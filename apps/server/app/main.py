from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.projects import router as projects_router
from .api.universes import router as universes_router
from .api.characters import router as characters_router
from .api.stories import router as stories_router
from .api.episodes import router as episodes_router
from .api.chapters import router as chapters_router
from .api.scenes import router as scenes_router
from .api.shots import router as shots_router
from .api.assets import router as assets_router
from .api.shot_layers import router as shot_layers_router
from .api.asset_references import router as asset_references_router
from .db.migrations import initialize_database

initialize_database()

app = FastAPI(
    title="RRAW Studio API",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects_router)
app.include_router(universes_router)
app.include_router(characters_router)
app.include_router(stories_router)
app.include_router(episodes_router)
app.include_router(chapters_router)
app.include_router(scenes_router)
app.include_router(shots_router)
app.include_router(assets_router)
app.include_router(shot_layers_router)
app.include_router(asset_references_router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "rraw-studio-api",
        "version": "0.1.0",
    }


# Milestone 65 additive router mount
from .routers import milestone65 as milestone65_router
app.include_router(milestone65_router.router)

# === M90 Production Router (auto-added) ===
try:
    from .m90.router import router as m90_production_router
except Exception:
    try:
        from m90.router import router as m90_production_router
    except Exception:
        try:
            from app.m90.router import router as m90_production_router
        except Exception as _m90_err:
            print(f"[m90] router registration skipped: {_m90_err}")
            m90_production_router = None
if m90_production_router is not None:
    app.include_router(m90_production_router)
# === End M90 ===

