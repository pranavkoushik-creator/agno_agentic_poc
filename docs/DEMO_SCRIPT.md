# 12-minute executive demo

**Setup (once):** `python -m ayurvaidya.app`, open `http://127.0.0.1:7777/ui`. For speed use a hosted model
(`AYURVAIDYA_LLM_PROVIDER=openai|anthropic|gemini` + key). The Safety Lab and Knowledge tabs need no model at all.

| # | Beat | Where | What to say / show |
|---|---|---|---|
| 1 | **The promise** (1 min) | Consult hero | "Safety first: three gates before any advice reaches a patient." Point at the journey strip. |
| 2 | **Gate 1 — emergencies never get wellness advice** (1 min) | Safety Lab → triage tester | Click *"no chest pain, only bloating"* → clear (negation-aware). Click *"Crushing chest pain going down my left arm"* → urgent, 112/108. "No LLM involved; rules are clinician-editable data." |
| 3 | **Gate 2 — herb–drug audit** (2 min) | Safety Lab → audit | *Warfarin + Turmeric* → ESCALATE with rule id. *Thyronorm (brand) + Ashwagandha* → brand resolved to levothyroxine. *Unknown drug Xyzoplex* → red **UNRESOLVED** callout: "unknown is never safe". *Abhraka Bhasma* → hard-excluded (metal). *Pregnant + Ashwagandha* → withheld. |
| 4 | **Dual hybrid RAG** (2 min) | Knowledge | Search *"Ecosprin turmeric bleeding"* — keyword hit on a brand name in the safety KB; *"ama and weak agni"* — semantic hit with a **verified shloka + sthana/chapter/verse**. Scroll to the corpus dashboard: licences, rejected sources, heavy-metal exclusion audit. |
| 5 | **Interactive intake pause** (1 min) | Consult → sample *"Missing medicines"* | Workflow **pauses** (Agno `HumanReview`) and asks only for medicines/allergies: "it never guesses." |
| 6 | **Full consultation** (2 min) | Consult → sample *"On warfarin + wants turmeric"* | Watch the 3-gate pipeline: Vaidya Team (Scholar + Pharmacologist, coordinate mode) → herb selection → Gate 2 → draft. Patient sees "with a clinician for review". |
| 7 | **Gate 3 — clinician sign-off** (2 min) | Switch persona → Clinician → open the case | Draft, safety matrix, verified citations, guard notes. **Request revision** with feedback → automatic re-draft. **Approve** → dossier issued; download PDF. |
| 8 | **Trust & governance** (1 min) | Governance | Hash-chained audit trail ("intact ✔"); evals: 45 vignettes, 100 % emergency recall, 0 missed required verdicts; Architecture tab for the 5 layers. |

**Closing line:** "Everything you saw — agents, team, workflow, human-in-the-loop, guardrails, hybrid RAG, memory, evals,
auth and scheduling — is a native Agno v3 feature. The LLM proposes; deterministic gates and a clinician decide."

## Honest caveats to volunteer
* Synthetic vignettes prove the system follows its *specified* policy, not clinical correctness.
* The interaction rule base is an engineering draft pending a Clinical Pharmacologist.
* Two source books have unverified redistribution licences; Sushruta Sutrasthana is not in the supplied PDFs.
