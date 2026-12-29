"""FastAPI application."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .categories import CATEGORIES
from .errors import NotFound, RitimRotaError
from .gpx import to_gpx
from .models import WalkPlan, WalkRequest
from .planner import Planner
from .providers.http import CachedClient
from .storage import Storage

STATIC = Path(__file__).parent / "static"
USER_AGENT = "RitimRota/1.0 (walking route planner)"


def create_app(
    db_path: str | Path | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    """`transport` lets tests serve fake responses instead of using the network."""
    storage = Storage(db_path or os.getenv("RITIMROTA_DB", "data/ritimrota.db"))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT}, transport=transport, follow_redirects=True
        ) as client:
            app.state.planner = Planner(CachedClient(client, storage))
            yield

    app = FastAPI(title="Ritim Rota", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(RitimRotaError)
    async def known_error(_: Request, exc: RitimRotaError) -> JSONResponse:
        content = {"detail": str(exc), "code": exc.code, "params": exc.params}
        return JSONResponse(content, status_code=exc.status)

    def load(walk_id: str) -> WalkPlan:
        plan = storage.load_walk(walk_id)
        if plan is None:
            raise NotFound("walk_not_found", "Walk not found.")
        return WalkPlan.model_validate_json(plan)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/categories")
    def categories() -> list[str]:
        return list(CATEGORIES)

    @app.post("/api/walks", status_code=201)
    async def create_walk(body: WalkRequest, request: Request) -> WalkPlan:
        plan = await request.app.state.planner.plan(body)
        storage.save_walk(plan.id, plan.model_dump_json())
        return plan

    @app.get("/api/walks/{walk_id}")
    def get_walk(walk_id: str) -> WalkPlan:
        return load(walk_id)

    @app.get("/api/walks/{walk_id}/gpx")
    def get_gpx(walk_id: str) -> Response:
        return Response(
            to_gpx(load(walk_id)),
            media_type="application/gpx+xml",
            headers={"Content-Disposition": 'attachment; filename="ritim-rota.gpx"'},
        )

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app


app = create_app()
