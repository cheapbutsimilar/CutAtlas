PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS observations (
    source_id TEXT NOT NULL, game TEXT NOT NULL, youtube_id TEXT NOT NULL,
    title TEXT NOT NULL, playlist TEXT NOT NULL, release_date TEXT, duration_sec REAL,
    seen_at TEXT NOT NULL, decision TEXT NOT NULL DEFAULT 'pending',
    channel_id TEXT, source_tier TEXT,
    PRIMARY KEY (source_id,youtube_id)
);
CREATE INDEX IF NOT EXISTS obs_video ON observations(youtube_id);
CREATE INDEX IF NOT EXISTS obs_game ON observations(game,decision);
CREATE TABLE IF NOT EXISTS roster (
    game TEXT NOT NULL, name TEXT NOT NULL, reference TEXT NOT NULL, PRIMARY KEY(game,name)
);
CREATE TABLE IF NOT EXISTS wiki (
    game TEXT NOT NULL, youtube_id TEXT NOT NULL, title TEXT NOT NULL, release_date TEXT,
    duration_sec REAL, version TEXT, characters TEXT NOT NULL, reference TEXT NOT NULL,
    PRIMARY KEY(game,youtube_id)
);
CREATE TABLE IF NOT EXISTS videos (
    youtube_id TEXT PRIMARY KEY, game TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL,
    category TEXT NOT NULL, sub_type TEXT NOT NULL,
    source_tier TEXT NOT NULL CHECK (source_tier IN ('official','curated_cutscene_rip')),
    source_id TEXT NOT NULL, channel_id TEXT NOT NULL, channel TEXT NOT NULL, locale TEXT NOT NULL,
    version TEXT, characters TEXT NOT NULL, tags TEXT NOT NULL, release_date TEXT, duration_sec REAL,
    method TEXT NOT NULL, search TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1, added_at TEXT NOT NULL,
    downloaded_path TEXT, downloaded_at TEXT, width INTEGER, height INTEGER, fps REAL,
    shot_path TEXT, shot_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS library ON videos(active,game,category,source_tier);
CREATE INDEX IF NOT EXISTS newest ON videos(active,release_date DESC, added_at DESC);
CREATE INDEX IF NOT EXISTS imported ON videos(active,added_at DESC);
CREATE INDEX IF NOT EXISTS local ON videos(downloaded_path) WHERE downloaded_path IS NOT NULL;
CREATE INDEX IF NOT EXISTS by_release ON videos(active,release_date DESC,(locale='KR') DESC,added_at DESC,youtube_id);
CREATE INDEX IF NOT EXISTS by_game ON videos(active,game,downloaded_at DESC,(locale='KR') DESC,
    (source_tier='official') DESC,release_date DESC,added_at DESC,youtube_id);
CREATE INDEX IF NOT EXISTS by_filter ON videos(active,game,category,sub_type,locale,source_tier,(downloaded_path IS NOT NULL));
CREATE INDEX IF NOT EXISTS by_category ON videos(active,category,game);
CREATE INDEX IF NOT EXISTS by_locale ON videos(active,locale);
CREATE INDEX IF NOT EXISTS by_tier ON videos(active,source_tier);
CREATE INDEX IF NOT EXISTS by_local ON videos(active,(downloaded_path IS NOT NULL),game);
CREATE INDEX IF NOT EXISTS inactive ON videos(youtube_id) WHERE active=0;
CREATE TABLE IF NOT EXISTS facets (
    youtube_id TEXT NOT NULL REFERENCES videos(youtube_id) ON DELETE CASCADE,
    kind TEXT NOT NULL, value TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY(youtube_id,kind,value)
);
CREATE INDEX IF NOT EXISTS by_value ON facets(kind,value,youtube_id);
CREATE TABLE IF NOT EXISTS edits (
    youtube_id TEXT PRIMARY KEY REFERENCES videos(youtube_id) ON DELETE CASCADE,
    patch TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suggestions (
    fingerprint TEXT PRIMARY KEY, prediction TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK(kind IN ('download','shots','clip','index')),
    youtube_id TEXT REFERENCES videos(youtube_id), dedupe TEXT NOT NULL, params TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued','running','done','failed','cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0, progress REAL NOT NULL DEFAULT 0, stage TEXT NOT NULL DEFAULT '',
    error TEXT, result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS live_job ON jobs(dedupe) WHERE state IN ('queued','running');
CREATE INDEX IF NOT EXISTS pending ON jobs(state,id);
CREATE INDEX IF NOT EXISTS live_video ON jobs(youtube_id,kind,state) WHERE state IN ('queued','running');
CREATE INDEX IF NOT EXISTS job_order ON jobs(
    CASE state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
    CASE WHEN state='queued' THEN id ELSE -id END
);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, youtube_id TEXT NOT NULL REFERENCES videos(youtube_id),
    seconds REAL NOT NULL CHECK(seconds>=0), note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,
    UNIQUE(youtube_id,seconds)
);
CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY AUTOINCREMENT, youtube_id TEXT NOT NULL REFERENCES videos(youtube_id),
    start_sec REAL NOT NULL, end_sec REAL NOT NULL, path TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL, duration_sec REAL NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS clips_by_video ON clips(youtube_id);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL, seen INTEGER NOT NULL,
    accepted INTEGER NOT NULL, skipped INTEGER NOT NULL, error TEXT, created_at TEXT NOT NULL
);
