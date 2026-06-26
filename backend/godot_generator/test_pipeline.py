"""
Pipeline validation for v1.2 (scenes/, export_presets, textured materials).
Run: python /app/backend/godot_generator/test_pipeline.py
"""
from __future__ import annotations
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.godot_generator.schema import (  # noqa: E402
    validate_spec, parse_llm_payload, AskUserResponse,
)
from backend.godot_generator.project import generate_godot_project_zip  # noqa: E402


SPEC_3D = {
    "schema_version": "1.1",
    "dimension": "3D",
    "project_name": "PlatformerDemo",
    "scene_name": "main",
    "description": "3D scene: textured ground, player capsule, audio.",
    "camera": {"position": {"x": 0, "y": 6, "z": 10}, "look_at": {"x": 0, "y": 1, "z": 0}},
    "nodes": [
        {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane",
         "scale": {"x": 2, "y": 1, "z": 2},
         "material": {"color": "#ffffff"}},
        {"id": "player", "name": "Player", "kind": "CharacterBody3D", "asset": "capsule",
         "position": {"x": 0, "y": 1, "z": 0},
         "material": {"color": "#3498db"},
         "script": "extends CharacterBody3D\n\nfunc _physics_process(d):\n\tmove_and_slide()\n"},
        {"id": "jump_sfx", "name": "JumpSfx", "kind": "AudioStreamPlayer",
         "audio_stream": "jump.wav"},
        {"id": "sun", "name": "Sun", "kind": "DirectionalLight3D",
         "position": {"x": 0, "y": 10, "z": 5},
         "light_color": "#fff5e0", "light_energy": 1.2},
    ],
}


def _ok(cond: bool, msg: str) -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")
    if not cond:
        raise AssertionError(msg)


def test_zip_layout():
    print("\n=== Zip layout (3D) ===")
    spec = validate_spec(SPEC_3D)
    z = generate_godot_project_zip(spec, project_id="p1")
    zf = zipfile.ZipFile(io.BytesIO(z))
    names = set(zf.namelist())

    _ok("project.godot" in names, "project.godot present at root")
    _ok("export_presets.cfg" in names, "export_presets.cfg present at root")
    _ok(".gitignore" in names, ".gitignore present at root")
    _ok("README.md" in names, "README.md present at root")
    _ok("scenes/main.tscn" in names, "scenes/main.tscn present")
    _ok("scripts/main.gd" in names, "scripts/main.gd present")
    _ok("scripts/player.gd" in names, "scripts/player.gd present")
    _ok("assets/audio/jump.wav" in names, "audio bundled")

    # project.godot must point at scenes/main.tscn
    pg = zf.read("project.godot").decode("utf-8")
    _ok('run/main_scene="res://scenes/main.tscn"' in pg,
        "project.godot main_scene points to res://scenes/main.tscn")

    # export_presets.cfg must list all 5 platforms
    cfg = zf.read("export_presets.cfg").decode("utf-8")
    for platform_name in (
        '"Windows Desktop"', '"macOS"', '"Linux/X11"', '"Android"', '"Web"'
    ):
        _ok(platform_name in cfg, f"export_presets.cfg includes {platform_name}")

    # .tscn references the bundled audio
    tscn = zf.read("scenes/main.tscn").decode("utf-8")
    _ok('res://assets/audio/jump.wav' in tscn, "tscn references jump.wav")
    _ok("[gd_scene" in tscn and "format=3" in tscn, "tscn header OK")
    _ok("StandardMaterial3D" in tscn, "tscn emits StandardMaterial3D")


def test_ask_user():
    print("\n=== ask_user payload ===")
    parsed = parse_llm_payload(
        {"action": "ask_user", "question": "Did you mean to use it as music?"}
    )
    _ok(isinstance(parsed, AskUserResponse), "parsed as AskUserResponse")


def main():
    print("==== AI GameForge :: Pipeline Validation v1.2 ====")
    test_zip_layout()
    test_ask_user()
    print("\n==== ALL CHECKS PASSED ====")


if __name__ == "__main__":
    main()
