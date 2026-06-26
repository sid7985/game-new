"""
Iteration 2 backend tests:
- Real CC0 GLB asset pipeline in /api/export
- Multi-turn refinement contract on /api/generate-scene
"""
import io
import os
import re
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

_created_projects: list[str] = []


# ----- fixtures -----
@pytest.fixture(scope="module")
def authed():
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {SESSION_TOKEN}",
        "Content-Type": "application/json",
    })
    yield s
    for pid in _created_projects:
        try:
            s.delete(f"{BASE_URL}/api/projects/{pid}", timeout=10)
        except Exception:
            pass


def _create_project(authed, name="TEST_iter2"):
    r = authed.post(f"{BASE_URL}/api/projects", json={"name": name}, timeout=15)
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    _created_projects.append(pid)
    return pid


def _put_spec(authed, pid, spec):
    r = authed.put(f"{BASE_URL}/api/projects/{pid}/spec",
                   json={"spec": spec}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


# =========================================================================
# GLB pipeline
# =========================================================================
class TestGLBPipeline:
    def test_export_includes_real_glb_bytes_for_referenced_assets(self, authed):
        pid = _create_project(authed, "TEST_glb_refs")
        spec = {
            "schema_version": "1.1",
            "project_name": "GLBProj",
            "scene_name": "Main",
            "description": "two GLBs referenced",
            "nodes": [
                {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane"},
                {"id": "robo", "name": "Robo", "kind": "CharacterBody3D",
                 "asset": "robot.glb",
                 "position": {"x": 0, "y": 0.5, "z": 0}},
                {"id": "coinpickup", "name": "Coin", "kind": "Area3D",
                 "asset": "coin.glb",
                 "position": {"x": 2, "y": 0.5, "z": 0}},
            ],
        }
        _put_spec(authed, pid, spec)
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()

        # Both referenced GLBs are bundled
        assert "assets/robot.glb" in names, names
        assert "assets/coin.glb" in names, names

        # No MISSING placeholders for these
        missing_names = [n for n in names if n.endswith(".MISSING.txt")]
        for asset in ("robot.glb", "coin.glb"):
            assert not any(asset in m for m in missing_names), missing_names

        # Real glTF 2.0 binary header magic
        for asset in ("robot.glb", "coin.glb"):
            data = zf.read(f"assets/{asset}")
            assert data[:4] == b"glTF", f"{asset} not a real glTF: {data[:8]!r}"
            assert len(data) > 100

    def test_export_excludes_unreferenced_glbs(self, authed):
        pid = _create_project(authed, "TEST_glb_only_referenced")
        # Only references robot.glb. Should NOT include coin/tree/barrel/crate.
        spec = {
            "schema_version": "1.1",
            "project_name": "OnlyRobot",
            "scene_name": "Main",
            "description": "only robot referenced",
            "nodes": [
                {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane"},
                {"id": "r1", "name": "R1", "kind": "CharacterBody3D",
                 "asset": "robot.glb"},
            ],
        }
        _put_spec(authed, pid, spec)
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200
        names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
        assert "assets/robot.glb" in names
        for unused in ("coin.glb", "tree.glb", "barrel.glb", "crate.glb"):
            assert f"assets/{unused}" not in names, (unused, names)

    def test_export_tscn_contains_ext_resource_for_glbs(self, authed):
        pid = _create_project(authed, "TEST_glb_tscn_extres")
        spec = {
            "schema_version": "1.1",
            "project_name": "ExtResProj",
            "scene_name": "Main",
            "description": "two GLBs",
            "nodes": [
                {"id": "ground", "name": "Ground", "kind": "StaticBody3D", "asset": "plane"},
                {"id": "robotA", "name": "RobotA", "kind": "CharacterBody3D",
                 "asset": "robot.glb"},
                {"id": "coinA", "name": "CoinA", "kind": "Area3D",
                 "asset": "coin.glb"},
            ],
        }
        _put_spec(authed, pid, spec)
        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        tscn_name = next(n for n in zf.namelist() if n.endswith(".tscn"))
        tscn = zf.read(tscn_name).decode("utf-8")

        # ext_resource for each referenced GLB
        for asset in ("robot.glb", "coin.glb"):
            pattern = re.compile(
                r'\[ext_resource\s+type="PackedScene"\s+path="res://assets/'
                + re.escape(asset)
                + r'"\s+id="[^"]+"\s*\]'
            )
            assert pattern.search(tscn), (
                f"Missing ext_resource for {asset} in tscn:\n{tscn[:1500]}"
            )

        # At least one node line should instance an ExtResource
        assert re.search(r"instance=ExtResource\(", tscn), tscn[:1500]


# =========================================================================
# Frontend asset reachability (served from frontend origin via dev server)
# =========================================================================
class TestFrontendAssetReachability:
    @pytest.mark.parametrize("asset",
        ["robot.glb", "coin.glb", "tree.glb", "barrel.glb", "crate.glb"])
    def test_glb_served_from_frontend(self, asset):
        url = f"{BASE_URL}/assets/{asset}"
        r = requests.get(url, timeout=15)
        assert r.status_code == 200, (url, r.status_code, r.text[:200])
        assert r.content[:4] == b"glTF", (url, r.content[:8])


# =========================================================================
# Multi-turn refinement
# =========================================================================
def _node_names(spec):
    out = []
    def walk(n):
        out.append(n.get("name", ""))
        for c in n.get("children", []) or []:
            walk(c)
    for n in spec.get("nodes", []):
        walk(n)
    return out


def _all_nodes(spec):
    out = []
    def walk(n):
        out.append(n)
        for c in n.get("children", []) or []:
            walk(c)
    for n in spec.get("nodes", []):
        walk(n)
    return out


def _find_node(spec, substr):
    substr = substr.lower()
    for n in _all_nodes(spec):
        name = (n.get("name") or "").lower()
        nid = (n.get("id") or "").lower()
        if substr in name or substr in nid:
            return n
    return None


class TestRefinement:
    @pytest.fixture(scope="class")
    def turn1(self, authed):
        pid = _create_project(authed, "TEST_refine_flow")
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={
                "project_id": pid,
                "prompt": ("a blue capsule player and a red enemy cube on a "
                           "ground plane"),
            },
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data.get("is_refinement") is False
        assert data.get("assistant_message", "").startswith("Generated"), \
            data.get("assistant_message")
        spec = data["spec"]
        # Has player + ground at minimum
        names_lower = [n.lower() for n in _node_names(spec)]
        assert any("player" in n or "capsule" in n for n in names_lower), names_lower
        assert any("ground" in n or "floor" in n or "plane" in n for n in names_lower), \
            names_lower
        return pid, spec

    def test_turn1_is_fresh(self, turn1):
        # implicit in fixture, just assert the spec presence
        pid, spec = turn1
        assert isinstance(spec.get("nodes"), list) and len(spec["nodes"]) >= 2

    def test_turn2_preserves_non_targeted_nodes(self, authed, turn1):
        pid, spec1 = turn1
        # Do NOT pass current_spec - server should fall back to stored spec
        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={
                "project_id": pid,
                "prompt": "make the enemy taller and bright orange",
            },
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["is_refinement"] is True
        assert data["assistant_message"].startswith("Updated"), data["assistant_message"]

        spec2 = data["spec"]

        # Player and ground should still exist
        names2_lower = [n.lower() for n in _node_names(spec2)]
        assert any("player" in n or "capsule" in n for n in names2_lower), names2_lower
        assert any("ground" in n or "floor" in n or "plane" in n for n in names2_lower), \
            names2_lower

        # Enemy should be orange-ish and taller
        enemy = _find_node(spec2, "enemy") or _find_node(spec2, "cube")
        assert enemy is not None, f"No enemy/cube node in {names2_lower}"

        mat = enemy.get("material") or {}
        color = (mat.get("color") or "").lower()
        assert re.match(r"^#[ef][0-9a-f]{5}$", color), (
            f"Enemy color {color!r} not orange-ish")
        r_, g_, b_ = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
        assert r_ >= 0xC0 and 0x60 <= g_ <= 0xC0 and b_ <= 0x60, (
            f"Enemy color {color} not orange (rgb={r_},{g_},{b_})")

        scale = enemy.get("scale") or {}
        assert (scale.get("y") or 1.0) > 1.0, f"enemy scale.y not >1: {scale}"

        # Stash spec2 on the fixture's project id by re-storing on class
        TestRefinement._spec_after_turn2 = spec2

    def test_turn3_explicit_current_spec_adds_robot(self, authed, turn1):
        pid, _ = turn1
        spec2 = getattr(TestRefinement, "_spec_after_turn2", None)
        assert spec2 is not None, "turn2 must run before turn3"

        r = authed.post(
            f"{BASE_URL}/api/generate-scene",
            json={
                "project_id": pid,
                "prompt": "now also add a robot guard",
                "current_spec": spec2,
            },
            timeout=180,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["is_refinement"] is True
        spec3 = data["spec"]

        # Preserve enemy with orange + tall
        enemy3 = _find_node(spec3, "enemy") or _find_node(spec3, "cube")
        assert enemy3 is not None
        mat = enemy3.get("material") or {}
        col = (mat.get("color") or "").lower()
        # Loose check: still orange-ish
        if re.match(r"^#[0-9a-f]{6}$", col):
            r_, _g_, b_ = int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16)
            assert r_ >= 0xB0 and b_ <= 0x80, f"Enemy color drift: {col}"
        sy = (enemy3.get("scale") or {}).get("y", 1.0)
        assert sy > 1.0, f"Enemy scale.y dropped: {sy}"

        # New robot node added
        robot = None
        for n in _all_nodes(spec3):
            name = (n.get("name") or "").lower()
            nid = (n.get("id") or "").lower()
            asset = (n.get("asset") or "").lower()
            if "robot" in name or "robot" in nid or asset == "robot.glb":
                robot = n
                break
        assert robot is not None, f"No robot node added. names={_node_names(spec3)}"

        TestRefinement._spec_after_turn3 = spec3

    def test_export_after_refinement_matches_latest_spec(self, authed, turn1):
        pid, _ = turn1
        spec3 = getattr(TestRefinement, "_spec_after_turn3", None)
        assert spec3 is not None

        r = authed.post(f"{BASE_URL}/api/export/{pid}", timeout=30)
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        tscn_name = next(n for n in zf.namelist() if n.endswith(".tscn"))
        tscn = zf.read(tscn_name).decode("utf-8")

        # If robot.glb is referenced in spec3, the export should include it
        glb_refs = {
            (n.get("asset") or "").lower()
            for n in _all_nodes(spec3)
            if (n.get("asset") or "").lower().endswith(".glb")
        }
        if "robot.glb" in glb_refs:
            assert "assets/robot.glb" in zf.namelist(), zf.namelist()
            assert 'path="res://assets/robot.glb"' in tscn, tscn[:1500]
