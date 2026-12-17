"""Loopback-only API for metadata, queue control, media ranges and curation."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from bisect import bisect_right
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from urllib.parse import urlparse

import requests
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from archiver import queue
from classifier.engine import NAMES
from classifier.taxonomy import CATEGORIES, SUBTYPES, VISUAL_TAGS
from collector import images
from collector.indexer import edit
from cutatlas.config import ROOT, Paths, Registry
from cutatlas.db import db, get_video, init, now, reconcile, refresh_bookmark_search
from cutatlas.library import Filters, browse, facet_counts
from web.wall import palette_page, wall_page


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class VideoQuery(Strict):
    q: str = Field("", max_length=180)
    game: list[str] = Field(default_factory=list, max_length=100)
    category: list[str] = Field(default_factory=list, max_length=50)
    sub_type: list[str] = Field(default_factory=list, max_length=100)
    character: list[str] = Field(default_factory=list, max_length=100)
    source_tier: list[str] = Field(default_factory=list, max_length=2)
    tag: list[str] = Field(default_factory=list, max_length=60)
    locale: list[str] = Field(default_factory=list, max_length=30)
    downloaded: bool | None = None
    bookmarked: bool = False
    clipped: bool = False
    sort: str = "discover"
    limit: int = Field(48, ge=1, le=120)
    offset: int = Field(0, ge=0)
    facets: bool = True


class WallQuery(VideoQuery):
    mode: Literal["videos", "shots"] = "shots"
    tone: list[str] = Field(default_factory=list, max_length=14)
    analyze: bool = False


class Mark(Strict):
    seconds: float = Field(ge=0)
    note: str = Field("", max_length=300)


class Note(Strict):
    note: str = Field(max_length=300)


class ClipRequest(Strict):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    mode: Literal["accurate", "copy"] = "accurate"


class ShotRequest(Strict):
    threshold: float = Field(0.35, ge=0, le=1)


class EditRequest(Strict):
    ids: list[str] = Field(min_length=1, max_length=500)
    patch: dict


class IndexRequest(Strict):
    sources: list[str] = Field(min_length=1, max_length=200)
    limit: int = Field(50, ge=1, le=500)


class PauseRequest(Strict):
    paused: bool


class DownloadRequest(Strict):
    ids: list[str] = Field(min_length=1, max_length=500)


def create_app(paths: Paths | None = None, worker=True) -> FastAPI:
    paths = paths or Paths()
    registry = Registry(paths.registry)

    @asynccontextmanager
    async def lifespan(app):
        init(paths)
        reconcile(paths)
        stop = threading.Event()
        thread = threading.Thread(target=queue.serve_worker, args=(paths, stop), daemon=True)
        if worker:
            thread.start()
        yield
        stop.set()
        if worker:
            thread.join(timeout=3)

    app = FastAPI(title="CutAtlas", version="1.0", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"]
    )

    @app.middleware("http")
    async def local(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if (
                request.headers.get("sec-fetch-site") == "cross-site"
                or origin
                and urlparse(origin).netloc.lower() != request.headers.get("host", "").lower()
            ):
                return JSONResponse({"detail": "로컬 화면에서만 변경할 수 있습니다."}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)}, 422)

    @app.exception_handler(LookupError)
    async def missing(request, exc):
        return JSONResponse({"detail": str(exc)}, 404)

    @app.head("/api/instance", status_code=204)
    def instance():
        return Response(status_code=204, headers={"X-CutAtlas-Instance": paths.instance_id})

    @app.get("/api/config")
    def config():
        games = [
            {
                "id": k,
                "name": g["name"],
                "english": g.get("english", k),
                "avatar": f"/api/games/{k}/avatar",
            }
            for k, g in registry.games.items()
        ]
        sources = [
            {
                "id": s.id,
                "game": s.game,
                "locale": s.locale,
                "tier": s.tier,
                "name": s.name,
                "playlist": s.playlist_name,
                "query": s.query,
                "url": s.url,
            }
            for s in registry.sources.values()
        ]
        return {
            "games": games,
            "sources": sources,
            "categories": CATEGORIES,
            "subtypes": SUBTYPES,
            "aliases": {game: NAMES.get(game, {}) for game in registry.games},
            "tags": {k: v[0] for k, v in VISUAL_TAGS.items()},
        }

    @app.get("/api/stats")
    def stats():
        with db(paths) as cx:
            games = dict(cx.execute("SELECT game,COUNT(*) FROM videos WHERE active=1 GROUP BY game"))
            counts = cx.execute("""SELECT COUNT(*) AS total,COUNT(downloaded_path) AS downloaded,
                (SELECT COUNT(DISTINCT b.youtube_id) FROM bookmarks b JOIN videos w USING(youtube_id)
                    WHERE w.active=1) AS bookmarked,
                (SELECT COUNT(DISTINCT c.youtube_id) FROM clips c JOIN videos w USING(youtube_id)
                    WHERE w.active=1) AS clipped,
                (SELECT COUNT(*) FROM clips) AS clips FROM videos WHERE active=1""").fetchone()
        return {"games": games, **dict(counts), "free": shutil.disk_usage(paths.home).free}

    @app.get("/api/videos")
    def videos(params: Annotated[VideoQuery, Query()]):
        filters = Filters(**params.model_dump(exclude={"sort", "offset", "limit", "facets"}))
        with db(paths) as cx:
            result = browse(cx, filters, params.sort, params.limit, params.offset)
            if params.facets:
                result["facets"] = facet_counts(cx, filters)
        return result

    @app.get("/api/wall")
    def wall(params: Annotated[WallQuery, Query()]):
        options = params.model_dump(include={"tone", "analyze", "sort", "offset", "limit", "facets"})
        filters = Filters(**params.model_dump(exclude={*options, "mode"}))
        with db(paths) as cx:
            return wall_page(paths, cx, filters, shots=params.mode == "shots", **options)

    @app.get("/api/videos/{vid}/palettes")
    def palettes(vid: str, offset: int = Query(0, ge=0), limit: int = Query(32, ge=1, le=120)):
        with db(paths) as cx:
            directory = get_video(cx, vid)["shot_path"]
        return palette_page(paths, directory, offset, limit)

    @app.post("/api/videos/{vid}/pin", status_code=201)
    def pin(vid: str):
        """Save a catalog entry before download. Existing time-zero notes remain untouched."""
        with db(paths, write=True) as cx:
            get_video(cx, vid)
            cx.execute(
                """INSERT OR IGNORE INTO bookmarks(youtube_id,seconds,created_at) VALUES(?,0,?)""",
                (vid, now()),
            )
            return dict(
                cx.execute("SELECT * FROM bookmarks WHERE youtube_id=? AND seconds=0", (vid,)).fetchone()
            )

    @app.get("/api/videos/{vid}")
    def detail(vid: str):
        with db(paths) as cx:
            item = get_video(cx, vid)
            item["bookmarks"] = [
                dict(r)
                for r in cx.execute(
                    "SELECT * FROM bookmarks WHERE youtube_id=? ORDER BY seconds", (vid,)
                )
            ]
            item["clips"] = [
                dict(r)
                for r in cx.execute(
                    "SELECT * FROM clips WHERE youtube_id=? ORDER BY created_at DESC", (vid,)
                )
            ]
            item["sources"] = [
                r[0]
                for r in cx.execute(
                    "SELECT source_id FROM observations WHERE youtube_id=? AND decision='accepted'",
                    (vid,),
                )
            ]
            w = cx.execute(
                "SELECT reference FROM wiki WHERE youtube_id=? AND game=?", (vid, item["game"])
            ).fetchone()
            item["wiki"] = w[0] if w else None
        return item

    @app.get("/api/videos/{vid}/poster")
    def thumbnail(vid: str):
        with db(paths) as cx:
            get_video(cx, vid)
        try:
            path = images.poster(paths, vid)
        except requests.RequestException as exc:
            raise HTTPException(502, "썸네일을 불러올 수 없습니다.") from exc
        return FileResponse(path, headers={"Cache-Control": "private, max-age=604800"})

    @app.get("/api/games/{game}/avatar")
    def avatar(game: str):
        meta = registry.games.get(game)
        if not meta:
            raise LookupError("등록되지 않은 게임")
        try:
            image = images.avatar(paths, game, meta.get("avatar", ""))
        except requests.RequestException as exc:
            raise HTTPException(502, "아이콘을 불러올 수 없습니다.") from exc
        return FileResponse(image, headers={"Cache-Control": "private, max-age=604800"})

    def local_file(relative: str | None, attachment=False):
        if not relative or not (file := paths.resolve(relative)).is_file():
            raise LookupError("보관된 파일을 찾을 수 없습니다.")
        return FileResponse(
            file,
            filename=file.name if attachment else None,
            headers={"Cache-Control": "private, no-cache"},
        )

    @app.api_route("/api/videos/{vid}/media", methods=["GET", "HEAD"])
    def media(vid: str, save: bool = False):
        with db(paths) as cx:
            item = get_video(cx, vid)
        return local_file(item["downloaded_path"], save)

    @app.get("/api/videos/{vid}/shots")
    def shots(
        vid: str,
        offset: int = Query(0, ge=0),
        limit: int = Query(200, ge=1, le=1000),
        at: float | None = Query(None, ge=0, allow_inf_nan=False),
    ):
        with db(paths) as cx:
            item = get_video(cx, vid)
        if not item["shot_path"]:
            return {"shots": [], "sheets": [], "total": 0, "threshold": None, "offset": 0}
        manifest = paths.resolve(item["shot_path"] + "/shots.json")
        if not manifest.is_file():
            raise LookupError("샷 분석을 다시 실행하세요.")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["total"] = len(data["shots"])
        if at is not None:
            index = max(0, bisect_right(data["shots"], at + 1e-5, key=lambda s: s["time_sec"]) - 1)
            offset = index // limit * limit
        data["offset"] = offset
        data["shots"] = data["shots"][offset : offset + limit]
        return data

    @app.get("/api/videos/{vid}/shots/{file}")
    def frame(vid: str, file: str, save: bool = False):
        if not re.fullmatch(r"(?:shot-\d+|contact-\d+)\.jpg|shots\.json", file):
            raise LookupError("허용되지 않는 파일 이름")
        with db(paths) as cx:
            item = get_video(cx, vid)
        if not item["shot_path"]:
            raise LookupError("분석 결과가 없습니다.")
        return local_file(item["shot_path"] + "/" + file, save)

    @app.get("/api/clips/{clip_id}")
    def get_clip(clip_id: int, save: bool = False):
        with db(paths) as cx:
            row = cx.execute("SELECT path FROM clips WHERE id=?", (clip_id,)).fetchone()
        if not row:
            raise LookupError("내보낸 클립이 없습니다.")
        return local_file(row["path"], save)

    @app.post("/api/videos/{vid}/bookmarks", status_code=201)
    def mark(vid: str, data: Mark):
        with db(paths, write=True) as cx:
            item = get_video(cx, vid)
            if not item["downloaded_path"] or data.seconds > item["duration_sec"]:
                raise ValueError("원본 재생 시간 안에서 위치를 지정하세요.")
            row = cx.execute(
                """INSERT INTO bookmarks(youtube_id,seconds,note,created_at)
                VALUES(?,?,?,?) ON CONFLICT(youtube_id,seconds) DO UPDATE SET
                note=CASE WHEN excluded.note='' THEN bookmarks.note ELSE excluded.note END RETURNING *""",
                (vid, round(data.seconds, 3), data.note.strip(), now()),
            ).fetchone()
            refresh_bookmark_search(cx, vid)
            return dict(row)

    @app.patch("/api/bookmarks/{mark_id}")
    def note(mark_id: int, data: Note):
        with db(paths, write=True) as cx:
            row = cx.execute(
                "UPDATE bookmarks SET note=? WHERE id=? RETURNING *", (data.note.strip(), mark_id)
            ).fetchone()
            if not row:
                raise LookupError("해당 북마크를 찾을 수 없습니다.")
            refresh_bookmark_search(cx, row["youtube_id"])
            return dict(row)

    @app.delete("/api/bookmarks/{mark_id}")
    def remove_mark(mark_id: int):
        with db(paths, write=True) as cx:
            removed = cx.execute(
                "DELETE FROM bookmarks WHERE id=? RETURNING youtube_id", (mark_id,)
            ).fetchone()
            if not removed:
                raise LookupError("해당 북마크를 찾을 수 없습니다.")
            refresh_bookmark_search(cx, removed[0])
        return {"removed": mark_id}

    @app.post("/api/edit")
    def modify(data: EditRequest):
        return {"changed": edit(paths, data.ids, data.patch)}

    @app.post("/api/download", status_code=202)
    def download(data: DownloadRequest):
        return {
            "jobs": queue.enqueue_many(
                paths,
                "download",
                data.ids,
                skip_local=True,
                height=int(os.getenv("CUTATLAS_HEIGHT", "1080")),
                rate=os.getenv("CUTATLAS_RATE"),
                sleep=float(os.getenv("CUTATLAS_SLEEP", "2")),
            )
        }

    @app.post("/api/videos/{vid}/shots", status_code=202)
    def rescan(vid: str, data: ShotRequest):
        return {"job": queue.enqueue(paths, "shots", vid, **data.model_dump())}

    @app.post("/api/videos/{vid}/clips", status_code=202)
    def make_clip(vid: str, data: ClipRequest):
        return {"job": queue.enqueue(paths, "clip", vid, **data.model_dump())}

    @app.post("/api/index", status_code=202)
    def add_sources(data: IndexRequest):
        return {"job": queue.enqueue(paths, "index", **data.model_dump())}

    @app.get("/api/queue")
    def jobs(
        limit: int = Query(50, ge=1, le=300),
        offset: int = Query(0, ge=0),
        state: Literal["queued", "running", "done", "failed", "cancelled"] | None = None,
    ):
        with db(paths) as cx:
            active = dict(cx.execute("SELECT state,COUNT(*) FROM jobs GROUP BY state"))
            paused = queue.is_paused(cx)
            query = "SELECT j.*,v.title,v.game FROM jobs j LEFT JOIN videos v USING(youtube_id)"
            params = []
            if state:
                query += " WHERE j.state=? ORDER BY j.id " + ("ASC" if state == "queued" else "DESC")
                params.append(state)
            else:
                query += """ ORDER BY CASE j.state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
                     CASE WHEN j.state='queued' THEN j.id ELSE -j.id END"""
            rows = cx.execute(query + " LIMIT ? OFFSET ?", [*params, limit, offset])
            return {
                "paused": paused,
                "rate_limit_job": queue.rate_limit_job(cx),
                "counts": active,
                "items": [queue.unpack_job(row) for row in rows],
            }

    @app.post("/api/queue/pause")
    def pause(data: PauseRequest):
        queue.set_paused(paths, data.paused)
        return {"paused": data.paused}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: int):
        return queue.get_job(paths, job_id)

    @app.post("/api/jobs/{job_id}/{action}")
    def job_action(job_id: int, action: Literal["cancel", "retry"]):
        return {"job": queue.change(paths, job_id, action)}

    @app.get("/api/catalog")
    def catalog():
        return local_file("catalog.json", True)

    dist = ROOT / "web" / "dist"
    if (dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    else:

        @app.get("/")
        def setup():
            return {"message": "web 폴더에서 npm ci, npm run build를 실행하고 서버를 재시작하세요."}

    return app
