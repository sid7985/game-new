"""
AI GameForge - FastAPI application entry point.
Supervisor runs:  uvicorn server:app --host 0.0.0.0 --port 8001
"""

from fastapi import FastAPI
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from auth import router as auth_router  # noqa: E402
from projects import router as projects_router  # noqa: E402
from user_assets import router as user_assets_router  # noqa: E402
from asset_resolver import router as asset_resolver_router  # noqa: E402
from github_deploy import router as github_deploy_router  # noqa: E402

app = FastAPI(title="AI GameForge")


@app.get("/api/")
async def root():
    return {"service": "AI GameForge", "version": "1.2"}


app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(user_assets_router)
app.include_router(asset_resolver_router)
app.include_router(github_deploy_router)

allowed_origins = os.environ.get("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=allowed_origins,
    allow_origin_regex=".*" if allowed_origins == ["*"] else None,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)
