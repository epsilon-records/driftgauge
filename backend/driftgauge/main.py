import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import __version__
from .config import get_settings
from .db import session_scope
from .logging_config import configure_logging
from .routers import core, meals, memoir, study

log = logging.getLogger("driftgauge")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.demo_mode:
        from .synthetic import seed_demo

        seed_demo()
    yield


app = FastAPI(
    title="DriftGauge API", version=__version__, lifespan=lifespan,
    docs_url="/api/v1/docs", openapi_url="/api/v1/openapi.json", redoc_url=None,
)

api = APIRouter(prefix="/api/v1")
api.include_router(core.router)
api.include_router(memoir.router)
api.include_router(study.router)
api.include_router(meals.router)


@api.get("/health")
def health() -> dict:
    with session_scope() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "version": __version__, "demo": get_settings().demo_mode}


app.include_router(api)


@app.middleware("http")
async def observe(request: Request, call_next):
    """Log the route template only: never the query string, the body or who asked."""
    request_id = uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error", extra={"request_id": request_id})
        response = JSONResponse({"detail": "Something went wrong on our side."}, status_code=500)
    # Rebuild the route template from the matched parameters, so dates and ids in the
    # address never reach the log. An unmatched address is not logged at all.
    template = "unmatched"
    if request.scope.get("route") is not None:
        template = request.url.path
        for name, value in request.scope.get("path_params", {}).items():
            template = template.replace(str(value), "{" + name + "}")
    log.info("request", extra={
        "request_id": request_id, "method": request.method,
        "route": template, "status": response.status_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    })
    response.headers["X-Request-Id"] = request_id
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
