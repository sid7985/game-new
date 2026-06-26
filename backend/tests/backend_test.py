"""
Backend integration tests for AI GameForge.

Covers:
- Health check (/api/)
- Auth (/api/auth/me, /api/auth/logout) with seeded session token
- Projects CRUD
- LLM /api/generate-scene (real Claude call - slow)
- Godot export
"""
import io
import os
import zipfile
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if not BASE_URL:
    # Fallback: frontend .env
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().strip('"')
                break
BASE_URL = BASE_URL.rstrip("/")

SESSION_TOKEN = "test_session_1782440667499"
USER_ID = "user_testseed01"
USER_EMAIL = "qa.tester@example.com"


# Module-level created project ids - cleaned up at end
_created_projects: list[str] = []


@pytest.fixture(scope="module")
def auth_headers():
    return {"Authorization": f"Bearer {SESSION_TOKEN}",
            "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def authed_session():
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {SESSION_TOKEN}",
                      "Content-Type": "application/json"})
    yield s
    # Cleanup at end
    for pid in _created_projects:
        try:
            s.delete(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        except Exception:
            pass


# ----------------------------- health -----------------------------

def test_api_root():
    r = requests.get(f"{BASE_URL}/api/", timeout=10)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data == {"service": "AI GameForge", "version": "1.1"}


# ----------------------------- auth -----------------------------

class TestAuth:
    def test_me_without_token_returns_401(self):
        r = requests.get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert r.status_code == 401

    def test_me_with_bearer_returns_profile(self, authed_session):
        r = authed_session.get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["user_id"] == USER_ID
        assert data["email"] == USER_EMAIL
        assert "name" in data
        assert "picture" in data

    def test_me_with_cookie_returns_profile(self):
        r = requests.get(
            f"{BASE_URL}/api/auth/me",
            cookies={"session_token": SESSION_TOKEN},
            timeout=10,
        )
        assert r.status_code == 200, r.text
        assert r.json()["user_id"] == USER_ID

    def test_logout_invalidates_session(self):
        """
        Use a temporary session that we will delete, to avoid breaking the
        shared seeded token used by all other tests.
        """
        import pymongo
        mc = pymongo.MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
        db = mc[os.environ.get("DB_NAME", "test_database")]
        tmp_token = "TEST_tmp_session_logout"
        from datetime import datetime, timezone, timedelta
        db.user_sessions.delete_many({"session_token": tmp_token})
        db.user_sessions.insert_one({
            "user_id": USER_ID,
            "session_token": tmp_token,
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

        # confirm works
        r = requests.get(
            f"{BASE_URL}/api/auth/me",
            cookies={"session_token": tmp_token},
            timeout=10,
        )
        assert r.status_code == 200

        # logout
        r = requests.post(
            f"{BASE_URL}/api/auth/logout",
            cookies={"session_token": tmp_token},
            timeout=10,
        )
        assert r.status_code == 200
        assert r.json().get("ok") is True

        # subsequent /me 401
        r = requests.get(
            f"{BASE_URL}/api/auth/me",
            cookies={"session_token": tmp_token},
            timeout=10,
        )
        assert r.status_code == 401


# ----------------------------- projects -----------------------------

class TestProjectsCRUD:
    def test_create_project_returns_default_spec(self, authed_session):
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_default"}, timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["project_id"].startswith("proj_")
        assert data["user_id"] == USER_ID
        assert data["name"] == "TEST_default"
        assert data["chat_history"] == []
        spec = data["spec"]
        assert spec["schema_version"] == "1.1"
        node_ids = {n["id"] for n in spec["nodes"]}
        assert "ground" in node_ids
        assert "sun" in node_ids
        _created_projects.append(data["project_id"])

    def test_list_projects_only_returns_user_projects(self, authed_session):
        r = authed_session.get(f"{BASE_URL}/api/projects", timeout=10)
        assert r.status_code == 200, r.text
        docs = r.json()
        assert isinstance(docs, list)
        # Should include at least our created project (if any in this run)
        if _created_projects:
            ids = {p["project_id"] for p in docs}
            assert _created_projects[0] in ids
        # Each item has summary fields only
        for p in docs:
            assert "project_id" in p
            assert "name" in p
            assert "updated_at" in p

    def test_get_project_by_id(self, authed_session):
        # Create
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_get"}, timeout=15)
        pid = r.json()["project_id"]
        _created_projects.append(pid)

        r = authed_session.get(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        assert r.status_code == 200
        assert r.json()["project_id"] == pid

    def test_get_unknown_project_404(self, authed_session):
        r = authed_session.get(f"{BASE_URL}/api/projects/proj_doesnotexist",
                               timeout=10)
        assert r.status_code == 404

    def test_get_other_users_project_404(self, authed_session):
        """Seed a project owned by another user_id; verify 404."""
        import pymongo
        mc = pymongo.MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
        db = mc[os.environ.get("DB_NAME", "test_database")]
        other_pid = "TEST_proj_other_user"
        db.projects.delete_one({"project_id": other_pid})
        db.projects.insert_one({
            "project_id": other_pid,
            "user_id": "user_someone_else",
            "name": "Not yours",
            "description": "",
            "spec": {"schema_version": "1.1", "nodes": []},
            "chat_history": [],
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
        })
        try:
            r = authed_session.get(f"{BASE_URL}/api/projects/{other_pid}",
                                   timeout=10)
            assert r.status_code == 404
        finally:
            db.projects.delete_one({"project_id": other_pid})

    def test_delete_project(self, authed_session):
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_delete_me"}, timeout=15)
        pid = r.json()["project_id"]

        r = authed_session.delete(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        assert r.status_code == 200

        r = authed_session.get(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        assert r.status_code == 404


# ----------------------------- generate-scene (LLM) -----------------------------

@pytest.fixture(scope="module")
def llm_project(authed_session):
    """Create a project to be used for LLM generation tests."""
    r = authed_session.post(f"{BASE_URL}/api/projects",
                            json={"name": "TEST_llm"}, timeout=15)
    assert r.status_code == 200
    pid = r.json()["project_id"]
    _created_projects.append(pid)
    return pid


class TestGenerateScene:
    def test_generate_scene_real_llm(self, authed_session, llm_project):
        payload = {
            "project_id": llm_project,
            "prompt": ("A 3D platformer with a blue capsule player, a red enemy "
                       "cube, and a ground plane"),
        }
        r = authed_session.post(f"{BASE_URL}/api/generate-scene",
                                json=payload, timeout=120)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "spec" in data
        spec = data["spec"]
        assert spec["schema_version"] == "1.1"
        assert spec.get("scene_name")
        assert spec.get("project_name")
        assert isinstance(spec.get("nodes"), list) and len(spec["nodes"]) > 0
        # chat history has 2 entries (user, assistant)
        assert len(data["chat_history"]) == 2
        assert data["chat_history"][0]["role"] == "user"
        assert data["chat_history"][1]["role"] == "assistant"

        # Persisted in project
        r = authed_session.get(f"{BASE_URL}/api/projects/{llm_project}",
                               timeout=10)
        assert r.status_code == 200
        stored = r.json()
        assert stored["spec"]["scene_name"] == spec["scene_name"]
        assert len(stored["chat_history"]) == 2

    def test_generate_scene_trivial_prompt_no_500(self, authed_session,
                                                  authed_session_separate=None):
        """
        A trivial prompt should not return a 500. The contract says malformed
        JSON from the LLM must surface as 422.
        """
        # Use a fresh project so test_generate_scene_real_llm's history
        # is not affected.
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_trivial"}, timeout=15)
        pid = r.json()["project_id"]
        _created_projects.append(pid)

        r = authed_session.post(
            f"{BASE_URL}/api/generate-scene",
            json={"project_id": pid, "prompt": "hi"},
            timeout=120,
        )
        # Either 200 (LLM produced valid JSON anyway) or 422 (parser rejected)
        # but never 500.
        assert r.status_code in (200, 422), (r.status_code, r.text)


# ----------------------------- export -----------------------------

class TestExport:
    def test_export_default_project_zip(self, authed_session):
        # Create a brand-new project so spec is the deterministic default
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_export"}, timeout=15)
        pid = r.json()["project_id"]
        _created_projects.append(pid)

        r = authed_session.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type", "").startswith("application/zip")

        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        # Required files
        assert any(n.endswith("project.godot") for n in names), names
        tscn_names = [n for n in names if n.endswith(".tscn")]
        assert tscn_names, names
        assert any(n.endswith("scripts/main.gd") for n in names), names
        assert any(n.endswith("README.md") for n in names), names

        # Inspect .tscn
        tscn_content = zf.read(tscn_names[0]).decode("utf-8")
        assert tscn_content.startswith("[gd_scene")
        assert "format=3" in tscn_content
        assert "Transform3D(" in tscn_content
        assert "None" not in tscn_content
        assert "null" not in tscn_content

    def test_export_includes_script_files_when_spec_has_scripts(self, authed_session):
        # Create + inject spec with a script
        r = authed_session.post(f"{BASE_URL}/api/projects",
                                json={"name": "TEST_export_script"}, timeout=15)
        pid = r.json()["project_id"]
        _created_projects.append(pid)

        spec = {
            "schema_version": "1.1",
            "project_name": "ScriptedProject",
            "scene_name": "Main",
            "description": "",
            "nodes": [
                {
                    "id": "player",
                    "name": "Player",
                    "kind": "CharacterBody3D",
                    "asset": "capsule",
                    "script": "extends CharacterBody3D\nfunc _ready():\n\tpass\n",
                }
            ],
        }
        r = authed_session.put(f"{BASE_URL}/api/projects/{pid}/spec",
                               json={"spec": spec}, timeout=15)
        assert r.status_code == 200, r.text

        r = authed_session.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        gd_files = [n for n in names if n.startswith("scripts/") and n.endswith(".gd")
                    and not n.endswith("main.gd")]
        assert gd_files, f"Expected script file for player node. Got: {names}"
