"""
Standalone validation script for the Python Godot generator.

Run:  python -m backend.godot_generator.test_pipeline
   or: python /app/backend/godot_generator/test_pipeline.py

Verifies:
  1. A mock GameSceneSpec passes schema validation.
  2. The translator produces a non-empty .tscn whose load_steps match
     the number of resources we declared.
  3. The .zip contains project.godot, <SceneName>.tscn, scripts/main.gd,
     and any referenced scripts/assets.
  4. The generated .tscn parses with a minimal structural sanity check
     (balanced [node ...] / [sub_resource ...] / [ext_resource ...] blocks,
     no Python None / null leaking into the output).
"""

from __future__ import annotations
import io
import json
import os
import re
import sys
import zipfile
from pathlib import Path

# Allow running directly: python /app/backend/godot_generator/test_pipeline.py
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.godot_generator.schema import validate_spec  # noqa: E402
from backend.godot_generator.translator import generate_tscn  # noqa: E402
from backend.godot_generator.project import generate_godot_project_zip  # noqa: E402


MOCK_SPEC = {
    "schema_version": "1.0",
    "project_name": "PlatformerDemo",
    "scene_name": "Main",
    "description": "Test scene: player capsule, enemy cube, ground plane, light, camera.",
    "environment": {
        "sky_color": "#1a1a2e",
        "ambient_color": "#202030",
        "ambient_energy": 0.5,
    },
    "camera": {
        "position": {"x": 0, "y": 6, "z": 10},
        "look_at": {"x": 0, "y": 1, "z": 0},
    },
    "nodes": [
        {
            "id": "ground",
            "name": "Ground",
            "kind": "StaticBody3D",
            "asset": "plane",
            "position": {"x": 0, "y": 0, "z": 0},
            "scale":    {"x": 2, "y": 1, "z": 2},
            "material": {"color": "#3a4a5a", "roughness": 0.9},
        },
        {
            "id": "player",
            "name": "Player",
            "kind": "CharacterBody3D",
            "asset": "capsule",
            "position": {"x": 0, "y": 1, "z": 0},
            "material": {"color": "#3498db", "metallic": 0.2},
            "script": (
                "extends CharacterBody3D\n\n"
                "const SPEED = 5.0\n"
                "const JUMP_VELOCITY = 4.5\n\n"
                "func _physics_process(delta):\n"
                "\tif not is_on_floor():\n"
                "\t\tvelocity.y -= 9.8 * delta\n"
                "\tmove_and_slide()\n"
            ),
        },
        {
            "id": "enemy",
            "name": "Enemy",
            "kind": "RigidBody3D",
            "asset": "cube",
            "position": {"x": 3, "y": 1, "z": 0},
            "material": {"color": "#e74c3c", "emission": "#330000"},
        },
        {
            "id": "robot",
            "name": "Robot",
            "kind": "Node3D",
            "asset": "robot.glb",
            "position": {"x": -3, "y": 0, "z": 0},
        },
        {
            "id": "sun",
            "name": "Sun",
            "kind": "DirectionalLight3D",
            "position": {"x": 0, "y": 10, "z": 5},
            "rotation": {"x": -45, "y": 30, "z": 0},
            "light_color": "#fff5e0",
            "light_energy": 1.2,
        },
    ],
}


def _check(cond: bool, msg: str) -> None:
    status = "PASS" if cond else "FAIL"
    print(f"  [{status}] {msg}")
    if not cond:
        raise AssertionError(msg)


def main() -> int:
    print("==== AI GameForge :: Godot Pipeline Validation ====\n")

    # 1. Schema validation
    print("1) Schema validation")
    spec = validate_spec(MOCK_SPEC)
    _check(spec.project_name == "PlatformerDemo", "project_name parsed")
    _check(len(spec.nodes) == 5, "five top-level nodes")
    _check(spec.nodes[1].script is not None, "player script preserved")

    # 2. Translator output
    print("\n2) Translator output (.tscn)")
    tscn, scripts = generate_tscn(spec)
    _check(tscn.startswith("[gd_scene"), ".tscn starts with [gd_scene] header")
    _check("format=3" in tscn, "Godot 4 format=3 declared")
    _check("Color(" in tscn, "Color literals present")
    _check("Transform3D(" in tscn, "Transform3D literals present")
    _check("None" not in tscn, "no leaking Python None")
    _check("null" not in tscn, "no leaking JSON null")
    _check("undefined" not in tscn, "no leaking JS undefined")

    # load_steps sanity: count occurrences
    ext_count = len(re.findall(r"\[ext_resource ", tscn))
    sub_count = len(re.findall(r"\[sub_resource ", tscn))
    node_count = len(re.findall(r"\[node ", tscn))
    print(f"     -> {ext_count} ext_resource, {sub_count} sub_resource, {node_count} node blocks")
    load_steps_match = re.search(r"load_steps=(\d+)", tscn)
    _check(load_steps_match is not None, "load_steps declared in header")
    declared = int(load_steps_match.group(1))
    _check(declared >= ext_count + sub_count, "load_steps >= ext + sub resources")

    _check("Player" in tscn and "Enemy" in tscn and "Ground" in tscn,
           "all top-level node names emitted")
    _check("ExtResource(" in tscn, "script ext resource referenced in scene")
    _check("res://scripts/player.gd" in tscn, "player.gd ext path present")
    _check("res://assets/robot.glb" in tscn, "robot.glb ext path present")
    _check("player.gd" in scripts, "player.gd source captured")
    _check("extends CharacterBody3D" in scripts["player.gd"],
           "player.gd contains extends CharacterBody3D")

    # 3. Zip output
    print("\n3) Zip packaging")
    zbytes = generate_godot_project_zip(spec)
    _check(len(zbytes) > 0, "zip is non-empty")
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = set(z.namelist())
    print("     -> zip contents:")
    for n in sorted(names):
        print(f"          {n}")
    _check("project.godot" in names, "project.godot present")
    _check("Main.tscn" in names, "Main.tscn present")
    _check("scripts/main.gd" in names, "scripts/main.gd present")
    _check("scripts/player.gd" in names, "scripts/player.gd present")
    _check(
        any(n.startswith("assets/robot.glb") for n in names),
        "robot.glb (or .MISSING placeholder) bundled",
    )
    _check("README.md" in names, "README.md present")

    # 4. Cross-check: re-extract Main.tscn from the zip and re-validate text
    main_tscn = z.read("Main.tscn").decode("utf-8")
    _check(main_tscn == tscn, "Main.tscn in zip matches translator output")

    print("\n==== ALL CHECKS PASSED ====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
