"""
LLM orchestration: calls Claude Sonnet via Emergent's universal key with a
strict system prompt that forces the model to return either a valid
GameSceneSpec JSON object OR an `ask_user` JSON object.

The output is parsed, sanitized, and validated against our Pydantic
schema before reaching the translator.
"""

from __future__ import annotations
import json
import logging
import os
import re
from typing import List, Optional, Tuple, Union

from emergentintegrations.llm.chat import LlmChat, UserMessage

from godot_generator.schema import (
    AskUserResponse,
    GameSceneSpec,
    PRIMITIVE_TYPES,
    GLB_ASSETS,
    BUILTIN_AUDIO,
    parse_llm_payload,
)

logger = logging.getLogger(__name__)

EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY", "")


def _system_prompt(user_asset_lines: str) -> str:
    return f"""You are AI GameForge, an expert Godot 4 game designer.

Your ONLY job is to translate the user's natural-language game request into
exactly ONE JSON object. You MUST NOT output anything else - no markdown
fences, no prose, no explanations, no preamble.

You may return EITHER:
  (A) A complete GameSceneSpec (the scene), OR
  (B) An `ask_user` clarification object (described below).

# (B) When to use ask_user instead of a scene

If the user's instruction conflicts with the available assets or with engine
capabilities (e.g. trying to use a .wav file as a visual texture, a .png as
a 3D mesh, an asset that wasn't uploaded, mixing 2D nodes into a 3D scene
when ambiguous, etc.), you MUST NOT guess. Return EXACTLY:

  {{ "action": "ask_user", "question": "<one specific question, <=200 chars>" }}

Examples that warrant ask_user:
  - User: "use 'jump.wav' as the player's texture" -> ask if they meant a
    sound effect for jumping, or if they intended to upload a PNG.
  - User: "make the enemy use my model.glb" but model.glb wasn't uploaded
    -> ask if they meant one of the built-in GLBs or want to upload one.
  - User: "convert this to 2D" on a 3D scene -> ask whether to keep player /
    enemies as 2D sprites (and if so, which texture to use).

# (A) GameSceneSpec schema v1.1

{{
  "schema_version": "1.1",
  "dimension": "2D" | "3D",
  "project_name": "<short PascalCase, no spaces>",
  "scene_name":   "<short PascalCase, no spaces>",
  "description":  "<1-2 sentences>",
  "environment":  {{
    "sky_color":     "<#rrggbb>",
    "ambient_color": "<#rrggbb>",
    "ambient_energy": <0..2>
  }},
  "camera": {{
    "position": {{"x": <num>, "y": <num>, "z": <num>}},
    "look_at":  {{"x": <num>, "y": <num>, "z": <num>}}
  }},
  "nodes": [
    {{
      "id":   "<unique snake_case id>",
      "name": "<PascalCase name>",
      "kind": "<see allowed kinds below>",
      "asset":         "<primitive name OR built-in GLB OR null>",
      "texture":       "<filename of a .png/.jpg asset OR null>",
      "audio_stream":  "<filename of a .wav/.mp3 asset OR null>",
      "audio_autoplay":  <true|false>,
      "audio_volume_db": <-80..6>,
      "audio_loop":      <true|false>,
      "particles_amount":   <1..1000>,
      "particles_color":    "<#rrggbb>",
      "particles_lifetime": <0.1..10.0>,
      "position": {{"x": <num>, "y": <num>, "z": <num>}},
      "rotation": {{"x": <num>, "y": <num>, "z": <num>}},
      "scale":    {{"x": <num>, "y": <num>, "z": <num>}},
      "material": {{ "color": "<#rrggbb>", "metallic": <0..1>, "roughness": <0..1>, "emission": "<#rrggbb or null>" }},
      "script": "<GDScript source string or null>",
      "children": [<same node shape, recursive>],
      "light_color":  "<#rrggbb>",
      "light_energy": <num>
    }}
  ]
}}

# Allowed node `kind` values

3D scenes ("dimension": "3D"):
  Node3D, MeshInstance3D, CharacterBody3D, StaticBody3D, RigidBody3D,
  Area3D, Camera3D, DirectionalLight3D, OmniLight3D,
  AudioStreamPlayer, AudioStreamPlayer3D, GPUParticles3D

2D scenes ("dimension": "2D"):
  Node2D, Sprite2D, CharacterBody2D, StaticBody2D, RigidBody2D, Area2D,
  Camera2D, AudioStreamPlayer, AudioStreamPlayer2D, GPUParticles2D

# Allowed built-in assets

Primitives (3D only): {sorted(PRIMITIVE_TYPES)}
Built-in GLB models : {sorted(GLB_ASSETS)}
Built-in audio files: {sorted(BUILTIN_AUDIO)}

# User-uploaded assets

{user_asset_lines}

# Rules

1. Decide `dimension` from the user's wording:
     - "3D", "FPS", "third-person", "RPG", "3D platformer"  -> "3D"
     - "2D", "top-down shooter", "side-scroller", "platformer" (no 3D word),
       "pixel-art", "Mario-style"                            -> "2D"
   If genuinely ambiguous, choose "3D" by default.

2. For 3D scenes always include: ground (StaticBody3D + plane), a key light
   (DirectionalLight3D), and at least one gameplay node.
   For 2D scenes include: a ground (StaticBody2D at the bottom of the
   screen), at least one gameplay node, and a Camera2D centered on the
   action. 2D coordinates use pixels; the visible viewport is roughly
   1280x720 with origin at top-left (Godot's default).

3. `asset` (the geometric/visual source) MUST be one of:
     - a 3D primitive ({sorted(PRIMITIVE_TYPES)}), or
     - a built-in GLB ({sorted(GLB_ASSETS)}), or
     - null.
   Never invent new asset names. Primitives are 3D-only; in a 2D scene set
   asset to null and use `texture` instead.

4. `texture` is for 2D Sprite2D nodes and must be either:
     - a user-uploaded image filename listed above, or
     - null.
   Never invent texture filenames. If the user references an unknown one,
   return `ask_user`.

5. `audio_stream` must be either:
     - a built-in audio filename ({sorted(BUILTIN_AUDIO)}), or
     - a user-uploaded .wav/.mp3 filename listed above, or
     - null.

6. Hex colors are 7 chars like "#3498db".
7. Use tabs for GDScript indentation.
8. Names/ids must use only [A-Za-z0-9_-].
9. For refinement turns (a <CURRENT_SCENE_JSON> block is present in the
   user message), preserve every node/property the user did not ask to
   change. Reuse existing `id` values.
10. Output ONLY the JSON object. No prose. No code fences.
"""


def _format_user_asset_lines(user_assets: Optional[List[dict]]) -> str:
    if not user_assets:
        return ("(none -- the user has not uploaded any files yet. If they "
                "reference a filename that is not in the built-in lists "
                "above, return an ask_user clarification.)")
    lines = []
    for a in user_assets:
        kind = a.get("kind", "file")
        size_kb = (a.get("size") or 0) / 1024
        lines.append(f"  - {a.get('filename')}  ({kind}, ~{size_kb:.1f} KB)")
    return "\n".join(lines)


# --- LLM output sanitation ------------------------------------------------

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


LlmResult = Union[GameSceneSpec, AskUserResponse]


async def generate_scene_spec(
    prompt: str,
    session_id: str,
    current_spec: Optional[dict] = None,
    user_assets: Optional[List[dict]] = None,
) -> Tuple[LlmResult, dict]:
    """
    Call Claude. Returns either a validated GameSceneSpec or an AskUserResponse,
    plus the raw payload dict (for debugging).

    user_assets: list of {"filename": str, "kind": "image"|"audio"|"model", "size": int}
    """
    if not EMERGENT_LLM_KEY:
        raise RuntimeError("EMERGENT_LLM_KEY is not configured on the backend.")

    user_asset_lines = _format_user_asset_lines(user_assets)

    chat = LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=session_id,
        system_message=_system_prompt(user_asset_lines),
    ).with_model("anthropic", "claude-sonnet-4-6")

    instruction = prompt.strip() or "Build a small 3D test scene."
    if current_spec:
        try:
            spec_json = json.dumps(current_spec, separators=(",", ":"))
        except (TypeError, ValueError):
            spec_json = "{}"
        user_text = (
            f"User instruction: {instruction}\n\n"
            f"<CURRENT_SCENE_JSON>\n{spec_json}\n</CURRENT_SCENE_JSON>\n\n"
            "Apply the user instruction to the scene above and return the "
            "complete updated GameSceneSpec JSON object only (or an ask_user "
            "object if you need clarification)."
        )
    else:
        user_text = instruction

    raw = await chat.send_message(UserMessage(text=user_text))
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
        parsed = parse_llm_payload(payload)
    except Exception as e:
        logger.warning("LLM JSON schema validation failed: %s\npayload=%s", e, payload)
        raise ValueError(f"LLM JSON failed schema validation: {e}") from e

    return parsed, payload
