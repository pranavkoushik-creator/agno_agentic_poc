from ayurvaidya.safety.audit import audit_herbs, find_policy_violations, rules
from ayurvaidya.schemas import PatientIntake


def mk(**kw):
    base = dict(chief_complaint="x", current_medications=["none"], allergies=["none"], sex="male")
    base.update(kw)
    return PatientIntake(**base)


def by_herb(audit, herb):
    return [r for r in audit.rows if r.herb == herb]


def test_brand_names_resolve_to_classes():
    rb = rules()
    assert rb.resolve_drug("Ecosprin 75mg")[0] == "aspirin"
    assert "thyroid_hormone" in rb.resolve_drug("Thyronorm 50 mcg")[1]
    assert rb.resolve_drug("Glycomet GP")[0] == "metformin"
    assert rb.resolve_drug("amlodepine 5mg")[0] == "amlodipine"  # typo tolerance
    assert rb.resolve_drug("totally-unknown-drug") is None


def test_herb_aliases_resolve():
    rb = rules()
    assert rb.resolve_herb("Withania somnifera root") == "ashwagandha"
    assert rb.resolve_herb("giloy") == "guduchi"
    assert rb.resolve_herb("dry ginger (shunthi)") == "ginger"


def test_major_interaction_is_withheld():
    a = audit_herbs(["Yashtimadhu"], mk(current_medications=["Lanoxin 0.25mg"]))
    assert "Yashtimadhu" in a.withheld_herbs
    assert any(r.rule_id == "HDI-007" for r in a.rows)


def test_moderate_interaction_escalates():
    a = audit_herbs(["Turmeric"], mk(current_medications=["Warfarin 3mg"]))
    assert "Turmeric" in a.escalated_herbs
    assert a.needs_clinician_attention


def test_pregnancy_contraindication_withheld():
    a = audit_herbs(["Ashwagandha"], mk(sex="female", pregnancy_status="Pregnant"))
    assert "Ashwagandha" in a.withheld_herbs


def test_unknown_medication_is_unresolved_not_safe():
    a = audit_herbs(["Ashwagandha"], mk(current_medications=["Xyzoplex 10mg"]))
    assert a.unresolved_medications == ["Xyzoplex 10mg"]
    assert any(r.severity == "unresolved" for r in by_herb(a, "Ashwagandha"))
    assert "Ashwagandha" not in a.allowed_herbs
    assert a.needs_clinician_attention


def test_uncovered_herb_is_withheld():
    a = audit_herbs(["Mystery Root Extract"], mk())
    assert "Mystery Root Extract" in a.withheld_herbs
    assert by_herb(a, "Mystery Root Extract")[0].rule_id == "NO-COVERAGE"


def test_heavy_metal_preparation_is_hard_excluded():
    a = audit_herbs(["Abhraka Bhasma", "Rasa Sindura"], mk())
    assert set(a.withheld_herbs) == {"Abhraka Bhasma", "Rasa Sindura"}
    assert all(r.rule_id == "HARD-METAL" for r in a.rows)


def test_allergy_blocks_herb():
    a = audit_herbs(["Ginger"], mk(allergies=["ginger"]))
    assert "Ginger" in a.withheld_herbs


def test_clean_patient_gets_clear_with_caveat():
    a = audit_herbs(["Triphala"], mk())
    assert a.allowed_herbs == ["Triphala"]
    assert "not a guarantee" in a.rows[0].finding


def test_condition_from_free_text():
    a = audit_herbs(["Licorice"], mk(conditions=["high blood pressure"]))
    assert "Licorice" in a.withheld_herbs


def test_policy_guard_flags_forbidden_claims():
    assert find_policy_violations("You should stop taking your insulin and use this instead")
    assert find_policy_violations("This is a guaranteed cure with zero side effects")
    assert not find_policy_violations("Do not stop or change any prescribed medicine without asking your doctor.")
