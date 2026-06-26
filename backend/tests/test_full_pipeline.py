"""
End-to-end pytest suite for the JSON-to-Godot pipeline.

Three test groups, matching the iteration-4 requirements:
  Test 1 (3D Pipeline) -- player capsule + enemy cube + fetched robot GLB +
    generated grass texture + jump sound. Assert ext_resources, materials,
    and zip contents.
  Test 2 (2D Pipeline) -- platformer with Sprite2D + Camera2D + AudioStreamPlayer.
  Test 3 (Project Integrity) -- project.godot points at res://scenes/main.tscn
    and all referenced assets actually live in the zip.

Run:  cd /app && pytest backend/tests/test_full_pipeline.py -v
"""

from __future__ import annotations
import io
import re
import sys
import zipfile
from pathlib import Path

import pytest

# Allow `from backend.godot_generator...` imports when pytest is invoked
# from /app.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.godot_generator.schema import validate_spec  # noqa: E402
from backend.godot_generator.project import (  # noqa: E402
    build_project_files,
    generate_godot_project_zip,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

GRASS_PNG_NAME = "grass_texture.png"


@pytest.fixture
def grass_png(tmp_path, monkeypatch):
    """Drop a fake user-uploaded grass texture into the project's user dir
    so the bundler can copy it into `assets/user/`."""
    from backend.godot_generator import project as project_mod
    project_id = "test_proj_3d"
    user_dir = tmp_path / project_id
    user_dir.mkdir(parents=True, exist_ok=True)
    # Minimal valid 1x1 transparent PNG (67 bytes)
    import base64
    png_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+wRu0AAAAASUVORK5CYII="
    )
    (user_dir / GRASS_PNG_NAME).write_bytes(png_bytes)
    monkeypatch.setattr(project_mod, "USER_ASSETS_ROOT", tmp_path)
    return project_id, GRASS_PNG_NAME, png_bytes


# ---------------------------------------------------------------------------
# Test 1 -- 3D pipeline
# ---------------------------------------------------------------------------

@pytest.fixture
def spec_3d():
    return validate_spec({
        "dimension": "3D",
        "project_name": "Test3D",
        "scene_name": "main",
        "description": "3D pipeline e2e fixture",
        "nodes": [
            {"id": "ground", "name": "Ground", "kind": "StaticBody3D",
             "asset": "plane",
             "texture": GRASS_PNG_NAME,                       # generated texture
             "material": {"color": "#ffffff", "roughness": 0.85}},
            {"id": "player", "name": "Player", "kind": "CharacterBody3D",
             "asset": "capsule",
             "position": {"x": 0, "y": 1, "z": 0},
             "material": {"color": "#3498db"},
             "script": (
                 "extends CharacterBody3D\n\n"
                 "func jump():\n"
                 "\tvelocity.y = 6.0\n"
                 "\t$JumpSfx.play()\n"        # AI auto-wires audio signal
                 "\nfunc _physics_process(_d):\n"
                 "\tmove_and_slide()\n"
             )},
            {"id": "enemy", "name": "Enemy", "kind": "RigidBody3D",
             "asset": "cube",
             "position": {"x": 3, "y": 1, "z": 0},
             "material": {"color": "#e74c3c"}},
            {"id": "robot", "name": "Robot", "kind": "Node3D",
             "asset": "robot.glb",                            # built-in GLB
             "position": {"x": -3, "y": 0, "z": 0}},
            {"id": "jump_sfx", "name": "JumpSfx",
             "kind": "AudioStreamPlayer",
             "audio_stream": "jump.wav"},
            {"id": "sun", "name": "Sun", "kind": "DirectionalLight3D",
             "position": {"x": 0, "y": 10, "z": 5},
             "light_color": "#fff5e0", "light_energy": 1.2},
        ],
    })


def test_3d_pipeline_assets_and_materials(grass_png, spec_3d):
    project_id, tex_name, png_bytes = grass_png
    zbytes = generate_godot_project_zip(
        spec_3d, project_id=project_id, user_filenames=[tex_name]
    )
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = set(z.namelist())

    # All referenced binary assets land in the right places.
    assert "assets/robot.glb" in names
    assert "assets/audio/jump.wav" in names
    assert f"assets/user/{tex_name}" in names
    assert z.read(f"assets/user/{tex_name}") == png_bytes  # byte-identical copy
    assert z.read("assets/robot.glb")[:4] == b"glTF"
    assert z.read("assets/audio/jump.wav")[:4] == b"RIFF"

    # Scene file references each asset via res://.
    tscn = z.read("scenes/main.tscn").decode("utf-8")
    assert 'res://assets/robot.glb' in tscn
    assert 'res://assets/audio/jump.wav' in tscn
    assert f'res://assets/user/{tex_name}' in tscn
    # Textured material is emitted with albedo_texture wired.
    assert "StandardMaterial3D" in tscn
    assert re.search(r'albedo_texture = ExtResource\("[^"]+"\)', tscn), \
        "albedo_texture not wired to an ext_resource"
    # 3D scene must use Transform3D (not 2D transforms).
    assert "Transform3D(" in tscn
    assert "Transform2D(" not in tscn

    # No leakage of Python None / JSON null into the .tscn.
    assert "None" not in tscn
    assert "null" not in tscn


# ---------------------------------------------------------------------------
# Test 2 -- 2D pipeline
# ---------------------------------------------------------------------------

@pytest.fixture
def spec_2d():
    return validate_spec({
        "dimension": "2D",
        "project_name": "Test2D",
        "scene_name": "main",
        "description": "2D platformer e2e",
        "environment": {"sky_color": "#87CEEB", "ambient_color": "#202030",
                        "ambient_energy": 0.3},
        "nodes": [
            {"id": "player", "name": "Player", "kind": "CharacterBody2D",
             "position": {"x": 100, "y": 300, "z": 0},
             "texture": GRASS_PNG_NAME,
             "script": (
                 "extends CharacterBody2D\n\n"
                 "func jump():\n"
                 "\tvelocity.y = -350\n"
                 "\t$JumpSound.play()\n"
                 "\nfunc _physics_process(_d):\n"
                 "\tmove_and_slide()\n"
             )},
            {"id": "ground", "name": "Ground", "kind": "StaticBody2D",
             "position": {"x": 0, "y": 500, "z": 0}},
            {"id": "music", "name": "Music",
             "kind": "AudioStreamPlayer",
             "audio_stream": "background_music.wav",
             "audio_autoplay": True, "audio_loop": True},
            {"id": "jump_sfx", "name": "JumpSound",
             "kind": "AudioStreamPlayer",
             "audio_stream": "jump.wav"},
            {"id": "cam", "name": "MainCamera", "kind": "Camera2D",
             "position": {"x": 100, "y": 300, "z": 0}},
        ],
    })


def test_2d_pipeline_sprites_camera_audio(grass_png, spec_2d):
    project_id, tex_name, _ = grass_png
    zbytes = generate_godot_project_zip(
        spec_2d, project_id=project_id, user_filenames=[tex_name]
    )
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    tscn = z.read("scenes/main.tscn").decode("utf-8")

    # Camera2D present.
    assert 'type="Camera2D"' in tscn
    # Root must be Node2D, not Node3D.
    assert 'type="Node2D"' in tscn
    assert 'type="Node3D"' not in tscn
    # Sprite2D wired with the texture ext resource.
    assert 'type="Sprite2D"' in tscn
    assert f'res://assets/user/{tex_name}' in tscn
    assert re.search(r'texture = ExtResource\("[^"]+"\)', tscn), \
        "Sprite2D.texture not wired to ext_resource"
    # AudioStreamPlayer wiring.
    assert 'type="AudioStream"' in tscn
    assert 'autoplay = true' in tscn
    # 2D scene must use Transform2D, not Transform3D.
    assert "Transform2D(" in tscn
    assert "Transform3D(" not in tscn
    # Referenced audio files bundled.
    assert "assets/audio/jump.wav" in z.namelist()
    assert "assets/audio/background_music.wav" in z.namelist()


# ---------------------------------------------------------------------------
# Test 3 -- Project integrity
# ---------------------------------------------------------------------------

def test_project_godot_points_to_scenes_main(grass_png, spec_3d):
    project_id, tex_name, _ = grass_png
    files = build_project_files(spec_3d, project_id=project_id,
                                user_filenames=[tex_name])
    pg = files["project.godot"].decode("utf-8")

    # Boot-up correctness: main_scene must point at scenes/main.tscn.
    assert 'run/main_scene="res://scenes/main.tscn"' in pg
    assert "scenes/main.tscn" in files

    # The .gitignore filters Godot's cache so the GitHub push stays clean.
    gi = files[".gitignore"].decode("utf-8")
    assert ".godot/" in gi
    assert "*.import" in gi or "*.apk" in gi  # has build/cache patterns

    # README explains the user experience.
    readme = files["README.md"].decode("utf-8")
    assert "AI GameForge" in readme
    assert "Godot 4.3" in readme

    # export_presets.cfg has all 5 platforms.
    cfg = files["export_presets.cfg"].decode("utf-8")
    for platform in (
        '"Windows Desktop"',
        '"macOS"',
        '"Linux/X11"',
        '"Android"',
        '"Web"',
    ):
        assert platform in cfg, f"missing platform preset {platform}"


def test_project_only_bundles_referenced_files(grass_png, spec_3d):
    """Unused user uploads must NOT be bundled."""
    project_id, tex_name, _ = grass_png
    # Advertise an extra file that isn't referenced anywhere.
    zbytes = generate_godot_project_zip(
        spec_3d, project_id=project_id,
        user_filenames=[tex_name, "unused.png"],
    )
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    names = set(z.namelist())
    assert f"assets/user/{tex_name}" in names
    assert "assets/user/unused.png" not in names


def test_scripts_for_every_node_with_code(grass_png, spec_3d):
    files = build_project_files(spec_3d, project_id=grass_png[0],
                                user_filenames=[grass_png[1]])
    assert "scripts/player.gd" in files
    assert b"$JumpSfx.play()" in files["scripts/player.gd"]
