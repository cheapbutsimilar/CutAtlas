"""FFmpeg/ffprobe operations. No shell interpolation, and only completed artifacts are published."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
from collections import deque
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont, ImageOps

from cutatlas.config import Paths
from cutatlas.db import db, get_video, now


def run(cmd: list[str]) -> str:
    proc = subprocess.run(
        cmd, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace"
    )
    if proc.returncode:
        raise RuntimeError(f"{cmd[0]} 실패 · {proc.stderr[-650:].strip()}")
    return proc.stdout


def probe(path: Path) -> dict:
    raw = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=index,codec_type,codec_name,width,height,avg_frame_rate,pix_fmt,duration",
            "-of",
            "json",
            str(path),
        ]
    )
    info = json.loads(raw)
    streams = info.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    if not video:
        raise ValueError("영상 스트림이 없습니다.")
    duration = float(info.get("format", {}).get("duration") or video.get("duration") or 0)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("재생 시간을 확인할 수 없습니다.")
    rate = video.get("avg_frame_rate", "0")
    return {
        "duration_sec": duration,
        "width": video["width"],
        "height": video["height"],
        "fps": float(Fraction(rate)) if rate != "0/0" else 0.0,
        "video_codec": video["codec_name"],
        "audio_codec": audio.get("codec_name"),
        "pix_fmt": video.get("pix_fmt"),
    }


def playable(source: Path, target: Path):
    meta = probe(source)
    video = (
        ["-c:v", "copy"]
        if meta["video_codec"] == "h264" and meta["pix_fmt"] in ("yuv420p", "yuvj420p")
        else ["-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p"]
    )
    audio = ["-c:a", "copy"] if meta["audio_codec"] in (None, "aac") else ["-c:a", "aac", "-b:a", "192k"]
    temp = target.with_suffix(".part.mp4")
    try:
        run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0?",
                *video,
                *audio,
                "-movflags",
                "+faststart",
                str(temp),
            ]
        )
        result = probe(temp)
        os.replace(temp, target)
        return result
    finally:
        temp.unlink(missing_ok=True)


def stamp(t: float) -> str:
    millis = round(t * 1000)
    minutes, milli = divmod(millis, 60000)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02}:{minute:02}:{milli // 1000:02}.{milli % 1000:03}"


def local_video(paths: Paths, video_id: str) -> tuple[dict, Path]:
    with db(paths) as cx:
        video = get_video(cx, video_id)
    if not video["downloaded_path"] or not (path := paths.resolve(video["downloaded_path"])).is_file():
        raise ValueError("먼저 원본을 다운로드하세요.")
    return video, path


def contact_sheets(folder: Path, shots: list[dict]) -> list[str]:
    """Page long compilations instead of allocating an unbounded canvas."""
    pages = []
    w, h, cols = 288, 162, 5
    font = ImageFont.load_default(size=14)
    for offset in range(0, len(shots), 25):
        part = shots[offset : offset + 25]
        image = Image.new(
            "RGB", (cols * (w + 8) + 8, math.ceil(len(part) / cols) * (h + 32) + 8), "#111318"
        )
        draw = ImageDraw.Draw(image)
        for i, shot in enumerate(part):
            x = (i % cols) * (w + 8) + 8
            y = (i // cols) * (h + 32) + 8
            with Image.open(folder / shot["file"]) as frame:
                thumb = ImageOps.contain(frame, (w, h))
                image.paste(thumb, (x + (w - thumb.width) // 2, y + (h - thumb.height) // 2))
            draw.text(
                (x + 1, y + h + 4),
                f"{shot['index']:04d}     {stamp(shot['time_sec'])}",
                fill="#e2e4ed",
                font=font,
            )
        name = f"contact-{len(pages) + 1:03d}.jpg"
        image.save(folder / name, quality=91)
        pages.append(name)
    return pages


def detect(source: Path, folder: Path, threshold: float, duration: float, progress) -> list[dict]:
    # Keep detection at source resolution. Select the first frame even in a completely static shot.
    vf = (
        f"select='eq(n,0)+gt(scene,{threshold:g})',metadata=mode=print:key=lavfi.scene_score,showinfo=checksum=0,"
        "scale=480:270:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    )
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-nostats",
        "-hide_banner",
        "-loglevel",
        "info",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-an",
        "-vf",
        vf,
        "-fps_mode",
        "vfr",
        "-q:v",
        "3",
        str(folder / "shot-%06d.jpg"),
    ]
    times = []
    scores = []
    time_base = None
    tail = deque(maxlen=6)
    with subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as proc:
        try:
            for line in proc.stderr:
                tail.append(line)
                if "metadata" in line and (m := re.search(r"lavfi\.scene_score=([0-9.+eE-]+)", line)):
                    scores.append(float(m[1]))
                if "showinfo" in line and (m := re.search(r"config in time_base:\s*(\d+/\d+)", line)):
                    time_base = Fraction(m[1])
                if "showinfo" in line and (
                    m := re.search(r"\bpts:\s*(-?\d+)\s+pts_time:\s*([0-9.+eE-]+)", line)
                ):
                    # Text pts_time may be rounded for long compilations. Prefer the exact time base.
                    seconds = max(0.0, float(int(m[1]) * time_base) if time_base else float(m[2]))
                    times.append(seconds)
                    progress(min(0.93, seconds / duration * 0.93), f"샷 감지 · {len(times)}컷")
        except BaseException:
            proc.kill()
            raise
    if proc.returncode or not times:
        raise RuntimeError("FFmpeg 샷 감지 실패 · " + " ".join(tail)[-550:])
    files = sorted(folder.glob("shot-*.jpg"))
    if len(files) != len(times):
        raise RuntimeError(f"타임스탬프 {len(times)}개와 프레임 {len(files)}개가 일치하지 않습니다.")
    return [
        {
            "index": i + 1,
            "time_sec": t,
            "end_sec": times[i + 1] if i + 1 < len(times) else duration,
            "scene_score": scores[i] if len(scores) == len(times) else None,
            "file": files[i].name,
        }
        for i, t in enumerate(times)
    ]


def analyze(paths: Paths, video_id: str, threshold: float = 0.35, progress=lambda *_: None) -> dict:
    if not 0 <= threshold <= 1:
        raise ValueError("샷 감도 기준은 0~1 사이여야 합니다.")
    video, source = local_video(paths, video_id)
    meta = probe(source)
    root = paths.resolve(f"shots/{video['game']}/{video_id}")
    root.mkdir(parents=True, exist_ok=True)
    # A published generation stays readable during a rescan or a crash.
    target = root / ("scan-" + uuid4().hex[:12])
    with tempfile.TemporaryDirectory(dir=root, prefix=".render-") as tmp:
        work = Path(tmp)
        shots = detect(source, work, threshold, meta["duration_sec"], progress)
        progress(0.95, "콘택트 시트 생성")
        sheets = contact_sheets(work, shots)
        data = {
            "youtube_id": video_id,
            "duration_sec": meta["duration_sec"],
            "threshold": threshold,
            "scan_id": target.name,
            "sheets": sheets,
            "shots": shots,
        }
        (work / "shots.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        work.rename(target)
    relative = paths.relative(target)
    with db(paths, write=True) as cx:
        cx.execute(
            "UPDATE videos SET shot_path=?,shot_count=?,duration_sec=? WHERE youtube_id=?",
            (relative, len(shots), meta["duration_sec"], video_id),
        )
    # Only remove generated files from our previous scan of this same video.
    if video["shot_path"]:
        prev = paths.resolve(video["shot_path"])
        if (
            prev.parent == root
            and re.fullmatch(r"scan-[a-f0-9]{12}", prev.name)
            and prev.is_dir()
            and prev != target
        ):
            for f in prev.iterdir():
                if re.fullmatch(r"(shot-\d+\.jpg|contact-\d+\.jpg|shots\.json)", f.name):
                    try:
                        f.unlink()
                    except OSError:
                        pass
            try:
                prev.rmdir()
            except OSError:
                pass
    return {"shot_path": relative, "shot_count": len(shots), "sheets": sheets, "threshold": threshold}


def validate_range(start: float, end: float, duration: float, mode: str):
    if mode not in ("accurate", "copy"):
        raise ValueError("클립 모드는 accurate 또는 copy입니다.")
    # Match the player even when subtraction rounds a 40 ms interval down by a few ulps.
    if not 0 <= start < end <= duration + 0.001 or end - start < 0.04 - 1e-9:
        raise ValueError("영상 안에서 0.04초 이상의 In/Out 구간을 지정하세요.")


def clip(paths: Paths, video_id: str, start: float, end: float, mode="accurate") -> dict:
    video, source = local_video(paths, video_id)
    validate_range(start, end, probe(source)["duration_sec"], mode)
    start, end = round(start, 3), round(end, 3)
    folder = paths.resolve(f"clips/{video['game']}/{video_id}")
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{video_id}_{round(start * 1000):09d}-{round(end * 1000):09d}_{mode}.mp4"
    target = folder / name
    temp = target.with_suffix(".part.mp4")
    codecs = (
        ["-c", "copy"]
        if mode == "copy"
        else [
            "-c:v",
            "libx264",
            "-crf",
            "17",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    )
    try:
        run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-nostdin",
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0?",
                *codecs,
                "-movflags",
                "+faststart",
                str(temp),
            ]
        )
        secs = probe(temp)["duration_sec"]
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    with db(paths, write=True) as cx:
        row = cx.execute(
            """INSERT INTO clips(youtube_id,start_sec,end_sec,path,mode,duration_sec,created_at)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET
                  duration_sec=excluded.duration_sec,created_at=excluded.created_at RETURNING *""",
            (video_id, start, end, paths.relative(target), mode, secs, now()),
        ).fetchone()
    return dict(row)
