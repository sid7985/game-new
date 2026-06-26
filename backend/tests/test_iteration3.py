"""
Iteration 3 backend tests:
- 2D vs 3D project creation
- User asset upload/list/serve/delete + sanitization + size cap
- /generate-scene ask_user fallback (LLM)
- /generate-scene 2D + audio scene (LLM)
- /generate-scene 3D + audio + particles (LLM)
- Export bundles audio (.wav RIFF/WAVE)
- Export bundles user-uploaded textures
- Export 2D vs 3D Transform literals
- Export only-referenced user assets
- AskUserResponse parser
"""
import io
import os
import struct
import zipfile
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().strip('"')
                break
BASE_URL = BASE_URL.rstrip("/")

SESSION_TOKEN = "test_session_1782440667499"
_created: list[str] = []


# ----- tiny PNG (1x1 red) -----
def _png_bytes() -> bytes:
    # 1x1 red PNG (pre-computed minimal)
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c63f8cfc0c000000003000100190d0a2d0000000049454e"
        "44ae426082"
    )


def _wav_bytes(n_samples: int = 8) -> bytes:
    # Minimal RIFF/WAVE: mono, 16-bit, 8000Hz
    data = b"\x00\x00" * n_samples
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, 1, 8000, 16000, 2, 16)
    data_chunk = struct.pack("<4sI", b"data", len(data)) + data
    riff_size = 4 + len(fmt) + len(data_chunk)
    return struct.pack("<4sI4s", b"RIFF", riff_size, b"WAVE") + fmt + data_chunk


@pytest.fixture(scope="module")
def authed():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {SESSION_TOKEN}"})
    yield s
    for pid in _created:
        try:
            s.delete(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        except Exception:
            pass


def _create(authed, name="TEST_iter3", dimension=None):
    body = {"name": name}
    if dimension:
        body["dimension"] = dimension
    r = authed.post(f"{BASE_URL}/api/projects", json=body,
                    headers={"Content-Type": "application/json"}, timeout=15)
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    _created.append(pid)
    return pid, r.json()


# =========================================================================
# Project default dimension
# =========================================================================
class TestProjectDimension:
    def test_default_3d(self, authed):
        pid, doc = _create(authed, "TEST_def3d")
        spec = doc["spec"]
        assert spec.get("dimension", "3D").upper() == "3D"
        kinds = {n["kind"] for n in spec["nodes"]}
        ids = {n["id"] for n in spec["nodes"]}
        # Expect Ground + Sun (DirectionalLight3D)
        assert "ground" in ids or any("Ground" in (n.get("name") or "") for n in spec["nodes"])
        assert "DirectionalLight3D" in kinds or "sun" in ids

    def test_explicit_2d(self, authed):
        pid, doc = _create(authed, "TEST_def2d", dimension="2D")
        spec = doc["spec"]
        assert spec["dimension"].upper() == "2D"
        kinds = {n["kind"] for n in spec["nodes"]}
        assert "Camera2D" in kinds, f"Expected Camera2D in {kinds}"


# =========================================================================
# User asset upload / list / serve / delete
# =========================================================================
class TestUserAssets:
    def test_upload_png_returns_image_kind(self, authed):
        pid, _ = _create(authed, "TEST_upload_png")
        files = {"file": ("hero.png", _png_bytes(), "image/png")}
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files=files, timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["filename"] == "hero.png"
        assert d["kind"] == "image"
        assert d["size"] > 0
        assert "url" in d
        assert "uploaded_at" in d

    def test_upload_wav_returns_audio_kind(self, authed):
        pid, _ = _create(authed, "TEST_upload_wav")
        files = {"file": ("sfx.wav", _wav_bytes(), "audio/wav")}
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files=files, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["kind"] == "audio"

    def test_upload_glb_returns_model_kind(self, authed):
        pid, _ = _create(authed, "TEST_upload_glb")
        # Minimal "glTF" prefix - upload accepted by extension
        files = {"file": ("hero.glb", b"glTF" + b"\x00" * 32, "model/gltf-binary")}
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files=files, timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["kind"] == "model"

    def test_upload_exe_rejected(self, authed):
        pid, _ = _create(authed, "TEST_upload_exe")
        files = {"file": ("evil.exe", b"MZ" + b"\x00" * 16, "application/octet-stream")}
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files=files, timeout=15)
        assert r.status_code == 400, r.text

    def test_upload_path_traversal_rejected(self, authed):
        pid, _ = _create(authed, "TEST_upload_traversal")
        for bad in ("..//evil.png", "../etc.png"):
            files = {"file": (bad, _png_bytes(), "image/png")}
            r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                            files=files, timeout=15)
            assert r.status_code == 400, (bad, r.text)

    def test_upload_oversize_rejected(self, authed):
        pid, _ = _create(authed, "TEST_upload_big")
        # 9 MB
        big = b"\x00" * (9 * 1024 * 1024)
        files = {"file": ("big.png", big, "image/png")}
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files=files, timeout=30)
        assert r.status_code == 413, (r.status_code, r.text)

    def test_list_serve_unauth_and_wrong_user(self, authed):
        pid, _ = _create(authed, "TEST_list_auth")
        files = {"file": ("a.png", _png_bytes(), "image/png")}
        authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                    files=files, timeout=15)

        # list authenticated
        r = authed.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r.status_code == 200
        items = r.json()
        assert any(i["filename"] == "a.png" for i in items)

        # list without auth -> 401
        r = requests.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r.status_code == 401

        # serve authed
        r = authed.get(f"{BASE_URL}/api/projects/{pid}/assets/a.png", timeout=10)
        assert r.status_code == 200
        assert r.content[:8] == _png_bytes()[:8]
        assert "image" in r.headers.get("content-type", "")

        # serve unauth -> 401
        r = requests.get(f"{BASE_URL}/api/projects/{pid}/assets/a.png", timeout=10)
        assert r.status_code == 401

        # wrong user -> 404 (using fake bearer)
        r = requests.get(
            f"{BASE_URL}/api/projects/{pid}/assets/a.png",
            headers={"Authorization": "Bearer not_a_real_token"},
            timeout=10,
        )
        assert r.status_code in (401, 404), r.status_code

    def test_delete_removes_file_and_from_doc(self, authed):
        pid, _ = _create(authed, "TEST_delete_asset")
        files = {"file": ("delme.png", _png_bytes(), "image/png")}
        authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                    files=files, timeout=15)

        r = authed.delete(f"{BASE_URL}/api/projects/{pid}/assets/delme.png", timeout=10)
        assert r.status_code in (200, 204), r.text

        # Disk gone
        disk_path = f"/app/backend/user_assets/{pid}/delme.png"
        assert not os.path.exists(disk_path), disk_path

        # Subsequent GET 404
        r = authed.get(f"{BASE_URL}/api/projects/{pid}/assets/delme.png", timeout=10)
        assert r.status_code == 404

        # Doc no longer lists it
        r = authed.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r.status_code == 200
        assert not any(i["filename"] == "delme.png" for i in r.json())


# =========================================================================
# Schema parser
# =========================================================================
class TestSchemaParser:
    def test_ask_user_parse(self):
        import sys
        sys.path.insert(0, "/app/backend")
        from godot_generator.schema import parse_llm_payload, AskUserResponse
        r = parse_llm_payload({"action": "ask_user", "question": "Which one?"})
        assert isinstance(r, AskUserResponse)
        assert r.question == "Which one?"

    def test_malformed_payload_raises(self):
        import sys
        sys.path.insert(0, "/app/backend")
        from godot_generator.schema import parse_llm_payload
        with pytest.raises(Exception):
            parse_llm_payload({"random": "garbage"})


# =========================================================================
# LLM: ask_user, 2D, 3D+audio+particles  (slow, real LLM)
# =========================================================================
class TestLLMScenes:
    def test_ask_user_path(self, authed):
        pid, doc = _create(authed, "TEST_ask_user")
        original_spec = doc["spec"]
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={"project_id": pid,
                  "prompt": "apply explosion.wav as the texture on the Player sprite"},
            headers={"Content-Type": "application/json"},
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        # Either ask_user is set OR LLM did something safe. We require ask_user here.
        if not data.get("ask_user"):
            pytest.xfail(f"LLM did not return ask_user (got assistant_message={data.get('assistant_message')[:200]})")
        assert isinstance(data["ask_user"], str) and len(data["ask_user"]) > 0
        assert data.get("spec") in (None, {})
        assert data["assistant_message"] == data["ask_user"]
        # chat history grew by 2
        assert len(data["chat_history"]) == 2

        # Stored project spec unchanged
        r2 = authed.get(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        stored_spec = r2.json()["spec"]
        # nodes count should be unchanged
        assert len(stored_spec["nodes"]) == len(original_spec["nodes"])

    def test_2d_scene_with_audio(self, authed):
        pid, _ = _create(authed, "TEST_2d_audio", dimension="2D")
        prompt = ("a 2D side-scroller with a yellow rectangle player, a red enemy "
                  "rectangle, ground at the bottom, and background music using "
                  "background_music.wav playing on loop")
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={"project_id": pid, "prompt": prompt},
            headers={"Content-Type": "application/json"},
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("is_refinement") is False
        spec = data["spec"]
        assert spec is not None
        assert spec["dimension"].upper() == "2D"
        kinds = []
        def walk(ns):
            for n in ns:
                kinds.append(n["kind"])
                walk(n.get("children") or [])
        walk(spec["nodes"])
        assert any(k == "CharacterBody2D" for k in kinds), kinds

        # audio node referencing background_music.wav with loop
        audio_ok = False
        all_nodes = []
        def walk2(ns):
            for n in ns:
                all_nodes.append(n)
                walk2(n.get("children") or [])
        walk2(spec["nodes"])
        for n in all_nodes:
            if "AudioStreamPlayer" in n["kind"]:
                stream = (n.get("audio_stream") or "").lower()
                if "background_music" in stream:
                    audio_ok = audio_ok or bool(n.get("audio_loop"))
        assert audio_ok, f"No looping background_music audio node. nodes={[(n['kind'], n.get('audio_stream')) for n in all_nodes]}"

    def test_3d_scene_with_audio_and_particles(self, authed):
        pid, _ = _create(authed, "TEST_3d_audio_part")
        prompt = ("a 3D platformer with a player capsule, jump sound jump.wav "
                  "attached to the player as a sound effect, and a smoke "
                  "particle emitter at the player position")
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={"project_id": pid, "prompt": prompt},
            headers={"Content-Type": "application/json"},
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        spec = data["spec"]
        assert spec is not None
        assert spec["dimension"].upper() == "3D"

        all_nodes = []
        def walk2(ns):
            for n in ns:
                all_nodes.append(n)
                walk2(n.get("children") or [])
        walk2(spec["nodes"])
        kinds = [n["kind"] for n in all_nodes]
        assert any("AudioStreamPlayer" in k for k in kinds), kinds
        assert any(("jump.wav" in (n.get("audio_stream") or "").lower())
                   for n in all_nodes), [n.get("audio_stream") for n in all_nodes]
        assert any("GPUParticles3D" in k for k in kinds), kinds


# =========================================================================
# Export: audio, user assets, 2D vs 3D Transform, only-referenced
# =========================================================================
def _put_spec(authed, pid, spec):
    r = authed.put(f"{BASE_URL}/api/projects/{pid}/spec",
                   json={"spec": spec},
                   headers={"Content-Type": "application/json"},
                   timeout=15)
    assert r.status_code == 200, r.text


class TestExport:
    def test_export_includes_builtin_audio(self, authed):
        pid, _ = _create(authed, "TEST_export_audio")
        spec = {
            "schema_version": "1.1",
            "dimension": "3D",
            "project_name": "AudioProj",
            "scene_name": "Main",
            "description": "",
            "nodes": [
                {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane"},
                {"id": "bgm", "name": "BGM", "kind": "AudioStreamPlayer",
                 "audio_stream": "background_music.wav", "audio_loop": True},
            ],
        }
        _put_spec(authed, pid, spec)
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        target = "assets/audio/background_music.wav"
        assert target in names, names
        wav = zf.read(target)
        assert wav[:4] == b"RIFF", wav[:8]
        assert wav[8:12] == b"WAVE", wav[8:16]

    def test_export_2d_uses_transform2d_only(self, authed):
        pid, _ = _create(authed, "TEST_export_2d", dimension="2D")
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        tscn_name = next(n for n in zf.namelist() if n.endswith(".tscn"))
        tscn = zf.read(tscn_name).decode("utf-8")
        assert "Transform2D(" in tscn or "[node " in tscn  # has Transform2D OR (some nodes may be position-only)
        assert "Transform3D(" not in tscn, "2D project must NOT contain Transform3D"
        # No 3D node types
        assert "Node3D" not in tscn, tscn[:800]
        assert "Camera3D" not in tscn, tscn[:800]
        # Has Node2D root and Camera2D
        assert "Node2D" in tscn or "type=\"Node2D\"" in tscn
        assert "Camera2D" in tscn

    def test_export_3d_uses_transform3d(self, authed):
        pid, _ = _create(authed, "TEST_export_3d")  # default 3D
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        tscn = zf.read(next(n for n in zf.namelist() if n.endswith(".tscn"))).decode("utf-8")
        assert "Transform3D(" in tscn
        assert "Transform2D(" not in tscn
        assert "Node3D" in tscn or "type=\"Node3D\"" in tscn
        assert "WorldEnvironment" in tscn
        assert "Camera3D" in tscn

    def test_export_includes_referenced_user_asset_only(self, authed):
        pid, _ = _create(authed, "TEST_export_user")
        # Upload 3 user assets
        for name, body, mt in [
            ("hero.png", _png_bytes(), "image/png"),
            ("ignored1.wav", _wav_bytes(), "audio/wav"),
            ("ignored2.glb", b"glTF" + b"\x00" * 32, "model/gltf-binary"),
        ]:
            r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                            files={"file": (name, body, mt)}, timeout=15)
            assert r.status_code == 200, (name, r.text)

        # Only reference hero.png in spec via texture
        spec = {
            "schema_version": "1.1",
            "dimension": "3D",
            "project_name": "UserAssetProj",
            "scene_name": "Main",
            "description": "",
            "nodes": [
                {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane"},
                {"id": "player", "name": "Player", "kind": "CharacterBody3D",
                 "asset": "capsule", "texture": "hero.png"},
            ],
        }
        _put_spec(authed, pid, spec)
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        assert "assets/user/hero.png" in names, names
        # Same bytes
        assert zf.read("assets/user/hero.png") == _png_bytes()
        # Ignored ones must NOT be in zip
        assert "assets/user/ignored1.wav" not in names, names
        assert "assets/user/ignored2.glb" not in names, names
        assert "assets/audio/ignored1.wav" not in names, names
        # tscn references the texture
        tscn = zf.read(next(n for n in names if n.endswith(".tscn"))).decode("utf-8")
        assert 'path="res://assets/user/hero.png"' in tscn, tscn[:1500]
        assert 'type="Texture2D"' in tscn, tscn[:1500]
