"""
Project packaging:
  * `build_project_files(spec, project_id, user_filenames) -> dict[str, bytes]`
    -- single source of truth for "what files should be in this project".
  * `generate_godot_project_zip(...)` wraps that into a downloadable .zip.

Layout produced:
    project.godot
    export_presets.cfg
    .gitignore
    README.md
    scenes/main.tscn
    scripts/main.gd
    scripts/<id>.gd           one per node that had a script
    assets/<glb>              only GLBs referenced by the scene
    assets/audio/<wav|mp3>    only audio referenced by the scene
    assets/user/<file>        only user uploads referenced by the scene
"""

from __future__ import annotations
import io
import zipfile
from pathlib import Path
from typing import Dict, Iterable, Optional, Set

from .schema import (
    GameSceneSpec,
    SceneNode,
    GLB_ASSETS,
    PRIMITIVE_TYPES,
)
from .translator import (
    AssetRegistry,
    generate_tscn,
    generate_default_gd_template,
)
from .deploy import (
    generate_project_godot,
    generate_export_presets,
    generate_gitignore,
    generate_readme,
)


BUILTIN_GLB_DIR = Path(__file__).parent.parent / "godot_assets"
BUILTIN_AUDIO_DIR = Path(__file__).parent.parent / "godot_assets" / "audio"
USER_ASSETS_ROOT = Path(__file__).parent.parent / "user_assets"


def _walk(node: SceneNode):
    yield node
    for c in node.children:
        yield from _walk(c)


def _collect_referenced_files(spec: GameSceneSpec) -> Set[str]:
    """Every external filename the scene references."""
    refs: Set[str] = set()
    for top in spec.nodes:
        for n in _walk(top):
            if n.asset and n.asset not in PRIMITIVE_TYPES:
                refs.add(n.asset)
            if n.texture:
                refs.add(n.texture)
            if n.audio_stream:
                refs.add(n.audio_stream)
    return refs


def _build_registry(project_id: Optional[str],
                    user_filenames: Optional[Iterable[str]]) -> AssetRegistry:
    user_dir = (USER_ASSETS_ROOT / project_id) if project_id else None
    return AssetRegistry(
        builtin_glb_dir=BUILTIN_GLB_DIR,
        builtin_audio_dir=BUILTIN_AUDIO_DIR,
        user_dir=user_dir,
        user_filenames=set(user_filenames or []),
    )


def build_project_files(
    spec: GameSceneSpec,
    project_id: Optional[str] = None,
    user_filenames: Optional[Iterable[str]] = None,
) -> Dict[str, bytes]:
    """
    Returns an ordered {arcname: bytes} dict suitable for zipping or for
    batch-pushing to GitHub. Text files are utf-8 encoded; binary files
    (referenced .glb/.wav/.png) are read verbatim.
    """
    registry = _build_registry(project_id, user_filenames)
    tscn_text, scripts = generate_tscn(spec, registry)

    files: Dict[str, bytes] = {}

    # Top-level text files
    files["project.godot"] = generate_project_godot(spec).encode("utf-8")
    files["export_presets.cfg"] = generate_export_presets(spec).encode("utf-8")
    files[".gitignore"] = generate_gitignore().encode("utf-8")
    files["README.md"] = generate_readme(
        spec.project_name, spec.description, spec.dimension
    ).encode("utf-8")

    # Scene + scripts
    files["scenes/main.tscn"] = tscn_text.encode("utf-8")
    files["scripts/main.gd"] = generate_default_gd_template(spec).encode("utf-8")
    for filename, source in scripts.items():
        files[f"scripts/{filename}"] = source.encode("utf-8")

    # Referenced binary assets
    for fname in sorted(_collect_referenced_files(spec)):
        src_path, godot_path = registry.resolve(fname)
        if not (src_path and godot_path and src_path.exists()):
            files[f"assets/missing/{fname}.MISSING.txt"] = (
                f"Asset '{fname}' was referenced by the scene but is not "
                f"available on the server. Replace this file with the "
                f"correct file before importing in Godot.\n"
            ).encode("utf-8")
            continue
        arcname = (
            godot_path[len("res://"):] if godot_path.startswith("res://") else godot_path
        )
        files[arcname] = src_path.read_bytes()

    return files


def generate_godot_project_zip(
    spec: GameSceneSpec,
    project_id: Optional[str] = None,
    user_filenames: Optional[Iterable[str]] = None,
) -> bytes:
    """Build a complete Godot 4 project as an in-memory zip."""
    files = build_project_files(spec, project_id, user_filenames)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for arcname, data in files.items():
            z.writestr(arcname, data)
    return buf.getvalue()


__all__ = [
    "BUILTIN_GLB_DIR",
    "BUILTIN_AUDIO_DIR",
    "USER_ASSETS_ROOT",
    "build_project_files",
    "generate_godot_project_zip",
]
