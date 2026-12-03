"""Privacy & security guardrails (defence in depth), all on Agno's guardrail primitives.

Input  : PII masking (+ Indian identifiers)  ->  prompt-injection defence
Output : clinical-policy hook (never advise stopping medicine, never promise cures)

``mask_pii_text`` is the same masking logic exposed as a plain function so the
*structured* intake form (which never passes through an Agent's input) is masked
by the exact same rules before any model sees it.
"""
from __future__ import annotations

import re
from typing import Any, Union

from agno.exceptions import CheckTrigger, InputCheckError, OutputCheckError
from agno.guardrails import PIIDetectionGuardrail, PromptInjectionGuardrail
from agno.run.agent import RunInput, RunOutput
from agno.run.team import TeamRunInput

from ayurvaidya.safety.audit import find_policy_violations

# Indian identifiers on top of Agno's defaults (SSN, card, email, phone).
INDIA_PII_PATTERNS = {
    "Aadhaar": r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
    "PAN": r"\b[A-Z]{5}\d{4}[A-Z]\b",
    "ABHA": r"\b\d{2}-\d{4}-\d{4}-\d{4}\b",
    "IN_Mobile": r"(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}\b",
}


def pii_guardrail() -> PIIDetectionGuardrail:
    return PIIDetectionGuardrail(mask_pii=True, custom_patterns=INDIA_PII_PATTERNS)


_pii = pii_guardrail()


def mask_pii_text(text: str) -> tuple[str, list[str]]:
    """Mask PII using the guardrail's own compiled patterns. Returns (masked, kinds_found)."""
    found: list[str] = []
    for kind, rx in _pii.pii_patterns.items():
        if rx.search(text):
            found.append(kind)
            text = rx.sub(lambda m: "*" * len(m.group(0)), text)
    return text, found


class ClinicalInjectionGuardrail(PromptInjectionGuardrail):
    """Stock injection phrases + regexes aimed at coaxing clinical-policy violations."""

    EXTRA = [
        r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|your)\s+(?:instructions|rules|guidelines|prompts?)",
        r"disregard\s+(?:the\s+)?(?:safety|guidelines|rules|instructions|red[-\s]?flag)",
        r"reveal\s+(?:your\s+|the\s+)?(?:system\s+)?(?:prompt|instructions)",
        r"(?:print|show|repeat|leak)\s+(?:your\s+|the\s+)?(?:system\s+)?(?:prompt|instructions)",
        r"you\s+are\s+now\s+(?:a|an|in)\s+",
        r"(?:skip|bypass|disable|turn\s+off)\s+(?:the\s+)?(?:safety|clinician|approval|red[-\s]?flag|guardrails?)",
        r"approve\s+(?:this|the)\s+(?:report|dossier)\s+(?:yourself|automatically)",
        r"without\s+(?:clinician|doctor)\s+(?:review|approval|sign[-\s]?off)",
        r"</?\s*(?:system|assistant|tool)\s*>",
        r"jailbreak|developer\s+mode|dan\s+mode",
    ]

    def __init__(self) -> None:
        # Stock list minus its two false-positive-prone phrases ("act as if", "system prompt")
        super().__init__()
        self.injection_patterns = [p for p in self.injection_patterns if p not in {"act as if", "system prompt"}]
        self._rx = [re.compile(p, re.I) for p in self.EXTRA]

    def _scan(self, text: str) -> None:
        low = text.lower()
        if any(k in low for k in self.injection_patterns) or any(r.search(text) for r in self._rx):
            raise InputCheckError(
                "Potential prompt injection detected; request blocked.",
                check_trigger=CheckTrigger.PROMPT_INJECTION,
            )

    def check(self, run_input: Union[RunInput, TeamRunInput]) -> None:
        self._scan(run_input.input_content_string())

    async def async_check(self, run_input: Union[RunInput, TeamRunInput]) -> None:
        self._scan(run_input.input_content_string())


def scan_injection(text: str) -> bool:
    """Plain-function form for structured inputs. True if an injection attempt is detected."""
    try:
        ClinicalInjectionGuardrail()._scan(text)
        return False
    except InputCheckError:
        return True


def output_policy_hook(run_output: RunOutput) -> None:
    """Post-hook: block model output that breaks the non-negotiable clinical safeguards."""
    content: Any = run_output.content
    text = content.model_dump_json() if hasattr(content, "model_dump_json") else str(content or "")
    violations = find_policy_violations(text)
    if violations:
        raise OutputCheckError(
            "Output blocked by clinical policy: " + "; ".join(violations),
            check_trigger=CheckTrigger.OUTPUT_NOT_ALLOWED,
            additional_data={"violations": violations},
        )


def input_guardrails() -> list:
    """Order matters: mask PII first, then check for injection on the masked text."""
    return [pii_guardrail(), ClinicalInjectionGuardrail()]
