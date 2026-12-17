"""Exercise the installed yt-dlp with a loopback byte-range origin, without contacting YouTube."""

import json
import re
import subprocess
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import VID, VID2

from archiver import queue
from archiver.download import fetch
from cutatlas.db import db, get_video


@contextmanager
def origin(payload: bytes):
    ranges = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/clip.mp4":
                self.send_error(404)
                return
            value = self.headers.get("Range", "")
            requested = re.fullmatch(r"bytes=(\d+)-(\d*)", value)
            begin = int(requested[1]) if requested else 0
            end = (
                min(len(payload) - 1, int(requested[2]))
                if requested and requested[2]
                else len(payload) - 1
            )
            ranges.append((begin, end))
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(end - begin + 1))
            self.send_header("Accept-Ranges", "bytes")
            if requested:
                self.send_header("Content-Range", f"bytes {begin}-{end}/{len(payload)}")
            self.end_headers()
            self.wfile.write(payload[begin : end + 1])

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/clip.mp4", ranges
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_resume_bytes_and_channel_filter(movie, reg, monkeypatch, tmp_path):
    """Inject local metadata in place of the network extractor. Keep production downloader flags."""
    with db(movie) as cx:
        src = movie.resolve(get_video(cx, VID)["downloaded_path"])
        owner = get_video(cx, VID2)["channel_id"]
    raw = src.read_bytes()
    prefix = 4096
    assert len(raw) > prefix
    stage = movie.resolve(f".incoming/{VID2}")
    stage.mkdir(parents=True)
    part = stage / "source.mp4.part"
    part.write_bytes(raw[:prefix])
    info = tmp_path / "movie.info.json"
    launch = subprocess.Popen

    def redirect(command, *args, **kwargs):
        if "yt_dlp" in command:
            assert command[-2:] == ["--", f"https://www.youtube.com/watch?v={VID2}"]
            command = [*command[:-2], "--proxy", "", "--load-info-json", str(info)]
        return launch(command, *args, **kwargs)

    monkeypatch.setattr("archiver.download.subprocess.Popen", redirect)
    with origin(raw) as (url, ranges):
        info.write_text(
            json.dumps(
                {
                    "id": VID2,
                    "title": "Local test",
                    "extractor": "youtube",
                    "extractor_key": "Youtube",
                    "channel_id": owner,
                    "duration": 3,
                    "formats": [
                        {
                            "format_id": "mux",
                            "url": url,
                            "ext": "mp4",
                            "height": 180,
                            "width": 320,
                            "vcodec": "avc1",
                            "acodec": "mp4a",
                            "filesize": len(raw),
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(RuntimeError):
            fetch(
                movie, VID2, reg.sources["genshin.kr"].channel_id, 1080, None, 0, None, lambda *_: None
            )
        assert not ranges and part.read_bytes() == raw[:prefix]
        job = queue.enqueue(movie, "download", VID2, sleep=0)
        with db(movie, write=True) as cx:
            cx.execute("UPDATE jobs SET state='running',attempts=1 WHERE id=?", (job,))
        outcome = queue.work(movie, only=[job])[0]
        assert outcome["state"] == "done", outcome["error"]
        assert outcome["attempts"] == 2
        assert ranges and ranges[0][0] == prefix
        assert all(begin >= prefix for begin, _ in ranges)
        assert not part.exists()
        assert outcome["result"]["shot_count"] == 3
        assert (movie.home / "download-archive.txt").read_text().strip() == f"youtube {VID2}"
        # A second queue run should reuse the published file, even though the origin is reachable.
        before = len(ranges)
        queue.enqueue(movie, "download", VID2, sleep=0)
        assert queue.work(movie)[0]["result"]["reused"]
        assert len(ranges) == before
