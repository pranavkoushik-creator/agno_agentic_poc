"""Consultation service: drives the Agno workflow through pause/resume and clinician decisions.

Runs the (slow, LLM-bound) workflow on a small thread pool and records every step in the
durable store so the web UI can poll live progress. A paused run (missing info, or the
clinician gate) is resumed with Agno's native ``continue_run``.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Optional

from ayurvaidya import case as case_store
from ayurvaidya import store
from ayurvaidya.schemas import PatientIntake, missing_critical_fields
from ayurvaidya.workflows.consultation import INTAKE_PROMPT_SCHEMA, build_consultation_workflow

log = logging.getLogger("ayurvaidya.service")


def _evt_name(ev: Any) -> str:
    return getattr(ev, "step_name", None) or getattr(ev, "workflow_name", None) or ""


class ConsultationService:
    def __init__(self, max_workers: int = 2) -> None:
        self.pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="consult")
        self._wf: Dict[str, Any] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ public API
    def start(self, user_id: str, intake: PatientIntake) -> str:
        cid = store.new_consultation(user_id, intake.model_dump(mode="json"))
        store.audit(cid, "consultation_created", actor=user_id)
        wf = build_consultation_workflow()
        with self._lock:
            self._wf[cid] = wf
        self.pool.submit(self._run, cid, user_id, wf, intake.model_dump_json(), None)
        return cid

    def submit_info(self, cid: str, answers: Dict[str, Any]) -> None:
        row = self._require(cid, "needs_info")
        wf = self._wf_for(cid)
        out = wf.get_last_run_output(session_id=cid)
        for req in out.step_requirements or []:
            if req.requires_user_input:
                req.set_user_input(validate=False, **{k: v for k, v in answers.items() if v not in (None, "", [])})
        store.audit(cid, "patient_submitted_missing_info", actor=row["user_id"], payload={"fields": list(answers)})
        store.update_consultation(cid, status="running", pending=None)
        self.pool.submit(self._run, cid, row["user_id"], wf, None, out)

    def decide(self, cid: str, decision: str, clinician: str, note: str = "", edits: Optional[dict] = None) -> None:
        """decision: approve | revise (send back with feedback) | reject (do not issue)."""
        row = self._require(cid, "awaiting_clinician")
        wf = self._wf_for(cid)
        out = wf.get_last_run_output(session_id=cid)
        if decision == "reject":
            store.record_decision(cid, "rejected", clinician, note)
            store.audit(cid, "clinician_rejected", clinician, {"note": note})
            store.update_consultation(cid, status="rejected", pending=None)
            return
        if decision == "revise" and not note.strip():
            raise ValueError("Revision feedback is required")
        reqs = [r for r in (out.step_requirements or []) if getattr(r, "needs_output_review", False) or getattr(r, "requires_output_review", False)]
        if not reqs:
            raise RuntimeError("No pending output-review requirement found")
        if decision == "approve":
            store.record_decision(cid, "revised" if edits else "approved", clinician, note, edits)
            store.audit(cid, "clinician_approved", clinician, {"note": note, "edited": bool(edits)})
            for r in reqs:
                r.confirm()
        else:
            store.audit(cid, "clinician_requested_revision", clinician, {"feedback": note})
            for r in reqs:
                r.reject(feedback=note)
        store.update_consultation(cid, status="running", pending=None)
        self.pool.submit(self._run, cid, row["user_id"], wf, None, out)

    def get(self, cid: str) -> Optional[Dict[str, Any]]:
        return store.get_consultation(cid)

    # ------------------------------------------------------------------ internals
    def _require(self, cid: str, status: str) -> Dict[str, Any]:
        row = store.get_consultation(cid)
        if not row:
            raise KeyError(cid)
        if row["status"] != status:
            raise RuntimeError(f"Consultation is '{row['status']}', expected '{status}'")
        return row

    def _wf_for(self, cid: str):
        wf = self._wf.get(cid)
        if wf is None:
            raise RuntimeError("Workflow instance not in memory (server restarted); please restart the consultation")
        # restore working memory if the process lost it
        if not case_store.case(cid):
            case_store.case(cid).update(store.load_case(cid))
        return wf

    def _run(self, cid: str, user_id: str, wf: Any, input_json: Optional[str], resume: Any) -> None:
        try:
            deps = {"consult_id": cid}
            store.update_consultation(cid, status="running")
            if resume is None:
                stream = wf.run(input=input_json, session_id=cid, user_id=user_id, dependencies=deps, stream=True, stream_events=True)
            else:
                stream = wf.continue_run(resume, stream=True, stream_events=True)
            for ev in stream:
                kind = getattr(ev, "event", "")
                if kind == "StepStarted":
                    store.add_progress(cid, _evt_name(ev), "running")
                elif kind == "StepCompleted":
                    store.add_progress(cid, _evt_name(ev), "done")
            out = wf.get_last_run_output(session_id=cid)
            self._settle(cid, user_id, out)
        except Exception as e:  # noqa: BLE001
            log.error("consultation %s failed: %s", cid, traceback.format_exc())
            store.audit(cid, "consultation_failed", payload={"error": str(e)[:500]})
            store.update_consultation(cid, status="failed", error=f"{type(e).__name__}: {e}"[:1000])

    def _settle(self, cid: str, user_id: str, out: Any) -> None:
        c = case_store.case(cid)
        store.save_case(cid, {k: v for k, v in c.items() if k != "retrieved"} | {"retrieved": c.get("retrieved", {})})
        if out.is_paused:
            step = getattr(out, "paused_step_name", "") or ""
            if "Collect Missing" in step:
                intake = PatientIntake.model_validate(c["intake"])
                store.update_consultation(
                    cid,
                    status="needs_info",
                    pending={
                        "message": "A few safety-critical details are missing. Please complete them so I never have to guess.",
                        "missing": missing_critical_fields(intake),
                        "fields": INTAKE_PROMPT_SCHEMA,
                        "current": c["intake"],
                    },
                )
                store.audit(cid, "paused_for_missing_info", payload={"missing": missing_critical_fields(intake)})
            else:
                store.update_consultation(cid, status="awaiting_clinician", pending={"dossier": c.get("draft_json"), "guard_notes": c.get("guard_notes", [])})
                store.audit(cid, "paused_for_clinician_signoff", payload={"step": step})
            return

        if c.get("emergency"):
            store.update_consultation(cid, status="emergency", result={"message": c["red_flag"]["message"], "hits": c["red_flag"]["hits"]})
            return
        final = c.get("final")
        if final:
            store.update_consultation(cid, status="issued", result=final, pending=None)
            self._schedule_followup(cid, user_id, c)
            return
        if c.get("blocked"):
            store.update_consultation(cid, status="blocked", result={"message": c["blocked"]})
            return
        text = out.content if isinstance(out.content, str) else str(out.content)
        if str(getattr(out.status, "value", out.status)).upper() in ("ERROR", "FAILED"):
            store.audit(cid, "consultation_failed", payload={"error": text[:400]})
            store.update_consultation(cid, status="failed", error=text[:1000])
            return
        store.update_consultation(cid, status="blocked", result={"message": text})

    # ------------------------------------------------------------------ follow-up scheduling
    def _schedule_followup(self, cid: str, user_id: str, c: Dict[str, Any]) -> None:
        """With explicit consent, schedule a weekly Vikriti check-in via Agno's scheduler."""
        intake = c.get("intake") or {}
        if not intake.get("consent_longitudinal"):
            store.audit(cid, "followup_not_scheduled", payload={"reason": "no consent"})
            return
        try:
            from agno.scheduler import ScheduleManager

            from ayurvaidya.db import get_db

            dow = (dt.date.today() + dt.timedelta(days=7)).weekday()  # 0=Mon
            cron_dow = (dow + 1) % 7  # cron: 0=Sunday
            sched = ScheduleManager(get_db()).create(
                name=f"followup-{cid}",
                cron=f"0 9 * * {cron_dow}",
                endpoint="/agents/followup-vaidya/runs",
                description="Weekly Vikriti check-in after an approved Ayurvedic Health Dossier",
                payload={"message": "Time for my weekly Vikriti check-in.", "user_id": user_id, "stream": "false"},
                timezone="Asia/Kolkata",
                if_exists="update",
                user_id=user_id,
            )
            store.audit(cid, "followup_scheduled", payload={"schedule": getattr(sched, "id", None), "cron": f"0 9 * * {cron_dow}"})
        except Exception as e:  # noqa: BLE001
            log.warning("could not schedule follow-up: %s", e)
            store.audit(cid, "followup_schedule_failed", payload={"error": str(e)[:300]})


_service: Optional[ConsultationService] = None


def get_service() -> ConsultationService:
    global _service
    if _service is None:
        _service = ConsultationService()
    return _service
