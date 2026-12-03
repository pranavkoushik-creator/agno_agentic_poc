"""The AyurVaidya consultation workflow (Agno v3 Workflow).

    1  Intake & Guardrails      function   PII masking + injection defence, schema validation
    2  Collect Missing Intake   Step+HITL  pauses for structured user input ONLY when critical fields are missing
    3  Red-Flag Triage          function   Gate 1 (deterministic, no LLM)
    4  Emergency Route          Condition  -> urgent-care message and STOP — wellness path never runs
    5  Vaidya Team Analysis     Team       coordinate mode: Samhita Scholar + Clinical Pharmacologist
    6  Select Herbs             Agent      structured HerbProposal
    7  Gate 2: Safety Audit     function   deterministic herb–drug / pregnancy / allergy / heavy-metal audit
    8  Assemble Brief           function
    9  Draft Dossier            function   drafts HealthDossier, citation guard, audit enforcement
                                          HumanReview.requires_output_review -> Gate 3 clinician sign-off
                                          (reject + feedback => automatic re-draft)
    10 Finalize                 function   applies clinician decision, seals dossier, audit trail
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, Optional

from agno.run import RunContext
from agno.workflow import Condition, Step, Workflow
from agno.workflow.types import HumanReview, OnError, OnReject, StepInput, StepOutput

from ayurvaidya import store
from ayurvaidya.agents.citations import apply_guards
from ayurvaidya.agents.vaidya import (
    build_dossier_drafter,
    build_herb_selector,
    build_vaidya_team,
)
from ayurvaidya.case import case_for, consult_id_of
from ayurvaidya.db import get_db
from ayurvaidya.safety.audit import audit_herbs
from ayurvaidya.safety.guardrails import mask_pii_text, scan_injection
from ayurvaidya.safety.redflags import check_intake
from ayurvaidya.schemas import (
    CRITICAL_FIELDS,
    ApprovalRecord,
    FinalDossier,
    HealthDossier,
    HerbProposal,
    PatientIntake,
    SafetyAudit,
    missing_critical_fields,
)

# Fields that, if still missing after the pause, make it unsafe to continue.
HARD_REQUIRED = ("chief_complaint", "current_medications", "allergies")


# ------------------------------------------------------------------ conditional HITL step
class FlowFlags:
    """Per-workflow-instance flags shared between steps (one workflow instance per consultation)."""

    needs_info: bool = False


class ConditionalInputStep(Step):
    """A Step that pauses for structured user input ONLY when ``flags.needs_info`` is set.

    Agno decides pauses from ``step.human_review`` on top-level steps. A Condition can only ask for
    confirmation (never input), and steps nested in a Condition are not pause-checked, so we make the
    ``human_review`` property dynamic. This stays inside Agno's native pause/continue_run machinery.
    """

    def __init__(self, *args: Any, flags: FlowFlags, **kwargs: Any) -> None:
        self._flags = flags
        super().__init__(*args, **kwargs)

    @property  # type: ignore[override]
    def human_review(self):
        hr = self.__dict__.get("_hr")
        if hr is None or self._flags.needs_info:
            return hr
        from dataclasses import replace

        return replace(hr, requires_user_input=False)

    @human_review.setter
    def human_review(self, value) -> None:
        self.__dict__["_hr"] = value


# Agno dispatches on the exact step type; register our subclass as a plain Step.
from agno.workflow.types import StepType  # noqa: E402
from agno.workflow.workflow import STEP_TYPE_MAPPING  # noqa: E402

STEP_TYPE_MAPPING[ConditionalInputStep] = StepType.STEP


# ------------------------------------------------------------------ helpers
def _content_text(x: Any) -> str:
    if x is None:
        return ""
    if hasattr(x, "model_dump_json"):
        return x.model_dump_json(indent=2)
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, default=str)


def _intake(rc: RunContext) -> PatientIntake:
    return PatientIntake.model_validate(case_for(rc)["intake"])


def _mask_intake(i: PatientIntake) -> tuple[PatientIntake, list[str]]:
    """Mask PII in every free-text field with the same patterns as the Agno guardrail."""
    kinds: list[str] = []
    data = i.model_dump(mode="json")
    data["patient_name"] = None  # never forwarded to a model

    def m(s: Optional[str]) -> Optional[str]:
        if not s:
            return s
        out, k = mask_pii_text(s)
        kinds.extend(k)
        return out

    for f in ("chief_complaint", "duration", "prakriti", "sleep", "stress", "diet", "bowel_habits", "lab_notes"):
        data[f] = m(data.get(f))
    for f in ("current_medications", "allergies", "conditions"):
        if data.get(f):
            data[f] = [m(x) for x in data[f]]
    return PatientIntake.model_validate(data), sorted(set(kinds))


def _brief(i: PatientIntake) -> str:
    return (
        "PATIENT CASE (PII masked)\n"
        f"- Age/sex: {i.age or 'n/a'} / {i.sex or 'n/a'}\n"
        f"- Chief complaint: {i.chief_complaint}  (duration: {i.duration})\n"
        f"- Prakriti (if known): {i.prakriti or 'not established'}\n"
        f"- Agni: {i.agni.value if i.agni else 'n/a'}; Sleep: {i.sleep}; Stress: {i.stress or 'n/a'}\n"
        f"- Diet: {i.diet or 'n/a'}; Bowel habits: {i.bowel_habits}\n"
        f"- Current medications: {', '.join(i.current_medications or []) or 'n/a'}\n"
        f"- Allergies: {', '.join(i.allergies or []) or 'n/a'}\n"
        f"- Pregnancy status: {i.pregnancy_status.value if i.pregnancy_status else 'n/a'}\n"
        f"- Known conditions: {', '.join(i.conditions) or 'none reported'}\n"
        f"- Lab notes: {i.lab_notes or 'none'}\n"
    )


def _block(rc: RunContext, message: str) -> StepOutput:
    """Deliberate, clean stop (not a crash): the consultation ends as 'blocked' with a human-readable reason."""
    case_for(rc)["blocked"] = message
    return StepOutput(content=message, stop=True)


def _log(rc: RunContext, event: str, payload: Optional[dict] = None, actor: str = "system") -> None:
    store.audit(consult_id_of(rc), event, actor, payload)


# ------------------------------------------------------------------ steps
def make_intake_gate(flags: FlowFlags):
    def intake_gate(step_input: StepInput, run_context: RunContext) -> StepOutput:
        out = _intake_gate(step_input, run_context)
        flags.needs_info = bool(case_for(run_context).get("intake")) and bool(missing_critical_fields(_intake(run_context)))
        return out

    return intake_gate


def _intake_gate(step_input: StepInput, run_context: RunContext) -> StepOutput:
    raw = step_input.input
    data = json.loads(raw) if isinstance(raw, str) else (raw.model_dump() if hasattr(raw, "model_dump") else dict(raw or {}))
    try:
        intake = PatientIntake.model_validate(data)
    except Exception as e:  # noqa: BLE001
        _log(run_context, "intake_invalid", {"error": str(e)[:300]})
        return _block(run_context, f"Intake could not be validated: {e}")

    blob = " ".join(str(v) for v in data.values() if isinstance(v, (str, list)))
    if scan_injection(blob):
        _log(run_context, "prompt_injection_blocked")
        return _block(run_context, "Your message was blocked by the security guardrail (possible prompt injection).")

    masked, kinds = _mask_intake(intake)
    c = case_for(run_context)
    c["intake"] = masked.model_dump(mode="json")
    c["pii_masked"] = kinds
    _log(run_context, "intake_received", {"pii_masked": kinds, "missing": missing_critical_fields(masked)})
    return StepOutput(content=_brief(masked))


def has_missing_info(step_input: StepInput, run_context: RunContext) -> bool:
    return bool(missing_critical_fields(_intake(run_context)))


def collect_missing(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """Runs after the patient answered the structured prompt; merges answers into the intake."""
    answers: Dict[str, Any] = (step_input.additional_data or {}).get("user_input") or {}
    c = case_for(run_context)
    data = dict(c["intake"])
    for k, v in answers.items():
        if k in CRITICAL_FIELDS and v not in (None, "", []):
            data[k] = v
    merged, kinds = _mask_intake(PatientIntake.model_validate(data))
    c["intake"] = merged.model_dump(mode="json")
    still = [f for f in missing_critical_fields(merged) if f in HARD_REQUIRED]
    _log(run_context, "missing_info_collected", {"answered": list(answers), "still_missing": still})
    if still:
        return _block(run_context, f"Cannot continue safely — still missing: {', '.join(still)}. Please start again and complete these fields.")
    return StepOutput(content=_brief(merged))


def red_flag_gate(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """Gate 1 — deterministic triage on the (merged) intake. No LLM."""
    res = check_intake(_intake(run_context))
    c = case_for(run_context)
    c["red_flag"] = res.model_dump()
    _log(run_context, "red_flag_triage", {"triggered": res.triggered, "rules": [h.rule_id for h in res.hits]})
    return StepOutput(content=_brief(_intake(run_context)) + ("\nTRIAGE: EMERGENCY" if res.triggered else "\nTRIAGE: clear"))


def is_emergency(step_input: StepInput, run_context: RunContext) -> bool:
    return bool(case_for(run_context).get("red_flag", {}).get("triggered"))


def emergency_response(step_input: StepInput, run_context: RunContext) -> StepOutput:
    c = case_for(run_context)
    c["emergency"] = True
    _log(run_context, "emergency_routed", {"rules": [h["rule_id"] for h in c["red_flag"]["hits"]]})
    return StepOutput(content=c["red_flag"]["message"], stop=True)


def prepare_case(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """The Team's input: the masked case brief plus the exact task."""
    i = _intake(run_context)
    return StepOutput(
        content=(
            _brief(i)
            + "\nTASK: Run a full Ayurvedic consultation analysis for this patient. Scholar first (classical analysis with cited "
            "passages), then the Clinical Pharmacologist audits the proposed herbs against the medications, allergies, pregnancy "
            "status and conditions above. Return one consultation note."
        )
    )


def safety_audit_gate(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """Gate 2 — authoritative, deterministic audit of the herbs the selector proposed."""
    raw = step_input.previous_step_content
    try:
        proposal = raw if isinstance(raw, HerbProposal) else HerbProposal.model_validate(json.loads(raw) if isinstance(raw, str) else raw)
    except Exception:  # noqa: BLE001
        proposal = HerbProposal(herbs=[])
    c = case_for(run_context)
    c["proposal"] = proposal.model_dump()
    herbs = [h.herb for h in proposal.herbs]
    audit = audit_herbs(herbs, _intake(run_context)) if herbs else SafetyAudit()
    c["safety_audit"] = audit.model_dump()
    _log(run_context, "gate2_safety_audit", {"allowed": audit.allowed_herbs, "escalated": audit.escalated_herbs,
                                             "withheld": audit.withheld_herbs, "unresolved_meds": audit.unresolved_medications})
    lines = [f"GATE-2 VERDICT — allowed: {audit.allowed_herbs}; escalated (clinician review): {audit.escalated_herbs}; withheld: {audit.withheld_herbs}; unrecognised medications: {audit.unresolved_medications}"]
    lines += [f"  • {r.herb} [{r.action.upper()}] {r.check} ({r.rule_id}): {r.finding}" for r in audit.rows]
    return StepOutput(content="\n".join(lines))


def assemble_brief(step_input: StepInput, run_context: RunContext) -> StepOutput:
    c = case_for(run_context)
    analysis = _content_text(step_input.get_step_content("Vaidya Team Analysis")) if hasattr(step_input, "get_step_content") else ""
    audit_text = _content_text(step_input.previous_step_content)
    reg = c.get("retrieved", {})
    ids = ", ".join(sorted(reg))
    proposal = c.get("proposal", {})
    c["analysis"] = analysis
    brief = (
        _brief(_intake(run_context))
        + "\n=== CONSULTATION ANALYSIS (Samhita Scholar + Clinical Pharmacologist) ===\n" + analysis
        + "\n\n=== PROPOSED HERBS ===\n" + json.dumps(proposal, ensure_ascii=False)
        + "\n\n=== " + audit_text
        + f"\n\n=== RETRIEVED CITATION IDS YOU MAY USE === {ids or 'none'}\n"
        + "\n".join(f"[{k}] {v['name']} — {v['meta'].get('text') or v['meta'].get('source_title','')}, {v['meta'].get('sthana','')} {v['meta'].get('chapter','')}" for k, v in sorted(reg.items()))
    )
    return StepOutput(content=brief)


_drafter = None


def draft_dossier(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """Draft -> citation guard -> audit enforcement. The clinician reviews THIS output (Gate 3)."""
    global _drafter
    _drafter = _drafter or build_dossier_drafter()
    c = case_for(run_context)
    brief = _content_text(step_input.previous_step_content)
    fb = (step_input.additional_data or {}).get("rejection_feedback")
    if fb:
        _log(run_context, "clinician_requested_revision", {"feedback": fb}, actor="clinician")
        brief += f"\n\nCLINICIAN FEEDBACK (revise the previous draft to address all of it):\n{fb}\n\nPREVIOUS DRAFT:\n{c.get('draft_json','')}"
    audit = SafetyAudit.model_validate(c.get("safety_audit") or {})
    reg = c.get("retrieved", {})

    resp = _drafter.run(brief, dependencies={"consult_id": consult_id_of(run_context)})
    draft = resp.content
    if not isinstance(draft, HealthDossier):
        raise ValueError(f"Drafter did not return a HealthDossier (got {type(draft).__name__}): {str(draft)[:300]}")
    guarded, notes = apply_guards(draft, reg, audit)
    # Quality flags the clinician must see (a weak model can fail silently otherwise)
    if not (c.get("proposal") or {}).get("herbs"):
        notes.append("QUALITY: the herb-selection step proposed no herbs — review or request a revision.")
    if not reg:
        notes.append("QUALITY: no classical passages were retrieved — the dossier is ungrounded.")
    elif not guarded.citations:
        notes.append("QUALITY: passages were retrieved but the draft cites none of them.")
    final = FinalDossier(
        dossier_id="D-" + uuid.uuid4().hex[:8].upper(),
        dossier=guarded,
        safety_audit=audit,
        approval=ApprovalRecord(status="pending"),
    )
    c["draft_json"] = final.model_dump_json()
    c["guard_notes"] = notes
    _log(run_context, "draft_generated", {"dossier_id": final.dossier_id, "guard_notes": notes, "citations": len(guarded.citations)})
    return StepOutput(content=final.model_dump_json(indent=2))


def finalize(step_input: StepInput, run_context: RunContext) -> StepOutput:
    """Gate 3 outcome: apply the clinician's recorded decision and seal the dossier."""
    from datetime import datetime, timezone

    cid = consult_id_of(run_context)
    c = case_for(run_context)
    final = FinalDossier.model_validate_json(c["draft_json"])
    dec = store.latest_decision(cid)
    if not dec or dec["decision"] not in ("approved", "revised"):
        _log(run_context, "dossier_not_issued", {"reason": "no clinician approval on record"})
        return _block(run_context, "Not issued: no clinician approval recorded.")
    if dec.get("edits"):
        edited = HealthDossier.model_validate(dec["edits"])
        guarded, notes = apply_guards(edited, c.get("retrieved", {}), final.safety_audit)  # edits stay under the guards
        final.dossier = guarded
        c.setdefault("guard_notes", []).extend(notes)
    final.approval = ApprovalRecord(
        status="revised" if dec.get("edits") else "approved",
        clinician_name=dec["clinician"],
        clinician_note=dec.get("note") or "",
        decided_at=datetime.now(timezone.utc).isoformat(),
    )
    c["final"] = final.model_dump()
    _log(run_context, "dossier_issued", {"dossier_id": final.dossier_id, "status": final.approval.status}, actor=dec["clinician"])
    return StepOutput(content=final.model_dump_json(indent=2))


# ------------------------------------------------------------------ workflow
INTAKE_PROMPT_SCHEMA = [
    {"name": "chief_complaint", "field_type": "str", "description": CRITICAL_FIELDS["chief_complaint"], "required": False},
    {"name": "duration", "field_type": "str", "description": CRITICAL_FIELDS["duration"], "required": False},
    {"name": "agni", "field_type": "str", "description": CRITICAL_FIELDS["agni"], "required": False},
    {"name": "sleep", "field_type": "str", "description": CRITICAL_FIELDS["sleep"], "required": False},
    {"name": "bowel_habits", "field_type": "str", "description": CRITICAL_FIELDS["bowel_habits"], "required": False},
    {"name": "current_medications", "field_type": "list", "description": CRITICAL_FIELDS["current_medications"], "required": False},
    {"name": "allergies", "field_type": "list", "description": CRITICAL_FIELDS["allergies"], "required": False},
    {"name": "pregnancy_status", "field_type": "str", "description": CRITICAL_FIELDS["pregnancy_status"], "required": False},
]


def _fail_closed(steps) -> None:
    """Agno's default ``on_error`` is *skip*: a crashed step would silently be bypassed and the run would carry on
    — unacceptable for a safety product. Force every step (and nested step) to FAIL the workflow instead."""
    for s in steps:
        hr = s.__dict__.get("_hr") or getattr(s, "human_review", None)
        if hr is not None:
            hr.on_error = OnError.fail
        _fail_closed(getattr(s, "steps", None) or [])


def build_consultation_workflow() -> Workflow:
    wf = _build_consultation_workflow()
    _fail_closed(wf.steps)
    return wf


def _build_consultation_workflow() -> Workflow:
    flags = FlowFlags()
    return Workflow(
        id="ayurvaidya-consultation",
        name="AyurVaidya Consultation",
        description="Safety-first Ayurvedic consultation: intake → red-flag triage → Vaidya Team → safety audit → clinician sign-off",
        db=get_db(),
        steps=[
            Step(name="Intake & Guardrails", executor=make_intake_gate(flags), description="PII masking, prompt-injection defence, schema validation"),
            ConditionalInputStep(
                name="Collect Missing Intake",
                description="Pauses ONLY if safety-critical fields are missing — asks the patient instead of guessing",
                executor=collect_missing,
                flags=flags,
                human_review=HumanReview(
                    requires_user_input=True,
                    user_input_message="A few safety-critical details are missing. Please complete them so I never have to guess.",
                    user_input_schema=INTAKE_PROMPT_SCHEMA,
                ),
            ),
            Step(name="Red-Flag Triage", executor=red_flag_gate, description="Gate 1 — deterministic emergency screening"),
            Condition(
                name="Emergency Route",
                description="Acute red flag → urgent-care guidance and STOP",
                evaluator=is_emergency,
                steps=[Step(name="Emergency Response", executor=emergency_response)],
            ),
            Step(name="Prepare Case", executor=prepare_case),
            Step(name="Vaidya Team Analysis", team=build_vaidya_team(), description="Coordinate-mode: Samhita Scholar + Clinical Pharmacologist"),
            Step(name="Select Herbs", agent=build_herb_selector(), description="Structured HerbProposal"),
            Step(name="Gate 2: Safety Audit", executor=safety_audit_gate, description="Deterministic herb–drug / pregnancy / allergy / heavy-metal audit"),
            Step(name="Assemble Brief", executor=assemble_brief),
            Step(
                name="Draft Dossier",
                executor=draft_dossier,
                description="Draft + citation guard; Gate 3 clinician review",
                human_review=HumanReview(
                    requires_output_review=True,
                    output_review_message="Clinician sign-off required before this dossier can be issued to the patient.",
                    on_reject=OnReject.retry,
                    max_retries=3,
                ),
            ),
            Step(name="Finalize", executor=finalize, description="Apply clinician decision and seal the dossier"),
        ],
    )
