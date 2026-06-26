# AI GameForge - Product Requirements Document

_Last updated: 2026-01-26_

## Original Problem Statement

Build "AI GameForge" — a web-based AI Scene Builder for Godot 4. Users type
a natural-language game-scene prompt, an AI (Claude Sonnet) returns a strict
`GameSceneSpec` JSON, a React Three Fiber 3D viewport renders it instantly,
and users can export the scene as a downloadable Godot 4 project zip
(`.tscn` + `.gd` + `project.godot`).

Positioned as "Cursor for 3D Game Development" — bridging high-level
prompt-to-game tools (Rosebud AI) and professional engines (Godot/Unity).

## Architecture (golden rule)

**The AI never writes raw Godot text.** Claude only emits a strict JSON
`GameSceneSpec`. A deterministic, hand-coded Python translator converts that
JSON into valid Godot 4 `.tscn` + `.gd` files. This pipeline was built and
validated first, before any other layer.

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
                   (live preview)              (downloadable .zip)
```

## Tech Stack

- **Frontend**: React 18.3 + Tailwind + `@react-three/fiber` + `@react-three/drei`
- **Backend**: FastAPI (Python 3.11)
- **Database**: MongoDB (motor)
- **Auth**: Emergent-managed Google OAuth
- **LLM**: Claude Sonnet 4.6 via Emergent Universal Key (`emergentintegrations`)

## User Personas

1. **Indie game developer** — uses AI GameForge to scaffold scenes in
   minutes, then opens the exported project in Godot 4 for refinement.
2. **Game-jam creator** — needs a working prototype scene fast; the
   prompt-driven workflow shortens hours of setup to a single sentence.
3. **Educator / hobbyist** — uses GameForge to teach Godot concepts via
   visual examples generated from natural language.

## Core MVP Requirements (Phase 1) — DELIVERED 2026-01-26

| # | Feature                                                           | Status |
|---|-------------------------------------------------------------------|--------|
| 1 | Strict Pydantic `GameSceneSpec` schema with null-tolerance        | ✅ |
| 2 | Deterministic JSON → Godot 4 `.tscn` translator + GDScript output | ✅ |
| 3 | Downloadable Godot project zip (`project.godot`, `Main.tscn`, scripts, README, assets) | ✅ |
| 4 | Emergent Google OAuth (session_id ↔ session_token cookie)         | ✅ |
| 5 | Project CRUD (`/api/projects`) per user                           | ✅ |
| 6 | `POST /api/generate-scene` calling Claude Sonnet 4.6              | ✅ |
| 7 | `POST /api/export/{project_id}` streams the zip                   | ✅ |
| 8 | React Three Fiber viewport with OrbitControls                     | ✅ |
| 9 | Three-pane workspace (Asset Library + Hierarchy / Viewport / Chat)| ✅ |
| 10 | Dashboard listing user's scenes                                  | ✅ |
| 11 | Asset library: 5 primitives + 5 GLB starter placeholders         | ✅ |
| 12 | Auto-test suite (15 backend + Playwright frontend)                | ✅ |

### Verified end-to-end
- Backend tests: 15/15 pass (`/app/backend/tests/backend_test.py`)
- Frontend Playwright: all 10 forge-workspace testids mount; chat → AI →
  hierarchy update → export download all verified.
- Standalone translator test: `python backend/godot_generator/test_pipeline.py`
  passes all 22 assertions.

## Out of scope (explicitly deferred)

- Monaco code editor with inline AI diffs
- Credits / billing / freemium UI
- Headless Godot cloud compilation to WebGL
- Custom GLB upload / asset import
- Real-time collaboration

## Prioritized Backlog

### P0 (next session)
- Replace the placeholder GLB stand-ins with real CC0 GLB models
  (`robot.glb`, `coin.glb`, `tree.glb`, `barrel.glb`, `crate.glb`).
- Multi-turn chat refinement: have the LLM honor the prior scene as
  context so prompts like "make the enemy taller" work.

### P1
- "Open in Godot" — generate a deep link / drag-and-drop tutorial card
  after export.
- Scene-history undo (revert to a previous spec from the chat history).
- Inline node inspector (click a hierarchy row to view JSON / transform).
- Multi-scene support per project.

### P2
- Code editor view for the generated GDScript with inline AI diff.
- Marketplace of community-shared scenes.
- Headless Godot WebGL build & in-browser run.
- Stripe-backed Pro tier (export volume / model upgrade).

## Implementation History

### 2026-01-26 — MVP shipped
- Built and validated `godot_generator/` translator before any HTTP layer.
- FastAPI routers: `auth.py`, `projects.py`.
- React frontend: Login → Dashboard → ForgeWorkspace.
- Hardened Pydantic schema against LLM-emitted nulls.
- Iterative scene rendering (no recursive React component) to avoid Babel
  traversal stack overflows.
- React downgraded to 18.3.1 for fiber 8.x compatibility.
- Chat form bottom-padded to clear the preview badge.

## Future / Wow ideas

- **One-click WebGL play** — once Godot headless export is on, embed an
  in-page preview so users see their game running, not just a 3D viewport.
- **Game-of-the-day** — surface community scenes on the dashboard to drive
  retention and inspiration.
- **Prompt-to-game-loop** — have Claude not just place nodes but write the
  player controller + camera follow + win condition.
