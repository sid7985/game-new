"""
Iteration 4 tests:
  - Regression: /api/auth/me, project CRUD, scene generation, ZIP export,
    asset upload listing/delete.
  - NEW: POST /api/projects/{pid}/assets/generate  (Nano Banana via Emergent LLM key)
  - NEW: POST /api/projects/{pid}/assets/fetch      (curated catalog)
  - NEW: POST /api/export-github/{pid}              (PyGithub deploy) - invalid PAT path
"""
import io
import os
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


def _png_bytes() -> bytes:
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c63f8cfc0c000000003000100190d0a2d0000000049454e"
        "44ae426082"
    )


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


def _create(authed, name="TEST_iter4"):
    r = authed.post(f"{BASE_URL}/api/projects", json={"name": name},
                    headers={"Content-Type": "application/json"}, timeout=15)
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    _created.append(pid)
    return pid


# ---------------------- Regression: Auth + CRUD --------------------------
class TestAuthAndCRUD:
    def test_auth_me_returns_seeded_user(self, authed):
        r = authed.get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("user_id") == "user_testseed01"

    def test_list_projects(self, authed):
        r = authed.get(f"{BASE_URL}/api/projects", timeout=15)
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), list)

    def test_create_and_get_project(self, authed):
        pid = _create(authed, "TEST_crud_iter4")
        r = authed.get(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["project_id"] == pid
        assert "spec" in body and "nodes" in body["spec"]


# ---------------------- Regression: scene gen + zip ----------------------
class TestSceneAndExport:
    def test_generate_scene(self, authed):
        pid = _create(authed, "TEST_genscene")
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={"project_id": pid,
                  "prompt": "A 3D platformer with a player capsule and a stone ground"},
            headers={"Content-Type": "application/json"},
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        spec = data.get("spec")
        assert spec is not None
        assert len(spec.get("nodes") or []) >= 2

    def test_export_zip(self, authed):
        pid = _create(authed, "TEST_zipexport")
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        ct = r.headers.get("content-type", "")
        assert ("zip" in ct or "octet-stream" in ct), ct
        assert len(r.content) > 0
        # sanity: openable as zip
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        assert len(zf.namelist()) > 0


# ---------------------- Regression: Asset upload/list/delete -------------
class TestAssetUploadFlow:
    def test_upload_list_delete(self, authed):
        pid = _create(authed, "TEST_assetcrud")
        # upload
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets",
                        files={"file": ("tiny.png", _png_bytes(), "image/png")},
                        timeout=15)
        assert r.status_code == 200, r.text
        # list
        r = authed.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r.status_code == 200
        assert any(a["filename"] == "tiny.png" for a in r.json())
        # delete
        r = authed.delete(f"{BASE_URL}/api/projects/{pid}/assets/tiny.png", timeout=10)
        assert r.status_code in (200, 204)


# ---------------------- NEW: Asset fetch (curated) -----------------------
class TestAssetFetchCatalog:
    def test_fetch_robot_glb(self, authed):
        pid = _create(authed, "TEST_fetchrobot")
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets/fetch",
                        json={"type": "3d_model", "query": "robot"},
                        headers={"Content-Type": "application/json"},
                        timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["filename"] == "robot.glb"
        assert d["kind"] == "model"
        assert d["size"] > 0
        assert d["source"] == "fetched"
        # confirm listable
        r2 = authed.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r2.status_code == 200
        assert any(a["filename"] == "robot.glb" for a in r2.json())

    def test_fetch_unknown_returns_404(self, authed):
        pid = _create(authed, "TEST_fetchmiss")
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets/fetch",
                        json={"type": "3d_model", "query": "nonexistent_thing"},
                        headers={"Content-Type": "application/json"},
                        timeout=15)
        assert r.status_code == 404, r.text
        # message should be clear
        body = r.json()
        msg = (body.get("detail") or "").lower()
        assert "nonexistent_thing" in msg or "no cc0 asset" in msg, body


# ---------------------- NEW: Nano Banana texture generation --------------
class TestAssetGenerateNanoBanana:
    """Real call - 15-40s. Mark slow."""
    @pytest.mark.slow
    def test_generate_texture(self, authed):
        pid = _create(authed, "TEST_nanogen")
        r = authed.post(f"{BASE_URL}/api/projects/{pid}/assets/generate",
                        json={"type": "texture", "prompt": "seamless mossy stone floor"},
                        headers={"Content-Type": "application/json"},
                        timeout=120)
        if r.status_code == 502:
            pytest.xfail(f"Nano Banana env issue (502): {r.text[:200]}")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["kind"] == "image"
        assert d["size"] > 0
        assert d["source"] == "generated"
        assert d["filename"].endswith(".png")
        # listable
        r2 = authed.get(f"{BASE_URL}/api/projects/{pid}/assets", timeout=10)
        assert r2.status_code == 200
        names = [a["filename"] for a in r2.json()]
        assert d["filename"] in names, names


# ---------------------- NEW: GitHub deploy invalid PAT -------------------
class TestGithubDeployAuth:
    def test_invalid_pat_returns_4xx(self, authed):
        pid = _create(authed, "TEST_ghdeploy")
        # Pydantic constraint requires PAT >=20 chars
        bad_pat = "ghp_invalidtoken_abcdefghijklmnop"  # 33 chars
        assert len(bad_pat) >= 20
        r = authed.post(
            f"{BASE_URL}/api/export-github/{pid}",
            json={"pat": bad_pat, "repo_name": "sid7985/game-new"},
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        # MUST NOT be 500. Must be a 4xx with clear message.
        assert r.status_code != 500, r.text
        assert 400 <= r.status_code < 500, (r.status_code, r.text)
        body = r.json()
        detail = (body.get("detail") or "").lower()
        # validate that error mentions PAT/token/auth
        assert any(tok in detail for tok in ("invalid", "token", "auth", "pat", "github")), body

    def test_short_pat_rejected_by_pydantic(self, authed):
        pid = _create(authed, "TEST_ghshort")
        r = authed.post(
            f"{BASE_URL}/api/export-github/{pid}",
            json={"pat": "short", "repo_name": "sid7985/game-new"},
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        # 422 is FastAPI Pydantic validation
        assert r.status_code in (400, 422), (r.status_code, r.text)
