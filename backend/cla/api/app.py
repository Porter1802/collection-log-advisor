import logging
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from cla.api import routes_dataset, routes_play, routes_rsn
from cla.api.deps import DatasetCache, NoDatasetError
from cla.api.schemas import AttemptOut
from cla.config import Settings, get_settings
from cla.db import datasets as db_datasets
from cla.db.session import make_session_factory, run_migrations
from cla.importer.service import ImportService
from cla.reference import ReferenceService
from cla.temple.service import SyncService

log = logging.getLogger(__name__)

CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "cla"
NO_CACHE = {"Cache-Control": "no-cache"}


def create_app(
    settings: Settings,
    *,
    start_scheduler: bool = True,
    import_service: ImportService | None = None,
    sync_service: SyncService | None = None,
    reference_service: ReferenceService | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
        run_migrations(settings.database_path)
        sf = make_session_factory(settings.database_path)
        ref = reference_service or ReferenceService(sf, settings)
        cache = DatasetCache(sf, ref)
        imp = import_service or ImportService(sf, settings, on_change=cache.invalidate)
        sync = sync_service or SyncService(sf, settings)
        app.state.settings = settings
        app.state.session_factory = sf
        app.state.cache = cache
        app.state.import_service = imp
        app.state.sync_service = sync
        app.state.reference = ref

        imp.recover_stale_attempts()
        if cache.get() is None:
            imp.refresh_async()
        scheduler: BackgroundScheduler | None = None
        if start_scheduler:
            scheduler = BackgroundScheduler(timezone="UTC")
            scheduler.add_job(
                imp.refresh_async, CronTrigger.from_crontab(settings.sheet_refresh_cron, timezone="UTC")
            )
            # wiki data once a day, half an hour after the sheet's default time; prices every 6 hours
            scheduler.add_job(ref.refresh, CronTrigger(hour=4, minute=30, timezone="UTC"))
            scheduler.add_job(ref.refresh_prices, "interval", hours=6)
            scheduler.start()
            ref.refresh_async()
        try:
            yield
        finally:
            ref.close()
            if scheduler is not None:
                scheduler.shutdown(wait=False)
            sf.kw["bind"].dispose()

    app = FastAPI(title="Collection Log Advisor", lifespan=lifespan)

    @app.exception_handler(NoDatasetError)
    async def _no_dataset(request: Request, exc: NoDatasetError):
        with request.app.state.session_factory() as s:
            attempt = db_datasets.latest_attempt(s)
            last = (
                AttemptOut.model_validate(attempt).model_dump(mode="json") if attempt else None
            )
        return JSONResponse(
            {"detail": "No dataset loaded yet", "last_attempt": last}, status_code=503
        )

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError):
        # drop "input" so non-finite floats (inf) can't break JSON encoding
        errors = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.middleware("http")
    async def _require_csrf_header(request: Request, call_next):
        # Bodiless cross-site POSTs are CORS "simple requests"; a custom header forces a preflight.
        if (
            request.method in ("POST", "PUT", "DELETE")
            and request.url.path.startswith("/api")
            and request.headers.get(CSRF_HEADER) != CSRF_VALUE
        ):
            return JSONResponse(
                {"detail": f"Missing {CSRF_HEADER}: {CSRF_VALUE} header"}, status_code=403
            )
        return await call_next(request)

    app.include_router(routes_dataset.router)
    app.include_router(routes_rsn.router)
    app.include_router(routes_rsn.rsn_router)
    app.include_router(routes_play.router)
    app.include_router(routes_play.rsn_router)

    static = Path(settings.static_dir)
    if static.is_dir():
        root = static.resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (root / path).resolve()
            if path and candidate.is_file() and candidate.is_relative_to(root):
                if candidate.name == "index.html":
                    return FileResponse(candidate, headers=NO_CACHE)
                return FileResponse(candidate)
            # a missing asset must not come back as HTML (a stale index.html would blank the page)
            if path.startswith("assets/") or PurePosixPath(path).suffix:
                raise HTTPException(status_code=404, detail="Not Found")
            return FileResponse(root / "index.html", headers=NO_CACHE)

    return app


def create_default_app() -> FastAPI:
    return create_app(get_settings())
