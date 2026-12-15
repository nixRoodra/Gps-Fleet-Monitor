import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import alerts, devices, geofences, health, telemetry
from app.core.config import settings
from app.db.session import SessionLocal
from app.services.alerts import detect_inactive_devices

logger = logging.getLogger(__name__)


async def _inactivity_sweep_loop() -> None:
    """Periodically check for devices that have stopped sending telemetry."""
    interval = max(1, settings.INACTIVITY_CHECK_INTERVAL_SECONDS)
    while True:
        await asyncio.sleep(interval)
        try:
            with SessionLocal() as db:
                detect_inactive_devices(db)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error during periodic device inactivity sweep")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Start and cleanly stop the periodic device inactivity monitor."""
    task = asyncio.create_task(_inactivity_sweep_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="GPS Fleet Monitor API",
    version="0.1.0",
    description="GPS telemetry ingestion and real-time fleet alert engine",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(devices.router)
app.include_router(telemetry.router)
app.include_router(geofences.router)
app.include_router(alerts.router)
