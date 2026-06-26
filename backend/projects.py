"""
Project + scene persistence and Godot export.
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
from godot_generator.project import generate_godot_project_zip
from godot_generator.schema import validate_spec
from llm_service import generate_scene_spec

router = APIRouter(prefix="/api", tags=["projects"])


class ChatMessage(BaseModel):
    role: str
    content: str
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class Project(BaseModel):
    project_id: str
    user_id: str
    name: str
    description: str = ""
    spec: dict
    chat_history: List[ChatMessage] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ProjectSummary(BaseModel):
    project_id: str
    name: str
    description: str = ""
    updated_at: str


class CreateProjectRequest(BaseModel):
    name: Optional[str] = None


class GenerateSceneRequest(BaseModel):
    project_id: str
    prompt: str
    # Optional: client-side current scene snapshot. If omitted, the server
    # falls back to the project's stored spec. Either way, on refinement
    # turns (chat_history non-empty) the current scene is passed to the LLM.
    current_spec: Optional[dict] = None


class GenerateSceneResponse(BaseModel):
    spec: dict
    assistant_message: str
    chat_history: List[ChatMessage]
    is_refinement: bool = False


class UpdateSpecRequest(BaseModel):
    spec: dict


DEFAULT_SPEC = {
    "schema_version": "1.0",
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
            "id": "ground",
            "name": "Ground",
            "kind": "StaticBody3D",
            "asset": "plane",
            "position": {"x": 0, "y": 0, "z": 0},
            "scale": {"x": 2, "y": 1, "z": 2},
            "material": {"color": "#1f2933", "roughness": 0.9},
        },
        {
            "id": "sun",
            "name": "Sun",
            "kind": "DirectionalLight3D",
            "position": {"x": 4, "y": 8, "z": 4},
            "rotation": {"x": -45, "y": 30, "z": 0},
            "light_color": "#fff5e0",
            "light_energy": 1.1,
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
    doc = {
        "project_id": project_id,
        "user_id": user["user_id"],
        "name": payload.name or "Untitled Scene",
        "description": "",
        "spec": DEFAULT_SPEC,
        "chat_history": [],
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

    # Refinement turn = the project already has chat history. In that case
    # we pass the current spec to the LLM so it can edit it. The client-
    # supplied `current_spec` (if any) wins; otherwise we use the stored
    # project spec.
    is_refinement = bool(project.get("chat_history"))
    current_spec_for_llm = None
    if is_refinement:
        current_spec_for_llm = payload.current_spec or project.get("spec")

    try:
        spec, _ = await generate_scene_spec(
            prompt=payload.prompt,
            session_id=payload.project_id,
            current_spec=current_spec_for_llm,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}")

    verb = "Updated" if is_refinement else "Generated"
    assistant_summary = (
        f"{verb} '{spec.scene_name}' with {len(spec.nodes)} top-level node(s)."
    )
    assistant_msg = ChatMessage(role="assistant", content=assistant_summary)

    new_history = list(project.get("chat_history", []))
    new_history.append(user_msg.model_dump())
    new_history.append(assistant_msg.model_dump())

    now = datetime.now(timezone.utc).isoformat()
    spec_dict = spec.model_dump()
    update_doc = {
        "spec": spec_dict,
        "chat_history": new_history,
        "updated_at": now,
    }
    if not is_refinement:
        # On the first prompt, adopt the AI-chosen project name.
        update_doc["name"] = spec.project_name

    await db.projects.update_one(
        {"project_id": payload.project_id, "user_id": user["user_id"]},
        {"$set": update_doc},
    )

    return GenerateSceneResponse(
        spec=spec_dict,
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
    blob = generate_godot_project_zip(spec)
    filename = f"{spec.project_name}.zip"
    return StreamingResponse(
        io.BytesIO(blob),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
