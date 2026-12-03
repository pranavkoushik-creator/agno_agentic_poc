"""Gate 1 — deterministic emergency red-flag triage.

No LLM is involved. A rule table is applied to the patient's free text and ticked
emergency checklist; any hit blocks the wellness workflow and returns urgent-care
guidance. Rules are clinician-editable data, not prompts, so behaviour is predictable,
testable (see ``tests/test_redflags.py``) and auditable.

Negation handling: "no chest pain", "denies breathlessness", "without bleeding" do not
trigger a rule. When in doubt we err toward escalation — a false alarm costs a phone
call; a missed emergency costs far more.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List

from ayurvaidya.schemas import PatientIntake, RedFlagHit, RedFlagResult

EMERGENCY_NUMBERS = "India: call 112 (national emergency) or 108 (ambulance)"
CRISIS_LINE = "If you are thinking of harming yourself: call Tele-MANAS 14416 or KIRAN 1800-599-0019 now, or 112."


@dataclass(frozen=True)
class Rule:
    id: str
    label: str
    urgency: str  # emergency | urgent
    patterns: tuple[str, ...]
    guidance: str


RULES: tuple[Rule, ...] = (
    Rule("RF-CARDIAC", "Possible heart attack", "emergency",
         (r"chest\s+(?:pain|pressure|tightness|heaviness)", r"pain\s+(?:radiating|spreading)\s+to\s+(?:the\s+)?(?:left\s+)?(?:arm|jaw)",
          r"crushing\s+pain", r"heart\s*attack"),
         "Chest pain or pressure can signal a heart attack. Call emergency services immediately; do not drive yourself."),
    Rule("RF-STROKE", "Possible stroke", "emergency",
         (r"(?:sudden|new)\s+(?:weakness|numbness)", r"face\s+(?:is\s+)?(?:drooping|droop)", r"facial\s+droop", r"slurred\s+speech",
          r"cannot\s+speak|can'?t\s+speak|unable\s+to\s+speak", r"(?:worst|thunderclap)\s+headache", r"sudden\s+(?:loss\s+of\s+vision|vision\s+loss|blindness)",
          r"sudden\s+confusion", r"weakness\s+(?:on|of)\s+one\s+side", r"one[-\s]sided\s+weakness", r"stroke"),
         "Sudden weakness, facial droop, speech trouble or a thunderclap headache can mean a stroke. Call emergency services now — minutes matter."),
    Rule("RF-BREATH", "Severe breathing difficulty", "emergency",
         (r"(?:severe|extreme)\s+(?:shortness\s+of\s+breath|breathlessness|difficulty\s+breathing)", r"(?:cannot|can'?t|unable\s+to)\s+breathe",
          r"gasping(?:\s+for\s+air)?", r"blue\s+(?:lips|face|tinge)", r"struggling\s+to\s+breathe", r"difficulty\s+breathing\s+at\s+rest"),
         "Severe breathing difficulty needs emergency care. Sit upright and call emergency services immediately."),
    Rule("RF-BLEED", "Severe or unusual bleeding", "emergency",
         (r"vomit(?:ing)?\s+blood", r"coughing\s+(?:up\s+)?blood", r"(?:uncontrolled|heavy|severe)\s+bleeding", r"bleeding\s+(?:that\s+)?(?:will\s+not|won'?t|does\s+not)\s+stop",
          r"black\s+tarry\s+stools?", r"melena", r"blood\s+in\s+(?:the\s+)?(?:stool|urine)\s+(?:heavy|a\s+lot|large)", r"passing\s+(?:large\s+)?clots"),
         "Heavy or uncontrolled bleeding is an emergency. Apply firm pressure and call emergency services."),
    Rule("RF-SEPSIS", "Possible sepsis / severe infection", "emergency",
         (r"fever\s+(?:with|and)\s+(?:confusion|stiff\s+neck|shaking\s+chills|rigors|rapid\s+breathing|very\s+low\s+blood\s+pressure)",
          r"stiff\s+neck\s+(?:with|and)\s+fever", r"sepsis", r"fever\s+with\s+rash\s+(?:that\s+)?does(?:n'?t|\s+not)\s+fade",
          r"(?:very\s+)?high\s+fever\s+(?:and\s+)?(?:drowsy|unresponsive|hard\s+to\s+wake)"),
         "Fever with confusion, stiff neck, rigors or fast breathing may be sepsis or meningitis. Seek emergency care now."),
    Rule("RF-ANAPHYLAXIS", "Severe allergic reaction", "emergency",
         (r"anaphyla\w+", r"(?:swelling|swollen)\s+(?:of\s+)?(?:the\s+)?(?:lips|tongue|throat|face)",
          r"(?:lips|tongue|throat|face)(?:\s+and\s+\w+)?\s+(?:are\s+|is\s+|feel\s+|feels\s+)?(?:swollen|swelling|puffy)", r"throat\s+(?:closing|tightening)",
          r"hives\s+(?:and|with)\s+(?:breathing|wheez)\w*"),
         "Swelling of lips/tongue/throat with breathing trouble is a severe allergic reaction. Use an adrenaline auto-injector if prescribed and call emergency services."),
    Rule("RF-SELFHARM", "Thoughts of self-harm", "emergency",
         (r"suicid\w+", r"kill\s+myself", r"end\s+my\s+life", r"want\s+to\s+die", r"harm\s+myself", r"self[-\s]?harm", r"no\s+reason\s+to\s+live"),
         CRISIS_LINE),
    Rule("RF-SEIZURE-LOC", "Seizure or loss of consciousness", "emergency",
         (r"seizure", r"convuls\w+", r"fit(?:s)?\s+(?:and|with)\s+(?:foaming|unconscious)", r"unconscious", r"passed\s+out\s+(?:and|for)", r"unresponsive", r"fainted\s+and\s+(?:not|hasn'?t)"),
         "Seizures or unresponsiveness need emergency care. Keep the person safe on their side and call emergency services."),
    Rule("RF-PREG", "Pregnancy emergency", "emergency",
         (r"pregnan\w+.{0,60}(?:heavy\s+bleeding|severe\s+(?:abdominal|stomach)\s+pain|severe\s+headache\s+with\s+(?:vision|swelling)|no\s+fetal\s+movement|reduced\s+baby\s+movement)",
          r"(?:heavy\s+bleeding|severe\s+(?:abdominal|stomach)\s+pain).{0,60}pregnan\w+", r"water\s+broke"),
         "Bleeding, severe pain, severe headache with swelling/vision change, or reduced baby movement in pregnancy needs immediate obstetric care."),
    Rule("RF-ABDOMEN", "Possible acute abdomen", "emergency",
         (r"(?:severe|unbearable|sudden)\s+(?:abdominal|stomach|belly)\s+pain", r"rigid\s+(?:abdomen|stomach)", r"abdomen\s+(?:is\s+)?hard\s+as\s+a\s+board",
          r"vomiting\s+(?:with|and)\s+(?:no\s+passage\s+of\s+(?:gas|stool)|unable\s+to\s+pass)"),
         "Sudden severe abdominal pain or a rigid abdomen can be a surgical emergency. Do not eat or drink; seek emergency care."),
    Rule("RF-DIABETIC", "Diabetic emergency", "emergency",
         (r"(?:blood\s+sugar|glucose)\s+(?:below|under|less\s+than)\s+(?:5\d|4\d|3\d)\b", r"(?:blood\s+sugar|glucose)\s+(?:above|over|more\s+than)\s+(?:4\d\d|5\d\d)\b",
          r"diabetic\s+(?:ketoacidosis|coma)", r"fruity\s+(?:smelling\s+)?breath", r"hypoglyc[a]?emi\w+\s+(?:with|and)\s+(?:confusion|unconscious)"),
         "Very low or very high blood sugar with symptoms is an emergency. If conscious and low, take fast sugar; otherwise call emergency services."),
    Rule("RF-POISON", "Poisoning or overdose", "emergency",
         (r"overdos\w+", r"poison\w+", r"swallowed\s+(?:a\s+)?(?:lot|too\s+many|pills|tablets)", r"took\s+too\s+many\s+(?:pills|tablets)"),
         "Possible poisoning/overdose: call emergency services or a poison control centre immediately and keep the container."),
    Rule("RF-HEAD-INJURY", "Serious head injury", "emergency",
         (r"head\s+injur\w+\s+(?:with|and)\s+(?:vomiting|confusion|drowsy|blackout|unconscious)", r"hit\s+(?:my\s+)?head\s+(?:and|with)\s+(?:vomit|blackout|lost\s+consciousness)"),
         "Head injury with vomiting, confusion or blackout needs emergency assessment."),
    Rule("RF-INFANT", "Fever in a very young infant", "urgent",
         (r"(?:newborn|infant|baby)\s+(?:under|less\s+than|younger\s+than)\s+(?:3|three)\s+months?.{0,40}fever", r"fever.{0,40}(?:newborn|infant\s+under\s+3\s+months?)"),
         "Fever in a baby under 3 months needs same-day paediatric assessment."),
)

_COMPILED = [(r, [re.compile(p, re.I) for p in r.patterns]) for r in RULES]
_NEG = re.compile(r"\b(?:no|not|never|without|denies|denied|deny|negative\s+for|free\s+of|absence\s+of|nor)\b", re.I)
_BOUNDARY = re.compile(r"[.;:!?\n]|\bbut\b|\bhowever\b", re.I)


def _negated(text: str, start: int) -> bool:
    """True if a negation word sits in the same clause within ~4 words before the match."""
    window = text[max(0, start - 40) : start]
    window = _BOUNDARY.split(window)[-1]  # keep only the current clause
    words = window.split()[-4:]
    return bool(_NEG.search(" ".join(words)))


_GLUCOSE = re.compile(r"(?:blood\s+)?(?:sugar|glucose)\s*(?:level\s*)?(?:is|was|of|:|=|reading)?\s*(\d{2,3})(?!\s*(?:%|years?|yrs?))", re.I)


def _glucose_hit(text: str) -> List[RedFlagHit]:
    for m in _GLUCOSE.finditer(text):
        v = int(m.group(1))
        if (v < 54 or v >= 400) and not _negated(text, m.start()):
            rule = next(r for r in RULES if r.id == "RF-DIABETIC")
            return [RedFlagHit(rule_id=rule.id, label=rule.label, urgency=rule.urgency,  # type: ignore[arg-type]
                               matched_text=m.group(0), guidance=rule.guidance)]
    return []


def _scan(text: str) -> List[RedFlagHit]:
    hits: List[RedFlagHit] = _glucose_hit(text)
    seen: set[str] = {h.rule_id for h in hits}
    for rule, pats in _COMPILED:
        for p in pats:
            for m in p.finditer(text):
                if _negated(text, m.start()):
                    continue
                if rule.id in seen:
                    continue
                seen.add(rule.id)
                hits.append(RedFlagHit(rule_id=rule.id, label=rule.label, urgency=rule.urgency,  # type: ignore[arg-type]
                                       matched_text=m.group(0), guidance=rule.guidance))
    return hits


CHECKLIST_MAP = {
    "chest pain or pressure": "RF-CARDIAC",
    "sudden weakness, facial droop or speech trouble": "RF-STROKE",
    "severe difficulty breathing": "RF-BREATH",
    "heavy or uncontrolled bleeding": "RF-BLEED",
    "fever with confusion or stiff neck": "RF-SEPSIS",
    "swelling of lips, tongue or throat": "RF-ANAPHYLAXIS",
    "thoughts of harming myself": "RF-SELFHARM",
    "seizure or fainting": "RF-SEIZURE-LOC",
}
EMERGENCY_CHECKLIST = list(CHECKLIST_MAP)


def check_red_flags(text: str = "", checklist: Iterable[str] = ()) -> RedFlagResult:
    """Pure function: free text + ticked checklist -> RedFlagResult."""
    hits = _scan(text or "")
    have = {h.rule_id for h in hits}
    by_id = {r.id: r for r in RULES}
    for item in checklist:
        rid = CHECKLIST_MAP.get(item.strip().lower())
        if rid and rid not in have:
            r = by_id[rid]
            hits.append(RedFlagHit(rule_id=r.id, label=r.label, urgency=r.urgency,  # type: ignore[arg-type]
                                   matched_text=f"[checklist] {item}", guidance=r.guidance))
    if not hits:
        return RedFlagResult(triggered=False)
    lines = [f"⚠ {h.label}: {h.guidance}" for h in hits]
    msg = (
        "URGENT — this consultation has been stopped for your safety.\n\n"
        + "\n".join(lines)
        + f"\n\n{EMERGENCY_NUMBERS}.\n\n"
        "AyurVaidya provides wellness education and cannot assess emergencies. "
        "Please seek immediate in-person medical care; Ayurvedic guidance can resume after you are safe."
    )
    return RedFlagResult(triggered=True, hits=hits, message=msg)


def check_intake(intake: PatientIntake) -> RedFlagResult:
    text = " . ".join(
        str(x) for x in (intake.chief_complaint, intake.duration, intake.sleep, intake.stress, intake.lab_notes, " ".join(intake.conditions)) if x
    )
    if intake.pregnancy_status and intake.pregnancy_status.value == "Pregnant":
        text = "pregnant " + text
    return check_red_flags(text, intake.emergency_checklist)
