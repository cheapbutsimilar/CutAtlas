"""Resumable yt-dlp acquisition and browser-compatible MP4 publication."""

from __future__ import annotations

import os
import re
import subprocess
from collections import deque
from pathlib import Path

from archiver.media import analyze, playable, probe
from collector.youtube import dlp, last_error
from cutatlas.config import BASE, CHANNEL_ID, VIDEO_ID, Paths
from cutatlas.db import db, get_video, now


def forget_missing(archive: Path, vid: str) -> None:
    """Under the single worker lock, retire only an orphaned marker, never other videos."""
    if not archive.exists():
        return
    original = archive.read_text(encoding="utf-8").splitlines(keepends=True)
    retained = [ln for ln in original if ln.strip() != f"youtube {vid}"]
    if len(retained) != len(original):
        tmp = archive.with_suffix(".tmp")
        tmp.write_text("".join(retained), encoding="utf-8", newline="")
        os.replace(tmp, archive)


def fetch(
    paths: Paths,
    vid: str,
    channel_id: str,
    height: int,
    browser: str | None,
    sleep: float,
    rate: str | None,
    progress,
) -> Path:
    if not VIDEO_ID.fullmatch(vid) or not CHANNEL_ID.fullmatch(channel_id):
        raise ValueError("지원하지 않는 YouTube 영상 또는 채널 ID입니다.")
    if not 144 <= height <= 4320 or not 0 <= sleep <= 3600:
        raise ValueError("해상도 또는 대기 시간 설정을 확인하세요.")
    if rate and not re.fullmatch(r"\d+(?:\.\d+)?[KMGkmg]?", rate):
        raise ValueError("전송 속도는 4M, 800K처럼 입력하세요.")
    archive = paths.home / "download-archive.txt"
    stage = paths.resolve(f".incoming/{vid}")
    stage.mkdir(exist_ok=True, parents=True)

    def existing():
        return next(
            (
                p
                for p in stage.iterdir()
                if p.is_file() and re.fullmatch(r"source\.(mp4|mkv|webm|mov|m4v)", p.name)
            ),
            None,
        )

    if cached := existing():
        probe(cached)
        return cached
    forget_missing(archive, vid)
    fmt = (
        f"bv[height<={height}][vcodec^=avc1]+ba[ext=m4a]/b[height<={height}][vcodec^=avc1]/"
        f"bv[height<={height}]+ba/b[height<={height}]/bv[height<={height}]"
    )
    if height > 1080:
        fmt = f"bv[height<={height}][height>1080]+ba/" + fmt
    cmd = dlp(browser) + [
        "--no-playlist",
        "--continue",
        "--part",
        "--no-overwrites",
        "--no-simulate",
        "--match-filters",
        f"channel_id = '{channel_id}'",
        "--download-archive",
        str(archive),
        "--sleep-interval",
        str(sleep),
        "--max-sleep-interval",
        str(sleep * 1.5),
        "--sleep-requests",
        "0.5",
        "--retries",
        "4",
        "--fragment-retries",
        "4",
        "--abort-on-unavailable-fragments",
        "--format",
        fmt,
        "--merge-output-format",
        "mp4/mkv",
        "--newline",
        "--progress",
        "--progress-delta",
        "0.5",
        "--progress-template",
        "download:PROGRESS %(progress._percent_str)s %(progress._speed_str)s",
        "-o",
        str(stage / "source.%(ext)s"),
    ]
    if rate:
        cmd += ["--limit-rate", rate]
    cmd += ["--", f"{BASE}/watch?v={vid}"]
    tail = deque(maxlen=15)
    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        encoding="utf-8",
        errors="replace",
    ) as proc:
        try:
            for line in proc.stdout:
                if match := re.search(r"PROGRESS\s+([\d.]+)%\s*(.*)", line):
                    progress(float(match[1]) * 0.006, f"다운로드 {match[1]}% · {match[2].strip()}")
                elif line.strip():
                    tail.append(line.strip())
        except BaseException:
            proc.kill()
            raise
    result = existing()
    if proc.returncode or not result:
        raise RuntimeError(last_error("\n".join(tail)))
    return result


def download(
    paths: Paths,
    video_id: str,
    *,
    height=1080,
    browser=None,
    sleep=2.0,
    rate=None,
    scenes=True,
    threshold=0.35,
    progress=lambda *_: None,
) -> dict:
    with db(paths) as cx:
        video = get_video(cx, video_id)
    path = paths.resolve(video["downloaded_path"] or f"videos/{video['game']}/{video_id}.mp4")
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.is_file()
    if new:
        progress(0.01, "yt-dlp 준비")
        source = fetch(
            paths,
            video_id,
            video["channel_id"],
            height,
            browser or os.getenv("CUTATLAS_COOKIES_FROM_BROWSER"),
            sleep,
            rate,
            progress,
        )
        progress(0.62, "MP4 재생 호환성 확인")
        meta = playable(source, path)
    else:
        meta = probe(path)
    relative = paths.relative(path)
    with db(paths, write=True) as cx:
        cx.execute(
            """UPDATE videos SET downloaded_path=?,downloaded_at=coalesce(downloaded_at,?),
            duration_sec=?,width=?,height=?,fps=?,shot_path=CASE WHEN ? THEN NULL ELSE shot_path END,
            shot_count=CASE WHEN ? THEN 0 ELSE shot_count END WHERE youtube_id=?""",
            (
                relative,
                now(),
                meta["duration_sec"],
                meta["width"],
                meta["height"],
                meta["fps"],
                new,
                new,
                video_id,
            ),
        )
    if new:
        source.unlink(missing_ok=True)
        try:
            source.parent.rmdir()
        except OSError:
            pass
    result = {"downloaded_path": relative, **meta, "reused": not new}
    if scenes and (
        new or not video["shot_path"] or not (paths.resolve(video["shot_path"]) / "shots.json").exists()
    ):
        progress(0.68, "장면 전환 분석")
        result.update(analyze(paths, video_id, threshold, lambda x, s: progress(0.68 + 0.31 * x, s)))
    return result
