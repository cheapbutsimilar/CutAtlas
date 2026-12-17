"""One cross-process worker per library. A released OS lock makes interrupted jobs recoverable."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time

from filelock import FileLock, Timeout

from archiver.download import download
from archiver.media import analyze, clip, validate_range
from collector.indexer import index
from collector.youtube import LIMIT_NOTICE, rate_limited
from cutatlas.config import Paths, Registry
from cutatlas.db import db, encode, export, now


def unpack_job(row) -> dict:
    result = dict(row)
    for field in ("params", "result"):
        if result[field]:
            result[field] = json.loads(result[field])
    return result


def get_job(paths: Paths, job_id: int) -> dict:
    with db(paths) as cx:
        row = cx.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise LookupError("대기열 항목이 없습니다.")
    return unpack_job(row)


def enqueue(paths: Paths, kind: str, video_id: str | None = None, **params) -> int:
    return enqueue_many(paths, kind, [video_id], **params)[0]


def enqueue_many(
    paths: Paths, kind: str, video_ids: list[str | None], *, skip_local=False, **params
) -> list[int]:
    """Reserve a batch atomically, preserving order and returning IDs of matching live jobs."""
    if kind not in ("download", "shots", "clip", "index"):
        raise ValueError("알 수 없는 작업입니다.")
    if kind == "index":
        source_ids = params.get("sources", [])
        if (
            video_ids != [None]
            or not source_ids
            or not Registry(paths.registry).select(sources=source_ids)
        ):
            raise ValueError("수집할 채널을 선택하세요.")
    if kind in ("shots", "download") and not 0 <= params.get("threshold", 0.35) <= 1:
        raise ValueError("샷 감도 기준은 0~1 사이여야 합니다.")
    suffix = (
        ":" + hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
        if kind in ("clip", "index")
        else ""
    )
    payload = encode(params)
    stamp = now()
    ids = []
    with db(paths, write=True) as cx:
        for video_id in dict.fromkeys(video_ids):
            key = f"{kind}:{video_id}{suffix}"
            if kind != "index":
                video = cx.execute(
                    "SELECT downloaded_path,duration_sec FROM videos WHERE youtube_id=? AND active=1",
                    (video_id,),
                ).fetchone()
                if not video:
                    raise LookupError("영상을 찾을 수 없습니다.")
                local = video["downloaded_path"]
                if skip_local and local and paths.resolve(local).is_file():
                    continue
                if kind in ("shots", "clip") and not local:
                    raise ValueError("먼저 영상을 다운로드하세요.")
                if kind == "clip":
                    validate_range(
                        params["start"],
                        params["end"],
                        video["duration_sec"],
                        params.get("mode", "accurate"),
                    )
            existing = cx.execute(
                "SELECT id FROM jobs WHERE dedupe=? AND state IN ('queued','running')", (key,)
            ).fetchone()
            if existing:
                ids.append(existing[0])
                continue
            ids.append(
                cx.execute(
                    """INSERT INTO jobs(kind,youtube_id,dedupe,params,state,created_at,updated_at)
                VALUES(?,?,?,?,'queued',?,?)""",
                    (kind, video_id, key, payload, stamp, stamp),
                ).lastrowid
            )
    return ids


def set_paused(paths: Paths, paused: bool):
    with db(paths, write=True) as cx:
        cx.execute("INSERT OR REPLACE INTO settings VALUES('paused',?)", ("1" if paused else "0",))
        if not paused:
            cx.execute("DELETE FROM settings WHERE name='rate_limit_job'")


def is_paused(cx):
    return bool(cx.execute("SELECT 1 FROM settings WHERE name='paused' AND value='1'").fetchone())


def rate_limit_job(cx):
    row = cx.execute("SELECT value FROM settings WHERE name='rate_limit_job'").fetchone()
    return int(row[0]) if row else None


def change(paths: Paths, job_id: int, action: str) -> int:
    if action not in ("retry", "cancel"):
        raise ValueError("재시도 또는 대기 취소만 가능합니다.")
    with db(paths, write=True) as cx:
        row = cx.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise LookupError("대기열 항목이 없습니다.")
        if action == "retry" and row["state"] in ("failed", "cancelled"):
            existing = cx.execute(
                "SELECT id FROM jobs WHERE dedupe=? AND state IN ('queued','running')", (row["dedupe"],)
            ).fetchone()
            if existing:
                return existing[0]
            cx.execute(
                """UPDATE jobs SET state='queued',progress=0,error=NULL,stage='',updated_at=?
                WHERE id=?""",
                (now(), job_id),
            )
        elif action == "cancel" and row["state"] == "queued":
            cx.execute(
                "UPDATE jobs SET state='cancelled',stage='취소',updated_at=? WHERE id=?", (now(), job_id)
            )
        else:
            raise ValueError("현재 작업 상태에서는 변경할 수 없습니다.")
    return job_id


def claim(paths: Paths, only=None) -> dict | None:
    # Must only be called under .worker.lock. A dead previous process may have left a running row.
    with db(paths, write=True) as cx:
        cx.execute(
            """UPDATE jobs SET state='queued',stage='중단 후 복구',updated_at=?
                    WHERE state='running'""",
            (now(),),
        )
        if is_paused(cx):
            return None
        sql = "SELECT id FROM jobs WHERE state='queued'"
        if only is not None:
            sql += " AND id IN (SELECT value FROM json_each(?))"
        row = cx.execute(
            sql + " ORDER BY id LIMIT 1", (encode(only),) if only is not None else ()
        ).fetchone()
        if not row:
            return None
        return unpack_job(
            cx.execute(
                """UPDATE jobs SET state='running',attempts=attempts+1,progress=0,
            stage='준비 중',updated_at=? WHERE id=? RETURNING *""",
                (now(), row[0]),
            ).fetchone()
        )


def execute(paths: Paths, job: dict) -> dict:
    last = 0
    highest = 0.0

    def progress(fraction: float, stage: str):
        nonlocal last, highest
        current = time.monotonic()
        if current - last < 0.45:
            return
        last = current
        highest = max(highest, min(0.99, fraction))
        with db(paths, write=True) as cx:
            cx.execute(
                "UPDATE jobs SET progress=?,stage=?,updated_at=? WHERE id=?",
                (highest, stage, now(), job["id"]),
            )

    p = job["params"]
    vid = job["youtube_id"]
    if job["kind"] == "download":
        return download(paths, vid, progress=progress, **p)
    if job["kind"] == "shots":
        return analyze(paths, vid, progress=progress, **p)
    if job["kind"] == "clip":
        progress(0.12, "클립 내보내기")
        return clip(paths, vid, **p)
    sources = Registry(paths.registry).select(sources=p["sources"])
    results = index(
        paths,
        sources,
        p["limit"],
        browser=os.getenv("CUTATLAS_COOKIES_FROM_BROWSER"),
        on_progress=progress,
    )
    failed = [r for r in results if r["error"]]
    if failed:
        if any(rate_limited(r["error"]) for r in failed):
            raise RuntimeError(LIMIT_NOTICE)
        raise RuntimeError(f"{len(failed)}/{len(results)}개 출처 실패 · {failed[0]['error']}")
    return {"scans": results, "accepted": sum(r["accepted"] for r in results)}


def work(
    paths: Paths, limit=0, only=None, wait=True, notify=None, stop: threading.Event | None = None
) -> list[dict]:
    completed = []
    lock = FileLock(str(paths.home / ".worker.lock"))
    while not limit or len(completed) < limit:
        if stop and stop.is_set():
            break
        try:
            lock.acquire(timeout=-1 if wait else 0)
        except Timeout:
            break
        try:
            job = claim(paths, only)
            if not job:
                break
            error = result = None
            try:
                result = execute(paths, job)
            except Exception as exc:
                error = (str(exc) or type(exc).__name__)[-850:]
            if job["kind"] in ("download", "shots"):
                try:
                    export(paths)
                except Exception as exc:
                    error = error or f"카탈로그 저장 실패 · {exc}"
            with db(paths, write=True) as cx:
                if error and job["kind"] in ("download", "index") and rate_limited(error):
                    # Commit the pause with the failed job before releasing the interprocess lock.
                    cx.execute("INSERT OR REPLACE INTO settings VALUES('paused','1')")
                    cx.execute(
                        "INSERT OR REPLACE INTO settings VALUES('rate_limit_job',?)", (job["id"],)
                    )
                    error = "HTTP 429 · 요청 제한으로 대기열을 일시 정지했습니다. 제한이 풀린 뒤 이 작업을 재시도하고 대기열을 다시 시작하세요."
                row = cx.execute(
                    """UPDATE jobs SET state=?,progress=?,stage=?,error=?,result=?,updated_at=?
                    WHERE id=? RETURNING *""",
                    (
                        "failed" if error else "done",
                        0 if error else 1,
                        "실패" if error else "완료",
                        error,
                        encode(result) if result else None,
                        now(),
                        job["id"],
                    ),
                ).fetchone()
            outcome = unpack_job(row)
            completed.append(outcome)
            if notify:
                notify(outcome)
        finally:
            lock.release()
    return completed


def serve_worker(paths: Paths, stop: threading.Event):
    import logging

    while not stop.is_set():
        try:
            work(paths, wait=False, stop=stop)
        except Exception:
            logging.exception("CutAtlas worker")
        stop.wait(0.9)
