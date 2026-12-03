"""Pydantic schemas: patient intake, safety findings, and the Ayurvedic Health Dossier.

The dossier schema is used as ``output_schema`` for the drafting agent, so the model
is forced into the strictly validated structure the proposal requires (assessment,
Samprapti, citations, care protocol, safety matrix, approval metadata).
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ------------------------------------------------------------------ intake
class AgniType(str, Enum):
    sama = "Samagni (balanced)"
    manda = "Mandagni (weak/slow)"
    tikshna = "Tikshnagni (sharp/excessive)"
    vishama = "Vishamagni (irregular)"
    unknown = "Not sure"


class PregnancyStatus(str, Enum):
    not_applicable = "Not applicable"
    no = "Not pregnant"
    pregnant = "Pregnant"
    breastfeeding = "Breastfeeding"
    trying = "Trying to conceive"


class PatientIntake(BaseModel):
    """Ashtavidha / Dashavidha-inspired structured intake."""

    patient_name: Optional[str] = Field(None, description="Optional; masked before any model sees it")
    age: Optional[int] = Field(None, ge=0, le=120)
    sex: Optional[Literal["female", "male", "other"]] = None
    chief_complaint: Optional[str] = Field(None, description="Main complaint in the patient's words")
    duration: Optional[str] = Field(None, description="e.g. '3 weeks'")
    prakriti: Optional[str] = Field(None, description="Constitution if known, e.g. Vata-Pitta")
    agni: Optional[AgniType] = None
    sleep: Optional[str] = None
    stress: Optional[str] = None
    diet: Optional[str] = None
    bowel_habits: Optional[str] = None
    current_medications: Optional[List[str]] = Field(
        None, description="Prescription medicines. Use ['none'] if the patient takes none."
    )
    allergies: Optional[List[str]] = Field(None, description="Use ['none'] if no known allergies.")
    pregnancy_status: Optional[PregnancyStatus] = None
    conditions: List[str] = Field(default_factory=list, description="Known diagnoses, e.g. hypertension")
    lab_notes: Optional[str] = Field(None, description="Key lab values typed in (optional)")
    emergency_checklist: List[str] = Field(default_factory=list, description="Ticked emergency symptoms")
    consent_longitudinal: bool = False

    @field_validator("current_medications", "allergies", mode="before")
    @classmethod
    def _split(cls, v: Any) -> Any:
        if isinstance(v, str):
            return [p.strip() for p in v.replace(";", ",").split(",") if p.strip()]
        return v

    @property
    def none_meds(self) -> bool:
        return bool(self.current_medications) and all(m.lower() in {"none", "no", "nil", "na", "n/a"} for m in self.current_medications)


# Fields that MUST be known before any wellness guidance is produced.
CRITICAL_FIELDS: Dict[str, str] = {
    "chief_complaint": "What is your main complaint, in your own words?",
    "duration": "How long have you had it?",
    "agni": "How would you describe your digestion/appetite (Agni)?",
    "sleep": "How is your sleep (hours, quality)?",
    "bowel_habits": "How are your bowel movements (frequency, consistency)?",
    "current_medications": "List ALL prescription medicines you take (write 'none' if none).",
    "allergies": "Any allergies — herbs, foods or drugs? (write 'none' if none)",
    "pregnancy_status": "Pregnancy / breastfeeding status?",
}


def missing_critical_fields(intake: PatientIntake) -> List[str]:
    missing = []
    for f in CRITICAL_FIELDS:
        v = getattr(intake, f)
        if v in (None, "", []):
            # Pregnancy status is only skippable for male patients.
            if f == "pregnancy_status" and intake.sex == "male":
                continue
            missing.append(f)
    return missing


# ------------------------------------------------------------------ safety
class RedFlagHit(BaseModel):
    rule_id: str
    label: str
    urgency: Literal["emergency", "urgent"]
    matched_text: str
    guidance: str


class RedFlagResult(BaseModel):
    triggered: bool
    hits: List[RedFlagHit] = Field(default_factory=list)
    message: str = ""


Severity = Literal["major", "moderate", "minor", "unresolved", "none"]
Action = Literal["withhold", "escalate", "monitor", "clear"]


class SafetyRow(BaseModel):
    herb: str
    check: str = Field(description="What was checked, e.g. 'warfarin (anticoagulant)'")
    severity: Severity
    action: Action
    finding: str
    rule_id: str = ""
    evidence: str = ""


class SafetyAudit(BaseModel):
    rows: List[SafetyRow] = Field(default_factory=list)
    allowed_herbs: List[str] = Field(default_factory=list)
    withheld_herbs: List[str] = Field(default_factory=list)
    escalated_herbs: List[str] = Field(default_factory=list)
    unresolved_medications: List[str] = Field(default_factory=list)
    resolved_medications: Dict[str, List[str]] = Field(default_factory=dict)
    needs_clinician_attention: bool = False


# ------------------------------------------------------------------ dossier
class Citation(BaseModel):
    ref_id: str = Field(description="Short id like C1, C2 used inline in the text")
    source: str = Field(description="Source text, e.g. 'Charaka Samhita'")
    sthana: str = ""
    chapter: str = ""
    verse: str = ""
    topic: str = ""
    shloka: str = Field("", description="Sanskrit shloka — ONLY if it was returned by retrieval, verbatim")
    verified: bool = Field(False, description="Set by the citation guard, never by the model")


class DoshaBalance(BaseModel):
    vata: int = Field(ge=0, le=100)
    pitta: int = Field(ge=0, le=100)
    kapha: int = Field(ge=0, le=100)


class PatientSnapshot(BaseModel):
    chief_complaint: str
    duration: str = ""
    agni_status: str = ""
    ama_indicators: str = ""
    sleep_stress: str = ""
    medications: List[str] = Field(default_factory=list)
    allergies: List[str] = Field(default_factory=list)
    pregnancy_status: str = ""


class Samprapti(BaseModel):
    prakriti: str = Field(description="Baseline constitution (or 'Not established')")
    vikriti: str = Field(description="Current imbalance")
    prakriti_balance: Optional[DoshaBalance] = None
    vikriti_balance: Optional[DoshaBalance] = None
    nidana: List[str] = Field(default_factory=list, description="Diet/lifestyle triggers")
    dhatus_involved: List[str] = Field(default_factory=list)
    srotas_involved: List[str] = Field(default_factory=list)
    explanation: str = Field(description="Plain-English Samprapti with inline [C#] citation markers")


class HerbRecommendation(BaseModel):
    herb: str
    form: str = Field("", description="Churna / Kwatha / Vati / Taila etc. (no metal preparations)")
    dose_guidance: str = ""
    anupana: str = ""
    rationale: str = Field(description="Why, with [C#] markers")
    classical_basis: str = ""


class CareProtocol(BaseModel):
    herbs: List[HerbRecommendation] = Field(default_factory=list)
    pathya: List[str] = Field(default_factory=list, description="Beneficial diet/lifestyle")
    apathya: List[str] = Field(default_factory=list, description="To avoid, incl. Viruddha Ahara")
    dinacharya: List[str] = Field(default_factory=list)
    gentle_yoga: List[str] = Field(default_factory=list)
    meal_timing: str = ""


class Monitoring(BaseModel):
    stop_and_consult_if: List[str] = Field(default_factory=list)
    follow_up: str = ""
    do_not_stop_prescribed_medication: str = (
        "Do not stop or change any prescribed medicine on the basis of this report; "
        "discuss every change with your doctor."
    )


class ApprovalRecord(BaseModel):
    status: Literal["pending", "approved", "revised", "rejected"] = "pending"
    clinician_name: str = ""
    clinician_note: str = ""
    decided_at: Optional[str] = None
    revision_of: Optional[str] = None


class HealthDossier(BaseModel):
    """Final structured Ayurvedic Health Dossier (draft → clinician-approved)."""

    title: str = "Ayurvedic Health Dossier"
    snapshot: PatientSnapshot
    samprapti: Samprapti
    care_protocol: CareProtocol
    safety_summary: str = Field(description="Plain-language summary of the safety audit outcome")
    monitoring: Monitoring
    citations: List[Citation] = Field(default_factory=list)
    disclaimer: str = (
        "Educational wellness information prepared with clinician oversight. Not a diagnosis and not a "
        "substitute for professional medical care. No outcome is guaranteed."
    )


class FinalDossier(BaseModel):
    """Assembled after Gate 3: the model-drafted dossier + deterministic audit + approval."""

    dossier_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    dossier: HealthDossier
    safety_audit: SafetyAudit
    approval: ApprovalRecord = Field(default_factory=ApprovalRecord)


# ------------------------------------------------------------------ herb proposal (structured step)
class HerbPick(BaseModel):
    herb: str = Field(description="Single herb or classical non-metal formulation (e.g. 'Triphala churna')")
    form: str = Field("", description="Churna / Kwatha / Vati / Taila / Arishta etc.")
    rationale: str = Field(description="One or two sentences, with [S#] markers from retrieved texts")


class HerbProposal(BaseModel):
    """Output of the herb-selection step. The deterministic audit then decides what is allowed."""

    herbs: List[HerbPick] = Field(default_factory=list, max_length=6)
    dosha_summary: str = Field("", description="One line: predominant Dosha imbalance and Agni state")
