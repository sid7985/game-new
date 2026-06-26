"""
Strict JSON schema (Pydantic models) for the GameSceneSpec.

The LLM is required to output exactly this shape. Anything else is rejected.
The translator (translator.py) consumes ONLY validated instances of these
models -- never raw LLM strings.

v1.1 changes:
  - dimension: "2D" | "3D"
  - 2D node kinds (Sprite2D, CharacterBody2D, etc.)
  - Audio node kinds (AudioStreamPlayer, AudioStreamPlayer2D/3D)
  - Particle node kinds (GPUParticles2D, GPUParticles3D)
  - per-node texture, audio_stream, audio_*, particles_* fields
  - "ask_user" response shape for clarification turns
"""

from __future__ import annotations
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict, field_validator


# ---------------------------------------------------------------------------
# Whitelisted built-in assets.
# User-uploaded assets are validated dynamically (by the API layer) against
# a per-project registry, NOT by this schema.
# ---------------------------------------------------------------------------

PRIMITIVE_TYPES = {"cube", "sphere", "plane", "capsule", "cylinder"}
GLB_ASSETS = {"robot.glb", "coin.glb", "tree.glb", "barrel.glb", "crate.glb"}
ALLOWED_ASSETS = PRIMITIVE_TYPES | GLB_ASSETS

BUILTIN_AUDIO = {
    "jump.wav", "coin_pickup.wav", "explosion.wav", "background_music.wav",
}

# Maximum size of recursive children list to keep validation cheap.
MAX_CHILDREN_DEPTH = 6


NodeKind = Literal[
    # 3D nodes
    "MeshInstance3D",
    "CharacterBody3D",
    "StaticBody3D",
    "RigidBody3D",
    "Area3D",
    "Camera3D",
    "DirectionalLight3D",
    "OmniLight3D",
    "Node3D",
    "AudioStreamPlayer3D",
    "GPUParticles3D",
    # 2D nodes
    "Node2D",
    "Sprite2D",
    "CharacterBody2D",
    "StaticBody2D",
    "RigidBody2D",
    "Area2D",
    "Camera2D",
    "AudioStreamPlayer2D",
    "GPUParticles2D",
    # Generic / non-positional
    "AudioStreamPlayer",
]


# ---------------------------------------------------------------------------
# Vec3 (used for both 3D and 2D -- in 2D mode z is ignored / used as z-index)
# ---------------------------------------------------------------------------

class Vec3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


# ---------------------------------------------------------------------------
# Material (3D PBR) -- not used for 2D sprites
# ---------------------------------------------------------------------------

class Material(BaseModel):
    model_config = ConfigDict(extra="forbid")
    color: str = "#cccccc"
    metallic: float = Field(default=0.0, ge=0.0, le=1.0)
    roughness: float = Field(default=0.7, ge=0.0, le=1.0)
    emission: Optional[str] = None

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

# Safe filename pattern: alnum, dash, underscore, dot.
_SAFE_FILENAME_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
)


def _is_safe_filename(name: str) -> bool:
    if not name or len(name) > 96:
        return False
    if name.startswith(".") or "/" in name or "\\" in name or ".." in name:
        return False
    return all(c in _SAFE_FILENAME_CHARS for c in name)


class SceneNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=64)
    kind: NodeKind = "MeshInstance3D"
    # asset is a built-in primitive name, a built-in GLB filename, or null.
    asset: Optional[str] = None
    position: Vec3 = Field(default_factory=Vec3)
    rotation: Vec3 = Field(default_factory=Vec3)
    scale: Vec3 = Field(default_factory=lambda: Vec3(x=1, y=1, z=1))
    material: Optional[Material] = Field(default_factory=Material)
    script: Optional[str] = None
    children: List["SceneNode"] = Field(default_factory=list)

    # Lights
    light_energy: float = 1.0
    light_color: str = "#ffffff"

    # 2D sprite texture or 3D material albedo image. May be a built-in
    # filename (currently none) or a user-uploaded filename. The API layer
    # validates user-uploaded filenames against the per-project registry.
    texture: Optional[str] = None

    # Audio playback nodes
    audio_stream: Optional[str] = None  # filename of .wav/.mp3
    audio_autoplay: bool = False
    audio_volume_db: float = 0.0  # -80 .. +6
    audio_loop: bool = False

    # Particle nodes (works for both GPUParticles2D and GPUParticles3D)
    particles_amount: int = Field(default=30, ge=1, le=1000)
    particles_color: str = "#ffffff"
    particles_lifetime: float = Field(default=1.0, ge=0.1, le=10.0)

    # ---- before-validators that coerce LLM-emitted nulls to defaults ----

    @field_validator("material", mode="before")
    @classmethod
    def _material_default(cls, v):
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

    @field_validator("id", "name", mode="before")
    @classmethod
    def _ident_str(cls, v):
        if v is None:
            return "Node"
        return str(v)

    @field_validator("kind", mode="before")
    @classmethod
    def _kind_default(cls, v):
        if v is None:
            return "MeshInstance3D"
        return v

    @field_validator("light_color", "particles_color", mode="before")
    @classmethod
    def _color_default(cls, v):
        return v if v is not None else "#ffffff"

    @field_validator("light_energy", mode="before")
    @classmethod
    def _light_energy_default(cls, v):
        return v if v is not None else 1.0

    @field_validator("audio_autoplay", "audio_loop", mode="before")
    @classmethod
    def _bool_default(cls, v):
        return bool(v) if v is not None else False

    @field_validator("audio_volume_db", mode="before")
    @classmethod
    def _audio_vol_default(cls, v):
        try:
            f = float(v) if v is not None else 0.0
        except (TypeError, ValueError):
            return 0.0
        return max(-80.0, min(6.0, f))

    @field_validator("particles_amount", mode="before")
    @classmethod
    def _part_amount_default(cls, v):
        if v is None:
            return 30
        try:
            return max(1, min(1000, int(v)))
        except (TypeError, ValueError):
            return 30

    @field_validator("particles_lifetime", mode="before")
    @classmethod
    def _part_life_default(cls, v):
        if v is None:
            return 1.0
        try:
            return max(0.1, min(10.0, float(v)))
        except (TypeError, ValueError):
            return 1.0

    # ---- value validators ----

    @field_validator("asset")
    @classmethod
    def _asset_ok(cls, v):
        if v is None:
            return None
        v = v.strip()
        if v not in ALLOWED_ASSETS:
            return None
        return v

    @field_validator("texture", "audio_stream")
    @classmethod
    def _filename_ok(cls, v):
        """Accept any safe filename. Existence is checked by the API layer
        against the per-project asset registry (built-in or user-uploaded)."""
        if v is None:
            return None
        v = v.strip()
        if not _is_safe_filename(v):
            return None
        return v

    @field_validator("id", "name")
    @classmethod
    def _ident_ok(cls, v: str) -> str:
        cleaned = "".join(c for c in v if c.isalnum() or c in ("_", "-"))
        return cleaned or "Node"


SceneNode.model_rebuild()


# ---------------------------------------------------------------------------
# Environment / camera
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
    """For 3D: 3D perspective camera. For 2D: orthographic camera
    (x/y position; zoom from `look_at.x` is unused -- we always frame the
    scene from the origin in 2D)."""
    model_config = ConfigDict(extra="forbid")
    position: Vec3 = Field(default_factory=lambda: Vec3(x=0, y=4, z=8))
    look_at: Vec3 = Field(default_factory=Vec3)


# ---------------------------------------------------------------------------
# Top-level spec
# ---------------------------------------------------------------------------

Dimension = Literal["2D", "3D"]


class GameSceneSpec(BaseModel):
    """
    The single contract between the LLM and the Godot translator.
    """
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.1"] = "1.1"
    dimension: Dimension = "3D"
    project_name: str = Field(default="AIGameForgeProject", max_length=64)
    scene_name: str = Field(default="Main", max_length=64)
    description: str = Field(default="", max_length=2000)
    environment: Environment = Field(default_factory=Environment)
    camera: CameraSpec = Field(default_factory=CameraSpec)
    nodes: List[SceneNode] = Field(default_factory=list)

    @field_validator("dimension", mode="before")
    @classmethod
    def _dim_default(cls, v):
        if v is None:
            return "3D"
        v = str(v).upper().strip()
        return v if v in ("2D", "3D") else "3D"

    @field_validator("schema_version", mode="before")
    @classmethod
    def _ver_default(cls, v):
        # Accept legacy "1.0" payloads by coercing to "1.1".
        if v in ("1.0", None):
            return "1.1"
        return v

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


# ---------------------------------------------------------------------------
# "Ask user" response shape (LLM clarification protocol)
# ---------------------------------------------------------------------------

class AskUserResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["ask_user"]
    question: str = Field(..., min_length=1, max_length=1000)


def parse_llm_payload(payload: dict):
    """
    Dispatch on the LLM's payload:
      - { "action": "ask_user", "question": "..." } -> AskUserResponse
      - GameSceneSpec-shaped dict                   -> GameSceneSpec

    Raises pydantic.ValidationError on malformed input.
    """
    if isinstance(payload, dict) and payload.get("action") == "ask_user":
        return AskUserResponse.model_validate(payload)
    return GameSceneSpec.model_validate(payload)


def validate_spec(payload: dict) -> GameSceneSpec:
    """Strict spec-only validation (rejects ask_user payloads)."""
    return GameSceneSpec.model_validate(payload)
