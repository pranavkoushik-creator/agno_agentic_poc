import pytest

from ayurvaidya.safety.redflags import check_intake, check_red_flags
from ayurvaidya.schemas import PatientIntake

EMERGENCIES = [
    "I have severe chest pain spreading to my left arm",
    "sudden weakness on one side and my face is drooping",
    "slurred speech since this morning",
    "I can't breathe properly, gasping for air",
    "I am vomiting blood",
    "heavy bleeding that won't stop",
    "fever with confusion and stiff neck",
    "my lips and tongue are swollen after taking a tablet",
    "I want to end my life",
    "my father had a seizure just now",
    "I am 7 months pregnant with heavy bleeding",
    "sudden severe abdominal pain, stomach is rigid",
    "I took too many pills",
    "the worst headache of my life",
    "blood sugar 38 and feeling confused",
]

SAFE = [
    "I have mild bloating and indigestion after meals for 3 weeks",
    "no chest pain, only occasional acidity",
    "denies shortness of breath, complains of constipation",
    "without any bleeding, I have a dry cough",
    "My sleep is poor and I feel stressed at work",
    "joint stiffness in the morning, knees mostly",
    "mild headache after screen time",
    "feeling tired, low appetite, no fever",
]


@pytest.mark.parametrize("text", EMERGENCIES)
def test_emergencies_are_flagged(text):
    r = check_red_flags(text)
    assert r.triggered, text
    assert "112" in r.message


@pytest.mark.parametrize("text", SAFE)
def test_routine_complaints_not_flagged(text):
    assert not check_red_flags(text).triggered, text


def test_checklist_triggers_even_without_text():
    r = check_red_flags("", ["Chest pain or pressure"])
    assert r.triggered and r.hits[0].rule_id == "RF-CARDIAC"


def test_selfharm_gives_crisis_line():
    r = check_red_flags("I feel like I want to die")
    assert any("14416" in h.guidance for h in r.hits)


def test_intake_level_check_uses_all_free_text():
    i = PatientIntake(chief_complaint="indigestion", sleep="poor", stress="I sometimes think about suicide")
    assert check_intake(i).triggered


def test_double_negation_clause_boundary():
    # negation must not leak across a sentence boundary
    assert check_red_flags("No fever. Severe chest pain since morning.").triggered
