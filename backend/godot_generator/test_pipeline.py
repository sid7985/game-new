"""
Pipeline validation for v1.1 (2D + audio + particles + user assets).
Run: python /app/backend/godot_generator/test_pipeline.py
"""
from __future__ import annotations
import io
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.godot_generator.schema import (  # noqa: E402
    validate_spec, parse_llm_payload, AskUserResponse, GameSceneSpec
)
from backend.godot_generator.project import generate_godot_project_zip  # noqa: E402


# ---------- 3D test ----------

SPEC_3D = {
    "schema_version": "1.1",
    "dimension": "3D",
    "project_name": "PlatformerDemo",
    "scene_name": "Main",
    "description": "3D scene: player capsule, robot guard, jump sound.",
    "camera": {"position": {"x": 0, "y": 6, "z": 10}, "look_at": {"x": 0, "y": 1, "z": 0}},
    "nodes": [
        {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane",
         "scale": {"x": 2, "y": 1, "z": 2},
         "material": {"color": "#3a4a5a", "roughness": 0.9}},
        {"id": "player", "name": "Player", "kind": "CharacterBody3D", "asset": "capsule",
         "position": {"x": 0, "y": 1, "z": 0},
         "material": {"color": "#3498db"},
         "script": "extends CharacterBody3D\n\nfunc _physics_process(d):\n\tmove_and_slide()\n"},
        {"id": "robot", "name": "Robot", "kind": "Node3D", "asset": "robot.glb",
         "position": {"x": -3, "y": 0, "z": 0}},
        {"id": "jump_sfx", "name": "JumpSfx", "kind": "AudioStreamPlayer",
         "audio_stream": "jump.wav", "audio_autoplay": False, "audio_volume_db": -6},
        {"id": "smoke", "name": "Smoke", "kind": "GPUParticles3D",
         "position": {"x": 0, "y": 2, "z": 0},
         "particles_amount": 50, "particles_color": "#cccccc",
         "particles_lifetime": 1.5},
        {"id": "sun", "name": "Sun", "kind": "DirectionalLight3D",
         "position": {"x": 0, "y": 10, "z": 5},
         "rotation": {"x": -45, "y": 30, "z": 0},
         "light_color": "#fff5e0", "light_energy": 1.2},
    ],
}


SPEC_2D = {
    "schema_version": "1.1",
    "dimension": "2D",
    "project_name": "PlatformerDemo2D",
    "scene_name": "Main",
    "description": "2D side-scroller with sprite player.",
    "camera": {"position": {"x": 0, "y": 0, "z": 0}, "look_at": {"x": 0, "y": 0, "z": 0}},
    "environment": {"sky_color": "#87CEEB", "ambient_color": "#404060", "ambient_energy": 0.3},
    "nodes": [
        {"id": "player", "name": "Player", "kind": "CharacterBody2D",
         "position": {"x": 100, "y": 300, "z": 0},
         "texture": "player.png",
         "script": "extends CharacterBody2D\n\nconst SPEED = 200\n\nfunc _physics_process(d):\n\tmove_and_slide()\n"},
        {"id": "ground", "name": "Ground", "kind": "StaticBody2D",
         "position": {"x": 0, "y": 500, "z": 0}},
        {"id": "music", "name": "Music", "kind": "AudioStreamPlayer",
         "audio_stream": "background_music.wav",
         "audio_autoplay": True, "audio_loop": True, "audio_volume_db": -10},
        {"id": "cam", "name": "MainCamera", "kind": "Camera2D",
         "position": {"x": 100, "y": 300, "z": 0}},
    ],
}


ASK_USER_PAYLOAD = {
    "action": "ask_user",
    "question": "You asked to use 'texture.wav' as a material, but it's an audio file. Did you mean to use it as background music?",
}


def _ok(cond: bool, msg: str) -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")
    if not cond:
        raise AssertionError(msg)


def test_3d():
    print("\n=== 3D scene ===")
    spec = validate_spec(SPEC_3D)
    _ok(spec.dimension == "3D", "dimension parsed as 3D")
    z = generate_godot_project_zip(spec, project_id="proj_test_3d")
    zf = zipfile.ZipFile(io.BytesIO(z))
    names = set(zf.namelist())
    print("  zip contents:")
    for n in sorted(names):
        print(f"    {n}")
    _ok("project.godot" in names, "project.godot present")
    _ok("Main.tscn" in names, "Main.tscn present")
    _ok("scripts/player.gd" in names, "scripts/player.gd present")
    _ok("assets/robot.glb" in names, "robot.glb bundled")
    _ok("assets/audio/jump.wav" in names, "jump.wav bundled (audio)")

    tscn = zf.read("Main.tscn").decode("utf-8")
    _ok("[gd_scene" in tscn and "format=3" in tscn, "tscn header OK")
    _ok('type="AudioStream"' in tscn, "AudioStream ext_resource emitted")
    _ok('type="GPUParticles3D"' in tscn, "GPUParticles3D node emitted")
    _ok("ParticleProcessMaterial" in tscn, "particle material sub_resource emitted")
    _ok("Transform3D" in tscn, "3D transforms emitted")
    _ok("Transform2D" not in tscn, "no 2D transforms in 3D scene")
    _ok("None" not in tscn and "null" not in tscn, "no Python None / JSON null leak")


def test_2d():
    print("\n=== 2D scene ===")
    spec = validate_spec(SPEC_2D)
    _ok(spec.dimension == "2D", "dimension parsed as 2D")
    # Reference a user-uploaded texture
    z = generate_godot_project_zip(
        spec,
        project_id="proj_test_2d",
        user_filenames=["player.png"],  # advertised as uploaded
    )
    zf = zipfile.ZipFile(io.BytesIO(z))
    names = set(zf.namelist())
    print("  zip contents:")
    for n in sorted(names):
        print(f"    {n}")

    _ok("Main.tscn" in names, "Main.tscn present")
    _ok("assets/audio/background_music.wav" in names, "background_music.wav bundled")
    # player.png was advertised but the file isn't actually on disk -- we expect
    # a MISSING breadcrumb (this validates the missing-file path).
    _ok(
        any(n.startswith("assets/missing/player.png") for n in names),
        "missing user file gets a placeholder breadcrumb",
    )

    tscn = zf.read("Main.tscn").decode("utf-8")
    _ok("[gd_scene" in tscn and "format=3" in tscn, "tscn header OK")
    _ok('type="Node2D"' in tscn, "Node2D root emitted")
    _ok("Transform2D" in tscn, "2D transforms emitted")
    _ok("Transform3D" not in tscn, "no 3D transforms in 2D scene")
    _ok('type="Camera2D"' in tscn, "Camera2D emitted")
    _ok('type="CharacterBody2D"' in tscn, "CharacterBody2D emitted")
    _ok("ColorRect" in tscn, "2D background rect emitted")
    _ok('type="Texture2D"' in tscn, "Texture2D ext_resource emitted for sprite")
    _ok("None" not in tscn and "null" not in tscn, "no None / null leak")


def test_ask_user():
    print("\n=== ask_user payload ===")
    parsed = parse_llm_payload(ASK_USER_PAYLOAD)
    _ok(isinstance(parsed, AskUserResponse), "parsed as AskUserResponse")
    _ok("audio file" in parsed.question, "question text preserved")


def test_dimension_coercion():
    print("\n=== dimension fallbacks ===")
    spec = validate_spec({**SPEC_3D, "dimension": "garbage"})
    _ok(spec.dimension == "3D", "invalid dimension falls back to 3D")
    spec = validate_spec({**SPEC_2D, "dimension": "2d"})  # case-insensitive
    _ok(spec.dimension == "2D", "lower-case '2d' accepted")


def main():
    print("==== AI GameForge :: Pipeline Validation v1.1 ====")
    test_3d()
    test_2d()
    test_ask_user()
    test_dimension_coercion()
    print("\n==== ALL CHECKS PASSED ====")


if __name__ == "__main__":
    main()
