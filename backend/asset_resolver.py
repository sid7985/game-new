"""
Asset Resolution Engine.

Two endpoints:
  POST /api/projects/{pid}/assets/generate
     body: {"type": "texture"|"sprite", "prompt": "...", "filename": "..."}
     Calls Gemini Nano Banana via the Emergent Universal Key to produce a
     PNG, saves it to the project's user-asset folder, and registers it.

  POST /api/projects/{pid}/assets/fetch
     body: {"type": "3d_model"|"audio"|"texture", "query": "..."}
     Resolves the query against a CURATED whitelist (built-in starter
     assets) and adds the asset to the project's user-asset folder.
     We deliberately do NOT proxy arbitrary URLs from the open internet
     -- the MVP only "fetches" from a vetted CC0 catalog so no third-
     party API keys are required.
"""

from __future__ import annotations
import base64
import logging
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import db
from godot_generator.project import (
    BUILTIN_GLB_DIR,
    BUILTIN_AUDIO_DIR,
    USER_ASSETS_ROOT,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["asset-resolution"])

EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")
NANO_BANANA_MODEL = os.environ.get(
    "NANO_BANANA_MODEL", "gemini-3.1-flash-image-preview"
)

SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# ---------------------------------------------------------------------------
# Curated CC0 catalog for `fetch`. The "fetch" call simply copies the
# corresponding bundled file into the project's user-asset folder so the
# scene can reference it the same way as an upload.
# ---------------------------------------------------------------------------

FETCH_CATALOG = {
    # 3D models
    "robot":  ("model", BUILTIN_GLB_DIR / "robot.glb",  "robot.glb"),
    "coin":   ("model", BUILTIN_GLB_DIR / "coin.glb",   "coin.glb"),
    "tree":   ("model", BUILTIN_GLB_DIR / "tree.glb",   "tree.glb"),
    "barrel": ("model", BUILTIN_GLB_DIR / "barrel.glb", "barrel.glb"),
    "crate":  ("model", BUILTIN_GLB_DIR / "crate.glb",  "crate.glb"),
    # Audio
    "jump":            ("audio", BUILTIN_AUDIO_DIR / "jump.wav",             "jump.wav"),
    "coin_pickup":     ("audio", BUILTIN_AUDIO_DIR / "coin_pickup.wav",      "coin_pickup.wav"),
    "explosion":       ("audio", BUILTIN_AUDIO_DIR / "explosion.wav",        "explosion.wav"),
    "background_music": ("audio", BUILTIN_AUDIO_DIR / "background_music.wav", "background_music.wav"),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class GenerateAssetRequest(BaseModel):
    type: str = Field(..., description="'texture' | 'sprite'")
    prompt: str = Field(..., min_length=3, max_length=600)
    # Optional filename hint. We always append _generated.png to disambiguate.
    filename: Optional[str] = Field(default=None, max_length=64)


class FetchAssetRequest(BaseModel):
    type: str = Field(..., description="'3d_model' | 'audio' | 'texture'")
    query: str = Field(..., min_length=1, max_length=64)


class AssetResolutionResult(BaseModel):
    filename: str
    kind: str  # "image" | "audio" | "model"
    size: int
    source: str  # "generated" | "fetched"


def _ext_kind_map(ext: str) -> Optional[str]:
    ext = ext.lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        return "image"
    if ext in (".wav", ".mp3", ".ogg"):
        return "audio"
    if ext in (".glb", ".gltf"):
        return "model"
    return None


async def _ensure_project(project_id: str, user_id: str) -> dict:
    project = await db.projects.find_one(
        {"project_id": project_id, "user_id": user_id}, {"_id": 0}
    )
    if not project:
        raise HTTPException(404, "Project not found")
    return project


async def _record_asset(project_id: str, user_id: str, filename: str,
                        kind: str, size: int) -> dict:
    project = await _ensure_project(project_id, user_id)
    meta = {
        "filename": filename,
        "kind": kind,
        "size": size,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    new_assets = [a for a in project.get("user_assets", []) if a.get("filename") != filename]
    new_assets.append(meta)
    await db.projects.update_one(
        {"project_id": project_id, "user_id": user_id},
        {"$set": {"user_assets": new_assets,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return meta


def _project_dir(project_id: str) -> Path:
    d = USER_ASSETS_ROOT / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_stem(s: str, fallback: str = "asset") -> str:
    cleaned = "".join(c if c.isalnum() or c in "_-" else "_" for c in (s or "").strip())
    cleaned = cleaned.strip("_-") or fallback
    return cleaned[:48]


# ---------------------------------------------------------------------------
# Generate (Nano Banana)
# ---------------------------------------------------------------------------

@router.post(
    "/projects/{project_id}/assets/generate",
    response_model=AssetResolutionResult,
)
async def generate_asset(project_id: str,
                         payload: GenerateAssetRequest,
                         user: dict = Depends(current_user)):
    if not EMERGENT_LLM_KEY:
        raise HTTPException(500, "EMERGENT_LLM_KEY is not configured")
    if payload.type not in ("texture", "sprite"):
        raise HTTPException(400, "type must be 'texture' or 'sprite'")

    # Build the actual filename we'll save.
    if payload.filename:
        stem = _safe_stem(Path(payload.filename).stem, "generated")
    else:
        stem = _safe_stem(payload.prompt, "generated")
    fname = f"{stem}_generated.png"

    # Sharpen the user's prompt depending on the asset role.
    if payload.type == "texture":
        full_prompt = (
            f"Seamless tileable game texture for a 3D PBR albedo map. "
            f"Subject: {payload.prompt}. No watermarks, no UI, no text, "
            f"no borders. Even lighting, flat orthographic view, "
            f"high-detail PNG suitable for use as albedo_texture in Godot 4."
        )
    else:  # sprite
        full_prompt = (
            f"Single 2D game sprite, transparent background, centered. "
            f"Subject: {payload.prompt}. No watermarks, no UI, no text. "
            f"Clean silhouette, low-poly cartoon style, PNG."
        )

    # Lazy import so a missing emergentintegrations doesn't break the server
    # at startup time.
    from emergentintegrations.llm.chat import LlmChat, UserMessage

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=f"asset-gen-{project_id}",
        system_message="You are a game-asset image generator.",
    ).with_model("gemini", NANO_BANANA_MODEL).with_params(modalities=["image", "text"])

    try:
        _text, images = await chat.send_message_multimodal_response(
            UserMessage(text=full_prompt)
        )
    except Exception as e:
        logger.exception("Nano Banana generation failed")
        raise HTTPException(502, f"Image generation failed: {e}")

    if not images:
        raise HTTPException(502, "Image generation returned no image data.")

    image_b64 = images[0].get("data")
    if not image_b64:
        raise HTTPException(502, "Image generation returned no payload.")

    img_bytes = base64.b64decode(image_b64)
    out = _project_dir(project_id) / fname
    out.write_bytes(img_bytes)

    meta = await _record_asset(project_id, user["user_id"], fname,
                               "image", len(img_bytes))
    return AssetResolutionResult(
        filename=fname, kind=meta["kind"], size=meta["size"], source="generated"
    )


# ---------------------------------------------------------------------------
# Fetch (curated catalog)
# ---------------------------------------------------------------------------

@router.post(
    "/projects/{project_id}/assets/fetch",
    response_model=AssetResolutionResult,
)
async def fetch_asset(project_id: str,
                      payload: FetchAssetRequest,
                      user: dict = Depends(current_user)):
    """
    MVP fetch: resolve `query` against the curated CC0 catalog. If the
    query matches a known asset key (or contains it), copy the bundled
    file into the project's user-asset folder. Returns 404 with a list
    of available queries if no match -- the LLM should fall back to
    `asset_action: generate` or use the built-in catalog directly.
    """
    await _ensure_project(project_id, user["user_id"])
    q = payload.query.strip().lower()

    # Direct hit or substring match.
    match = None
    if q in FETCH_CATALOG:
        match = q
    else:
        for key in FETCH_CATALOG:
            if key in q or q in key:
                match = key
                break

    if not match:
        raise HTTPException(
            404,
            f"No CC0 asset matches '{payload.query}'. "
            f"Available: {sorted(FETCH_CATALOG.keys())}. "
            f"Use `asset_action: generate` if you need a custom asset."
        )

    kind_map = {"model": "model", "audio": "audio", "texture": "image"}
    cat_kind, src_path, fname = FETCH_CATALOG[match]
    if not src_path.exists():
        raise HTTPException(500, f"Catalog file missing on disk: {src_path}")

    target = _project_dir(project_id) / fname
    shutil.copyfile(src_path, target)
    size = target.stat().st_size

    meta = await _record_asset(
        project_id, user["user_id"], fname, kind_map.get(cat_kind, cat_kind), size
    )
    return AssetResolutionResult(
        filename=fname, kind=meta["kind"], size=meta["size"], source="fetched"
    )
