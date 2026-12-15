from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import devices, health, telemetry
from app.core.config import settings

app = FastAPI(
    title="GPS Fleet Monitor API",
    version="0.1.0",
    description="GPS telemetry ingestion and real-time fleet alert engine",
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
