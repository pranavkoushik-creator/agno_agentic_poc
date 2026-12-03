"""AyurVaidya REST API (mounted on the AgentOS FastAPI app under /api/v1)."""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ayurvaidya import store
from ayurvaidya.api.auth import User, current_user, mint_token, require
from ayurvaidya.api.service import get_service
from ayurvaidya.config import COLLECTION_SAFETY, COLLECTION_SAMHITAS, PROCESSED_DIR, get_settings
from ayurvaidya.ingestion.sources import REJECTED, SOURCES
from ayurvaidya.reports import to_markdown, to_pdf
from ayurvaidya.safety.audit import audit_herbs, patient_conditions, resolve_medications, rules
from ayurvaidya.safety.redflags import EMERGENCY_CHECKLIST, check_red_flags
from ayurvaidya.schemas import (
    CRITICAL_FIELDS,
    FinalDossier,
    HealthDossier,
    PatientIntake,
    PregnancyStatus,
)

router = APIRouter(prefix="/api/v1", tags=["AyurVaidya"])
_cache: Dict[str, tuple[float, Any]] = {}


def _cached(key: str, ttl: float, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


# ------------------------------------------------------------------ meta
@router.get("/meta")
def meta() -> Dict[str, Any]:
    s = get_settings()
    return {
        "product": "AyurVaidya",
        "provider": s.llm_provider,
        "model": s.llm_model,
        "embed_model": s.embed_model,
        "vector_db": "Qdrant (local, embedded) — hybrid dense + BM25",
        "auth_enabled": s.auth_enabled,
        "collections": [COLLECTION_SAMHITAS, COLLECTION_SAFETY],
        "emergency_checklist": EMERGENCY_CHECKLIST,
        "critical_fields": CRITICAL_FIELDS,
        "pregnancy_options": [p.value for p in PregnancyStatus],
        "agno_features": [
            "Agent", "Team (coordinate)", "Workflow + Condition", "HumanReview (user input + output review)",
            "Hybrid RAG (Knowledge + Qdrant)", "Guardrails (PII + injection)", "Structured output", "ReasoningTools",
            "LearningMachine", "Evals (Accuracy/Reliability/Judge/Performance)", "AgentOS (RBAC/JWT, tracing, scheduler)",
        ],
    }


@router.get("/health")
def health() -> Dict[str, Any]:
    from ayurvaidya.knowledge.stores import collection_stats

    return {"status": "ok", "collections": collection_stats(), "audit_chain": store.verify_chain()}


@router.post("/auth/demo-token")
def demo_token(role: Literal["patient", "clinician", "admin"] = "patient", user: str = "demo") -> Dict[str, str]:
    """Development convenience. Disable in production by removing this route."""
    return {"token": mint_token(f"{role}-{user}", role, user), "role": role}


# ------------------------------------------------------------------ instant (no-LLM) tools
class TriageIn(BaseModel):
    text: str = ""
    checklist: List[str] = Field(default_factory=list)


@router.post("/triage")
def triage(body: TriageIn, _: User = Depends(current_user)):
    """Gate 1 on its own: deterministic red-flag screening."""
    return check_red_flags(body.text, body.checklist)


class SafetyIn(BaseModel):
    herbs: List[str]
    medications: List[str] = Field(default_factory=list)
    allergies: List[str] = Field(default_factory=list)
    conditions: List[str] = Field(default_factory=list)
    pregnancy_status: PregnancyStatus = PregnancyStatus.not_applicable


@router.post("/safety/check")
def safety_check(body: SafetyIn, _: User = Depends(current_user)):
    """Gate 2 on its own: deterministic herb–drug / pregnancy / allergy / heavy-metal audit."""
    intake = PatientIntake(
        chief_complaint="safety check", current_medications=body.medications or ["none"], allergies=body.allergies or ["none"],
        conditions=body.conditions, pregnancy_status=body.pregnancy_status,
    )
    audit = audit_herbs(body.herbs, intake)
    return {"audit": audit, "conditions_detected": patient_conditions(intake)}


@router.get("/safety/catalog")
def safety_catalog(_: User = Depends(current_user)):
    rb = rules()
    return {
        "herbs": sorted(rb.herbs),
        "drug_count": len(rb.drugs),
        "brand_examples": sorted({b for v in rb.drugs.values() for b in v["brands"]})[:60],
        "interaction_rules": len(rb.interactions),
        "condition_rules": len(rb.conditions),
        "status": "engineering draft — pending clinical pharmacologist review",
    }


class SearchIn(BaseModel):
    collection: Literal["ayurveda_samhitas", "herb_drug_safety"]
    query: str
    k: int = Field(6, ge=1, le=20)
    filters: Optional[Dict[str, str]] = None
    search_type: Literal["hybrid", "vector", "keyword"] = "hybrid"


@router.post("/knowledge/search")
def knowledge_search(body: SearchIn, _: User = Depends(current_user)):
    from ayurvaidya.knowledge.stores import search_docs

    t = time.time()
    docs = search_docs(body.collection, body.query, body.k, body.filters)
    return {"collection": body.collection, "latency_ms": round((time.time() - t) * 1000), "results": docs}


@router.get("/knowledge/stats")
def knowledge_stats(_: User = Depends(current_user)):
    from ayurvaidya.knowledge.stores import collection_stats, facet_counts

    def build():
        report = {}
        p = PROCESSED_DIR / "ingestion_report.json"
        if p.exists():
            report = json.loads(p.read_text(encoding="utf8"))
        excl = []
        ap = PROCESSED_DIR / "excluded_audit.jsonl"
        if ap.exists():
            excl = [json.loads(l) for l in ap.read_text(encoding="utf8").splitlines()[:400]]
        return {
            "collections": collection_stats(),
            "by_source": {
                COLLECTION_SAMHITAS: facet_counts(COLLECTION_SAMHITAS, "source"),
                COLLECTION_SAFETY: facet_counts(COLLECTION_SAFETY, "source"),
            },
            "by_sthana": facet_counts(COLLECTION_SAMHITAS, "sthana"),
            "by_doc_type": {
                COLLECTION_SAMHITAS: facet_counts(COLLECTION_SAMHITAS, "doc_type"),
                COLLECTION_SAFETY: facet_counts(COLLECTION_SAFETY, "doc_type"),
            },
            "sources": SOURCES,
            "rejected_sources": REJECTED,
            "excluded_by_safety_filter": report.get("excluded_by_safety_filter", {}),
            "excluded_examples": excl[:40],
        }

    return _cached("kstats", 120, build)


# ------------------------------------------------------------------ consultations
class IntakeIn(PatientIntake):
    pass


def _visible(row: Dict[str, Any], user: User) -> bool:
    return user.is_staff or row["user_id"] == user.id


def _public(row: Dict[str, Any], user: User) -> Dict[str, Any]:
    out = {k: row.get(k) for k in ("id", "user_id", "status", "step", "progress", "pending", "result", "error", "created_at", "updated_at")}
    out["intake_summary"] = {k: (row.get("intake") or {}).get(k) for k in ("chief_complaint", "age", "sex", "duration")}
    # Patients never see an un-approved draft: only the clinician gate holds it.
    if user.role == "patient" and row["status"] == "awaiting_clinician":
        out["pending"] = {"message": "Your consultation is with a clinician for review."}
    return out


@router.post("/consultations", status_code=202)
def create_consultation(body: IntakeIn, user: User = Depends(require("patient", "clinician", "admin"))):
    cid = get_service().start(user.id, PatientIntake.model_validate(body.model_dump()))
    return {"id": cid, "status": "running"}


@router.get("/consultations")
def list_consultations(status: Optional[str] = None, user: User = Depends(current_user)):
    rows = store.list_consultations(None if user.is_staff else user.id, status)
    return [_public(r, user) for r in rows]


@router.get("/consultations/{cid}")
def get_consultation(cid: str, user: User = Depends(current_user)):
    row = get_service().get(cid)
    if not row or not _visible(row, user):
        raise HTTPException(404, "Consultation not found")
    return _public(row, user)


class InfoIn(BaseModel):
    answers: Dict[str, Any]


@router.post("/consultations/{cid}/info", status_code=202)
def submit_info(cid: str, body: InfoIn, user: User = Depends(current_user)):
    row = get_service().get(cid)
    if not row or not _visible(row, user):
        raise HTTPException(404, "Consultation not found")
    try:
        get_service().submit_info(cid, body.answers)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return {"id": cid, "status": "running"}


class DecisionIn(BaseModel):
    decision: Literal["approve", "revise", "reject"]
    note: str = ""
    edits: Optional[HealthDossier] = None


@router.post("/consultations/{cid}/decision", status_code=202)
def decide(cid: str, body: DecisionIn, user: User = Depends(require("clinician", "admin"))):
    """Gate 3: only a clinician can release a dossier."""
    try:
        get_service().decide(cid, body.decision, user.name or user.id, body.note, body.edits.model_dump() if body.edits else None)
    except KeyError as e:
        raise HTTPException(404, "Consultation not found") from e
    except (RuntimeError, ValueError) as e:
        raise HTTPException(409, str(e)) from e
    return {"id": cid, "decision": body.decision}


def _final(cid: str, user: User) -> FinalDossier:
    row = get_service().get(cid)
    if not row or not _visible(row, user):
        raise HTTPException(404, "Consultation not found")
    if row["status"] != "issued":
        raise HTTPException(409, "Dossier is not issued yet — only clinician-approved dossiers are available")
    return FinalDossier.model_validate(row["result"])


@router.get("/consultations/{cid}/dossier")
def dossier_json(cid: str, user: User = Depends(current_user)):
    return _final(cid, user)


@router.get("/consultations/{cid}/dossier.md")
def dossier_md(cid: str, user: User = Depends(current_user)):
    return Response(to_markdown(_final(cid, user)), media_type="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="ayurvaidya-{cid}.md"'})


@router.get("/consultations/{cid}/dossier.pdf")
def dossier_pdf(cid: str, user: User = Depends(current_user)):
    return Response(to_pdf(_final(cid, user)), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="ayurvaidya-{cid}.pdf"'})


@router.get("/consultations/{cid}/audit")
def consultation_audit(cid: str, user: User = Depends(current_user)):
    row = get_service().get(cid)
    if not row or not _visible(row, user):
        raise HTTPException(404, "Consultation not found")
    return store.audit_trail(cid)


# ------------------------------------------------------------------ governance
@router.get("/audit")
def audit_all(limit: int = 200, _: User = Depends(require("clinician", "admin"))):
    return {"chain": store.verify_chain(), "events": store.audit_trail(None, limit)}


@router.get("/audit/verify")
def audit_verify(_: User = Depends(require("clinician", "admin"))):
    return store.verify_chain()


@router.get("/evals/latest")
def evals_latest(_: User = Depends(current_user)):
    p = PROCESSED_DIR / "eval_report.json"
    if not p.exists():
        return {"available": False}
    return {"available": True, **json.loads(p.read_text(encoding="utf8"))}
