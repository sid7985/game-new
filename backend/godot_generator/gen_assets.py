"""
Generate the 5 starter GLB models for AI GameForge.

These are programmatically built from trimesh primitives so they are:
  - tiny (a few KB each)
  - deterministic (same bytes every run)
  - 100% original / CC0-equivalent (no third-party download required)
  - valid glTF 2.0 (loads in Three.js / drei `useGLTF` AND Godot 4)

Run:  python /app/backend/godot_generator/gen_assets.py
"""

from __future__ import annotations
import shutil
from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial


# Output directories
BACKEND_DIR = Path(__file__).parent.parent / "godot_assets"
FRONTEND_DIR = Path("/app/frontend/public/assets")
BACKEND_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR.mkdir(parents=True, exist_ok=True)


def _mat(color_hex: str, metallic: float = 0.0, roughness: float = 0.7) -> PBRMaterial:
    r = int(color_hex[1:3], 16) / 255.0
    g = int(color_hex[3:5], 16) / 255.0
    b = int(color_hex[5:7], 16) / 255.0
    return PBRMaterial(
        baseColorFactor=[r, g, b, 1.0],
        metallicFactor=metallic,
        roughnessFactor=roughness,
    )


def _apply_material(mesh: trimesh.Trimesh, color_hex: str, **kw) -> trimesh.Trimesh:
    mesh.visual = trimesh.visual.TextureVisuals(material=_mat(color_hex, **kw))
    return mesh


def _translate(mesh: trimesh.Trimesh, t) -> trimesh.Trimesh:
    m = mesh.copy()
    m.apply_translation(t)
    return m


def make_coin() -> trimesh.Trimesh:
    """A short golden cylinder."""
    coin = trimesh.creation.cylinder(radius=0.35, height=0.08, sections=24)
    coin.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    return _apply_material(coin, "#FFD54F", metallic=0.9, roughness=0.25)


def make_crate() -> trimesh.Trimesh:
    """A wooden box."""
    box = trimesh.creation.box(extents=(0.9, 0.9, 0.9))
    box.apply_translation([0, 0.45, 0])
    return _apply_material(box, "#A0735A", metallic=0.0, roughness=0.85)


def make_barrel() -> trimesh.Trimesh:
    """A short fat cylinder with a darker rim."""
    body = trimesh.creation.cylinder(radius=0.45, height=1.0, sections=20)
    body.apply_translation([0, 0.5, 0])
    _apply_material(body, "#8D6E63", metallic=0.05, roughness=0.85)

    rim_top = trimesh.creation.cylinder(radius=0.48, height=0.08, sections=20)
    rim_top.apply_translation([0, 0.95, 0])
    _apply_material(rim_top, "#5D4037", metallic=0.4, roughness=0.6)

    rim_bot = trimesh.creation.cylinder(radius=0.48, height=0.08, sections=20)
    rim_bot.apply_translation([0, 0.05, 0])
    _apply_material(rim_bot, "#5D4037", metallic=0.4, roughness=0.6)

    return trimesh.util.concatenate([body, rim_top, rim_bot])


def make_tree() -> trimesh.Trimesh:
    """A simple low-poly tree: trunk + 2-stack cones."""
    trunk = trimesh.creation.cylinder(radius=0.12, height=0.7, sections=10)
    trunk.apply_translation([0, 0.35, 0])
    _apply_material(trunk, "#5D4037", metallic=0.0, roughness=0.95)

    # cones (low-poly conifer)
    top1 = trimesh.creation.cone(radius=0.55, height=0.8, sections=8)
    top1.apply_translation([0, 0.65, 0])
    _apply_material(top1, "#2E7D32", metallic=0.0, roughness=0.9)

    top2 = trimesh.creation.cone(radius=0.42, height=0.7, sections=8)
    top2.apply_translation([0, 1.15, 0])
    _apply_material(top2, "#388E3C", metallic=0.0, roughness=0.9)

    top3 = trimesh.creation.cone(radius=0.3, height=0.6, sections=8)
    top3.apply_translation([0, 1.6, 0])
    _apply_material(top3, "#43A047", metallic=0.0, roughness=0.9)

    return trimesh.util.concatenate([trunk, top1, top2, top3])


def make_robot() -> trimesh.Trimesh:
    """A small humanoid robot built from primitives."""
    # body
    body = trimesh.creation.box(extents=(0.6, 0.7, 0.4))
    body.apply_translation([0, 0.85, 0])
    _apply_material(body, "#90A4AE", metallic=0.6, roughness=0.4)

    # head
    head = trimesh.creation.box(extents=(0.45, 0.45, 0.45))
    head.apply_translation([0, 1.42, 0])
    _apply_material(head, "#CFD8DC", metallic=0.7, roughness=0.3)

    # eye (single visor)
    visor = trimesh.creation.box(extents=(0.35, 0.08, 0.02))
    visor.apply_translation([0, 1.46, 0.22])
    _apply_material(visor, "#00B0FF", metallic=0.1, roughness=0.2)

    # arms (left, right)
    arm_l = trimesh.creation.cylinder(radius=0.08, height=0.6, sections=10)
    arm_l.apply_translation([-0.4, 0.85, 0])
    _apply_material(arm_l, "#78909C", metallic=0.6, roughness=0.4)
    arm_r = trimesh.creation.cylinder(radius=0.08, height=0.6, sections=10)
    arm_r.apply_translation([0.4, 0.85, 0])
    _apply_material(arm_r, "#78909C", metallic=0.6, roughness=0.4)

    # legs
    leg_l = trimesh.creation.cylinder(radius=0.1, height=0.5, sections=10)
    leg_l.apply_translation([-0.16, 0.25, 0])
    _apply_material(leg_l, "#546E7A", metallic=0.6, roughness=0.45)
    leg_r = trimesh.creation.cylinder(radius=0.1, height=0.5, sections=10)
    leg_r.apply_translation([0.16, 0.25, 0])
    _apply_material(leg_r, "#546E7A", metallic=0.6, roughness=0.45)

    # antenna
    ant = trimesh.creation.cylinder(radius=0.02, height=0.18, sections=8)
    ant.apply_translation([0, 1.74, 0])
    _apply_material(ant, "#FFB300", metallic=0.4, roughness=0.4)

    return trimesh.util.concatenate(
        [body, head, visor, arm_l, arm_r, leg_l, leg_r, ant]
    )


BUILDERS = {
    "coin.glb":   make_coin,
    "crate.glb":  make_crate,
    "barrel.glb": make_barrel,
    "tree.glb":   make_tree,
    "robot.glb":  make_robot,
}


def export(name: str, mesh: trimesh.Trimesh) -> Path:
    """Export a single mesh as a .glb file with deterministic vertex order."""
    # trimesh.util.concatenate may return a Scene if materials differ; force Scene
    scene = mesh if isinstance(mesh, trimesh.Scene) else trimesh.Scene(mesh)
    out = BACKEND_DIR / name
    data = trimesh.exchange.gltf.export_glb(scene, include_normals=True)
    out.write_bytes(data)
    return out


def main() -> None:
    print(f"Backend assets dir : {BACKEND_DIR}")
    print(f"Frontend assets dir: {FRONTEND_DIR}\n")
    for name, builder in BUILDERS.items():
        m = builder()
        out = export(name, m)
        # mirror to frontend so React Three Fiber can load via /assets/<name>
        mirror = FRONTEND_DIR / name
        shutil.copyfile(out, mirror)
        size_kb = out.stat().st_size / 1024
        print(f"  + {name:<12}  {size_kb:6.1f} KB")
    print("\nDone. Real GLBs are now bundled in both backend and frontend.")


if __name__ == "__main__":
    main()
