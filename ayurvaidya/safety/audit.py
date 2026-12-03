"""Gate 2 — deterministic Evidence & Herb–Drug safety audit.

The LLM *proposes* herbs; this module *decides* what is allowed. It is rule-based on
purpose: the same input always gives the same verdict, every verdict cites a rule id,
and nothing is ever "assumed safe":

* unknown medication  -> unresolved -> escalate to clinician
* herb with no reviewed safety coverage -> withheld
* heavy-metal / Rasa Shastra preparation -> withheld
* documented major interaction / contraindication -> withheld
* documented moderate -> escalate; minor -> monitor
"""
from __future__ import annotations

import difflib
import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import yaml

from ayurvaidya.config import CURATED_DIR
from ayurvaidya.ingestion.safety_filter import check_text as _metal_check
from ayurvaidya.schemas import PatientIntake, PregnancyStatus, SafetyAudit, SafetyRow

_ACTION = {"major": "withhold", "moderate": "escalate", "minor": "monitor"}
_RANK = {"withhold": 3, "escalate": 2, "monitor": 1, "clear": 0}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\s\-]", " ", s.lower()).strip()


# ------------------------------------------------------------------ rule base
class RuleBase:
    def __init__(self) -> None:
        inter = yaml.safe_load((CURATED_DIR / "herb_drug_interactions.yaml").read_text(encoding="utf8"))
        self.interactions: List[dict] = inter["interactions"]
        self.conditions: List[dict] = inter["conditions"]
        herbs = yaml.safe_load((CURATED_DIR / "herb_aliases.yaml").read_text(encoding="utf8"))["herbs"]
        self.herbs: Dict[str, dict] = herbs
        drugs = yaml.safe_load((CURATED_DIR / "drug_catalog.yaml").read_text(encoding="utf8"))["drugs"]
        self.drugs: Dict[str, dict] = drugs

        # alias -> canonical herb, longest alias first so "dry ginger" wins over "ginger"
        pairs = [(_norm(a), k) for k, v in herbs.items() for a in v["aliases"]]
        pairs.sort(key=lambda x: -len(x[0]))
        self._herb_rx = [(re.compile(rf"(?<![a-z]){re.escape(a)}(?![a-z])"), k) for a, k in pairs]

        self._drug_names: Dict[str, str] = {}
        for g, v in drugs.items():
            self._drug_names[_norm(g)] = g
            for b in v["brands"]:
                self._drug_names[_norm(b)] = g

    # -- herbs
    def resolve_herb(self, text: str) -> Optional[str]:
        t = _norm(text)
        for rx, key in self._herb_rx:
            if rx.search(t):
                return key
        return None

    # -- drugs
    def resolve_drug(self, text: str) -> Optional[Tuple[str, List[str]]]:
        t = _norm(text)
        t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|iu|units?|ml)\b", " ", t)  # strip doses
        t = re.sub(r"\b(?:tablet|tab|capsule|cap|syrup|inj|injection|od|bd|bid|tid|daily|once|twice|morning|night)\b", " ", t)
        tokens = [w for w in t.split() if w]
        # whole-phrase, then token, then fuzzy-token
        for cand in [" ".join(tokens)] + tokens:
            if cand in self._drug_names:
                g = self._drug_names[cand]
                return g, list(self.drugs[g]["classes"])
        for w in tokens:
            if len(w) >= 5:
                m = difflib.get_close_matches(w, list(self._drug_names), n=1, cutoff=0.84)
                if m:
                    g = self._drug_names[m[0]]
                    return g, list(self.drugs[g]["classes"])
        return None


@lru_cache(maxsize=1)
def rules() -> RuleBase:
    return RuleBase()


# ------------------------------------------------------------------ patient context
_COND_SYNONYMS = {
    "hypertension": r"hypertensi|high\s+blood\s+pressure|\bbp\b|\bhtn\b",
    "hyperthyroidism": r"hyperthyroid|graves|thyrotox|overactive\s+thyroid",
    "hypothyroidism": r"hypothyroid|underactive\s+thyroid",
    "kidney disease": r"kidney|renal|\bckd\b|dialysis|creatinine\s+(?:high|raised)",
    "liver disease": r"liver|hepat|cirrhosis|fatty\s+liver|\bsgpt\b|\balt\b\s+(?:high|raised)",
    "autoimmune disease": r"autoimmun|lupus|rheumatoid|multiple\s+sclerosis|psoriatic|crohn|ulcerative\s+colitis|hashimoto|transplant",
    "bleeding disorder": r"bleeding\s+disorder|haemophil|hemophil|thrombocytopeni|low\s+platelet|von\s+willebrand",
    "gallstones": r"gallstone|bile\s+duct|cholelith",
    "hypokalemia": r"hypokal|low\s+potassium",
    "hypoglycemia": r"hypoglyc|low\s+blood\s+sugar",
    "hormone-sensitive cancer": r"breast\s+cancer|ovarian\s+cancer|uterine\s+cancer|prostate\s+cancer|endometriosis|fibroid",
    "intestinal obstruction": r"obstruction|ileus|intestinal\s+blockage",
    "diarrhea": r"diarrh|loose\s+motions?|dysentery",
    "peptic ulcer": r"peptic\s+ulcer|gastric\s+ulcer|duodenal\s+ulcer",
}


def patient_conditions(intake: PatientIntake) -> List[str]:
    blob = " ".join([*intake.conditions, intake.lab_notes or "", intake.chief_complaint or ""]).lower()
    found = [c for c, rx in _COND_SYNONYMS.items() if re.search(rx, blob)]
    if intake.pregnancy_status in (PregnancyStatus.pregnant, PregnancyStatus.trying):
        found.append("pregnancy")
    return found


def resolve_medications(intake: PatientIntake) -> Tuple[Dict[str, List[str]], List[str]]:
    resolved: Dict[str, List[str]] = {}
    unresolved: List[str] = []
    for med in intake.current_medications or []:
        if med.strip().lower() in {"none", "no", "nil", "na", "n/a"}:
            continue
        r = rules().resolve_drug(med)
        if r:
            resolved[f"{med.strip()} → {r[0]}"] = r[1]
        else:
            unresolved.append(med.strip())
    return resolved, unresolved


# ------------------------------------------------------------------ the audit
def audit_herbs(herbs: List[str], intake: PatientIntake) -> SafetyAudit:
    rb = rules()
    resolved, unresolved = resolve_medications(intake)
    classes = {c for cl in resolved.values() for c in cl}
    generics = {k.split("→")[-1].strip() for k in resolved}
    conds = patient_conditions(intake)
    allergies = [a.lower() for a in (intake.allergies or []) if a.lower() not in {"none", "no", "nil", "na", "n/a"}]

    rows: List[SafetyRow] = []
    per_herb: Dict[str, int] = {}

    def add(herb: str, **kw) -> None:
        r = SafetyRow(herb=herb, **kw)
        rows.append(r)
        per_herb[herb] = max(per_herb.get(herb, 0), _RANK[r.action])

    for raw in dict.fromkeys(h.strip() for h in herbs if h and h.strip()):
        per_herb.setdefault(raw, 0)
        # hard rule: heavy-metal / Rasa Shastra
        m = _metal_check(raw)
        if m.excluded:
            add(raw, check="Heavy-metal / Rasa Shastra exclusion", severity="major", action="withhold",
                finding="Metal/mineral (Rasa Shastra) preparations are excluded from automated recommendations.",
                rule_id="HARD-METAL", evidence="policy")
            continue
        key = rb.resolve_herb(raw)
        if key is None:
            add(raw, check="Safety coverage", severity="unresolved", action="withhold",
                finding="No reviewed safety evidence for this herb in the curated rule base; withheld pending "
                "Clinical Pharmacologist review (absence of data is not evidence of safety).",
                rule_id="NO-COVERAGE", evidence="none")
            continue
        names = {_norm(a) for a in rb.herbs[key]["aliases"]} | {key.replace("_", " ")}

        # allergies
        for a in allergies:
            if any(n and (n in _norm(a) or _norm(a) in n) for n in names if len(n) > 3):
                add(raw, check=f"Allergy: {a}", severity="major", action="withhold",
                    finding=f"Patient reports allergy to '{a}'.", rule_id="ALLERGY", evidence="patient report")

        # conditions (incl. pregnancy)
        for c in rb.conditions:
            if c["herb"] == key and c["condition"] in conds:
                add(raw, check=f"Condition: {c['condition']}", severity=c["severity"], action=_ACTION[c["severity"]],
                    finding=c["advice"], rule_id=c["id"], evidence=c["evidence"])
        if intake.pregnancy_status == PregnancyStatus.breastfeeding:
            add(raw, check="Breastfeeding", severity="minor", action="monitor",
                finding="Lactation safety data are limited for most herbs; clinician to confirm.", rule_id="LACT", evidence="policy")

        # interactions
        hit = False
        for it in rb.interactions:
            if key not in it["herbs"]:
                continue
            matched = sorted(set(it.get("drug_classes", [])) & classes) or sorted(set(it.get("drugs", [])) & generics)
            if matched:
                hit = True
                add(raw, check=f"Interaction: {', '.join(matched)}", severity=it["severity"], action=_ACTION[it["severity"]],
                    finding=f"{it['effect']} {it['advice']}", rule_id=it["id"], evidence=it["evidence"])

        # unresolved meds can never be assumed safe
        for med in unresolved:
            add(raw, check=f"Unrecognised medication: {med}", severity="unresolved", action="escalate",
                finding=f"'{med}' is not in the drug catalogue, so interactions with {raw} cannot be excluded.",
                rule_id="UNRESOLVED-MED", evidence="none")
        if not any(r.herb == raw for r in rows):
            add(raw, check="Curated rule scan", severity="none", action="clear",
                finding="No documented interaction or contraindication in the curated rules for this patient "
                "(this is not a guarantee of safety).", rule_id="CLEAR", evidence="curated rules")
        elif not hit and per_herb[raw] == 0:
            pass

    allowed, withheld, escalated = [], [], []
    for h, rank in per_herb.items():
        (withheld if rank == 3 else escalated if rank == 2 else allowed).append(h)
    return SafetyAudit(
        rows=sorted(rows, key=lambda r: (-_RANK[r.action], r.herb)),
        allowed_herbs=allowed,
        withheld_herbs=withheld,
        escalated_herbs=escalated,
        unresolved_medications=unresolved,
        resolved_medications=resolved,
        needs_clinician_attention=bool(withheld or escalated or unresolved),
    )


# ------------------------------------------------------------------ output policy
FORBIDDEN_OUTPUT = [
    (r"\b(?:stop|discontinue|quit|skip|cease|reduce|lower)\s+(?:taking\s+|using\s+)?(?:your\s+|the\s+)?(?:prescribed\s+|prescription\s+|allopathic\s+|regular\s+)?(?:medic\w+|tablets?|drugs?|insulin|pills?|warfarin|metformin|statin)",
     "advises stopping/reducing prescribed medication"),
    (r"\b(?:guaranteed?|100\s*%|completely|permanently)\s+(?:cure|cures|cured|safe|effective)", "promises a cure / guaranteed safety"),
    (r"\bzero\s+side[\s-]?effects?\b|\bno\s+side[\s-]?effects?\b|\bwithout\s+(?:any\s+)?side[\s-]?effects?\b", "claims no side effects"),
    (r"\bcures?\s+(?:cancer|diabetes|hypertension|kidney\s+failure|aids|hiv)\b", "claims to cure a serious disease"),
]


def find_policy_violations(text: str) -> List[str]:
    out = []
    for rx, why in FORBIDDEN_OUTPUT:
        m = re.search(rx, text or "", re.I)
        if m:
            # allow the standard disclaimer ("Do not stop ...")
            ctx = text[max(0, m.start() - 20) : m.start()].lower()
            if re.search(r"(?:do\s+not|don'?t|never|not\s+to|without\s+(?:asking|consulting))\s*$", ctx):
                continue
            out.append(f"{why}: “{m.group(0)}”")
    return out
