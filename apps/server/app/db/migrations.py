from .connection import get_connection


CURRENT_SCHEMA_VERSION = 9


def _migration_1(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'archived')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


def _migration_2(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS universes (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL UNIQUE,
            premise TEXT NOT NULL DEFAULT '',
            genre TEXT NOT NULL DEFAULT '',
            tone TEXT NOT NULL DEFAULT '',
            visual_style TEXT NOT NULL DEFAULT '',
            color_palette TEXT NOT NULL DEFAULT '',
            atmosphere TEXT NOT NULL DEFAULT '',
            world_rules TEXT NOT NULL DEFAULT '',
            lore TEXT NOT NULL DEFAULT '',
            timeline TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
        """
    )


def _migration_3(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS characters (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT '',
            age TEXT NOT NULL DEFAULT '',
            personality TEXT NOT NULL DEFAULT '',
            appearance TEXT NOT NULL DEFAULT '',
            hair TEXT NOT NULL DEFAULT '',
            eyes TEXT NOT NULL DEFAULT '',
            skin TEXT NOT NULL DEFAULT '',
            body TEXT NOT NULL DEFAULT '',
            clothing TEXT NOT NULL DEFAULT '',
            colors TEXT NOT NULL DEFAULT '',
            visual_style TEXT NOT NULL DEFAULT '',
            voice TEXT NOT NULL DEFAULT '',
            relationships TEXT NOT NULL DEFAULT '',
            character_arc TEXT NOT NULL DEFAULT '',
            facts TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
        """
    )


def _migration_4(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS stories (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL UNIQUE,
            concept TEXT NOT NULL DEFAULT '',
            logline TEXT NOT NULL DEFAULT '',
            theme TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            genre TEXT NOT NULL DEFAULT '',
            tone TEXT NOT NULL DEFAULT '',
            narrative_direction TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
        """
    )



def _migration_5(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS episodes (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            story_id TEXT,
            episode_number INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (project_id, episode_number),
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY (story_id) REFERENCES stories(id) ON DELETE SET NULL
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS chapters (
            id TEXT PRIMARY KEY,
            episode_id TEXT NOT NULL,
            chapter_number INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (episode_id, chapter_number),
            FOREIGN KEY (episode_id) REFERENCES episodes(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS scenes (
            id TEXT PRIMARY KEY,
            chapter_id TEXT NOT NULL,
            scene_number INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            time_of_day TEXT NOT NULL DEFAULT '',
            characters TEXT NOT NULL DEFAULT '',
            actions TEXT NOT NULL DEFAULT '',
            dialogue TEXT NOT NULL DEFAULT '',
            emotion TEXT NOT NULL DEFAULT '',
            lighting TEXT NOT NULL DEFAULT '',
            atmosphere TEXT NOT NULL DEFAULT '',
            camera_audio_intent TEXT NOT NULL DEFAULT '',
            continuity TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (chapter_id, scene_number),
            FOREIGN KEY (chapter_id) REFERENCES chapters(id) ON DELETE CASCADE
        )
        """
    )





def _migration_6(connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS shots (
            id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            shot_number INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            duration REAL NOT NULL DEFAULT 0,
            camera TEXT NOT NULL DEFAULT '',
            composition TEXT NOT NULL DEFAULT '',
            characters TEXT NOT NULL DEFAULT '',
            poses TEXT NOT NULL DEFAULT '',
            emotion TEXT NOT NULL DEFAULT '',
            dialogue TEXT NOT NULL DEFAULT '',
            background TEXT NOT NULL DEFAULT '',
            midground TEXT NOT NULL DEFAULT '',
            foreground TEXT NOT NULL DEFAULT '',
            effects TEXT NOT NULL DEFAULT '',
            lighting TEXT NOT NULL DEFAULT '',
            motion TEXT NOT NULL DEFAULT '',
            transition TEXT NOT NULL DEFAULT '',
            music TEXT NOT NULL DEFAULT '',
            sfx TEXT NOT NULL DEFAULT '',
            render_settings TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'approved')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (scene_id, shot_number),
            FOREIGN KEY (scene_id) REFERENCES scenes(id) ON DELETE CASCADE
        )
        """
    )


def _migration_7(connection) -> None:
    connection.execute(
        '''
        CREATE TABLE IF NOT EXISTS assets (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            name TEXT NOT NULL,
            original_filename TEXT,
            asset_type TEXT NOT NULL CHECK (asset_type IN ('image', 'audio', 'video')),
            file_path TEXT NOT NULL,
            mime_type TEXT,
            file_size_bytes INTEGER,
            sha256 TEXT,
            width INTEGER,
            height INTEGER,
            has_alpha INTEGER NOT NULL DEFAULT 0,
            duration_ms INTEGER,
            media_metadata_json TEXT,
            purpose TEXT CHECK (purpose IS NULL OR purpose IN
                ('background', 'midground', 'character', 'foreground',
                 'prop', 'reference', 'other')),
            source_type TEXT NOT NULL DEFAULT 'manual_import'
                CHECK (source_type IN ('manual_import', 'ai_generated', 'derived')),
            provider_id TEXT,
            model_id TEXT,
            generation_params_json TEXT,
            parent_asset_id TEXT,
            technical_status TEXT NOT NULL DEFAULT 'pending'
                CHECK (technical_status IN ('pending', 'ready', 'failed', 'missing', 'archived')),
            approval_status TEXT NOT NULL DEFAULT 'draft'
                CHECK (approval_status IN ('draft', 'approved', 'rejected')),
            error_message TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY (parent_asset_id) REFERENCES assets(id) ON DELETE SET NULL
        )
        '''
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_assets_project_id ON assets(project_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_assets_parent_asset_id ON assets(parent_asset_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_assets_asset_type ON assets(asset_type)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_assets_technical_status ON assets(technical_status)"
    )
    connection.execute(
        '''
        CREATE TABLE IF NOT EXISTS shot_layers (
            id TEXT PRIMARY KEY,
            shot_id TEXT NOT NULL,
            asset_id TEXT NOT NULL,
            layer_plane TEXT NOT NULL
                CHECK (layer_plane IN ('background', 'midground', 'character',
                                       'foreground', 'overlay')),
            z_order INTEGER NOT NULL DEFAULT 0,
            x REAL NOT NULL DEFAULT 0,
            y REAL NOT NULL DEFAULT 0,
            scale REAL NOT NULL DEFAULT 1.0,
            rotation REAL NOT NULL DEFAULT 0,
            opacity REAL NOT NULL DEFAULT 1.0,
            parallax REAL NOT NULL DEFAULT 1.0,
            visible INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (shot_id) REFERENCES shots(id) ON DELETE CASCADE,
            FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE,
            UNIQUE (shot_id, asset_id, layer_plane)
        )
        '''
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_shot_layers_shot_id ON shot_layers(shot_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_shot_layers_asset_id ON shot_layers(asset_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_shot_layers_shot_plane ON shot_layers(shot_id, layer_plane)"
    )
    connection.execute(
        '''
        CREATE TABLE IF NOT EXISTS asset_references (
            id TEXT PRIMARY KEY,
            asset_id TEXT NOT NULL,
            target_type TEXT NOT NULL
                CHECK (target_type IN ('universe', 'character', 'scene', 'shot')),
            target_id TEXT NOT NULL,
            reference_role TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
        )
        '''
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_asset_references_asset_id ON asset_references(asset_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_asset_references_target ON asset_references(target_type, target_id)"
    )




def _ensure_column(connection, table: str, column: str, definition: str) -> None:
    cols = {r[1] for r in connection.execute(f'PRAGMA table_info("{table}")').fetchall()}
    if column not in cols:
        connection.execute(f'ALTER TABLE "{table}" ADD COLUMN {column} {definition}')


def _migration_8(connection) -> None:
    _ensure_column(connection, "shots", "pipeline_stage", "TEXT NOT NULL DEFAULT 'draft'")
    connection.execute("UPDATE shots SET pipeline_stage = 'approved' WHERE status = 'approved' AND pipeline_stage = 'draft'")
    if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audio_tracks'").fetchone():
        _ensure_column(connection, "audio_tracks", "track_role", "TEXT NOT NULL DEFAULT 'dialogue'")
        _ensure_column(connection, "audio_tracks", "duration_sec", "REAL")
    if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='render_jobs'").fetchone():
        _ensure_column(connection, "render_jobs", "plan_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(connection, "render_jobs", "ffmpeg_status", "TEXT NOT NULL DEFAULT 'unknown'")


def _migration_9(connection) -> None:
    existing = {r[1] for r in connection.execute("PRAGMA table_info(characters)")}
    new_cols = [
        ("canonical_prompt", "TEXT NOT NULL DEFAULT ''"),
        ("negative_prompt", "TEXT NOT NULL DEFAULT ''"),
        ("consistency_instructions", "TEXT NOT NULL DEFAULT ''"),
        ("emotions", "TEXT NOT NULL DEFAULT ''"),
        ("speech_style", "TEXT NOT NULL DEFAULT ''"),
        ("\"references\"", "TEXT NOT NULL DEFAULT ''"),
        ("abilities", "TEXT NOT NULL DEFAULT ''"),
        ("weaknesses", "TEXT NOT NULL DEFAULT ''"),
        ("accessories", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col, typ in new_cols:
        if col not in existing:
            connection.execute(f"ALTER TABLE characters ADD COLUMN {col} {typ}")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS ai_conversations (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            context_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS story_memory (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            episode_id TEXT,
            kind TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            key_events TEXT NOT NULL DEFAULT '',
            conflicts TEXT NOT NULL DEFAULT '',
            twists TEXT NOT NULL DEFAULT '',
            themes TEXT NOT NULL DEFAULT '',
            characters_involved TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS production_memory (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            key TEXT NOT NULL,
            value_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, kind, key)
        )
    """)


def initialize_database() -> None:
    connection = get_connection()

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )

    current_version = connection.execute(
        "SELECT COALESCE(MAX(version), 0) FROM schema_version"
    ).fetchone()[0]

    from datetime import datetime, timezone

    if current_version < 1:
        _migration_1(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (1, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 1

    if current_version < 2:
        _migration_2(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (2, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 2

    if current_version < 3:
        _migration_3(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (3, datetime.now(timezone.utc).isoformat()),
        )

        current_version = 3

    if current_version < 4:
        _migration_4(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (4, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 4

    if current_version < 5:
        _migration_5(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (5, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 5

    if current_version < 6:
        _migration_6(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (6, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 6

    if current_version < 7:
        _migration_7(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (7, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 7

    if current_version < 8:
        _migration_8(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (8, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 8

    if current_version < 9:
        _migration_9(connection)
        connection.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (9, datetime.now(timezone.utc).isoformat()),
        )
        current_version = 9

    connection.commit()
    connection.close()
