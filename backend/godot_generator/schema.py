"""
Strict JSON schema (Pydantic models) for the GameSceneSpec.

The LLM is required to output exactly this shape. Anything else is rejected.
The translator (translator.py) consumes ONLY validated instances of these
models — never raw LLM strings.
"""

from __future__ import annotations
from typing import List, Optional, Literal, Tuple
from pydantic import BaseModel, Field, ConfigDict, field_validator

# ---------------------------------------------------------------------------
# Whitelisted node types and assets.
# Anything outside these lists is rejected by validation.
# ---------------------------------------------------------------------------

PRIMITIVE_TYPES = {"cube", "sphere", "plane", "capsule", "cylinder"}
GLB_ASSETS = {"robot.glb", "coin.glb", "tree.glb", "barrel.glb", "crate.glb"}
ALLOWED_ASSETS = PRIMITIVE_TYPES | GLB_ASSETS

# Godot 4 node types this translator knows how to emit
NodeKind = Literal[
    "MeshInstance3D",
    "CharacterBody3D",
    "StaticBody3D",
    "RigidBody3D",
    "Area3D",
    "Camera3D",
    "DirectionalLight3D",
    "OmniLight3D",
    "Node3D",
]


# ---------------------------------------------------------------------------
# Transform / appearance primitives
# ---------------------------------------------------------------------------

class Vec3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    @classmethod
    def from_any(cls, v) -> "Vec3":
        if isinstance(v, Vec3):
            return v
        if isinstance(v, (list, tuple)) and len(v) == 3:
            return cls(x=float(v[0]), y=float(v[1]), z=float(v[2]))
        if isinstance(v, dict):
            return cls(**v)
        return cls()


class Material(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Hex color, e.g. "#3498db". Validated to always be 7 chars.
    color: str = "#cccccc"
    metallic: float = Field(default=0.0, ge=0.0, le=1.0)
    roughness: float = Field(default=0.7, ge=0.0, le=1.0)
    emission: Optional[str] = None  # hex or None

    @field_validator("color", mode="before")
    @classmethod
    def _color_default(cls, v):
        return v if v is not None else "#cccccc"

    @field_validator("metallic", "roughness", mode="before")
    @classmethod
    def _scalar_default(cls, v, info):
        if v is None:
            return 0.0 if info.field_name == "metallic" else 0.7
        return v

    @field_validator("color")
    @classmethod
    def _color_ok(cls, v: str) -> str:
        v = (v or "").strip()
        if not (len(v) == 7 and v.startswith("#")):
            return "#cccccc"
        try:
            int(v[1:], 16)
        except ValueError:
            return "#cccccc"
        return v.lower()

    @field_validator("emission")
    @classmethod
    def _emission_ok(cls, v):
        if v is None:
            return None
        v = v.strip()
        if not (len(v) == 7 and v.startswith("#")):
            return None
        try:
            int(v[1:], 16)
        except ValueError:
            return None
        return v.lower()


# ---------------------------------------------------------------------------
# Scene node
# ---------------------------------------------------------------------------

class SceneNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=64)
    kind: NodeKind = "MeshInstance3D"
    # asset is either a primitive name ("cube") or a GLB filename ("robot.glb")
    asset: Optional[str] = None
    position: Vec3 = Field(default_factory=Vec3)
    rotation: Vec3 = Field(default_factory=Vec3)  # euler degrees
    scale: Vec3 = Field(default_factory=lambda: Vec3(x=1, y=1, z=1))
    material: Optional[Material] = Field(default_factory=Material)
    script: Optional[str] = None  # GDScript source
    children: List["SceneNode"] = Field(default_factory=list)
    # For lights:
    light_energy: float = 1.0
    light_color: str = "#ffffff"

    @field_validator("material", mode="before")
    @classmethod
    def _material_default(cls, v):
        # The LLM often emits `material: null` for non-visible nodes
        # (lights, cameras). Coerce to default so downstream code can
        # always read .color / .roughness without None checks.
        if v is None:
            return Material()
        return v

    @field_validator("position", "rotation", "scale", mode="before")
    @classmethod
    def _vec_default(cls, v, info):
        if v is None:
            return Vec3(x=1, y=1, z=1) if info.field_name == "scale" else Vec3()
        return v

    @field_validator("children", mode="before")
    @classmethod
    def _children_default(cls, v):
        return v or []

    @field_validator("asset")
    @classmethod
    def _asset_ok(cls, v):
        if v is None:
            return None
        v = v.strip()
        if v not in ALLOWED_ASSETS:
            # Reject unknown assets to keep the pipeline deterministic.
            return None
        return v

    @field_validator("id", "name")
    @classmethod
    def _ident_ok(cls, v: str) -> str:
        # Strip characters that would break .tscn syntax.
        cleaned = "".join(c for c in v if c.isalnum() or c in ("_", "-"))
        return cleaned or "Node"


SceneNode.model_rebuild()


# ---------------------------------------------------------------------------
# Top-level spec
# ---------------------------------------------------------------------------

class Environment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sky_color: str = "#1a1a2e"
    ambient_color: str = "#202030"
    ambient_energy: float = 0.4

    @field_validator("sky_color", "ambient_color")
    @classmethod
    def _hex_ok(cls, v: str) -> str:
        v = (v or "").strip()
        if not (len(v) == 7 and v.startswith("#")):
            return "#1a1a2e"
        try:
            int(v[1:], 16)
        except ValueError:
            return "#1a1a2e"
        return v.lower()


class CameraSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: Vec3 = Field(default_factory=lambda: Vec3(x=0, y=4, z=8))
    look_at: Vec3 = Field(default_factory=Vec3)


class GameSceneSpec(BaseModel):
    """
    The single contract between the LLM and the Godot translator.
    """
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    project_name: str = Field(default="AIGameForgeProject", max_length=64)
    scene_name: str = Field(default="Main", max_length=64)
    description: str = Field(default="", max_length=2000)
    environment: Environment = Field(default_factory=Environment)
    camera: CameraSpec = Field(default_factory=CameraSpec)
    nodes: List[SceneNode] = Field(default_factory=list)

    @field_validator("environment", mode="before")
    @classmethod
    def _env_default(cls, v):
        return v if v is not None else Environment()

    @field_validator("camera", mode="before")
    @classmethod
    def _camera_default(cls, v):
        return v if v is not None else CameraSpec()

    @field_validator("description", mode="before")
    @classmethod
    def _desc_default(cls, v):
        return v if v is not None else ""

    @field_validator("project_name", "scene_name")
    @classmethod
    def _ident_ok(cls, v: str) -> str:
        cleaned = "".join(c for c in v if c.isalnum() or c in ("_", "-"))
        return cleaned or "Project"


def validate_spec(payload: dict) -> GameSceneSpec:
    """
    Validate an arbitrary dict (typically from the LLM) into a strict
    GameSceneSpec. Raises ValidationError if the input is malformed.
    """
    return GameSceneSpec.model_validate(payload)
