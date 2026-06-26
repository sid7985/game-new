"""
Deterministic JSON -> Godot 4 (.tscn / .gd / project.godot) translator.

v1.1 supports:
  * dimension == "3D" -- emits 3D nodes (Node3D root, Camera3D)
  * dimension == "2D" -- emits 2D nodes (Node2D root, Camera2D)
  * AudioStreamPlayer / AudioStreamPlayer2D / AudioStreamPlayer3D
  * GPUParticles2D / GPUParticles3D
  * Sprite2D backed by a texture (built-in or user-uploaded)
  * User-uploaded assets resolved via an injected asset registry
"""

from __future__ import annotations
import hashlib
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .schema import (
    GameSceneSpec,
    SceneNode,
    Vec3,
    Material,
    PRIMITIVE_TYPES,
    GLB_ASSETS,
    BUILTIN_AUDIO,
)


# ---------------------------------------------------------------------------
# Asset registry: tells the translator where to find a referenced file.
# Built-in files live in /app/backend/godot_assets/...; user-uploaded files
# in /app/backend/user_assets/<project_id>/...
# ---------------------------------------------------------------------------

class AssetRegistry:
    """
    Maps a referenced filename to:
      - source_path: real file on disk (used by the zip packer)
      - godot_path:  res:// path baked into the .tscn

    The translator never opens files itself; it just emits paths.
    The zip packer (project.py) consults the registry to decide what bytes
    to put inside the export.
    """

    def __init__(
        self,
        builtin_glb_dir: Path,
        builtin_audio_dir: Path,
        user_dir: Optional[Path],
        user_filenames: Optional[Set[str]] = None,
    ) -> None:
        self.builtin_glb_dir = builtin_glb_dir
        self.builtin_audio_dir = builtin_audio_dir
        self.user_dir = user_dir
        self.user_filenames = set(user_filenames or [])

    # -- resolution ----------------------------------------------------------

    def resolve(self, filename: str) -> Tuple[Optional[Path], Optional[str]]:
        """
        Return (source_path_on_disk, godot_res_path) for a referenced file.
        Either field may be None if the file is unknown.

        Path layout in the exported .zip:
            assets/<glb_filename>           for GLBs
            assets/audio/<audio_filename>   for built-in audio
            assets/user/<filename>          for user-uploaded files
        """
        # Built-in GLB
        if filename in GLB_ASSETS:
            return (
                self.builtin_glb_dir / filename,
                f"res://assets/{filename}",
            )
        # Built-in audio
        if filename in BUILTIN_AUDIO:
            return (
                self.builtin_audio_dir / filename,
                f"res://assets/audio/{filename}",
            )
        # User upload
        if filename in self.user_filenames and self.user_dir is not None:
            return (
                self.user_dir / filename,
                f"res://assets/user/{filename}",
            )
        return (None, None)

    def is_known(self, filename: Optional[str]) -> bool:
        if not filename:
            return False
        path, _ = self.resolve(filename)
        return path is not None


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _stable_id(prefix: str, key: str) -> str:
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


def _rotation_matrix(euler_deg: Vec3) -> Tuple[float, ...]:
    rx, ry, rz = (math.radians(euler_deg.x),
                  math.radians(euler_deg.y),
                  math.radians(euler_deg.z))
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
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


def _transform3d_literal(position: Vec3, rotation: Vec3, scale: Vec3) -> str:
    m = _rotation_matrix(rotation)
    bxx, bxy, bxz = m[0] * scale.x, m[1] * scale.y, m[2] * scale.z
    byx, byy, byz = m[3] * scale.x, m[4] * scale.y, m[5] * scale.z
    bzx, bzy, bzz = m[6] * scale.x, m[7] * scale.y, m[8] * scale.z
    parts = [bxx, byx, bzx,
             bxy, byy, bzy,
             bxz, byz, bzz,
             position.x, position.y, position.z]
    parts_str = ", ".join(f"{round(p, 6)}" for p in parts)
    return f"Transform3D({parts_str})"


def _transform2d_literal(position: Vec3, rotation: Vec3, scale: Vec3) -> str:
    """Godot Transform2D(xx, xy, yx, yy, ox, oy). 2D rotation = rotation.z (deg)."""
    angle = math.radians(rotation.z)
    cos_a, sin_a = math.cos(angle), math.sin(angle)
    sx, sy = scale.x or 1.0, scale.y or 1.0
    parts = [cos_a * sx, sin_a * sx,
             -sin_a * sy, cos_a * sy,
             position.x, position.y]
    parts_str = ", ".join(f"{round(p, 6)}" for p in parts)
    return f"Transform2D({parts_str})"


def _look_at_transform(eye: Vec3, target: Vec3) -> str:
    fx = target.x - eye.x
    fy = target.y - eye.y
    fz = target.z - eye.z
    flen = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
    zx, zy, zz = -fx / flen, -fy / flen, -fz / flen
    ux, uy, uz = 0.0, 1.0, 0.0
    rx = uy * zz - uz * zy
    ry = uz * zx - ux * zz
    rz = ux * zy - uy * zx
    rlen = math.sqrt(rx * rx + ry * ry + rz * rz) or 1.0
    rx, ry, rz = rx / rlen, ry / rlen, rz / rlen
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
# Mesh resource table
# ---------------------------------------------------------------------------

PRIMITIVE_TO_MESH = {
    "cube":     ("BoxMesh",      {}),
    "sphere":   ("SphereMesh",   {}),
    "plane":    ("PlaneMesh",    {"size": "Vector2(10, 10)"}),
    "capsule":  ("CapsuleMesh",  {}),
    "cylinder": ("CylinderMesh", {}),
}

# Dimension-agnostic kinds: valid in BOTH 2D and 3D scenes.
_AGNOSTIC_KINDS = {"AudioStreamPlayer"}

# Which kinds emit which Godot type. Lights/audio/particles handled separately.
_2D_KINDS = {
    "Node2D", "Sprite2D",
    "CharacterBody2D", "StaticBody2D", "RigidBody2D", "Area2D",
    "Camera2D", "AudioStreamPlayer2D", "GPUParticles2D",
} | _AGNOSTIC_KINDS
_3D_BODY_KINDS = {
    "CharacterBody3D", "StaticBody3D", "RigidBody3D", "Area3D",
}
_2D_BODY_KINDS = {"CharacterBody2D", "StaticBody2D", "RigidBody2D", "Area2D"}


def _is_2d_kind(kind: str) -> bool:
    return kind in _2D_KINDS


def _is_pure_2d_kind(kind: str) -> bool:
    """2D-only kinds -- the 3D path uses this to know when to coerce."""
    return kind in _2D_KINDS and kind not in _AGNOSTIC_KINDS


# ---------------------------------------------------------------------------
# GDScript sanitizer
# ---------------------------------------------------------------------------

def _sanitize_gd_script(src: str) -> str:
    if not src:
        return ""
    src = re.sub(r"^```[a-zA-Z0-9_+-]*\n", "", src.strip())
    src = re.sub(r"\n```$", "", src)
    src = src.replace("\r\n", "\n")
    if not src.endswith("\n"):
        src += "\n"
    return src


# ---------------------------------------------------------------------------
# Resource bookkeeping
# ---------------------------------------------------------------------------

class _ResourceTable:
    def __init__(self) -> None:
        self.sub_meshes: Dict[str, Tuple[str, dict]] = {}
        self.sub_materials: Dict[str, Material] = {}
        # textured materials: sub_id -> (Material, ext_id of texture or None)
        self.sub_textured_materials: Dict[str, Tuple[Material, Optional[str]]] = {}
        self.sub_particle_mats: Dict[str, dict] = {}
        self.ext_resources: List[Tuple[str, str, str]] = []
        self._ext_by_file: Dict[str, str] = {}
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

    def add_textured_material(self, mat: Material, tex_ext_id: Optional[str]) -> str:
        key = f"texmat:{mat.color}:{mat.metallic}:{mat.roughness}:{mat.emission}:{tex_ext_id}"
        sub_id = _stable_id("TexMaterial", key)
        if sub_id not in self.sub_textured_materials:
            self.sub_textured_materials[sub_id] = (mat, tex_ext_id)
        return sub_id

    def add_particle_material(self, color: str, lifetime: float) -> str:
        key = f"pmat:{color}:{lifetime}"
        sub_id = _stable_id("ParticleMat", key)
        if sub_id not in self.sub_particle_mats:
            self.sub_particle_mats[sub_id] = {
                "color": color,
                "lifetime": lifetime,
            }
        return sub_id

    def add_ext(self, type_: str, godot_path: str) -> str:
        if godot_path in self._ext_by_file:
            return self._ext_by_file[godot_path]
        self._ext_counter += 1
        ext_id = f"ext_{self._ext_counter}_{_stable_id('e', godot_path)}"
        self.ext_resources.append((type_, godot_path, ext_id))
        self._ext_by_file[godot_path] = ext_id
        return ext_id


# ---------------------------------------------------------------------------
# Main entry: generate_tscn(spec, registry) -> (tscn_text, scripts_dict)
# ---------------------------------------------------------------------------

def generate_tscn(spec: GameSceneSpec, registry: AssetRegistry) -> Tuple[str, Dict[str, str]]:
    if spec.dimension == "2D":
        return _generate_tscn_2d(spec, registry)
    return _generate_tscn_3d(spec, registry)


# ===========================================================================
# 3D path
# ===========================================================================

def _emit_3d_node(node: SceneNode, parent_path: str,
                  table: _ResourceTable, registry: AssetRegistry,
                  lines: List[str]) -> None:
    node_type = node.kind

    # If the LLM mistakenly used a pure-2D kind in a 3D scene, fall back to Node3D
    if _is_pure_2d_kind(node_type):
        node_type = "Node3D"

    # Decide the actual emitted Godot type for nodes with GLB assets
    emitted_type = node_type
    if node.asset in GLB_ASSETS and node_type == "MeshInstance3D":
        emitted_type = "Node3D"

    transform = _transform3d_literal(node.position, node.rotation, node.scale)
    lines.append(f'[node name="{node.name}" type="{emitted_type}" parent="{parent_path}"]')
    lines.append(f"transform = {transform}")

    # Lights
    if emitted_type in ("DirectionalLight3D", "OmniLight3D"):
        lines.append(f"light_color = {_color_literal(node.light_color)}")
        lines.append(f"light_energy = {node.light_energy}")

    # AudioStreamPlayer3D / AudioStreamPlayer
    if emitted_type in ("AudioStreamPlayer3D", "AudioStreamPlayer") and node.audio_stream:
        _, godot_path = registry.resolve(node.audio_stream)
        if godot_path:
            ext_id = table.add_ext("AudioStream", godot_path)
            lines.append(f'stream = ExtResource("{ext_id}")')
        lines.append(f"autoplay = {str(node.audio_autoplay).lower()}")
        lines.append(f"volume_db = {node.audio_volume_db}")

    # GPUParticles3D
    if emitted_type == "GPUParticles3D":
        pmat_id = table.add_particle_material(node.particles_color, node.particles_lifetime)
        lines.append(f"amount = {node.particles_amount}")
        lines.append(f"lifetime = {node.particles_lifetime}")
        lines.append(f'process_material = SubResource("{pmat_id}")')
        lines.append("emitting = true")

    # MeshInstance3D for primitives -- with optional albedo texture
    if emitted_type == "MeshInstance3D" and node.asset in PRIMITIVE_TYPES:
        mesh_id = table.add_primitive_mesh(node.asset)
        if node.texture:
            _, tex_path = registry.resolve(node.texture)
            tex_ext = table.add_ext("Texture2D", tex_path) if tex_path else None
            mat_id = table.add_textured_material(node.material, tex_ext)
        else:
            mat_id = table.add_material(node.material)
        lines.append(f'mesh = SubResource("{mesh_id}")')
        lines.append(f'material_override = SubResource("{mat_id}")')

    # Script
    if node.script and node.script.strip():
        ext_id = table.add_ext("Script", f"res://scripts/{node.id}.gd")
        lines.append(f'script = ExtResource("{ext_id}")')

    lines.append("")

    # Auto-add MeshInstance3D child for physics-body primitives (with optional albedo texture)
    if emitted_type in _3D_BODY_KINDS and node.asset in PRIMITIVE_TYPES:
        mesh_id = table.add_primitive_mesh(node.asset)
        if node.texture:
            _, tex_path = registry.resolve(node.texture)
            tex_ext = table.add_ext("Texture2D", tex_path) if tex_path else None
            mat_id = table.add_textured_material(node.material, tex_ext)
        else:
            mat_id = table.add_material(node.material)
        child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
        lines.append(f'[node name="Mesh" type="MeshInstance3D" parent="{child_path}"]')
        lines.append(f'mesh = SubResource("{mesh_id}")')
        lines.append(f'material_override = SubResource("{mat_id}")')
        lines.append("")

    # Inject the GLB instance child
    if node.asset in GLB_ASSETS:
        _, godot_path = registry.resolve(node.asset)
        if godot_path:
            ext_id = table.add_ext("PackedScene", godot_path)
            child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
            lines.append(
                f'[node name="{node.name}_Model" parent="{child_path}" '
                f'instance=ExtResource("{ext_id}")]'
            )
            lines.append("")

    # Recurse
    child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
    for child in node.children:
        _emit_3d_node(child, child_path, table, registry, lines)


def _generate_tscn_3d(spec: GameSceneSpec, registry: AssetRegistry) -> Tuple[str, Dict[str, str]]:
    table = _ResourceTable()
    scripts: Dict[str, str] = {}

    # Pre-collect scripts from the tree
    def collect_scripts(n: SceneNode) -> None:
        if n.script and n.script.strip():
            scripts[f"{n.id}.gd"] = _sanitize_gd_script(n.script)
        for c in n.children:
            collect_scripts(c)
    for n in spec.nodes:
        collect_scripts(n)

    body: List[str] = []

    # Root + WorldEnvironment + Camera
    body.append(f'[node name="{spec.scene_name}" type="Node3D"]')
    body.append("")

    env_id = _stable_id("Env", f"env:{spec.environment.sky_color}:{spec.environment.ambient_color}")
    body.append('[node name="WorldEnvironment" type="WorldEnvironment" parent="."]')
    body.append(f'environment = SubResource("{env_id}")')
    body.append("")

    cam_transform = _look_at_transform(spec.camera.position, spec.camera.look_at)
    body.append('[node name="Camera3D" type="Camera3D" parent="."]')
    body.append(f"transform = {cam_transform}")
    body.append("current = true")
    body.append("")

    for n in spec.nodes:
        _emit_3d_node(n, ".", table, registry, body)

    # Header
    header = _build_header_3d(spec, table, env_id)
    return "\n".join(header + body) + "\n", scripts


def _build_header_3d(spec: GameSceneSpec, table: _ResourceTable, env_id: str) -> List[str]:
    load_steps = (
        len(table.ext_resources)
        + len(table.sub_meshes)
        + len(table.sub_materials)
        + len(table.sub_textured_materials)
        + len(table.sub_particle_mats)
        + 2
    )
    out: List[str] = [f"[gd_scene load_steps={load_steps} format=3]", ""]
    for t, path, ext_id in table.ext_resources:
        out.append(f'[ext_resource type="{t}" path="{path}" id="{ext_id}"]')
    if table.ext_resources:
        out.append("")
    for sub_id, (mesh_type, props) in table.sub_meshes.items():
        out.append(f'[sub_resource type="{mesh_type}" id="{sub_id}"]')
        for k, v in props.items():
            out.append(f"{k} = {v}")
        out.append("")
    for sub_id, mat in table.sub_materials.items():
        out.append(f'[sub_resource type="StandardMaterial3D" id="{sub_id}"]')
        out.append(f"albedo_color = {_color_literal(mat.color)}")
        out.append(f"metallic = {mat.metallic}")
        out.append(f"roughness = {mat.roughness}")
        if mat.emission:
            out.append("emission_enabled = true")
            out.append(f"emission = {_color_literal(mat.emission)}")
        out.append("")
    for sub_id, (mat, tex_ext_id) in table.sub_textured_materials.items():
        out.append(f'[sub_resource type="StandardMaterial3D" id="{sub_id}"]')
        out.append(f"albedo_color = {_color_literal(mat.color)}")
        if tex_ext_id is not None:
            out.append(f'albedo_texture = ExtResource("{tex_ext_id}")')
        out.append(f"metallic = {mat.metallic}")
        out.append(f"roughness = {mat.roughness}")
        if mat.emission:
            out.append("emission_enabled = true")
            out.append(f"emission = {_color_literal(mat.emission)}")
        out.append("")
    for sub_id, pm in table.sub_particle_mats.items():
        out.append(f'[sub_resource type="ParticleProcessMaterial" id="{sub_id}"]')
        out.append(f"color = {_color_literal(pm['color'])}")
        out.append("gravity = Vector3(0, -3, 0)")
        out.append("initial_velocity_min = 1.0")
        out.append("initial_velocity_max = 3.0")
        out.append("")
    out.append(f'[sub_resource type="Environment" id="{env_id}"]')
    out.append("background_mode = 1")
    out.append(f"background_color = {_color_literal(spec.environment.sky_color)}")
    out.append("ambient_light_source = 2")
    out.append(f"ambient_light_color = {_color_literal(spec.environment.ambient_color)}")
    out.append(f"ambient_light_energy = {spec.environment.ambient_energy}")
    out.append("")
    return out


# ===========================================================================
# 2D path
# ===========================================================================

def _emit_2d_node(node: SceneNode, parent_path: str,
                  table: _ResourceTable, registry: AssetRegistry,
                  lines: List[str]) -> None:
    node_type = node.kind
    # If LLM emitted a 3D kind in a 2D scene, coerce to Node2D
    if not _is_2d_kind(node_type):
        node_type = "Node2D"

    transform = _transform2d_literal(node.position, node.rotation, node.scale)
    lines.append(f'[node name="{node.name}" type="{node_type}" parent="{parent_path}"]')
    lines.append(f"transform = {transform}")

    # Sprite2D texture
    if node_type == "Sprite2D" and node.texture:
        _, godot_path = registry.resolve(node.texture)
        if godot_path:
            ext_id = table.add_ext("Texture2D", godot_path)
            lines.append(f'texture = ExtResource("{ext_id}")')
        lines.append(f"modulate = {_color_literal(node.material.color if node.material else '#ffffff')}")

    # Camera2D
    if node_type == "Camera2D":
        lines.append("zoom = Vector2(1, 1)")
        lines.append("enabled = true")

    # Audio (AudioStreamPlayer or AudioStreamPlayer2D)
    if node_type in ("AudioStreamPlayer2D", "AudioStreamPlayer") and node.audio_stream:
        _, godot_path = registry.resolve(node.audio_stream)
        if godot_path:
            ext_id = table.add_ext("AudioStream", godot_path)
            lines.append(f'stream = ExtResource("{ext_id}")')
        lines.append(f"autoplay = {str(node.audio_autoplay).lower()}")
        lines.append(f"volume_db = {node.audio_volume_db}")

    # Particles
    if node_type == "GPUParticles2D":
        pmat_id = table.add_particle_material(node.particles_color, node.particles_lifetime)
        lines.append(f"amount = {node.particles_amount}")
        lines.append(f"lifetime = {node.particles_lifetime}")
        lines.append(f'process_material = SubResource("{pmat_id}")')
        lines.append("emitting = true")

    # Script
    if node.script and node.script.strip():
        ext_id = table.add_ext("Script", f"res://scripts/{node.id}.gd")
        lines.append(f'script = ExtResource("{ext_id}")')

    lines.append("")

    # For 2D body kinds (Character/Static/Rigid/Area Body 2D) with a texture,
    # auto-add a Sprite2D + CollisionShape2D child.
    if node_type in _2D_BODY_KINDS and node.texture:
        _, godot_path = registry.resolve(node.texture)
        child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
        if godot_path:
            ext_id = table.add_ext("Texture2D", godot_path)
            lines.append(f'[node name="Sprite" type="Sprite2D" parent="{child_path}"]')
            lines.append(f'texture = ExtResource("{ext_id}")')
            lines.append("")

    # Recurse
    child_path = node.name if parent_path == "." else f"{parent_path}/{node.name}"
    for child in node.children:
        _emit_2d_node(child, child_path, table, registry, lines)


def _generate_tscn_2d(spec: GameSceneSpec, registry: AssetRegistry) -> Tuple[str, Dict[str, str]]:
    table = _ResourceTable()
    scripts: Dict[str, str] = {}

    def collect_scripts(n: SceneNode) -> None:
        if n.script and n.script.strip():
            scripts[f"{n.id}.gd"] = _sanitize_gd_script(n.script)
        for c in n.children:
            collect_scripts(c)
    for n in spec.nodes:
        collect_scripts(n)

    body: List[str] = []
    body.append(f'[node name="{spec.scene_name}" type="Node2D"]')
    body.append("")

    # If no Camera2D node was provided by the LLM, inject a default one
    has_camera = any(n.kind == "Camera2D" for n in spec.nodes)
    if not has_camera:
        body.append('[node name="Camera2D" type="Camera2D" parent="."]')
        body.append("position = Vector2(0, 0)")
        body.append("enabled = true")
        body.append("zoom = Vector2(1, 1)")
        body.append("")

    # If a sky color was provided, render a background ColorRect that fills
    # the visible area. This avoids the export looking pitch black on first
    # open in Godot.
    body.append('[node name="Background" type="ColorRect" parent="."]')
    body.append("offset_left = -640")
    body.append("offset_top = -360")
    body.append("offset_right = 640")
    body.append("offset_bottom = 360")
    body.append(f"color = {_color_literal(spec.environment.sky_color)}")
    body.append("")

    for n in spec.nodes:
        _emit_2d_node(n, ".", table, registry, body)

    header = _build_header_2d(table)
    return "\n".join(header + body) + "\n", scripts


def _build_header_2d(table: _ResourceTable) -> List[str]:
    load_steps = (
        len(table.ext_resources)
        + len(table.sub_meshes)
        + len(table.sub_materials)
        + len(table.sub_particle_mats)
        + 2
    )
    out: List[str] = [f"[gd_scene load_steps={load_steps} format=3]", ""]
    for t, path, ext_id in table.ext_resources:
        out.append(f'[ext_resource type="{t}" path="{path}" id="{ext_id}"]')
    if table.ext_resources:
        out.append("")
    for sub_id, pm in table.sub_particle_mats.items():
        out.append(f'[sub_resource type="ParticleProcessMaterial" id="{sub_id}"]')
        out.append(f"color = {_color_literal(pm['color'])}")
        out.append("gravity = Vector3(0, 98, 0)")
        out.append("initial_velocity_min = 50.0")
        out.append("initial_velocity_max = 150.0")
        out.append("")
    return out


# ---------------------------------------------------------------------------
# project.godot
# ---------------------------------------------------------------------------

# project.godot generation lives in `deploy.py` now -- the translator only
# emits scene `.tscn` text and GDScript file contents.


def generate_default_gd_template(spec: GameSceneSpec) -> str:
    root_type = "Node2D" if spec.dimension == "2D" else "Node3D"
    return (
        "# Auto-generated by AI GameForge\n"
        f"# Scene: {spec.scene_name}  (dimension: {spec.dimension})\n"
        f"# Description: {spec.description or '(no description)'}\n"
        f"extends {root_type}\n\n"
        "func _ready():\n"
        '\tprint("AI GameForge scene loaded.")\n'
    )
