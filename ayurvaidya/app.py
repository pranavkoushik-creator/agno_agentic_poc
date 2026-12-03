"""AgentOS entrypoint — the production runtime.

    python -m ayurvaidya.app          # serves on http://127.0.0.1:7777

What AgentOS gives us here (all native Agno features):
  * FastAPI service exposing every agent / team / workflow (+ the Control Plane / AgentOS UI)
  * Session, memory, learning and trace storage on one DB
  * Optional JWT authorization with RBAC roles and per-user data isolation
  * OpenTelemetry tracing of agent runs, model calls, tools and workflow steps
  * Cron scheduler (weekly Vikriti follow-ups)
Our custom REST API (/api/v1) and the web UI (/ui) are mounted on the same app.
"""
from __future__ import annotations

import logging
from pathlib import Path

from agno.os import AgentOS
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from ayurvaidya.agents.vaidya import (
    build_dossier_drafter,
    build_followup_vaidya,
    build_herb_selector,
    build_pharmacologist,
    build_samhita_scholar,
    build_vaidya_team,
)
from ayurvaidya.api.auth import ROLE_SCOPES  # noqa: F401  (documented scopes)
from ayurvaidya.api.routes import router
from ayurvaidya.config import PROJECT_ROOT, get_settings
from ayurvaidya.db import get_db
from ayurvaidya.knowledge.stores import safety_kb, samhitas_kb
from ayurvaidya.workflows.consultation import build_consultation_workflow

log = logging.getLogger("ayurvaidya")
WEB_DIR = PROJECT_ROOT / "web"


def _authorization():
    """JWT + RBAC for AgentOS's native routes. Same secret/claims as our REST API."""
    from agno.os.authz import Authorization, Role

    from ayurvaidya.api.auth import AUDIENCE

    s = get_settings()
    return Authorization(
        verification_keys=[s.jwt_secret],
        algorithm=s.jwt_algorithm,
        audience=AUDIENCE,
        verify_audience=True,
        roles=[
            Role("patient", scopes=ROLE_SCOPES["patient"], name="Patient", description="Own consultations only"),
            Role("clinician", scopes=ROLE_SCOPES["clinician"], name="Clinician", description="Review queue and approvals"),
            Role("admin", scopes=ROLE_SCOPES["admin"], name="Admin", description="Full access"),
        ],
        excluded_route_paths=["/api/v1/*", "/ui*", "/", "/docs", "/openapi.json", "/health"],
    )


def create_app() -> FastAPI:
    s = get_settings()
    base = FastAPI(title="AyurVaidya API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    base.include_router(router)

    if WEB_DIR.exists():
        # explicit index routes first: Starlette's directory redirect loops once AgentOS wraps the app
        @base.get("/ui", include_in_schema=False)
        @base.get("/ui/", include_in_schema=False)
        def _ui_index():
            return FileResponse(WEB_DIR / "index.html")

        base.mount("/ui", StaticFiles(directory=str(WEB_DIR)), name="ui")

    @base.get("/app", include_in_schema=False)
    def _app_redirect():
        return RedirectResponse("/ui/")

    kwargs = {}
    if s.auth_enabled:
        kwargs.update(authorization=_authorization(), user_isolation=True)

    os_ = AgentOS(
        id="ayurvaidya-os",
        name="AyurVaidya OS",
        description="Virtual Vaidya & Integrative Health Report OS — safety-first Ayurvedic decision support",
        version="1.0.0",
        db=get_db(),
        agents=[
            build_followup_vaidya(),
            build_samhita_scholar(),
            build_pharmacologist(),
            build_herb_selector(),
            build_dossier_drafter(),
        ],
        teams=[build_vaidya_team()],
        workflows=[build_consultation_workflow()],
        knowledge=[samhitas_kb(), safety_kb()],
        base_app=base,
        tracing=True,
        scheduler=True,
        telemetry=False,
        cors_allowed_origins=["http://localhost:7777", "http://127.0.0.1:7777"],
        **kwargs,
    )
    return os_.get_app()


app = create_app()


def main() -> None:
    import uvicorn

    s = get_settings()
    log.info("AyurVaidya UI → http://%s:%s/ui   |   API docs → /api/docs   |   AgentOS → /docs", s.host, s.port)
    uvicorn.run("ayurvaidya.app:app", host=s.host, port=s.port, reload=False)


if __name__ == "__main__":
    main()
