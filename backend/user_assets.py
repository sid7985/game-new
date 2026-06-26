"""
Per-project user-asset upload, list, delete, and serve.

Storage layout: /app/backend/user_assets/<project_id>/<filename>

Allowed file kinds (by extension):
  image: .png .jpg .jpeg .webp
  audio: .wav .mp3 .ogg
  model: .glb .gltf

Max file size: 8 MB. Filenames are sanitized to a safe set.
"""

from __future__ import annotations
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from auth import current_user
from db import db
from godot_generator.project import USER_ASSETS_ROOT

router = APIRouter(prefix="/api", tags=["assets"])

MAX_FILE_SIZE = 8 * 1024 * 1024  # 8 MB

EXT_KIND = {
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
    ".wav": "audio", ".mp3": "audio", ".ogg": "audio",
    ".glb": "model", ".gltf": "model",
}

_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


class UserAsset(BaseModel):
    filename: str
    kind: str
    size: int
    uploaded_at: str
    url: str


def _safe_filename(raw: str) -> str:
    """
    Reject anything that looks like a path-traversal attempt. Returns
    the basename if safe; raises HTTPException(400) otherwise. This is
    strict: callers that want to *sanitize* odd-but-not-malicious names
    should preprocess via `_sanitize_upload_filename` first.
    """
    if not raw:
        raise HTTPException(400, "Invalid filename")
    if "/" in raw or "\\" in raw or ".." in raw:
        raise HTTPException(400, "Invalid filename: path components not allowed")
    name = Path(raw).name
    if not name or name != raw or len(name) > 96 or name.startswith("."):
        raise HTTPException(400, "Invalid filename")
    if not _SAFE_NAME.match(name):
        raise HTTPException(
            400,
            "Invalid filename: only [A-Za-z0-9._-] are permitted",
        )
    return name


def _sanitize_upload_filename(raw: str) -> str:
    """For incoming uploads: reject traversal, but replace spaces and
    other harmless-but-noisy characters so the file is still accepted."""
    if not raw:
        raise HTTPException(400, "Invalid filename")
    if "/" in raw or "\\" in raw or ".." in raw:
        raise HTTPException(400, "Invalid filename: path components not allowed")
    name = Path(raw).name
    if not name or name.startswith(".") or len(name) > 96:
        raise HTTPException(400, "Invalid filename")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not cleaned or cleaned.startswith("."):
        raise HTTPException(400, "Invalid filename")
    return cleaned


def _project_dir(user_id: str, project_id: str) -> Path:
    d = USER_ASSETS_ROOT / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


async def _ensure_project(project_id: str, user_id: str) -> dict:
    project = await db.projects.find_one(
        {"project_id": project_id, "user_id": user_id}, {"_id": 0}
    )
    if not project:
        raise HTTPException(404, "Project not found")
    return project


def _kind_for(filename: str) -> Optional[str]:
    return EXT_KIND.get(Path(filename).suffix.lower())


def _asset_to_dict(meta: dict, project_id: str) -> dict:
    return {
        "filename": meta["filename"],
        "kind": meta["kind"],
        "size": meta["size"],
        "uploaded_at": meta["uploaded_at"],
        "url": f"/api/projects/{project_id}/assets/{meta['filename']}",
    }


@router.post("/projects/{project_id}/assets", response_model=UserAsset)
async def upload_asset(project_id: str,
                       file: UploadFile = File(...),
                       user: dict = Depends(current_user)):
    project = await _ensure_project(project_id, user["user_id"])

    safe = _sanitize_upload_filename(file.filename or "upload")
    kind = _kind_for(safe)
    if kind is None:
        raise HTTPException(
            400,
            f"Unsupported file type. Allowed: {sorted(EXT_KIND.keys())}",
        )

    # Read into memory, enforcing the size cap.
    body = await file.read()
    if len(body) > MAX_FILE_SIZE:
        raise HTTPException(413, "File too large (limit 8 MB)")

    pdir = _project_dir(user["user_id"], project_id)
    target = pdir / safe
    target.write_bytes(body)

    meta = {
        "filename": safe,
        "kind": kind,
        "size": len(body),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }

    # Replace any existing entry for the same filename.
    new_assets = [a for a in project.get("user_assets", []) if a.get("filename") != safe]
    new_assets.append(meta)
    await db.projects.update_one(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"$set": {"user_assets": new_assets,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
    )

    return _asset_to_dict(meta, project_id)


@router.get("/projects/{project_id}/assets", response_model=List[UserAsset])
async def list_assets(project_id: str, user: dict = Depends(current_user)):
    project = await _ensure_project(project_id, user["user_id"])
    return [_asset_to_dict(a, project_id) for a in project.get("user_assets", [])]


@router.delete("/projects/{project_id}/assets/{filename}")
async def delete_asset(project_id: str, filename: str,
                       user: dict = Depends(current_user)):
    project = await _ensure_project(project_id, user["user_id"])
    safe = _safe_filename(filename)
    assets = project.get("user_assets", [])
    new_assets = [a for a in assets if a.get("filename") != safe]
    if len(new_assets) == len(assets):
        raise HTTPException(404, "Asset not found")

    target = USER_ASSETS_ROOT / project_id / safe
    if target.exists():
        try:
            target.unlink()
        except OSError:
            pass

    await db.projects.update_one(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"$set": {"user_assets": new_assets,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"ok": True}


@router.get("/projects/{project_id}/assets/{filename}")
async def serve_asset(project_id: str, filename: str,
                      user: dict = Depends(current_user)):
    """Serve a user-uploaded file. Auth required so other users can't read it."""
    await _ensure_project(project_id, user["user_id"])
    safe = _safe_filename(filename)
    target = USER_ASSETS_ROOT / project_id / safe
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "Asset not found")
    mime, _ = mimetypes.guess_type(str(target))
    return FileResponse(str(target), media_type=mime or "application/octet-stream",
                        filename=safe)
