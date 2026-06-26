"""
Godot 4 deterministic project generator.

This module translates a strict GameSceneSpec JSON object into a valid
Godot 4 project (`.tscn` scene files + `.gd` GDScript files + `project.godot`),
and packages it as a downloadable zip. The LLM is NEVER allowed to write
.tscn text directly — it can only produce JSON, which this hand-coded
translator converts deterministically.
"""

from .schema import GameSceneSpec, SceneNode, validate_spec
from .translator import generate_tscn, generate_project_godot
from .project import generate_godot_project_zip

__all__ = [
    "GameSceneSpec",
    "SceneNode",
    "validate_spec",
    "generate_tscn",
    "generate_project_godot",
    "generate_godot_project_zip",
]
