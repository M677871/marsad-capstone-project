"""Mrsad API application factory.

Run with a SINGLE worker. In-process state that cannot be shared between workers: the periodic
sync, the inference pool, the WebSocket event hub, the live attendance sessions, the ticker, and
the evidence-clip frame buffers and encode worker.
    uvicorn app.main:app --reload
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth import FailureRateLimiter, hash_password
from app.core.config import Settings, get_settings
from app.core.database import Database, ensure_schema_current
from app.core.inference import InferencePool, InferenceUnavailableError, WorkerConfig
from app.core.logging import QUIET_LOGGERS as QUIET_LOGGERS  # tests read it from here
from app.core.logging import quiet_third_party_loggers
from app.core.middleware import SecurityHeadersMiddleware, install_cors, install_error_handlers
from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.core.reference.services.periodic_sync import run_periodic_sync
from app.core.reference.services.sync import SyncService
from app.core.sis_client import SISClient, SISLoginClient
from app.features.attendance import LiveSessionRegistry
from app.features.enrollment import stale_enrollments
from app.features.identity import BrandingService, LoginLimiters
from app.features.proctoring import LiveExamRegistry, build_clip_runtime, clip_service, run_purge
from app.features.realtime import router as ws_router
from app.router import api_router
from app.ticker import run_ticker

logger = logging.getLogger("app")


def utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    settings: Settings | None = None,
    *,
    sis_transport: httpx.AsyncBaseTransport | None = None,
    run_background_tasks: bool = True,
    clock: Callable[[], datetime] = utc_now,
    pooled_database: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    quiet_third_party_loggers()

    database = Database(settings.database_url, echo=settings.database_echo, pooled=pooled_database)
    sis_client = SISClient(
        base_url=settings.sis_base_url,
        service_key=settings.sis_service_key.get_secret_value(),
        timeout_seconds=settings.sis_timeout_seconds,
        public_key_ttl_seconds=settings.sis_public_key_ttl_seconds,
        public_key_refetch_min_seconds=settings.sis_public_key_refetch_min_seconds,
        max_concurrent_requests=settings.sis_max_concurrent_requests,
        transport=sis_transport,
    )
    # The one-page login's SIS call (core/sis_client/login_client.py): same SIS, same timeout.
    sis_login_client = SISLoginClient(
        base_url=settings.sis_base_url,
        timeout_seconds=settings.sis_timeout_seconds,
        transport=sis_transport,
    )
    sync_service = SyncService(
        database.sessionmaker,
        sis_client,
        lazy_min_interval_seconds=settings.sis_lazy_sync_min_interval_seconds,
    )

    inference_pool = InferencePool(
        WorkerConfig(
            checkpoint_path=str(settings.face_checkpoint_path)
            if settings.face_checkpoint_path
            else None,
            source=settings.face_checkpoint_source,
            margin=settings.mtcnn_margin,
            min_face_size=settings.mtcnn_min_face_size,
            min_probability=settings.mtcnn_min_probability,
            torch_threads=settings.inference_torch_threads,
            # Until 2026-10-14 the YOLO_* settings stopped here and the worker used its own
            # defaults (the same values), so setting them in the environment did nothing.
            yolo_weights=settings.yolo_weights,
            yolo_image_size=settings.yolo_image_size,
            yolo_person_confidence=settings.yolo_person_confidence,
            yolo_phone_confidence=settings.yolo_phone_confidence,
            quality_gate=settings.enroll_quality_gate,
            multi_face_channels_last=settings.inference_multi_face_channels_last,
        ),
        workers=settings.inference_workers,
        timeout_seconds=settings.inference_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if run_background_tasks:
            # Before anything touches the database: a schema behind the code is refused with the
            # command to run, not discovered later as a missing table mid-request.
            await ensure_schema_current(database.engine)
        stop = asyncio.Event()
        periodic: asyncio.Task[None] | None = None
        if run_background_tasks and settings.sis_sync_interval_minutes > 0:
            periodic = asyncio.create_task(
                run_periodic_sync(
                    database.sessionmaker,
                    sync_service,
                    interval_seconds=settings.sis_sync_interval_minutes * 60,
                    stop=stop,
                )
            )
        # Said once, loudly: an unconfigured channel must not be discovered from a missing
        # warning letter.
        app.state.channels.warn_about_unconfigured()
        if run_background_tasks and settings.inference_warmup:
            # Load the models now so a missing or mismatched checkpoint is discovered at
            # startup rather than during someone's first enrollment. A failure is logged and
            # leaves the ML endpoints answering 503 — the rest of the platform still works.
            with suppress(InferenceUnavailableError):
                await inference_pool.start()
            if inference_pool.status != "ready":
                logger.warning(
                    "face recognition is unavailable: %s",
                    inference_pool.failure_reason or "no checkpoint configured",
                )
            else:
                await _warn_about_stale_enrollments(database, inference_pool)
        clip_tasks: list[asyncio.Task[None]] = []
        if run_background_tasks and clips.enabled:
            # Loudly, once: clips that cannot be encoded must not be discovered from a failed
            # clip during somebody's exam review.
            clips.verify_encoder()
            async with database.sessionmaker() as session:
                stale = await clip_service.fail_abandoned(session)
                await session.commit()
            if stale:
                logger.warning(
                    "%d evidence clip(s) were still processing when the API last stopped; "
                    "they are marked failed",
                    stale,
                )
            clip_tasks.append(asyncio.create_task(clips.worker.run(stop)))
            if settings.clip_purge_interval_seconds > 0:
                clip_tasks.append(
                    asyncio.create_task(
                        run_purge(
                            database.sessionmaker,
                            clips.storage,
                            clock=clock,
                            interval_seconds=settings.clip_purge_interval_seconds,
                            stop=stop,
                        )
                    )
                )
        ticker: asyncio.Task[None] | None = None
        if run_background_tasks and settings.ticker_interval_seconds > 0:
            ticker = asyncio.create_task(
                run_ticker(
                    database.sessionmaker,
                    hub=_app.state.event_hub,
                    registry=_app.state.live_sessions,
                    exams=_app.state.live_exams,
                    channels=_app.state.channels,
                    interval_seconds=settings.ticker_interval_seconds,
                    stop=stop,
                )
            )
        try:
            yield
        finally:
            stop.set()
            for task in (periodic, ticker, *clip_tasks):
                if task is not None:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
            if clip_tasks:
                # Whatever was still recording or waiting to be encoded is lost with this
                # process; its rows say so rather than wait in "processing" for ever.
                abandoned = clips.worker.abandon()
                with suppress(SQLAlchemyError):
                    async with database.sessionmaker() as session:
                        await clip_service.fail_abandoned(
                            session, abandoned, reason=clip_service.STOPPED
                        )
                        await session.commit()
            inference_pool.shutdown()
            await sis_client.aclose()
            await sis_login_client.aclose()
            await database.dispose()

    # The interactive docs and the schema describe every endpoint to anyone who asks. Useful in
    # development; in production they are simply not served.
    production = settings.environment == "production"
    app = FastAPI(
        title="Mrsad API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    app.state.settings = settings
    # Injected so tests can freeze it; nothing else in the app calls datetime.now() directly.
    app.state.clock = clock
    app.state.db = database
    app.state.sis_client = sis_client
    app.state.sis_login_client = sis_login_client
    app.state.sync_service = sync_service
    app.state.branding_service = BrandingService(
        sis_client, ttl_seconds=settings.branding_cache_seconds
    )
    app.state.inference_pool = inference_pool
    # In-process live state (D-RT-1). Both require a SINGLE uvicorn worker.
    app.state.channels = Channels(settings)
    app.state.event_hub = EventHub()
    app.state.live_sessions = LiveSessionRegistry()
    app.state.live_exams = LiveExamRegistry()
    # Evidence clips (features/proctoring/clips): the frame buffers, the recorder, the encode
    # worker and the storage, wired in one place (runtime.py). Also in-process: single worker.
    clips = build_clip_runtime(
        settings, sessionmaker=database.sessionmaker, hub=app.state.event_hub, clock=clock
    )
    app.state.clips = clips
    app.state.admin_login_limiter = FailureRateLimiter(
        settings.admin_login_max_failures, settings.admin_login_window_seconds
    )
    app.state.camera_pair_limiter = FailureRateLimiter(
        settings.camera_pair_max_failures, settings.camera_pair_window_seconds
    )
    # The one-page login's limiters, per identifier and per client address (in-process).
    app.state.login_limiters = LoginLimiters(
        identifier=FailureRateLimiter(
            settings.login_max_failures_per_identifier, settings.login_window_seconds
        ),
        client=FailureRateLimiter(
            settings.login_max_failures_per_client, settings.login_window_seconds
        ),
    )
    # Compared against for unknown admin emails so login timing does not reveal accounts.
    app.state.dummy_password_hash = hash_password("timing-equaliser", settings.bcrypt_rounds)

    # Cross-cutting HTTP concerns (app/core/middleware), in this order. Starlette runs the
    # middleware added last first:
    #   1. CORS, with the allowed origins from .env;
    #   2. the security headers, added last so they are outermost: CORS preflights and error
    #      responses carry them too;
    #   3. the exception handlers, which give every error the body {"error": {...}}.
    install_cors(app, settings)
    app.add_middleware(SecurityHeadersMiddleware)
    install_error_handlers(app)
    app.include_router(api_router, prefix="/api")
    app.include_router(ws_router)
    return app


async def _warn_about_stale_enrollments(database: Database, pool: InferencePool) -> None:
    """Say loudly, at startup, if the loaded model cannot recognise anyone already enrolled.

    Changing the checkpoint invalidates every stored embedding (they are never compared across
    model versions). Those students are not broken, but they are not recognisable either, and
    the only fix is to enroll them again.
    """
    info = pool.model_info
    if info is None:  # pragma: no cover - only called when the pool is ready
        return
    try:
        async with database.sessionmaker() as session:
            stale = await stale_enrollments(session, model_version=info.model_version)
    except SQLAlchemyError:  # the database check in /api/health reports this properly
        logger.warning("could not check for stale enrollments")
        return
    if stale:
        logger.warning(
            "%d student(s) hold %d embedding(s) from a different model version; they will NOT "
            "be recognised until they are enrolled again (current model %s)",
            stale.students,
            stale.embeddings,
            info.model_version[:16],
        )


_app: FastAPI | None = None


def __getattr__(name: str) -> FastAPI:
    """`app.main:app` is built lazily so importing this module (e.g. in tests) needs no env."""
    global _app
    if name != "app":
        raise AttributeError(name)
    if _app is None:
        logging.basicConfig(level=logging.INFO)
        _app = create_app()
    return _app
