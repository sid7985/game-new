"""
Deterministic JSON -> Godot 4 (.tscn / .gd / project.godot) translator.

This module never lets the LLM write Godot syntax. It accepts a validated
GameSceneSpec and emits well-formed Godot 4 text files.
"""

from __future__ import annotations
import hashlib
import math
import re
from typing import List, Tuple, Dict

from .schema import (
    GameSceneSpec,
    SceneNode,
    Vec3,
    Material,
    PRIMITIVE_TYPES,
    GLB_ASSETS,
)

# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _stable_id(prefix: str, key: str) -> str:
    """Stable, deterministic sub_resource id."""
    h = hashlib.md5(key.encode("utf-8")).hexdigest()[:6]
    return f"{prefix}_{h}"


def _hex_to_color(hex_color: str) -> Tuple[float, float, float, float]:
    h = hex_color.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (round(r, 4), round(g, 4), round(b, 4), 1.0)


def _color_literal(hex_color: str) -> str:
    r, g, b, a = _hex_to_color(hex_color)
    return f"Color({r}, {g}, {b}, {a})"


def _vec3_literal(v: Vec3) -> str:
    return f"Vector3({v.x}, {v.y}, {v.z})"


def _rotation_matrix(euler_deg: Vec3) -> Tuple[float, ...]:
    """Convert euler degrees (XYZ order) into a 3x3 rotation matrix flattened."""
    rx, ry, rz = (math.radians(euler_deg.x),
                  math.radians(euler_deg.y),
                  math.radians(euler_deg.z))
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    # Rz * Ry * Rx
    m00 = cy * cz
    m01 = sx * sy * cz - cx * sz
    m02 = cx * sy * cz + sx * sz
    m10 = cy * sz
    m11 = sx * sy * sz + cx * cz
    m12 = cx * sy * sz - sx * cz
    m20 = -sy
    m21 = sx * cy
    m22 = cx * cy
    return (m00, m01, m02, m10, m11, m12, m20, m21, m22)


def _transform_literal(position: Vec3, rotation: Vec3, scale: Vec3) -> str:
    """Build a Godot 4 Transform3D literal."""
    m = _rotation_matrix(rotation)
    # Apply scale to basis columns
    bxx, bxy, bxz = m[0] * scale.x, m[1] * scale.y, m[2] * scale.z
    byx, byy, byz = m[3] * scale.x, m[4] * scale.y, m[5] * scale.z
    bzx, bzy, bzz = m[6] * scale.x, m[7] * scale.y, m[8] * scale.z
    parts = [bxx, byx, bzx,
             bxy, byy, bzy,
             bxz, byz, bzz,
             position.x, position.y, position.z]
    parts_str = ", ".join(f"{round(p, 6)}" for p in parts)
    return f"Transform3D({parts_str})"


def _look_at_transform(eye: Vec3, target: Vec3) -> str:
    """
    Build a Transform3D that positions a camera at `eye` looking at `target`.
    Up is world Y.
    """
    fx = target.x - eye.x
    fy = target.y - eye.y
    fz = target.z - eye.z
    flen = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
    # Godot cameras look down -Z, so forward axis is from eye -> target,
    # but the z column of the basis must point away from the target.
    zx, zy, zz = -fx / flen, -fy / flen, -fz / flen
    # right = up x z
    ux, uy, uz = 0.0, 1.0, 0.0
    rx = uy * zz - uz * zy
    ry = uz * zx - ux * zz
    rz = ux * zy - uy * zx
    rlen = math.sqrt(rx * rx + ry * ry + rz * rz) or 1.0
    rx, ry, rz = rx / rlen, ry / rlen, rz / rlen
    # up' = z x right
    upx = zy * rz - zz * ry
    upy = zz * rx - zx * rz
    upz = zx * ry - zy * rx
    parts = [rx, upx, zx,
             ry, upy, zy,
             rz, upz, zz,
             eye.x, eye.y, eye.z]
    parts_str = ", ".join(f"{round(p, 6)}" for p in parts)
    return f"Transform3D({parts_str})"


# ---------------------------------------------------------------------------
# Mesh / shape resource generation
# ---------------------------------------------------------------------------

PRIMITIVE_TO_MESH = {
    "cube":     ("BoxMesh",      {}),
    "sphere":   ("SphereMesh",   {}),
    "plane":    ("PlaneMesh",    {"size": "Vector2(10, 10)"}),
    "capsule":  ("CapsuleMesh",  {}),
    "cylinder": ("CylinderMesh", {}),
}


def _sanitize_gd_script(src: str) -> str:
    """
    Make a best-effort safety pass on LLM-emitted GDScript:
    strip code fences, normalize line endings.
    The script is still text the user will see — we don't try to be a
    GDScript compiler, but we keep it from breaking the .tscn parser.
    """
    if not src:
        return ""
    # Strip markdown code fences if the LLM accidentally added them
    src = re.sub(r"^```[a-zA-Z0-9_+-]*\n", "", src.strip())
    src = re.sub(r"\n```$", "", src)
    src = src.replace("\r\n", "\n")
    if not src.endswith("\n"):
        src += "\n"
    return src


# ---------------------------------------------------------------------------
# Resource collector — first pass through the node tree.
# ---------------------------------------------------------------------------

class _ResourceTable:
    """Tracks sub_resources, ext_resources, and produces a deterministic load order."""

    def __init__(self) -> None:
        self.sub_meshes: Dict[str, Tuple[str, dict]] = {}
        self.sub_materials: Dict[str, Material] = {}
        self.ext_glbs: Dict[str, str] = {}        # asset_name -> ext_id
        self.ext_scripts: Dict[str, str] = {}     # script_path -> ext_id
        self._ext_counter = 0

    def add_primitive_mesh(self, primitive: str) -> str:
        sub_id = _stable_id("Mesh", f"prim:{primitive}")
        if sub_id not in self.sub_meshes:
            self.sub_meshes[sub_id] = PRIMITIVE_TO_MESH[primitive]
        return sub_id

    def add_material(self, mat: Material) -> str:
        key = f"mat:{mat.color}:{mat.metallic}:{mat.roughness}:{mat.emission}"
        sub_id = _stable_id("Material", key)
        if sub_id not in self.sub_materials:
            self.sub_materials[sub_id] = mat
        return sub_id

    def add_glb(self, asset: str) -> str:
        if asset not in self.ext_glbs:
            self._ext_counter += 1
            self.ext_glbs[asset] = f"ext_{self._ext_counter}_{_stable_id('glb', asset)}"
        return self.ext_glbs[asset]

    def add_script(self, path: str) -> str:
        if path not in self.ext_scripts:
            self._ext_counter += 1
            self.ext_scripts[path] = f"ext_{self._ext_counter}_{_stable_id('gd', path)}"
        return self.ext_scripts[path]

    def total_load_steps(self) -> int:
        return (len(self.sub_meshes)
                + len(self.sub_materials)
                + len(self.ext_glbs)
                + len(self.ext_scripts)
                + 1)  # +1 for the WorldEnvironment


def _collect_resources(node: SceneNode, table: _ResourceTable,
                       scripts_out: Dict[str, str]) -> None:
    """Walk the tree, register meshes/materials/scripts/glb refs."""
    # Mesh
    if node.asset and node.asset in PRIMITIVE_TYPES:
        table.add_primitive_mesh(node.asset)
        table.add_material(node.material)
    elif node.asset and node.asset in GLB_ASSETS:
        table.add_glb(node.asset)

    # Script
    if node.script and node.script.strip():
        script_filename = f"{node.id}.gd"
        scripts_out[script_filename] = _sanitize_gd_script(node.script)
        table.add_script(f"res://scripts/{script_filename}")

    for child in node.children:
        _collect_resources(child, table, scripts_out)


# ---------------------------------------------------------------------------
# Scene text emission
# ---------------------------------------------------------------------------

def _emit_node_block(node: SceneNode, parent_path: str,
                     table: _ResourceTable, lines: List[str]) -> None:
    """
    Recursively emit `[node ...]` blocks for one SceneNode and its children.

    `parent_path` follows Godot's convention: "." = direct child of root,
    "Player" = child of "Player", etc.
    """

    # ---- Decide actual Godot type ----
    # If asset is a GLB, instantiate it as a Node3D parent and add a child
    # mesh-instance via an external scene later. For simplicity we treat
    # GLB-backed nodes as Node3D placeholders that load the GLB at runtime.
    if node.asset in GLB_ASSETS:
        node_type = node.kind if node.kind != "MeshInstance3D" else "Node3D"
    elif node.asset in PRIMITIVE_TYPES:
        node_type = node.kind
    else:
        node_type = node.kind

    transform = _transform_literal(node.position, node.rotation, node.scale)

    lines.append(f'[node name="{node.name}" type="{node_type}" parent="{parent_path}"]')
    lines.append(f"transform = {transform}")

    # Lights
    if node_type in ("DirectionalLight3D", "OmniLight3D"):
        lines.append(f"light_color = {_color_literal(node.light_color)}")
        lines.append(f"light_energy = {node.light_energy}")

    # MeshInstance3D for primitives
    if node_type == "MeshInstance3D" and node.asset in PRIMITIVE_TYPES:
        mesh_id = table.add_primitive_mesh(node.asset)
        mat_id = table.add_material(node.material)
        lines.append(f'mesh = SubResource("{mesh_id}")')
        lines.append(f'material_override = SubResource("{mat_id}")')

    # Script
    if node.script and node.script.strip():
        script_path = f"res://scripts/{node.id}.gd"
        ext_id = table.add_script(script_path)
        lines.append(f'script = ExtResource("{ext_id}")')

    lines.append("")  # blank line between nodes

    # ---- Children ----
    # For bodies (CharacterBody3D / StaticBody3D / RigidBody3D / Area3D)
    # with a primitive asset, auto-add a MeshInstance3D + CollisionShape3D child.
    if (node_type in ("CharacterBody3D", "StaticBody3D", "RigidBody3D", "Area3D")
            and node.asset in PRIMITIVE_TYPES):
        mesh_id = table.add_primitive_mesh(node.asset)
        mat_id = table.add_material(node.material)
        child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
        lines.append(f'[node name="Mesh" type="MeshInstance3D" parent="{child_path}"]')
        lines.append(f'mesh = SubResource("{mesh_id}")')
        lines.append(f'material_override = SubResource("{mat_id}")')
        lines.append("")

    # Recurse
    child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
    for child in node.children:
        _emit_node_block(child, child_path, table, lines)


def generate_tscn(spec: GameSceneSpec) -> Tuple[str, Dict[str, str]]:
    """
    Convert a validated GameSceneSpec into:
    - the text of the main .tscn scene file
    - a dict of {filename: source} for all .gd scripts referenced by the scene
    """
    table = _ResourceTable()
    scripts: Dict[str, str] = {}

    # Resource collection pass
    for n in spec.nodes:
        _collect_resources(n, table, scripts)

    # ---- Build header (ext_resources + sub_resources) ----
    header: List[str] = []
    body: List[str] = []

    # We have to know load_steps up front; it equals
    # (#ext_resource lines) + (#sub_resource lines) + 1 for the root node.
    load_steps = (len(table.ext_glbs)
                  + len(table.ext_scripts)
                  + len(table.sub_meshes)
                  + len(table.sub_materials)
                  + 2)  # +1 root node, +1 for WorldEnvironment sub-resource

    header.append(f'[gd_scene load_steps={load_steps} format=3]')
    header.append("")

    # ext resources: scripts
    for path, ext_id in table.ext_scripts.items():
        header.append(f'[ext_resource type="Script" path="{path}" id="{ext_id}"]')

    # ext resources: GLBs (treated as PackedScene refs)
    for asset, ext_id in table.ext_glbs.items():
        header.append(f'[ext_resource type="PackedScene" path="res://assets/{asset}" id="{ext_id}"]')

    if table.ext_scripts or table.ext_glbs:
        header.append("")

    # sub resources: meshes
    for sub_id, (mesh_type, props) in table.sub_meshes.items():
        header.append(f'[sub_resource type="{mesh_type}" id="{sub_id}"]')
        for k, v in props.items():
            header.append(f"{k} = {v}")
        header.append("")

    # sub resources: materials (StandardMaterial3D)
    for sub_id, mat in table.sub_materials.items():
        header.append(f'[sub_resource type="StandardMaterial3D" id="{sub_id}"]')
        header.append(f"albedo_color = {_color_literal(mat.color)}")
        header.append(f"metallic = {mat.metallic}")
        header.append(f"roughness = {mat.roughness}")
        if mat.emission:
            header.append("emission_enabled = true")
            header.append(f"emission = {_color_literal(mat.emission)}")
        header.append("")

    # Environment sub-resource
    env_id = _stable_id("Env", f"env:{spec.environment.sky_color}:{spec.environment.ambient_color}")
    header.append(f'[sub_resource type="Environment" id="{env_id}"]')
    header.append("background_mode = 1")  # Color
    header.append(f"background_color = {_color_literal(spec.environment.sky_color)}")
    header.append("ambient_light_source = 2")  # Color
    header.append(f"ambient_light_color = {_color_literal(spec.environment.ambient_color)}")
    header.append(f"ambient_light_energy = {spec.environment.ambient_energy}")
    header.append("")

    # ---- Root node ----
    body.append(f'[node name="{spec.scene_name}" type="Node3D"]')
    body.append("")

    # WorldEnvironment
    body.append('[node name="WorldEnvironment" type="WorldEnvironment" parent="."]')
    body.append(f'environment = SubResource("{env_id}")')
    body.append("")

    # Camera (auto-injected from spec.camera)
    cam_transform = _look_at_transform(spec.camera.position, spec.camera.look_at)
    body.append('[node name="Camera3D" type="Camera3D" parent="."]')
    body.append(f"transform = {cam_transform}")
    body.append("current = true")
    body.append("")

    # User-defined nodes
    for n in spec.nodes:
        _emit_node_block(n, ".", table, body)

    # Re-emit GLB instances. GLBs are referenced as ext_resource PackedScenes;
    # for nodes whose asset is a .glb we add an `instance =` line on the node.
    # We do this by rewriting body lines: find lines that started a node with
    # asset==GLB and inject the instance line. Simpler: do a post-pass on `spec`.
    glb_lines = []
    def _walk_glb(node: SceneNode, parent_path: str):
        if node.asset in GLB_ASSETS:
            ext_id = table.ext_glbs[node.asset]
            # Add a child Node3D that instances the GLB
            child_name = f"{node.name}_Model"
            full_parent = node.name if parent_path == "." else f"{parent_path}/{node.name}"
            glb_lines.append(f'[node name="{child_name}" parent="{full_parent}" instance=ExtResource("{ext_id}")]')
            glb_lines.append("")
        child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
        for c in node.children:
            _walk_glb(c, child_path)
    for n in spec.nodes:
        _walk_glb(n, ".")
    body.extend(glb_lines)

    return "\n".join(header + body) + "\n", scripts


# ---------------------------------------------------------------------------
# project.godot
# ---------------------------------------------------------------------------

def generate_project_godot(spec: GameSceneSpec) -> str:
    return (
        "; Godot 4 project file generated by AI GameForge.\n"
        "; Do not edit unless you know what you are doing.\n\n"
        "config_version=5\n\n"
        "[application]\n\n"
        f'config/name="{spec.project_name}"\n'
        f'run/main_scene="res://{spec.scene_name}.tscn"\n'
        'config/features=PackedStringArray("4.2", "Forward Plus")\n\n'
        "[rendering]\n\n"
        'renderer/rendering_method="forward_plus"\n'
    )


def generate_default_gd_template(spec: GameSceneSpec) -> str:
    """A small README-style .gd file shipped alongside the project."""
    return (
        "# Auto-generated by AI GameForge\n"
        f"# Scene: {spec.scene_name}\n"
        f"# Description: {spec.description or '(no description)'}\n"
        "extends Node3D\n\n"
        "func _ready():\n"
        '\tprint("AI GameForge scene loaded.")\n'
    )
