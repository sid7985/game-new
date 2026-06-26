# AI GameForge - Product Requirements Document

_Last updated: 2026-02-26 (fork iteration 4)_

## Original Problem Statement

Build "AI GameForge" — a web-based AI Scene Builder for Godot 4. Users type
a natural-language game-scene prompt, an AI (Claude Sonnet) returns a strict
`GameSceneSpec` JSON, a React Three Fiber 3D viewport renders it instantly,
and users can export the scene as a downloadable Godot 4 project zip
(`.tscn` + `.gd` + `project.godot`) OR push directly to GitHub.

Positioned as "Cursor for 3D Game Development" — bridging high-level
prompt-to-game tools (Rosebud AI) and professional engines (Godot/Unity).

## Architecture (golden rule)

**The AI never writes raw Godot text.** Claude only emits a strict JSON
`GameSceneSpec`. A deterministic, hand-coded Python translator converts that
JSON into valid Godot 4 `.tscn` + `.gd` files.

```
User prompt ──► Claude Sonnet ──► GameSceneSpec JSON
                                       │
                          (Pydantic strict validation)
                                       │
                                       ▼
                       Deterministic Python translator
                                       │
                          ┌────────────┴────────────┐
                          ▼                         ▼
                  React Three Fiber          Godot 4 project
                   (live preview)              .zip + GitHub push
```

## Tech Stack

- **Frontend**: React 18.3 + Tailwind + `@react-three/fiber` + `@react-three/drei`
- **Backend**: FastAPI (Python 3.11) + PyGithub
- **Database**: MongoDB (motor)
- **Auth**: Emergent-managed Google OAuth
- **LLM**: Claude Sonnet 4.6 via Emergent Universal Key (`emergentintegrations`)
- **Image gen**: Gemini Nano Banana (`gemini-3.1-flash-image-preview`) via Emergent Universal Key

## Core MVP Requirements — DELIVERED

| # | Feature | Status |
|---|---|---|
| 1 | Strict Pydantic `GameSceneSpec` schema with null-tolerance | ✅ |
| 2 | Deterministic JSON → Godot 4 `.tscn` translator + GDScript output | ✅ |
| 3 | Downloadable Godot project zip with `export_presets.cfg` | ✅ |
| 4 | Emergent Google OAuth (session_id ↔ session_token cookie) | ✅ |
| 5 | Project CRUD per user | ✅ |
| 6 | `POST /api/generate-scene` calling Claude Sonnet 4.6 | ✅ |
| 7 | `POST /api/export/{project_id}` streams the zip | ✅ |
| 8 | R3F viewport (2D Ortho + 3D Perspective) with OrbitControls | ✅ |
| 9 | Three-pane workspace (Library + Hierarchy / Viewport / Chat) | ✅ |
| 10 | Dashboard listing user's scenes | ✅ |
| 11 | Asset library: 5 primitives + 5 GLB starters + curated audio | ✅ |
| 12 | Multi-turn AI refinement (preserve current scene context) | ✅ |
| 13 | User asset upload (PNG/JPG/GLB/WAV/MP3) | ✅ |
| 14 | Asset Manager UI with drag-drop, preview, audio playback | ✅ |
| 15 | `ask_user` clarification protocol for ambiguous prompts | ✅ |
| 16 | AI texture/sprite generation (Gemini Nano Banana) | ✅ |
| 17 | Fetch curated CC0 assets (`/assets/fetch` against bundled catalog) | ✅ |
| 18 | GitHub Deploy: push generated Godot project to user-owned repo via PAT | ✅ |
| 19 | Auto-test suite (pytest backend + Playwright frontend) | ✅ |

## Out of scope (deferred)

- Monaco code editor with inline AI diffs
- Credits / billing / freemium UI
- Headless Godot cloud compilation to WebGL
- Real-time collaboration
- Public-internet CC0 fetching (Poly Pizza / Kenney / Freesound) — requires
  user-supplied keys for Poly Pizza & Freesound; Kenney has no public API.

## Prioritized Backlog

### P1
- **Public-internet CC0 fetching**: requires user-provided keys.
  - Poly Pizza for 3D `.glb` (needs free API key from poly.pizza settings)
  - Freesound for audio (needs free OAuth token)
  - Kenney.nl: no public API — would require curated GitHub-hosted CDN list.
- **AI Generate UX upgrade**: replace `window.prompt` with a proper modal
  (description + texture/sprite toggle + style preset selector).
- **"Open in Godot"** post-export card: deep link / drag-drop tutorial.
- **Scene-history undo**: revert to a previous spec from the chat history.
- **Inline node inspector**: click a hierarchy row to view JSON / transform.

### P2
- Multi-scene support per project.
- Code editor view for the generated GDScript with inline AI diff.
- Marketplace of community-shared scenes.
- Headless Godot WebGL build & in-browser run.
- Stripe-backed Pro tier (export volume / model upgrade).

## Implementation History

### 2026-02-26 — Fork iteration 4: GitHub Deploy + AI Texture Gen verified
- Fixed 3 frontend lint errors blocking compile (TopBar prop+import,
  GithubDeployModal unescaped apostrophe).
- Confirmed (testing agent) that GitHub deploy endpoint validates PAT
  correctly (401 on invalid PAT, no destructive push) and the modal
  surfaces errors via `[data-testid=github-deploy-error]`.
- **Critical fix**: Nano Banana model id corrected from
  `gemini-2.5-flash-image-preview` → `gemini-3.1-flash-image-preview`
  (per emergentintegrations Feb 2026 playbook). End-to-end texture
  generation verified — 1.3 MB PNG saved to disk + registered in DB.
- Hardened AssetManager error rendering: non-JSON 5xx now shows
  "AI generation temporarily unavailable" instead of raw Cloudflare HTML.

### 2026-01-26 → 2026-02 — Earlier iterations 1-3
- Iteration 1: MVP shipped (translator + chat + R3F viewport + ZIP export).
- Iteration 2: Multi-turn refinement, real CC0 GLB models, audio assets,
  Sprite2D 2D pipeline, asset upload, AssetManager UI.
- Iteration 3: `ask_user` protocol, user_assets pipeline, `export_presets.cfg`
  multi-OS export, pytest validation suite.
- Iteration 4 (this session): GitHub deploy + AI texture gen polished.

## Known issues / carryovers

- Path-traversal upload rejection edge case (carryover from iteration 3) —
  user_assets endpoint rejects `../` but error mapping is generic.
- Node-level `texture` field is not yet honored in 3D `.tscn` export
  (only `material.color` is applied to StandardMaterial3D).
- `test_iteration2.test_turn2_preserves_non_targeted_nodes` is flaky due
  to LLM non-determinism (Claude sometimes returns grey instead of orange
  for "bright orange enemy"). Not a code defect.

## Future / Wow ideas

- **One-click WebGL play** — once Godot headless export is on, embed an
  in-page preview so users see their game running, not just a 3D viewport.
- **Game-of-the-day** — surface community scenes on the dashboard to drive
  retention and inspiration.
- **Prompt-to-game-loop** — have Claude not just place nodes but write the
  player controller + camera follow + win condition.
