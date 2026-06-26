"""
LLM orchestration: calls Claude Sonnet via Emergent's universal key with a
strict system prompt that forces the model to return ONLY a valid
GameSceneSpec JSON object. The output is then parsed, sanitized, and
validated against our Pydantic schema before reaching the translator.
"""

from __future__ import annotations
import json
import logging
import os
import re
from typing import Tuple

from emergentintegrations.llm.chat import LlmChat, UserMessage

from godot_generator.schema import (
    GameSceneSpec,
    PRIMITIVE_TYPES,
    GLB_ASSETS,
    validate_spec,
)

logger = logging.getLogger(__name__)

EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")

SYSTEM_PROMPT = f"""You are AI GameForge, an expert Godot 4 game designer.

Your ONLY job is to translate the user's natural-language game-scene request
into a single JSON object that exactly matches the GameSceneSpec schema below.
You MUST NOT output anything else - no markdown fences, no prose, no
explanations, no preamble. Output ONLY the JSON object.

# GameSceneSpec schema (v1.0)

{{
  "schema_version": "1.0",
  "project_name": "<short PascalCase project name, no spaces>",
  "scene_name": "<short PascalCase scene name, no spaces, e.g. Main>",
  "description": "<1-2 sentence description>",
  "environment": {{
    "sky_color":     "<#rrggbb>",
    "ambient_color": "<#rrggbb>",
    "ambient_energy": <number 0..2>
  }},
  "camera": {{
    "position": {{"x": <num>, "y": <num>, "z": <num>}},
    "look_at":  {{"x": <num>, "y": <num>, "z": <num>}}
  }},
  "nodes": [
    {{
      "id":   "<unique snake_case id>",
      "name": "<PascalCase name>",
      "kind": "<one of: MeshInstance3D | CharacterBody3D | StaticBody3D | RigidBody3D | Area3D | Camera3D | DirectionalLight3D | OmniLight3D | Node3D>",
      "asset": "<one of: {sorted(PRIMITIVE_TYPES)} OR one of: {sorted(GLB_ASSETS)} OR null>",
      "position": {{"x": <num>, "y": <num>, "z": <num>}},
      "rotation": {{"x": <num>, "y": <num>, "z": <num>}},
      "scale":    {{"x": <num>, "y": <num>, "z": <num>}},
      "material": {{
        "color":     "<#rrggbb>",
        "metallic":  <0..1>,
        "roughness": <0..1>,
        "emission":  "<#rrggbb or null>"
      }},
      "script": "<optional GDScript source string, or null>",
      "children": [<same node shape, recursive>],
      "light_color":  "<#rrggbb>",
      "light_energy": <number>
    }}
  ]
}}

# Rules

1. Always include a ground/floor (StaticBody3D with asset "plane"), a key
   light (DirectionalLight3D), and at least one gameplay node.
2. Choose `kind` according to physics needs:
     - player or moving actor      -> CharacterBody3D
     - static scenery / ground     -> StaticBody3D
     - dynamic objects / enemies   -> RigidBody3D (if requested) else CharacterBody3D
     - decoration only             -> MeshInstance3D or Node3D
3. `asset` MUST be either null, a primitive from {sorted(PRIMITIVE_TYPES)},
   or a GLB from {sorted(GLB_ASSETS)}. Never invent new asset names.
4. Use hex colors like "#3498db" (always 7 chars).
5. Place the camera so the whole scene is visible (typical: y=4..8, z=8..14,
   looking at the player or scene origin).
6. For scripts, use real working GDScript (Godot 4 syntax). Keep them short
   (under ~30 lines) and idiomatic.
7. Use tabs for GDScript indentation, never spaces.
8. Coordinates use Y as up. Ground plane should be at y=0; place objects
   slightly above (y >= 0.5) so they don't intersect the ground.
9. Names and ids must use only [A-Za-z0-9_-].
10. Output ONLY the JSON object. No prose. No code fences. No trailing text.
"""


def _strip_code_fences(text: str) -> str:
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*\n(.*)\n```$", t, re.DOTALL)
    if m:
        return m.group(1).strip()
    return t


def _extract_json_object(text: str) -> str:
    start = text.find("{")
    if start == -1:
        return text
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return text[start:]


async def generate_scene_spec(prompt: str, session_id: str) -> Tuple[GameSceneSpec, dict]:
    if not EMERGENT_LLM_KEY:
        raise RuntimeError("EMERGENT_LLM_KEY is not configured on the backend.")

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=session_id,
        system_message=SYSTEM_PROMPT,
    ).with_model("anthropic", "claude-sonnet-4-6")

    user_msg = UserMessage(text=prompt.strip() or "Build a small 3D test scene.")

    raw = await chat.send_message(user_msg)
    if not isinstance(raw, str):
        raw = str(raw)

    cleaned = _strip_code_fences(raw)
    cleaned = _extract_json_object(cleaned)

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as e:
        logger.warning("LLM JSON parse failed: %s\nraw=%s", e, raw[:500])
        raise ValueError(f"LLM returned invalid JSON: {e}") from e

    try:
        spec = validate_spec(payload)
    except Exception as e:
        logger.warning("LLM JSON schema validation failed: %s\npayload=%s", e, payload)
        raise ValueError(f"LLM JSON failed schema validation: {e}") from e

    return spec, payload
