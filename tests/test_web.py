from concurrent.futures import ThreadPoolExecutor

from conftest import VID, VID2
from fastapi.testclient import TestClient

from archiver.queue import work
from collector.indexer import edit, reclassify
from cutatlas.db import db, export, init
from web.api import create_app


def test_reopening_same_library_checks_identity_without_returning_paths(library, monkeypatch, tmp_path):
    from dataclasses import replace
    from http.client import HTTPConnection

    from cutatlas.__main__ import same_instance

    with TestClient(create_app(library, worker=False)) as api:
        reply = api.head("/api/instance")
        assert reply.status_code == 204
        assert reply.headers["x-cutatlas-instance"] == library.instance_id
        assert str(library.home) not in str(reply.headers)
        calls = []

        def head(self, method, path):
            calls.append((self.host, self.port, method, path))

        class Identity:
            status = reply.status_code

            def getheader(self, key):
                return reply.headers.get(key)

        monkeypatch.setattr(HTTPConnection, "request", head)
        monkeypatch.setattr(HTTPConnection, "getresponse", lambda self: Identity())
        assert same_instance(library, 8765)
        assert not same_instance(replace(library, home=tmp_path / "other"), 8765)
        assert not same_instance(replace(library, rules=tmp_path / "other.json"), 8765)
        assert calls == [("127.0.0.1", 8765, "HEAD", "/api/instance")] * 3


def test_health_and_filters(library):
    with TestClient(create_app(library, worker=False)) as api:
        assert len(api.get("/api/config").json()["games"]) >= 9
        assert api.get("/api/stats").json()["total"] == 2
        assert api.get("/api/videos?source_tier=official&character=Raiden+Shogun").json()["total"] == 1
        assert api.get("/api/videos?game=genshin&game=hsr&locale=KR").json()["total"] == 1
        assert api.get("/api/videos?game=genshin&game=hsr&downloaded=0").json()["total"] == 2
        assert api.get("/api/videos?offset=0&limit=1").json()["items"][0]["youtube_id"] in (VID, VID2)
        assert api.get("/api/videos?limit=1000").status_code == 422
        assert api.get("/api/videos?sort=1%3B").status_code == 422
        assert api.get("/api/videos/unknown").status_code == 404
        assert api.get(f"/api/videos/{VID}/media").status_code == 404
        assert api.get(f"/api/videos/{VID}/shots").json()["total"] == 0
        assert (
            api.post(
                "/api/edit", json={"ids": [VID, VID2], "patch": {"add_tags": ["cel_shading", "sakuga"]}}
            ).status_code
            == 200
        )
        assert api.get("/api/videos?tag=cel_shading&tag=sakuga").json()["total"] == 2
        assert api.get("/api/videos?tag=cel_shading&tag=impact_frames").json()["total"] == 0
        assert (
            api.post("/api/edit", json={"ids": [VID], "patch": {"source_tier": "official"}}).status_code
            == 422
        )
        bad_edit = {"ids": [VID], "patch": {"tags": ["../esc"]}}
        assert api.post("/api/edit", json=bad_edit).status_code == 422
        assert api.get("/api/catalog").json()[0]["youtube_id"] == VID


def test_http_rejects_cross_site_local_files_and_invalid_sources(library):
    with TestClient(create_app(library, worker=False)) as api:
        assert api.get("/api/stats", headers={"host": "fake.example"}).status_code == 400
        assert (
            api.post(
                "/api/queue/pause", json={"paused": True}, headers={"Origin": "https://bad.example"}
            ).status_code
            == 403
        )
        assert (
            api.post(
                "/api/queue/pause", json={"paused": True}, headers={"Sec-Fetch-Site": "cross-site"}
            ).status_code
            == 403
        )
        assert (
            api.post("/api/index", json={"sources": ["https://not-a-registered-source"]}).status_code
            == 422
        )
        assert api.post("/api/download", json={"ids": [VID], "browser": "edge"}).status_code == 422
        assert api.post("/api/download", json={"ids": ["../outside"]}).status_code == 404
        assert api.get(f"/api/videos/{VID}/shots/archive.db").status_code == 404
        assert api.get("/api/clips/1").status_code == 404


def test_queue_from_ui_and_cancellation(library):
    with TestClient(create_app(library, worker=False)) as api:
        assert api.post("/api/queue/pause", json={"paused": True}).json()["paused"]
        jid = api.post("/api/download", json={"ids": [VID]}).json()["jobs"][0]
        assert api.post("/api/download", json={"ids": [VID, VID]}).json()["jobs"] == [jid]
        assert api.get(f"/api/jobs/{jid}").json()["state"] == "queued"
        assert api.get("/api/videos?game=genshin").json()["items"][0]["queue_state"] == "queued"
        assert api.post(f"/api/jobs/{jid}/cancel").status_code == 200
        assert api.post(f"/api/jobs/{jid}/retry").json()["job"] == jid
        assert (
            api.post(
                "/api/index", json={"sources": ["genshin.kr", "hsr.trailers"], "limit": 5}
            ).status_code
            == 202
        )
        assert api.get("/api/queue?limit=1").json()["counts"]["queued"] == 2
        assert api.get("/api/queue?limit=1&offset=1&state=queued").json()["items"][0]["kind"] == "index"
        assert not api.get("/api/queue?state=failed").json()["items"]
        assert api.get("/api/queue?state=anything").status_code == 422
        assert not api.post("/api/queue/pause", json={"paused": False}).json()["paused"]


def test_paused_transfer_reports_limit_job_across_queue_pages(library, monkeypatch):
    def limited(*args, **kwargs):
        raise RuntimeError("HTTP 429")

    monkeypatch.setattr("archiver.queue.download", limited)
    with TestClient(create_app(library, worker=False)) as api:
        first, second = api.post("/api/download", json={"ids": [VID, VID2]}).json()["jobs"]
        work(library)
        state = api.get("/api/queue?limit=1").json()
        assert state["items"][0]["id"] == second
        assert state["paused"] and state["rate_limit_job"] == first
        api.post(f"/api/jobs/{first}/retry")
        api.post("/api/queue/pause", json={"paused": False})
        assert api.get("/api/queue").json()["rate_limit_job"] is None


def test_media_bookmark_clipper_and_range(movie):
    with TestClient(create_app(movie, worker=False)) as api:
        base = f"/api/videos/{VID}"
        response = api.get(base + "/media", headers={"Range": "bytes=0-99"})
        assert response.status_code == 206 and len(response.content) == 100
        assert response.headers["content-range"].startswith("bytes 0-99/")
        assert api.get(base + "/media", headers={"Range": "bytes=900000000000-"}).status_code == 416
        assert api.post(base + "/bookmarks", json={"seconds": 8}).status_code == 422
        b = api.post(base + "/bookmarks", json={"seconds": 1.051, "note": "전환"}).json()
        assert api.post(base + "/bookmarks", json={"seconds": 1.051}).json()["note"] == "전환"
        assert api.get("/api/videos?bookmarked=true").json()["total"] == 1
        path = f"/api/bookmarks/{b['id']}"
        assert api.patch(path, json={"note": "광원 변화"}).json()["note"] == "광원 변화"
        assert api.get(base).json()["bookmarks"][0]["seconds"] == 1.051
        assert api.delete(path).status_code == 200
        assert api.get(base).json()["bookmarks"] == []
        assert api.post(base + "/clips", json={"start": 2, "end": 1}).status_code == 422
        assert api.post(base + "/shots", json={"threshold": 1.01}).status_code == 422
        api.post(base + "/shots", json={"threshold": 0.35})
        api.post(base + "/clips", json={"start": 0.4, "end": 2.3})
        assert all(job["state"] == "done" for job in work(movie))
        shots = api.get(base + "/shots?limit=2&offset=1").json()
        assert len(shots["shots"]) == 2 and shots["total"] == 3
        at = api.get(base + "/shots?limit=2&at=2.2").json()
        assert at["offset"] == 2 and at["shots"][0]["index"] == 3
        assert api.get(base + "/shots?at=-1").status_code == 422
        assert api.get(base + "/shots/" + shots["sheets"][0]).headers["content-type"] == "image/jpeg"
        assert api.get(base + "/shots/shots.json").json()["threshold"] == 0.35
        assert api.get("/api/videos?clipped=1&downloaded=1").json()["total"] == 1
        clip = api.get(base).json()["clips"][0]
        assert (
            "attachment"
            in api.get("/api/clips/" + str(clip["id"]) + "?save=true").headers["content-disposition"]
        )
        assert api.post("/api/download", json={"ids": [VID]}).json()["jobs"] == []


def test_concurrent_bookmarks(movie):
    with TestClient(create_app(movie, worker=False)) as api, ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(
            pool.map(
                lambda _: api.post(f"/api/videos/{VID}/bookmarks", json={"seconds": 0.5}).status_code,
                range(8),
            )
        )
        assert replies == [201] * 8
        with db(movie) as cx:
            assert cx.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0] == 1


def test_searchable_notes_never_export_or_stale(movie):
    base = f"/api/videos/{VID}/bookmarks"
    with TestClient(create_app(movie, worker=False)) as api:

        def contains(q):
            return api.get("/api/videos", params={"q": q}).json()["total"]

        assert "Raiden Shogun" in api.get("/api/config").json()["aliases"]["genshin"]["라이덴 쇼군"]
        m = api.post(base, json={"seconds": 0.5, "note": "임팩트 직전 Flash"}).json()
        key = "/api/bookmarks/" + str(m["id"])
        api.post(base, json={"seconds": 0.8, "note": "후속 폭발"})
        assert contains("쇼군 임팩트 flash") == 1
        api.patch(key, json={"note": "Lightning 낙뢰"})
        assert contains("flash") == 0 and contains("lightning 후속") == 1
        edit(movie, [VID], {"add_tags": ["slow_motion"]})
        assert reclassify(movie) == 2
        assert contains("Raiden 낙뢰 슬로") == 1
        with db(movie, write=True) as cx:
            cx.execute("UPDATE videos SET search='test' WHERE youtube_id=?", (VID,))
            cx.execute("PRAGMA user_version=3")
        init(movie)
        assert contains("lightning") == 1
        api.delete(key)
        assert not contains("lightning") and contains("후속") == 1
        export(movie)
        assert "후속" not in (movie.home / "catalog.json").read_text(encoding="utf8")
