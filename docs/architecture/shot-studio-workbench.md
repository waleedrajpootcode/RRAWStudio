# RRAW Studio - Shot Studio & 2.5D Workbench Architecture

## Production Hierarchy

RRAW Studio organizes creative production in a top-down hierarchy:

    Project
      -> Episode
        -> Chapter
          -> Scene
            -> Shot
              -> ShotLayer (bound to Project Asset)

- **Routes (`apps/web/src/app/AppShell.tsx`)**: `/projects/:projectId/shots` (and `/shots` via stored `rraw.activeProjectId`).
- **Workspace Entry (`apps/web/src/pages/ProjectWorkspacePage.tsx`)**: Opens Shot Studio directly from the `Shots` module card.

## Workbench Layout (`apps/web/src/pages/ShotStudioPage.tsx`)

Shot Studio provides a desktop-first production workbench designed for `1440px+`, `1280px`, and `1024px` viewports:

1. **Compact Header**: Displays active Project, `Episode / Chapter / Scene` breadcrumb, active Shot code/title/status, unsaved-change indicator, `+ New Shot`, and `Save Shot` / `Create Shot`.
2. **Production Navigator (Left)**: Collapsible `Episode -> Chapter -> Scene -> Shot` hierarchy tree plus concise Scene Intent context.
3. **2.5D Composition Stage (Center - `apps/web/src/components/CompositionStage25D.tsx`)**:
   - 16:9 viewport rendering visible `ShotLayer` entries sorted ascending by `z_order`.
   - Applies CSS transforms (`x`, `y`, `scale`, `rotation`, `opacity`) scaled proportionally to the viewport width.
   - Supports click-to-select, pointer drag-to-reposition (`x`/`y`), safe-area/rule-of-thirds guides, and a lightweight hover `Parallax` depth preview.
   - Displays browser-safe asset previews when available or structured plane placeholders (`background`, `midground`, `character`, `foreground`, `overlay`) with missing-source warnings, plus explicit loading, empty, and error states.
4. **Shot Inspector (Right)**: Independently scrollable accordion sections (`Identity`, `Camera & Composition`, `Performance`, `Visual & 2.5D Depth Cues`, `Audio`, `Render Settings`) mapped directly to `Shot` / `ShotDraft` (`apps/web/src/api/shots.ts`).
5. **Bottom Production Tray (`ASSETS` / `LAYERS` / `COMPOSITION`)**: Keeps tab panels mounted via `hidden` so switching tabs preserves filters, search, and picker state without duplicate API requests.

## Shot / Layer / Asset Synchronization

- **Single Source of Truth**: `ShotStudioPage` owns `shotLayers`, `projectAssets`, and `selectedLayerId`, passing synchronized state and CRUD callbacks to both `CompositionStage25D` and `ShotLayerStackPanel`.
- **Shot Switching**: Changing scenes or shots clears previous `shotLayers` and `selectedLayerId` immediately before fetching the next shot's layers, preventing stale layer flashes; async effects use cancellation guards.
- **Asset Library (`apps/web/src/components/AssetLibraryPanel.tsx`, `apps/web/src/api/assets.ts`)**: Local-first `source_path` import, search/filter controls, metadata editing, missing-file status indicators, `onAssetMutated` sync, and `+ Stage in Shot` handoff into the Layer Stack.
- **Layer Stack (`apps/web/src/components/ShotLayerStackPanel.tsx`, `apps/web/src/api/shotLayers.ts`)**: Z-order depth stack, visibility toggles, `x`/`y`/`scale`/`rotation`/`opacity`/`parallax`/`z_order`/`layer_plane` editing, `Reset` transform action, and layer add/remove persisted via backend endpoints.

## Current Scope Boundary (50% Workbench Checkpoint)

This workbench establishes the shot composition and layer staging foundation. Timeline/keyframes, camera animation curves, and FFmpeg video rendering belong to subsequent milestones.

## Verified G3 & Long-Form Proof (2026-12-31)
- Active server: `http://127.0.0.1:8001` (60 OpenAPI routes), SQLite `PRAGMA integrity_check` ok on `storage\rraw.sqlite3` and `storage\rraw_studio.db`.
- 20-minute proof: `storage\renders\proof_20m\rraw_20min_proof.mp4` (120x10s chunked concat, `h264` + `aac`, `1200.064s`, FFmpeg validation exit `0`).
- Readiness contract: `GET /api/m90/readiness/{shot_id}` returns `200` with `blockers: [{"code": "SHOT_NOT_FOUND", ...}]` when missing; legacy `rnd_262975faf422` and 3 stub 8 B PNGs left untouched.
