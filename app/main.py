import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.database.mongo import connect_db, close_db, ensure_indexes
from app.api.routes import health, auth, clients, products, conversations, instagram, test_api, search, admin, catalogue_options, knowledge, ai_analytics

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
# HTTPX request URLs can include Instagram OAuth credentials.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    await ensure_indexes()
    from app.services.admin_bootstrap import ensure_admin
    await ensure_admin()
    recovery = None
    if settings.instagram_recovery_enabled:
        from app.services.instagram_recovery import run_recovery
        recovery = asyncio.create_task(run_recovery())
    try:
        yield
    finally:
        if recovery:
            recovery.cancel()
            with suppress(asyncio.CancelledError):
                await recovery
        await close_db()


app = FastAPI(
    title=settings.app_name,
    version="3.1.0",
    description="Production-oriented Instagram DM automation for clothing businesses.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(clients.router)
app.include_router(products.router)
app.include_router(conversations.router)
app.include_router(instagram.router)
app.include_router(test_api.router)
app.include_router(search.router)
app.include_router(admin.router)
app.include_router(catalogue_options.router)
app.include_router(knowledge.router)
app.include_router(ai_analytics.router)

frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/dashboard", StaticFiles(directory=frontend_dir / "client", html=True), name="dashboard")
app.mount("/admin", StaticFiles(directory=frontend_dir / "admin", html=True), name="admin")
