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

# === M100 AI Partner + Character DNA + Subtitles (additive) ===
try:
    from .routers import ai_partner as _m100_ai_partner
    app.include_router(_m100_ai_partner.router)
    from .routers import character_dna as _m100_char_dna
    app.include_router(_m100_char_dna.router)
    from .routers import subtitles as _m100_subtitles
    app.include_router(_m100_subtitles.router)
    print("[m100] AI Partner, Character DNA, Subtitles routers mounted")
    # M100_AI_PARTNER_MOUNTED
except Exception as _m100_err:
    print(f"[m100] router mount skipped: {_m100_err}")
# === End M100 ===

# === M100 G6 AI Roles (additive, safe) ===
try:
    from .routers import ai_roles as _m100_ai_roles
    app.include_router(_m100_ai_roles.router)
    print("[m100] AI Roles router mounted (10 role templates)")
    # M100_AI_ROLES_MOUNTED
except Exception as _m100_roles_err:
    print(f"[m100] ai_roles mount skipped: {_m100_roles_err}")
# === End M100 G6 ===

# === M100 G1 AI Provider Onboarding (additive, safe) ===
try:
    from .routers import ai_provider as _m100_ai_provider
    app.include_router(_m100_ai_provider.router)
    print("[m100] AI Provider Onboarding router mounted")
    # M100_AI_PROVIDER_MOUNTED
except Exception as _m100_prov_err:
    print(f"[m100] ai_provider mount skipped: {_m100_prov_err}")
# === End M100 G1 ===
