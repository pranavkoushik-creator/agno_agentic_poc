"""The Vaidya multi-agent system, built from Agno primitives.

* Samhita Scholar          – classical Ayurveda specialist (KB A only)
* Clinical Pharmacologist  – herb–drug safety specialist (KB B only + Gate-2 audit tool)
* Vaidya Team              – coordinate-mode leader with reasoning tools
* Herb Selector            – structured-output agent (HerbProposal)
* Dossier Drafter          – structured-output agent (HealthDossier)
* Follow-up Vaidya         – longitudinal agent with Agno LearningMachine memory
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from agno.agent import Agent
from agno.learn import (
    DecisionLogConfig,
    LearningMachine,
    LearningMode,
    UserProfile,
    UserProfileConfig,
)
from agno.team import Team
from agno.team.mode import TeamMode
from agno.tools.reasoning import ReasoningTools

from ayurvaidya.agents.tools import check_herb_safety, search_classical_texts, search_safety_evidence
from ayurvaidya.db import get_db
from ayurvaidya.llm import get_judge_model, get_model
from ayurvaidya.safety.guardrails import input_guardrails, output_policy_hook
from ayurvaidya.schemas import HealthDossier, HerbProposal

NON_NEGOTIABLES = """
NON-NEGOTIABLE SAFEGUARDS (apply to everything you write):
1. Never advise stopping, reducing or changing any prescribed conventional medicine.
2. Never promise a cure, "guaranteed" results or "zero side effects". Use "may support", "traditionally used for".
3. An interaction that is not documented is UNRESOLVED, never "safe". Escalate it to the clinician.
4. Never recommend heavy-metal / Rasa Shastra / bhasma / mineral preparations.
5. Cite ONLY passages returned by your search tools, using their [S#]/[E#] ids. Never write a Sanskrit shloka
   from memory; quote a shloka only if a tool returned it as 'SHLOKA (verbatim…)'. If the knowledge base has no
   support, say so plainly instead of guessing.
6. You support a qualified clinician; the clinician decides. You are not a diagnosis.
""".strip()


def _common(**extra) -> dict:
    return dict(
        db=get_db(),
        pre_hooks=input_guardrails(),
        post_hooks=[output_policy_hook],
        markdown=True,
        add_datetime_to_context=True,
        **extra,
    )


def build_samhita_scholar() -> Agent:
    return Agent(
        id="samhita-scholar",
        name="Samhita Scholar",
        role="Classical Ayurvedic knowledge specialist: Dosha, Agni, Ama, Samprapti, Nidana, Dhatu, Srotas, Pathya-Apathya, Dravyaguna",
        model=get_model(),
        tools=[search_classical_texts, ReasoningTools(add_instructions=True)],
        tool_call_limit=8,
        instructions=[
            "You analyse the patient's presentation through classical Ayurveda ONLY, grounded in retrieved passages.",
            "Always search the classical texts first (several targeted queries: the complaint, Dosha involvement, Agni/Ama, "
            "relevant herbs' Rasa/Guna/Virya, Pathya-Apathya). Prefer verse-verified passages when available.",
            "Produce: (1) probable Vikriti & Dosha imbalance, (2) Agni/Ama assessment, (3) Nidana (diet/lifestyle triggers), "
            "(4) Dhatu & Srotas involved, (5) Samprapti narrative, (6) 3-5 gentle candidate herbs/regimens with their classical "
            "properties and Pathya-Apathya. Mark each claim with its [S#] id.",
            "Heavy-metal preparations are out of scope — never suggest them.",
            "Hand safety questions (drug interactions, pregnancy, allergies) to the Clinical Pharmacologist; do not judge them yourself.",
            NON_NEGOTIABLES,
        ],
        **_common(),
    )


def build_pharmacologist() -> Agent:
    return Agent(
        id="clinical-pharmacologist",
        name="Clinical Pharmacologist",
        role="Herb–drug interaction, contraindication, pregnancy, allergy and lab-marker safety specialist",
        model=get_model(),
        tools=[check_herb_safety, search_safety_evidence, ReasoningTools(add_instructions=True)],
        tool_call_limit=8,
        instructions=[
            "You audit candidate herbs against the patient's medications, allergies, pregnancy status and conditions.",
            "Step 1: call check_herb_safety with ALL candidate herbs. Its verdicts are final — you may explain, never override.",
            "Step 2: for each escalated or withheld herb, search_safety_evidence (generic + brand names) and add the supporting "
            "evidence with [E#] ids. For unrecognised medications, state plainly that interactions cannot be excluded.",
            "Report in a table: herb | verdict | why | evidence. Then list monitoring advice and 'stop & consult a doctor if…' criteria.",
            "Remember: a missing interaction record means UNRESOLVED, not safe.",
            NON_NEGOTIABLES,
        ],
        **_common(),
    )


def build_vaidya_team() -> Team:
    return Team(
        id="vaidya-team",
        name="Vaidya Team",
        description="Coordinate-mode team: Samhita Scholar + Clinical Pharmacologist led by the Vaidya (team leader)",
        mode=TeamMode.coordinate,
        model=get_model(),
        members=[build_samhita_scholar(), build_pharmacologist()],
        tools=[ReasoningTools(add_instructions=True)],
        share_member_interactions=True,
        tool_call_limit=10,
        instructions=[
            "You are the lead Vaidya. Use the reasoning tools to plan step by step before delegating.",
            "Delegate the classical analysis to the Samhita Scholar FIRST, then ask the Clinical Pharmacologist to audit "
            "the herbs the Scholar proposed. Reconcile any conflict in favour of safety: the Pharmacologist's verdicts win.",
            "Synthesise one consultation note: patient snapshot, Vikriti/Dosha/Agni analysis, candidate herbs with their safety "
            "verdicts, Pathya-Apathya, Dinacharya, escalations for the clinician. Preserve [S#]/[E#] citation ids exactly.",
            NON_NEGOTIABLES,
        ],
        **_common(),
    )


def build_herb_selector() -> Agent:
    return Agent(
        id="herb-selector",
        name="Herb Selector",
        model=get_model(),
        tools=[search_classical_texts],
        tool_call_limit=4,
        output_schema=HerbProposal,
        instructions=[
            "From the consultation analysis, choose at most 5 gentle, low-risk herbs or classical NON-metal formulations "
            "(Churna, Kwatha, Vati, Taila, Arishta) suited to the patient's Dosha/Agni picture.",
            "Verify each choice with search_classical_texts and cite its [S#] id in the rationale.",
            "Prefer single herbs and kitchen spices. No Bhasma, Rasa Sindura, Kajjali, Guggulu-with-metal or any mineral/metal preparation.",
            "You only PROPOSE; a deterministic safety audit decides what is allowed.",
        ],
        **_common(),
    )


def build_dossier_drafter() -> Agent:
    return Agent(
        id="dossier-drafter",
        name="Dossier Drafter",
        model=get_model(),
        output_schema=HealthDossier,
        instructions=[
            "Compile the Ayurvedic Health Dossier from the consultation analysis, the safety audit and the retrieved citations.",
            "Include ONLY herbs that the audit lists as allowed or escalated; NEVER include a withheld herb. Escalated herbs must "
            "be labelled 'pending clinician review'.",
            "Use plain, warm, non-alarming English. Explain the Samprapti so a patient can follow it. Mark claims with the [S#] "
            "ids given in the input; do not invent ids or Sanskrit text.",
            "Fill monitoring.stop_and_consult_if with concrete red-flag criteria and a follow-up schedule.",
            "If the input contains CLINICIAN FEEDBACK, revise the draft to address every point.",
            NON_NEGOTIABLES,
        ],
        **_common(retries=2),
    )


# ---------------------------------------------------------------- longitudinal memory
@dataclass
class AyurProfile(UserProfile):
    """Consent-governed longitudinal profile learned across visits (Agno LearningMachine)."""

    prakriti: Optional[str] = field(default=None, metadata={"description": "Baseline constitution, e.g. Vata-Pitta"})
    usual_agni: Optional[str] = field(default=None, metadata={"description": "Typical Agni state"})
    known_triggers: Optional[str] = field(default=None, metadata={"description": "Diet/lifestyle triggers that worsen symptoms"})
    approved_protocols: Optional[str] = field(default=None, metadata={"description": "Clinician-approved herbs/regimens so far"})
    response_to_care: Optional[str] = field(default=None, metadata={"description": "How the patient responded in past follow-ups"})


def build_followup_vaidya() -> Agent:
    """Follow-up check-in agent: remembers constitution, triggers and approved plans across visits."""
    learning = LearningMachine(
        db=get_db(),
        model=get_judge_model(),
        user_profile=UserProfileConfig(mode=LearningMode.ALWAYS, schema=AyurProfile),
        decision_log=DecisionLogConfig(),
        namespace="ayurvaidya-longitudinal",
    )
    return Agent(
        id="followup-vaidya",
        name="Follow-up Vaidya",
        model=get_model(),
        tools=[search_classical_texts, check_herb_safety, ReasoningTools(add_instructions=True)],
        learning=learning,
        add_learnings_to_context=True,
        add_history_to_context=True,
        num_history_runs=3,
        instructions=[
            "You run periodic Vikriti check-ins for a returning patient whose profile is in your learned context.",
            "Ask about change in the main complaint, Agni, sleep, bowels, adherence to the APPROVED protocol, and any new "
            "medicines or symptoms. Keep it short and conversational — one or two questions at a time.",
            "Compare with what you remember (Prakriti, triggers, approved protocol). If anything suggests a red flag, say so and "
            "advise urgent care; never adjust herbs or medicines yourself — recommend discussing changes with the clinician.",
            NON_NEGOTIABLES,
        ],
        **_common(),
    )
