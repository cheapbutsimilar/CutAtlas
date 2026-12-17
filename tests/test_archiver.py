import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import VID, VID2
from PIL import Image
from yt_dlp.utils import match_filter_func

from archiver import media, queue
from archiver.download import download, fetch, forget_missing
from cutatlas.db import db, get_video, reconcile


def test_exact_minimum_interval_with_fractional_start():
    # Subtracting these two doubles gives 0.03999999999999915.
    media.validate_range(25.0, 25.04, 35.062132, "accurate")
    with pytest.raises(ValueError):
        media.validate_range(25.0, 25.039, 35.062132, "accurate")


def test_shots_and_clip_accuracy(movie):
    result = media.analyze(movie, VID)
    folder = movie.resolve(result["shot_path"])
    data = json.loads((folder / "shots.json").read_text())
    times = [s["time_sec"] for s in data["shots"]]
    assert times == pytest.approx([0, 1, 2], abs=0.04)
    assert data["threshold"] == 0.35 and data["shots"][-1]["end_sec"] == pytest.approx(3, abs=0.04)
    assert data["scan_id"] == folder.name
    assert data["shots"][0]["scene_score"] == 0
    assert all(s["scene_score"] > 0.35 for s in data["shots"][1:])
    for s in data["shots"]:
        with Image.open(folder / s["file"]) as image:
            assert image.width == 480
    assert (folder / "contact-001.jpg").stat().st_size > 3000
    second = media.analyze(movie, VID, 0.25)
    assert second["shot_path"] != result["shot_path"] and not folder.exists()
    one = media.clip(movie, VID, 0.25, 2.35)
    again = media.clip(movie, VID, 0.25, 2.35)
    assert again["id"] == one["id"]
    assert media.probe(movie.resolve(one["path"]))["duration_sec"] == pytest.approx(2.1, abs=0.04)
    copied = media.clip(movie, VID, 1, 2, "copy")
    assert 0.9 < copied["duration_sec"] < 1.15
    for invalid in ((-1, 1), (1, 1), (2, 4), (2, 1), (0, 0.01), (0, float("nan"))):
        with pytest.raises(ValueError):
            media.clip(movie, VID, *invalid)
    with pytest.raises(ValueError):
        media.analyze(movie, VID, 1.5)


def test_first_frame_and_no_redownload(movie, monkeypatch):
    monkeypatch.setattr("archiver.download.fetch", lambda *_: pytest.fail("unexpected transfer"))
    result = download(movie, VID, threshold=1.0)
    assert result["reused"] and result["shot_count"] == 1
    assert "shot_count" not in download(movie, VID)
    movie.resolve(result["downloaded_path"]).unlink()
    assert reconcile(movie) == 1
    with db(movie) as cx:
        assert get_video(cx, VID)["shot_path"] is None
        assert not get_video(cx, VID)["downloaded_path"]


def test_no_double_download_under_contention(library, monkeypatch):
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: queue.enqueue(library, "download", VID), range(18)))
    assert len(set(ids)) == 1
    count = []

    def fake(paths, job):
        count.append(job["id"])
        return {"ok": True}

    monkeypatch.setattr(queue, "execute", fake)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda _: queue.work(library), range(3)))
    assert count == [ids[0]]


def test_interruption_pause_retry_and_failure(library, monkeypatch):
    one = queue.enqueue(library, "download", VID)
    two = queue.enqueue(library, "download", VID2)
    with db(library, write=True) as cx:
        cx.execute("UPDATE jobs SET state='running',attempts=1 WHERE id=?", (one,))
    queue.set_paused(library, True)
    assert queue.work(library) == []
    assert queue.get_job(library, one)["state"] == "queued"
    queue.change(library, two, "cancel")

    def fail(*args, **kwargs):
        raise RuntimeError("simulated network error")

    monkeypatch.setattr(queue, "download", fail)
    queue.set_paused(library, False)
    assert queue.work(library)[0]["state"] == "failed"
    assert queue.get_job(library, one)["attempts"] == 2
    assert queue.get_job(library, two)["state"] == "cancelled"
    queue.change(library, one, "retry")
    queue.change(library, two, "retry")
    monkeypatch.setattr(queue, "download", lambda *a, **kw: {"ok": True})
    assert queue.work(library, only=[two])[0]["id"] == two
    assert queue.work(library)[0]["id"] == one
    assert queue.get_job(library, one)["attempts"] == 3
    with pytest.raises(ValueError):
        queue.change(library, one, "cancel")
    stop = threading.Event()
    stop.set()
    assert queue.work(library, stop=stop) == []


def test_service_rate_limit_preserves_remaining_transfers(library, monkeypatch):
    one, two = queue.enqueue_many(library, "download", [VID, VID2])
    calls = []

    def limited(paths, vid, **kwargs):
        calls.append(vid)
        raise RuntimeError("HTTP Error 429: Too Many Requests")

    monkeypatch.setattr(queue, "download", limited)
    result = queue.work(library)
    assert calls == [VID]
    assert result[0]["state"] == "failed" and "429" in result[0]["error"]
    assert queue.get_job(library, two)["state"] == "queued"
    with db(library) as cx:
        assert queue.is_paused(cx)
    assert queue.change(library, one, "retry") == one
    assert queue.work(library) == []
    monkeypatch.setattr(queue, "download", lambda *args, **kwargs: {"ok": True})
    queue.set_paused(library, False)
    assert [r["id"] for r in queue.work(library)] == [one, two]


def test_retire_only_orphan(paths):
    file = paths.home / "download-archive.txt"
    file.write_text(f"youtube {VID}\nyoutube {VID2}\nother {VID}\n", encoding="utf8")
    forget_missing(file, VID)
    assert file.read_text(encoding="utf8") == f"youtube {VID2}\nother {VID}\n"


def test_download_command_checks_owner_and_resumes(paths, reg, monkeypatch):
    args = []
    owner = reg.sources["genshin.kr"].channel_id
    stage = paths.resolve(f".incoming/{VID}")

    class Download:
        returncode = 0
        stdout = ["PROGRESS  25.0%  1MiB/s"]

        def __init__(self, command, **kwargs):
            args.extend(command)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            (stage / "source.mp4").write_bytes(b"media")

    monkeypatch.setattr("archiver.download.subprocess.Popen", Download)
    progress = []
    result = fetch(paths, VID, owner, 1080, "edge", 3, "2M", lambda f, s: progress.append(f))
    assert result == stage / "source.mp4" and progress == [0.15]
    assert {
        "--continue",
        "--part",
        "--no-playlist",
        "--ignore-config",
        "--abort-on-unavailable-fragments",
    } <= set(args)
    for flag, value in {
        "--cookies-from-browser": "edge",
        "--sleep-interval": "3",
        "--max-sleep-interval": "4.5",
        "--limit-rate": "2M",
        "--download-archive": str(paths.home / "download-archive.txt"),
    }.items():
        assert args[args.index(flag) + 1] == value
    allow = match_filter_func(args[args.index("--match-filters") + 1])
    assert allow({"channel_id": owner}) is None
    assert allow({"channel_id": reg.sources["hsr.en"].channel_id}) is not None
    assert allow({}) is not None
    assert args[-1] == f"https://www.youtube.com/watch?v={VID}"
    with pytest.raises(ValueError):
        fetch(paths, VID, "bad-owner", 1080, None, 2, None, None)
    with pytest.raises(ValueError):
        fetch(paths, VID, owner, 1080, None, 2, "2M --other", None)


def test_bulk_reservation_is_atomic_and_ordered(library):
    with pytest.raises(LookupError):
        queue.enqueue_many(library, "download", [VID, "missing"])
    with db(library) as cx:
        assert cx.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
    ids = queue.enqueue_many(library, "download", [VID2, VID, VID2], rate="2M")
    assert len(ids) == 2 and ids[0] < ids[1]
    assert queue.enqueue_many(library, "download", [VID, VID2]) == ids[::-1]
    assert queue.get_job(library, ids[0])["params"]["rate"] == "2M"
