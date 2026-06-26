"""
Godot 4 deterministic project generator (public API).
"""

from .schema import (
    GameSceneSpec,
    SceneNode,
    AskUserResponse,
    validate_spec,
    parse_llm_payload,
)
from .translator import (
    AssetRegistry,
    generate_tscn,
)
from .project import (
    build_project_files,
    generate_godot_project_zip,
    BUILTIN_GLB_DIR,
    BUILTIN_AUDIO_DIR,
    USER_ASSETS_ROOT,
)
from .deploy import (
    generate_project_godot,
    generate_export_presets,
    generate_gitignore,
    generate_readme,
)

__all__ = [
    "GameSceneSpec",
    "SceneNode",
    "AskUserResponse",
    "AssetRegistry",
    "validate_spec",
    "parse_llm_payload",
    "generate_tscn",
    "generate_project_godot",
    "generate_export_presets",
    "generate_gitignore",
    "generate_readme",
    "build_project_files",
    "generate_godot_project_zip",
    "BUILTIN_GLB_DIR",
    "BUILTIN_AUDIO_DIR",
    "USER_ASSETS_ROOT",
]
