"""python -m cutatlas. Paths resolve from the project by default, independent of the shell's cwd."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

from archiver import queue
from classifier.assist import Assistant
from classifier.taxonomy import CATEGORIES
from collector.enrich import enrich
from collector.images import avatar, poster
from collector.indexer import edit, index, reclassify, resolve_wiki
from collector.wiki import import_table
from cutatlas.config import ROOT, TIERS, Paths, Registry
from cutatlas.db import db, export, get_video, init, reconcile
from cutatlas.library import Filters, matching_ids


def clock(value: str) -> float:
    try:
        parts = value.split(":")
        if not 1 <= len(parts) <= 3:
            raise ValueError
        total = 0
        for i, part in enumerate(parts):
            seconds = float(part)
            if not math.isfinite(seconds) or seconds < 0 or (i > 0 and seconds >= 60):
                raise ValueError
            total = total * 60 + seconds
        return total
    except ValueError as exc:
        raise argparse.ArgumentTypeError("초 또는 HH:MM:SS.mmm 형식으로 입력하세요.") from exc


def display(value):
    print(json.dumps(value, ensure_ascii=False, default=str), flush=True)


def same_instance(paths: Paths, port: int) -> bool:
    """Only reuse an already running server for the same library and configuration."""
    from http.client import HTTPConnection, HTTPException

    connection = HTTPConnection("127.0.0.1", port, timeout=0.65)
    try:
        connection.request("HEAD", "/api/instance")
        reply = connection.getresponse()
        return reply.status == 204 and reply.getheader("X-CutAtlas-Instance") == paths.instance_id
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def selectors(p, indices=False):
    p.add_argument("--game", action="append", default=[])
    p.add_argument("--source", action="append", default=[], help="게임.출처 키 (반복 가능)")
    p.add_argument("--source-tier", action="append", choices=TIERS, default=[])
    p.add_argument("--locale", action="append", type=str.upper, default=[])
    if indices:
        p.add_argument("--playlists-only", action="store_true")
        return
    p.add_argument("--id", action="append", default=[])
    p.add_argument("--category", action="append", choices=list(CATEGORIES), default=[])
    p.add_argument("--sub-type", action="append", default=[])
    p.add_argument("--character", action="append", default=[])
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--downloaded", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--bookmarked", action="store_true")
    p.add_argument("--q", default="")


def assistance(p):
    p.add_argument("--llm", action="store_true", help="미분류 공식 항목만 OpenAI 호환 모델로 보조 분류")
    p.add_argument("--llm-budget", type=int, default=25)


def parser():
    root = argparse.ArgumentParser(prog="python -m cutatlas", description="로컬 게임 시네마틱 아카이브")
    root.add_argument("--home", type=Path, help="데이터 저장 경로")
    root.add_argument("--registry", type=Path, help="games.yaml 경로")
    root.add_argument("--rules", type=Path, help="JSON 추가 규칙")
    sub = root.add_subparsers(dest="cmd", required=True)
    for name in ("init", "stats", "export", "reconcile"):
        sub.add_parser(name)
    p = sub.add_parser("verify")
    p.add_argument(
        "--media", action="store_true", help="FFprobe로 원본·클립을 확인하고 샷과 시트를 검사"
    )
    p.add_argument("--images", action="store_true", help="활성 영상의 모든 썸네일이 캐시되었는지 검사")
    p = sub.add_parser("sources")
    selectors(p, True)
    p = sub.add_parser("index")
    selectors(p, True)
    assistance(p)
    p.add_argument("--limit", type=int, default=50, help="출처당 최대 개수, 0은 전체")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--cookies-from-browser", default=os.getenv("CUTATLAS_COOKIES_FROM_BROWSER"))
    p.add_argument("--delay", type=float, default=1.25)
    p.add_argument("--no-rss", action="store_true")
    p.add_argument("--details", action="store_true")
    p = sub.add_parser("wiki")
    p.add_argument("--game", action="append", default=[])
    p.add_argument("--resolve", action="store_true", help="위키의 미연결 영상 ID를 공식 업로더와 대조")
    p.add_argument("--limit", type=int, default=10, help="미연결 영상 확인 수 (0은 전체)")
    p.add_argument("--cookies-from-browser", default=os.getenv("CUTATLAS_COOKIES_FROM_BROWSER"))
    p = sub.add_parser("reclassify")
    p.add_argument("--game", action="append", default=[])
    assistance(p)
    p = sub.add_parser("retag")
    selectors(p)
    p.add_argument("--set-category", choices=list(CATEGORIES))
    p.add_argument("--set-sub-type")
    p.add_argument("--set-version")
    p.add_argument("--add-tag", action="append")
    p.add_argument("--remove-tag", action="append")
    p.add_argument("--add-character", action="append")
    p.add_argument("--all", action="store_true", help="필터 없이 전체 수정")
    for cmd in ("list", "enrich", "cache-images", "queue", "download", "shots"):
        p = sub.add_parser(cmd)
        selectors(p)
        p.add_argument("--limit", type=int, default=25 if cmd in ("list", "enrich") else 0)
        if cmd == "enrich":
            p.add_argument("--delay", type=float, default=2.0)
        if cmd in ("queue", "download", "shots"):
            p.add_argument("--threshold", type=float, default=0.35)
        if cmd in ("queue", "download"):
            p.add_argument("--height", type=int, default=int(os.getenv("CUTATLAS_HEIGHT", 1080)))
            p.add_argument("--rate", default=os.getenv("CUTATLAS_RATE"))
            p.add_argument("--sleep", type=float, default=float(os.getenv("CUTATLAS_SLEEP", 2)))
            p.add_argument("--cookies-from-browser")
            p.add_argument("--no-shots", action="store_true")
    p = sub.add_parser("work")
    p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("jobs")
    p.add_argument("--limit", type=int, default=20)
    for cmd in ("retry", "cancel"):
        sub.add_parser(cmd).add_argument("job_id", type=int)
    for cmd in ("pause", "resume"):
        sub.add_parser(cmd)
    p = sub.add_parser("clip")
    p.add_argument("video_id")
    p.add_argument("--start", "--in", type=clock, required=True)
    p.add_argument("--end", "--out", type=clock, required=True)
    p.add_argument("--mode", choices=("accurate", "copy"), default="accurate")
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="서버가 준비되면 기본 브라우저로 열기")
    return root


def stats(paths, reg):
    with db(paths) as cx:
        counts = dict(
            cx.execute("""SELECT COUNT(*) total,COUNT(DISTINCT game) games,
             COUNT(release_date) dated,COUNT(downloaded_path) downloaded,coalesce(SUM(shot_count),0) shots
             FROM videos WHERE active=1""").fetchone()
        )
        counts["categories"] = dict(
            cx.execute("SELECT category,COUNT(*) FROM videos WHERE active GROUP BY category")
        )
        counts["tiers"] = dict(
            cx.execute("SELECT source_tier,COUNT(*) FROM videos WHERE active GROUP BY source_tier")
        )
        counts["sources"] = len(reg.sources)
        counts["home"] = paths.home
    display(counts)


def perform(paths, ids=None, limit=0):
    results = queue.work(paths, limit, ids, notify=display)
    if ids:
        results = [queue.get_job(paths, j) for j in ids]
        if any(j["state"] == "queued" for j in results):
            print("대기열이 일시 정지되었습니다. resume 실행 후 work로 이어가세요.")
        for j in results:
            if j["state"] == "failed" and j["error"]:
                print(f"#{j['id']} {j['error']}", file=sys.stderr)
    return int(any(r["state"] != "done" for r in results))


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    defaults = Paths()
    paths = Paths(
        (a.home or defaults.home).resolve(), a.registry or defaults.registry, a.rules or defaults.rules
    )
    if a.rules and not a.rules.is_file():
        raise ValueError("지정한 규칙 파일을 찾을 수 없습니다.")
    registry = Registry(paths.registry)
    cmd = a.cmd
    if cmd == "verify":
        from cutatlas.verify import verify

        report = verify(paths, registry, media=a.media, images=a.images)
        display(report)
        return int(bool(report["errors"]))
    if missing := set(getattr(a, "game", [])) - registry.games.keys():
        raise ValueError(f"등록되지 않은 게임 {missing}")
    for field in ("limit", "llm_budget", "sleep", "delay", "threshold"):
        v = getattr(a, field, 0)
        if not math.isfinite(v) or v < 0 or (field == "threshold" and v > 1):
            raise ValueError(f"{field} 범위 오류")
    init(paths)
    assist = Assistant(paths, a.llm_budget) if getattr(a, "llm", False) else None
    if cmd == "serve":
        import threading
        import time
        import webbrowser

        import uvicorn

        from web.api import create_app

        if not (ROOT / "web/dist/index.html").is_file():
            raise RuntimeError("먼저 web 폴더에서 npm ci 및 npm run build를 실행하세요.")
        if not 1 <= a.port <= 65535:
            raise ValueError("포트는 1~65535 사이로 지정하세요.")
        url = f"http://127.0.0.1:{a.port}/"
        if a.open and same_instance(paths, a.port):
            webbrowser.open(url)
            return 0
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(paths),
                host="127.0.0.1",
                port=a.port,
                access_log=False,
                timeout_graceful_shutdown=5,
            )
        )
        if a.open:

            def open_browser():
                while not server.started and not server.should_exit:
                    time.sleep(0.1)
                if server.started:
                    webbrowser.open(url)

            threading.Thread(target=open_browser, daemon=True).start()
        if sys.platform == "win32":
            # Browsers routinely abandon HTTP ranges while scrubbing. On Windows the
            # proactor can lose connection_lost on a reset and block server shutdown.
            # FFmpeg and yt-dlp already run in the synchronous worker thread.
            import asyncio

            asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
        else:
            server.run()
    elif cmd in ("stats", "init"):
        stats(paths, registry)
    elif cmd == "export":
        display({"exported": export(paths), "file": paths.home / "catalog.json"})
    elif cmd == "reconcile":
        display({"updated": reconcile(paths)})
    elif cmd in ("sources", "index"):
        sources = registry.select(a.game, a.source, a.locale, a.source_tier, a.playlists_only)
        if cmd == "sources":
            for s in sources:
                print(s.id, s.locale, s.tier, s.name, s.playlist_name or s.query, s.url, sep="\t")
            return 0
        results = index(
            paths,
            sources,
            a.limit,
            a.start,
            a.cookies_from_browser,
            a.delay,
            not a.no_rss,
            a.details,
            assist,
            lambda f, s: print(f"{f:5.1%}  {s}", flush=True),
        )
        for result in results:
            display(result)
        stats(paths, registry)
        if assist and assist.errors:
            display({"llm_errors": assist.errors})
        return int(any(result.get("error") for result in results) or bool(assist and assist.errors))
    elif cmd == "wiki":
        errors = 0
        for game, meta in registry.games.items():
            if a.game and game not in a.game:
                continue
            for entry in meta.get("wiki", []):
                try:
                    display(
                        {"game": game, "kind": entry["kind"], "rows": import_table(paths, game, entry)}
                    )
                except Exception as exc:
                    errors += 1
                    display({"game": game, "error": str(exc)})
        if a.resolve:
            for result in resolve_wiki(paths, a.game, a.limit, a.cookies_from_browser):
                display(result)
                errors += int(bool(result.get("error")))
        display({"refreshed": reclassify(paths, a.game)})
        return int(bool(errors))
    elif cmd == "reclassify":
        display(
            {
                "reclassified": reclassify(paths, a.game, assist),
                "llm_errors": assist.errors if assist else [],
            }
        )
        return int(bool(assist and assist.errors))
    elif cmd == "jobs":
        with db(paths) as cx:
            display({"paused": queue.is_paused(cx), "rate_limit_job": queue.rate_limit_job(cx)})
            for row in cx.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (a.limit or -1,)):
                display(queue.unpack_job(row))
    elif cmd in ("pause", "resume"):
        queue.set_paused(paths, cmd == "pause")
        display({"paused": cmd == "pause"})
    elif cmd in ("retry", "cancel"):
        display({"job": queue.change(paths, a.job_id, cmd)})
    elif cmd == "work":
        return perform(paths, limit=a.limit)
    elif cmd == "clip":
        return perform(
            paths, [queue.enqueue(paths, "clip", a.video_id, start=a.start, end=a.end, mode=a.mode)]
        )
    else:
        filters = Filters(
            a.q,
            a.game,
            a.category,
            a.sub_type,
            a.character,
            a.source_tier,
            a.tag,
            a.locale,
            a.downloaded,
            a.bookmarked,
            ids=a.id,
            source_id=a.source,
        )
        if cmd in ("download", "queue", "shots"):
            reconcile(paths)
            if filters.downloaded is None and not a.id:
                filters.downloaded = cmd == "shots"
        with db(paths) as cx:
            ids = matching_ids(cx, filters, 0 if cmd == "enrich" else getattr(a, "limit", 0))
            if cmd == "list":
                for vid in ids:
                    display(get_video(cx, vid))
                return 0
            if cmd == "enrich":
                missing = {
                    r[0]
                    for r in cx.execute(
                        "SELECT youtube_id FROM videos WHERE release_date IS NULL OR duration_sec IS NULL"
                    )
                }
                ids = [i for i in ids if i in missing][: (a.limit or None)]
        if not ids:
            print("일치하는 항목이 없습니다.")
            return int(bool(a.id))
        if cmd == "retag":
            if filters == Filters() and not a.all:
                raise ValueError("전체 수정에는 --all 또는 대상 필터를 지정하세요.")
            patch = {
                k: v
                for k, v in {
                    "category": a.set_category,
                    "sub_type": a.set_sub_type,
                    "version": a.set_version,
                    "add_tags": a.add_tag,
                    "remove_tags": a.remove_tag,
                    "add_characters": a.add_character,
                }.items()
                if v is not None
            }
            display({"changed": edit(paths, ids, patch)})
        elif cmd == "enrich":
            result = enrich(
                paths,
                ids,
                a.delay,
                lambda i, n, s, m: print(f"{i}/{n} · {s}건 보강, {m}건 미확인", flush=True),
            )
            display(result)
            return int(bool(result["stopped"]))
        elif cmd == "cache-images":
            import time

            for key, game in registry.games.items():
                if game.get("avatar"):
                    avatar(paths, key, game["avatar"])
            missed = 0
            for vid in ids:
                if not paths.resolve(f"images/posters/{vid}.jpg").exists():
                    try:
                        poster(paths, vid)
                    except Exception as exc:
                        missed += 1
                        print(vid, str(exc))
                    time.sleep(0.6)
            display({"images": len(ids) - missed, "missed": missed})
        else:
            params = {"threshold": a.threshold}
            if cmd != "shots":
                params.update(
                    height=a.height,
                    rate=a.rate,
                    sleep=a.sleep,
                    browser=a.cookies_from_browser,
                    scenes=not a.no_shots,
                )
            jobs = queue.enqueue_many(paths, "shots" if cmd == "shots" else "download", ids, **params)
            display({"queued": len(jobs), "jobs": jobs})
            if cmd != "queue":
                return perform(paths, jobs)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, RuntimeError, LookupError, OSError) as exc:
        sys.exit(f"오류 · {exc}")
