"""
Project + scene persistence and Godot export.
v1.1: handles ask_user LLM responses and bundles user-uploaded assets.
"""

from __future__ import annotations
import io
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from auth import current_user
from db import db
from godot_generator import (
    AskUserResponse,
    generate_godot_project_zip,
    validate_spec,
)
from llm_service import generate_scene_spec

router = APIRouter(prefix="/api", tags=["projects"])


class ChatMessage(BaseModel):
    role: str
    content: str
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class UserAsset(BaseModel):
    filename: str
    kind: str
    size: int
    uploaded_at: str


class Project(BaseModel):
    project_id: str
    user_id: str
    name: str
    description: str = ""
    spec: dict
    chat_history: List[ChatMessage] = Field(default_factory=list)
    user_assets: List[UserAsset] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ProjectSummary(BaseModel):
    project_id: str
    name: str
    description: str = ""
    updated_at: str


class CreateProjectRequest(BaseModel):
    name: Optional[str] = None
    dimension: Optional[str] = None  # "2D" or "3D"


class GenerateSceneRequest(BaseModel):
    project_id: str
    prompt: str
    current_spec: Optional[dict] = None


class GenerateSceneResponse(BaseModel):
    # Either spec OR ask_user is populated.
    spec: Optional[dict] = None
    ask_user: Optional[str] = None  # the question text
    assistant_message: str
    chat_history: List[ChatMessage]
    is_refinement: bool = False


class UpdateSpecRequest(BaseModel):
    spec: dict


def _default_spec(dimension: str = "3D") -> dict:
    if dimension == "2D":
        return {
            "schema_version": "1.1",
            "dimension": "2D",
            "project_name": "AIGameForgeProject",
            "scene_name": "Main",
            "description": "An empty 2D starter scene.",
            "environment": {
                "sky_color": "#87CEEB",
                "ambient_color": "#1a1a2e",
                "ambient_energy": 0.4,
            },
            "camera": {
                "position": {"x": 640, "y": 360, "z": 0},
                "look_at": {"x": 640, "y": 360, "z": 0},
            },
            "nodes": [
                {
                    "id": "cam",
                    "name": "MainCamera",
                    "kind": "Camera2D",
                    "position": {"x": 640, "y": 360, "z": 0},
                },
            ],
        }
    return {
        "schema_version": "1.1",
        "dimension": "3D",
        "project_name": "AIGameForgeProject",
        "scene_name": "Main",
        "description": "An empty starter scene.",
        "environment": {
            "sky_color": "#0b0b14",
            "ambient_color": "#1a1a2e",
            "ambient_energy": 0.4,
        },
        "camera": {
            "position": {"x": 0, "y": 5, "z": 9},
            "look_at": {"x": 0, "y": 0.5, "z": 0},
        },
        "nodes": [
            {
                "id": "ground", "name": "Ground", "kind": "StaticBody3D",
                "asset": "plane", "position": {"x": 0, "y": 0, "z": 0},
                "scale": {"x": 2, "y": 1, "z": 2},
                "material": {"color": "#1f2933", "roughness": 0.9},
            },
            {
                "id": "sun", "name": "Sun", "kind": "DirectionalLight3D",
                "position": {"x": 4, "y": 8, "z": 4},
                "rotation": {"x": -45, "y": 30, "z": 0},
                "light_color": "#fff5e0", "light_energy": 1.1,
            },
        ],
    }


@router.get("/projects", response_model=List[ProjectSummary])
async def list_projects(user: dict = Depends(current_user)):
    docs = await db.projects.find(
        {"user_id": user["user_id"]},
        {"_id": 0, "project_id": 1, "name": 1, "description": 1, "updated_at": 1},
    ).sort("updated_at", -1).to_list(200)
    return [ProjectSummary(**d) for d in docs]


@router.post("/projects", response_model=Project)
async def create_project(payload: CreateProjectRequest,
                         user: dict = Depends(current_user)):
    now = datetime.now(timezone.utc).isoformat()
    project_id = f"proj_{uuid.uuid4().hex[:12]}"
    dim = (payload.dimension or "3D").upper()
    if dim not in ("2D", "3D"):
        dim = "3D"
    doc = {
        "project_id": project_id,
        "user_id": user["user_id"],
        "name": payload.name or "Untitled Scene",
        "description": "",
        "spec": _default_spec(dim),
        "chat_history": [],
        "user_assets": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.projects.insert_one(doc)
    doc.pop("_id", None)
    return Project(**doc)


@router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: str, user: dict = Depends(current_user)):
    doc = await db.projects.find_one(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"_id": 0},
    )
    if not doc:
        raise HTTPException(404, "Project not found")
    doc.setdefault("user_assets", [])
    return Project(**doc)


@router.delete("/projects/{project_id}")
async def delete_project(project_id: str, user: dict = Depends(current_user)):
    res = await db.projects.delete_one(
        {"project_id": project_id, "user_id": user["user_id"]}
    )
    if res.deleted_count == 0:
        raise HTTPException(404, "Project not found")
    return {"ok": True}


@router.put("/projects/{project_id}/spec", response_model=Project)
async def update_spec(project_id: str, payload: UpdateSpecRequest,
                      user: dict = Depends(current_user)):
    spec = validate_spec(payload.spec).model_dump()
    now = datetime.now(timezone.utc).isoformat()
    res = await db.projects.find_one_and_update(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"$set": {"spec": spec, "updated_at": now}},
        return_document=True,
        projection={"_id": 0},
    )
    if not res:
        raise HTTPException(404, "Project not found")
    res.setdefault("user_assets", [])
    return Project(**res)


@router.post("/generate-scene", response_model=GenerateSceneResponse)
async def generate_scene(payload: GenerateSceneRequest,
                         user: dict = Depends(current_user)):
    project = await db.projects.find_one(
        {"project_id": payload.project_id, "user_id": user["user_id"]},
        {"_id": 0},
    )
    if not project:
        raise HTTPException(404, "Project not found")

    user_msg = ChatMessage(role="user", content=payload.prompt)

    is_refinement = bool(project.get("chat_history"))
    current_spec_for_llm = None
    if is_refinement:
        current_spec_for_llm = payload.current_spec or project.get("spec")

    user_asset_meta = project.get("user_assets", [])

    try:
        result, _raw = await generate_scene_spec(
            prompt=payload.prompt,
            session_id=payload.project_id,
            current_spec=current_spec_for_llm,
            user_assets=user_asset_meta,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}")

    now = datetime.now(timezone.utc).isoformat()
    new_history = list(project.get("chat_history", []))
    new_history.append(user_msg.model_dump())

    if isinstance(result, AskUserResponse):
        # Save the question as an assistant chat message but DO NOT modify
        # the scene. The client will display it and wait for a follow-up.
        assistant_msg = ChatMessage(role="assistant", content=result.question)
        new_history.append(assistant_msg.model_dump())
        await db.projects.update_one(
            {"project_id": payload.project_id, "user_id": user["user_id"]},
            {"$set": {"chat_history": new_history, "updated_at": now}},
        )
        return GenerateSceneResponse(
            spec=None,
            ask_user=result.question,
            assistant_message=result.question,
            chat_history=[ChatMessage(**m) for m in new_history],
            is_refinement=is_refinement,
        )

    # Otherwise: result is a GameSceneSpec.
    spec = result
    verb = "Updated" if is_refinement else "Generated"
    assistant_summary = (
        f"{verb} '{spec.scene_name}' ({spec.dimension}) with "
        f"{len(spec.nodes)} top-level node(s)."
    )
    assistant_msg = ChatMessage(role="assistant", content=assistant_summary)
    new_history.append(assistant_msg.model_dump())

    spec_dict = spec.model_dump()
    update_doc = {
        "spec": spec_dict,
        "chat_history": new_history,
        "updated_at": now,
    }
    if not is_refinement:
        update_doc["name"] = spec.project_name

    await db.projects.update_one(
        {"project_id": payload.project_id, "user_id": user["user_id"]},
        {"$set": update_doc},
    )

    return GenerateSceneResponse(
        spec=spec_dict,
        ask_user=None,
        assistant_message=assistant_summary,
        chat_history=[ChatMessage(**m) for m in new_history],
        is_refinement=is_refinement,
    )


@router.post("/export/{project_id}")
async def export_project(project_id: str, user: dict = Depends(current_user)):
    project = await db.projects.find_one(
        {"project_id": project_id, "user_id": user["user_id"]},
        {"_id": 0},
    )
    if not project:
        raise HTTPException(404, "Project not found")

    spec = validate_spec(project["spec"])
    user_filenames = [a["filename"] for a in project.get("user_assets", [])]
    blob = generate_godot_project_zip(
        spec, project_id=project_id, user_filenames=user_filenames
    )
    filename = f"{spec.project_name}.zip"
    return StreamingResponse(
        io.BytesIO(blob),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
