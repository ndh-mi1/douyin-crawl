"""Tests for Phase 10 local web UI (mocked pipeline)."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import patch

import pytest

import config
from core.pipeline import JobStatus, write_status
from core.transcriber import TranscriptSegment, segments_to_json


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import webui

    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    jobs.mkdir()
    out.mkdir()
    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "TEMP_DIR", tmp_path / "temp")
    monkeypatch.setattr(config, "PUBLISH_DIR", out / "reels")
    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)
    monkeypatch.setattr(webui.config, "TEMP_DIR", tmp_path / "temp")
    monkeypatch.setattr(webui.config, "PUBLISH_DIR", out / "reels")

    app = webui.create_app()
    with TestClient(app) as test_client:
        yield test_client, jobs, out


def _running_status(job_id: str, planned: Path) -> JobStatus:
    status = JobStatus(job_id=job_id, status="running", stage="render", progress=95.0)
    status.artifacts["planned_output"] = str(planned)
    return status


def test_startup_settles_jobs_left_running_by_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A restart kills the worker thread; status.json would say "running" forever."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import webui

    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    jobs.mkdir()
    out.mkdir()
    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)

    finished_out = out / "finished.mp4"
    finished_out.write_bytes(b"fake mp4")
    finished_dir = jobs / "job_finished"
    finished_dir.mkdir()
    write_status(
        finished_dir / "status.json", _running_status("job_finished", finished_out)
    )

    broken_dir = jobs / "job_broken"
    broken_dir.mkdir()
    write_status(
        broken_dir / "status.json",
        _running_status("job_broken", out / "never_written.mp4"),
    )

    with patch.object(webui, "_is_playable", lambda path: path == finished_out):
        with TestClient(webui.create_app()):
            pass

    from core.pipeline import read_status

    finished = read_status(finished_dir / "status.json")
    assert finished.status == "done"
    assert finished.progress == 100.0
    assert finished.output == str(finished_out)

    broken = read_status(broken_dir / "status.json")
    assert broken.status == "error"
    assert "khởi động lại" in (broken.error or "")


def test_interrupted_job_turns_done_once_ffmpeg_finishes_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FFmpeg outlives the restart, so a job marked interrupted can still finish."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import webui
    from core.pipeline import read_status

    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    jobs.mkdir()
    out.mkdir()
    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)

    rendering = out / "half_written.mp4"
    rendering.write_bytes(b"partial")
    job_dir = jobs / "job_mid_render"
    job_dir.mkdir()
    status = _running_status("job_mid_render", rendering)
    write_status(job_dir / "status.json", status)

    playable = {"ready": False}
    monkeypatch.setattr(webui, "_is_playable", lambda path: playable["ready"])

    with TestClient(webui.create_app()) as test_client:
        assert read_status(job_dir / "status.json").status == "error"

        # FFmpeg finishes; the next poll must flip the job to done on its own.
        playable["ready"] = True
        payload = test_client.get("/api/jobs/job_mid_render").json()

    assert payload["status"] == "done"
    assert payload["output"] == str(rendering)
    assert read_status(job_dir / "status.json").status == "done"


def test_health(client) -> None:
    test_client, *_ = client
    with patch(
        "core.system_health.probe_ffmpeg",
        return_value=(True, "ffmpeg", None),
    ):
        res = test_client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["ffmpeg_ok"] is True
    assert "keep_music_available" in data
    assert "douyin_cookies_ok" in data
    assert "recommended_audio_mode" in data


def test_feed_api_reports_each_channel(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")

    test_client, *_ = client
    urls = ["https://www.douyin.com/user/AAA", "https://www.douyin.com/user/BBB"]
    for url in urls:
        added = test_client.post("/api/channels", json={"url": url, "daily_limit": 3})
        assert added.status_code == 200

    data = test_client.get("/api/feed").json()
    assert data["config"]["channel_urls"] == urls
    assert [c["url"] for c in data["channels"]] == urls
    assert all(c["daily_limit"] == 3 for c in data["channels"])


def test_legacy_feed_config_never_deletes_channels(client, tmp_path, monkeypatch) -> None:
    """A stale browser tab posting its own list once wiped the real channels."""
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    test_client, *_ = client

    for url in ("https://www.douyin.com/user/AAA", "https://www.douyin.com/user/BBB"):
        assert test_client.post("/api/channels", json={"url": url}).status_code == 200

    stale = test_client.post(
        "/api/feed/config",
        json={"channel_urls": ["https://www.douyin.com/user/OLD"], "daily_limit": 3},
    )
    assert stale.status_code == 200

    urls = {c["url"] for c in test_client.get("/api/channels").json()["channels"]}
    assert urls == {
        "https://www.douyin.com/user/AAA",
        "https://www.douyin.com/user/BBB",
    }, "a stale tab must neither delete channels nor resurrect old ones"


def test_legacy_feed_config_updates_known_channel(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    test_client, *_ = client

    url = "https://www.douyin.com/user/AAA"
    test_client.post("/api/channels", json={"url": url, "daily_limit": 2})
    test_client.post("/api/feed/config", json={"channel_urls": [url], "daily_limit": 5})

    channels = test_client.get("/api/channels").json()["channels"]
    assert len(channels) == 1
    assert channels[0]["daily_limit"] == 5


def test_channel_crud_api(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    test_client, *_ = client

    created = test_client.post(
        "/api/channels",
        json={"url": "https://www.douyin.com/user/AAA", "name": "Kênh A", "daily_limit": 2},
    )
    assert created.status_code == 200, created.text
    channel_id = created.json()["id"]

    listing = test_client.get("/api/channels").json()
    assert [c["label"] for c in listing["channels"]] == ["Kênh A"]
    assert listing["channels"][0]["daily_limit"] == 2
    assert listing["max_channels"] == config.FEED_MAX_CHANNELS

    edited = test_client.post(
        f"/api/channels/{channel_id}", json={"name": "Kênh mới", "quality_preset": "fast"}
    )
    assert edited.status_code == 200
    detail = test_client.get(f"/api/channels/{channel_id}").json()
    assert detail["label"] == "Kênh mới"
    assert detail["quality_preset"] == "fast"
    assert detail["videos"] == []

    assert test_client.delete(f"/api/channels/{channel_id}").status_code == 200
    assert test_client.get("/api/channels").json()["channels"] == []
    assert test_client.get(f"/api/channels/{channel_id}").status_code == 404


def test_delete_channel_removes_its_videos(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed
    import webui
    from core.pipeline import JobStatus, write_status

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    test_client, jobs, out = client
    publish = out / "reels"
    publish.mkdir(exist_ok=True)
    monkeypatch.setattr(config, "PUBLISH_DIR", publish)
    monkeypatch.setattr(webui.config, "PUBLISH_DIR", publish)

    created = test_client.post(
        "/api/channels",
        json={"url": "https://www.douyin.com/user/AAA", "name": "Kênh A"},
    )
    channel_id = created.json()["id"]

    mp4 = out / "clip1_vi.mp4"
    mp4.write_bytes(b"MP4")
    job_dir = jobs / "job-clip1"
    job_dir.mkdir()
    write_status(
        job_dir / "status.json",
        JobStatus(
            job_id="job-clip1",
            status="done",
            stage="done",
            progress=100.0,
            output=str(mp4),
            artifacts={"feed_channel_id": channel_id, "douyin_video_id": "clip1"},
        ),
    )
    feed.save_feed_state(
        feed.FeedState(
            channels={
                channel_id: feed.ChannelProgress(catalog=[{"video_id": "clip1"}])
            }
        )
    )

    resp = test_client.delete(f"/api/channels/{channel_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["deleted"]["outputs"] >= 1
    assert body["deleted"]["jobs"] >= 1
    assert not mp4.is_file()
    assert not job_dir.is_dir()
    assert test_client.get("/api/library?channel_id=" + channel_id).json()["items"] == []


def test_add_channel_refuses_beyond_the_cap(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    monkeypatch.setattr(config, "FEED_MAX_CHANNELS", 2)
    test_client, *_ = client

    for i in range(2):
        assert test_client.post(
            "/api/channels", json={"url": f"https://www.douyin.com/user/{i}"}
        ).status_code == 200

    refused = test_client.post(
        "/api/channels", json={"url": "https://www.douyin.com/user/extra"}
    )
    assert refused.status_code == 400
    assert "Tối đa" in refused.json()["detail"]


def test_library_filters_by_channel(client, tmp_path, monkeypatch) -> None:
    test_client, jobs, out = client

    def make_job(job_id: str, channel_id: str | None) -> None:
        job_dir = jobs / job_id
        job_dir.mkdir()
        output = out / f"{job_id}.mp4"
        output.write_bytes(b"MP4")
        arts = {"douyin_title": job_id}
        if channel_id:
            arts["feed_channel_id"] = channel_id
        write_status(
            job_dir / "status.json",
            JobStatus(
                job_id=job_id,
                status="done",
                stage="done",
                progress=100.0,
                output=str(output),
                artifacts=arts,
            ),
        )

    make_job("job_a", "chan-a")
    make_job("job_b", "chan-b")
    make_job("job_manual", None)

    everything = test_client.get("/api/library").json()["items"]
    assert {x["job_id"] for x in everything} == {"job_a", "job_b", "job_manual"}

    only_a = test_client.get("/api/library?channel_id=chan-a").json()["items"]
    assert [x["job_id"] for x in only_a] == ["job_a"]

    # The single-link page must not mix a channel's output into its list.
    loose = test_client.get("/api/library?channel_id=none").json()["items"]
    assert [x["job_id"] for x in loose] == ["job_manual"]


def test_feed_config_caps_channel_count(client, tmp_path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    monkeypatch.setattr(config, "FEED_MAX_CHANNELS", 5)

    test_client, *_ = client
    for i in range(9):
        test_client.post("/api/channels", json={"url": f"https://www.douyin.com/user/{i}"})

    data = test_client.get("/api/feed").json()
    assert len(data["config"]["channel_urls"]) == 5


def test_glossary_api(client, tmp_path, monkeypatch) -> None:
    test_client, *_ = client
    import config

    path = tmp_path / "glossary_user.json"
    monkeypatch.setattr(config, "GLOSSARY_USER_FILE", path)
    res = test_client.post(
        "/api/glossary",
        json={"entries": {"测试": "thử"}},
    )
    assert res.status_code == 200
    assert res.json()["count"] == 1
    get_res = test_client.get("/api/glossary")
    assert get_res.json()["user"].get("测试") == "thử"


def test_index_html(client) -> None:
    test_client, *_ = client
    res = test_client.get("/")
    assert res.status_code == 200
    body = res.text.lower()
    assert "douyin-crawl" in body
    assert "lồng tiếng" in body
    assert "bắt đầu dịch" in body
    assert 'value="medium" selected' in res.text or "value='medium' selected" in res.text
    # Landing page runs every channel without opening each one.
    assert "btnRunAllChannels" in res.text
    assert "Chạy toàn bộ kênh" in res.text
    assert "progress-bar" in body
    assert "btncontinue" in body
    assert "preview" in body
    assert "douyinurl" in body
    assert 'id="library"' in res.text
    assert "work-three-col" in body or "workthreecol" in body.replace("-", "")
    assert "tools-feed" in body
    assert "livebadge" in body.replace("-", "")
    # Landing page is the channel menu; channel pages live under #/kenh/<id>.
    assert 'id="channelgrid"' in body
    assert 'id="btnaddchannel"' in body
    assert "#/kenh" in body
    assert "#577590" in res.text
    assert "be+vietnam+pro" in body
    assert "preset" in body
    assert "health-bar" in body
    assert "id=\"workspacenav\"" in body.replace("-", "")
    fav = test_client.get("/favicon.ico")
    assert fav.status_code == 200


def test_start_job_mocked(client) -> None:
    test_client, jobs, out = client

    def fake_run(video_path, **kwargs):
        job_id = kwargs["job_id"]
        status_path = jobs / job_id / "status.json"
        output = out / f"{Path(video_path).stem}_vi.mp4"
        output.write_bytes(b"mp4")
        write_status(
            status_path,
            JobStatus(
                job_id=job_id,
                status="done",
                stage="done",
                progress=100.0,
                input=str(video_path),
                output=str(output),
            ),
        )

    with patch("webui.run_pipeline", side_effect=fake_run):
        res = test_client.post(
            "/api/jobs",
            data={
                "audio_mode": "subs",
                "model": "tiny",
                "device": "cpu",
                "pause_for_review": "false",
            },
            files={"video": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
        )
    assert res.status_code == 200
    job_id = res.json()["job_id"]
    for _ in range(100):
        st = test_client.get(f"/api/jobs/{job_id}")
        if st.json().get("status") == "done":
            break
        time.sleep(0.05)
    st = test_client.get(f"/api/jobs/{job_id}")
    assert st.status_code == 200
    assert st.json()["status"] == "done"
    out_res = test_client.get(f"/api/jobs/{job_id}/output")
    assert out_res.status_code == 200
    assert out_res.content.startswith(b"mp4")
    assert out_res.headers.get("content-type", "").startswith("video/")
    disp = (out_res.headers.get("content-disposition") or "").lower()
    assert "attachment" not in disp
    dl = test_client.get(f"/api/jobs/{job_id}/output", params={"download": "1"})
    assert dl.status_code == 200
    assert "attachment" in (dl.headers.get("content-disposition") or "").lower()


def test_transcript_and_continue_api(client) -> None:
    test_client, jobs, out = client
    job_id = "reviewjob1"
    root = jobs / job_id
    root.mkdir(parents=True)
    segments = [
        TranscriptSegment(0.0, 1.0, "你好", translation="xin chào"),
        TranscriptSegment(1.0, 2.0, "世界", translation="thế giới"),
    ]
    segments_to_json(segments, root / "transcript.json")
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="waiting_review",
            stage="review",
            progress=48.0,
            input=str(root / "clip.mp4"),
            dub=True,
            keep_music=True,
            artifacts={"planned_output": str(out / "clip_vi.mp4")},
        ),
    )

    tr = test_client.get(f"/api/jobs/{job_id}/transcript")
    assert tr.status_code == 200
    assert len(tr.json()["segments"]) == 2

    continued: dict = {}

    def fake_continue(jid, **kwargs):
        continued["job_id"] = jid
        continued["segments"] = kwargs.get("segments")
        output = out / "clip_vi.mp4"
        output.write_bytes(b"mp4")
        write_status(
            jobs / jid / "status.json",
            JobStatus(
                job_id=jid,
                status="done",
                stage="done",
                progress=100.0,
                output=str(output),
            ),
        )

    with patch("webui.continue_pipeline", side_effect=fake_continue):
        res = test_client.post(
            f"/api/jobs/{job_id}/continue",
            json={
                "segments": [
                    {
                        "start": 0.0,
                        "end": 1.0,
                        "text": "你好",
                        "translation": "chào bạn",
                    },
                    {
                        "start": 1.0,
                        "end": 2.0,
                        "text": "世界",
                        "translation": "thế giới",
                    },
                ]
            },
        )
    assert res.status_code == 200
    for _ in range(100):
        if continued.get("job_id") == job_id:
            break
        time.sleep(0.05)
    assert continued["job_id"] == job_id
    assert continued["segments"][0].translation == "chào bạn"


def test_reject_bad_extension(client) -> None:
    test_client, *_ = client
    res = test_client.post(
        "/api/jobs",
        data={"audio_mode": "subs"},
        files={"video": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400


def test_library_hides_done_without_output(client) -> None:
    test_client, jobs, out = client
    job_id = "ghostdone1"
    root = jobs / job_id
    root.mkdir(parents=True)
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="done",
            stage="done",
            progress=100.0,
            input="x.mp4",
            output=str(out / "missing_vi.mp4"),
        ),
    )
    res = test_client.get("/api/library")
    assert res.status_code == 200
    assert not any(it["job_id"] == job_id for it in res.json()["items"])


def test_library_lists_done_job(client) -> None:
    test_client, jobs, out = client
    job_id = "libjob1"
    root = jobs / job_id
    root.mkdir(parents=True)
    output = out / "done.mp4"
    output.write_bytes(b"mp4")
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="done",
            stage="done",
            progress=100.0,
            input="x.mp4",
            output=str(output),
            artifacts={"douyin_video_id": "vid9", "douyin_title": "demo"},
        ),
    )
    res = test_client.get("/api/library")
    assert res.status_code == 200
    items = res.json()["items"]
    assert any(it["job_id"] == job_id and it["output_ready"] for it in items)


def _done_job_with_reels_assets(jobs: Path, out: Path, job_id: str) -> tuple[Path, Path]:
    root = jobs / job_id
    root.mkdir(parents=True)
    output = out / f"{job_id}.mp4"
    output.write_bytes(b"mp4")
    reels = out / "reels" / job_id
    reels.mkdir(parents=True)
    cover = reels / "cover.jpg"
    cover.write_bytes(b"\xff\xd8\xff\xe0jpegdata")
    part = reels / "part01.mp4"
    part.write_bytes(b"partdata")
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="done",
            stage="done",
            progress=100.0,
            input="x.mp4",
            output=str(output),
            artifacts={
                "cover": str(cover),
                "cover_title": "Vòng tay ngọc từ xương cừu",
                "parts": f'["{part.as_posix()}"]',
            },
        ),
    )
    return cover, part


def test_library_offers_the_cover_and_the_reels_parts(client) -> None:
    test_client, jobs, out = client
    _done_job_with_reels_assets(jobs, out, "reelsjob1")

    items = test_client.get("/api/library").json()["items"]
    item = next(it for it in items if it["job_id"] == "reelsjob1")

    assert item["cover_ready"] is True
    assert item["cover_url"] == "/api/jobs/reelsjob1/cover"
    assert [p["index"] for p in item["parts"]] == [1]


def test_the_cover_and_part_files_can_be_downloaded(client) -> None:
    test_client, jobs, out = client
    _done_job_with_reels_assets(jobs, out, "reelsjob2")

    cover = test_client.get("/api/jobs/reelsjob2/cover")
    assert cover.status_code == 200
    assert cover.headers["content-type"] == "image/jpeg"

    part = test_client.get("/api/jobs/reelsjob2/parts/1")
    assert part.status_code == 200
    assert part.content == b"partdata"

    assert test_client.get("/api/jobs/reelsjob2/parts/9").status_code == 404


def test_a_job_without_reels_assets_reports_none(client) -> None:
    test_client, jobs, out = client
    job_id = "plainjob"
    root = jobs / job_id
    root.mkdir(parents=True)
    output = out / "plain.mp4"
    output.write_bytes(b"mp4")
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="done",
            stage="done",
            progress=100.0,
            output=str(output),
        ),
    )

    items = test_client.get("/api/library").json()["items"]
    item = next(it for it in items if it["job_id"] == job_id)

    assert item["cover_ready"] is False
    assert item["cover_url"] is None
    assert item["parts"] == []
    assert test_client.get(f"/api/jobs/{job_id}/cover").status_code == 404


def test_library_marks_stale_running_job(client) -> None:
    test_client, jobs, _ = client
    job_id = "stalejob1"
    root = jobs / job_id
    root.mkdir(parents=True)
    write_status(
        root / "status.json",
        JobStatus(
            job_id=job_id,
            status="running",
            stage="transcribe",
            progress=28.0,
            input="x.mp4",
        ),
    )
    res = test_client.get("/api/library")
    stale = next(it for it in res.json()["items"] if it["job_id"] == job_id)
    assert stale["stale"] is True
    assert stale["running"] is False


def test_get_job_live_fields(client) -> None:
    import json
    from datetime import datetime, timedelta, timezone

    test_client, jobs, _ = client
    job_id = "livejob1"
    root = jobs / job_id
    root.mkdir(parents=True)
    (root / "clip.mp4").write_bytes(b"mp4")
    old = (datetime.now(timezone.utc) - timedelta(seconds=300)).isoformat()
    status = JobStatus(
        job_id=job_id,
        status="running",
        stage="transcribe",
        progress=28.0,
        input=str(root / "clip.mp4"),
        updated_at=old,
    )
    (root / "status.json").write_text(
        json.dumps(status.to_dict(), ensure_ascii=False),
        encoding="utf-8",
    )
    res = test_client.get(f"/api/jobs/{job_id}")
    data = res.json()
    assert data["live_state"] == "stale"
    assert data["stale"] is True
    assert data["seconds_since_update"] >= 300
    assert data.get("source_url")


def test_douyin_ingest_share_paste_mocked(client, tmp_path: Path) -> None:
    test_client, jobs, out = client
    from core.douyin_source.types import AcquireResult, DouyinVideoMeta

    fake_video = tmp_path / "dy.mp4"
    fake_video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    captured: dict = {}

    def fake_ingest(url, **kwargs):
        captured["url"] = url
        return [
            AcquireResult(
                meta=DouyinVideoMeta(video_id="x1", webpage_url=url, title="t"),
                local_path=fake_video,
            )
        ]

    def fake_run(video_path, **kwargs):
        job_id = kwargs["job_id"]
        write_status(
            jobs / job_id / "status.json",
            JobStatus(
                job_id=job_id,
                status="done",
                stage="done",
                progress=100.0,
                input=str(video_path),
                output=str(out / "o.mp4"),
            ),
        )
        (out / "o.mp4").write_bytes(b"mp4")

    paste = "abc #tag https://v.douyin.com/AbCdEfGh/ 复制此链接"
    with (
        patch("core.douyin_source.ingest_douyin_url", side_effect=fake_ingest),
        patch("webui.run_pipeline", side_effect=fake_run),
    ):
        res = test_client.post(
            "/api/douyin/ingest",
            data={
                "url": paste,
                "limit": "1",
                "audio_mode": "subs",
                "pause_for_review": "false",
            },
        )
    assert res.status_code == 200, res.text
    assert res.json()["extracted_url"] == "https://v.douyin.com/AbCdEfGh"
    assert captured["url"] == "https://v.douyin.com/AbCdEfGh"


def test_feed_api(client) -> None:
    test_client, _, _ = client
    res = test_client.get("/api/feed")
    assert res.status_code == 200
    assert "config" in res.json()

    res2 = test_client.post(
        "/api/feed/config",
        json={"channel_url": "https://www.douyin.com/user/MS4wLjABAAAAtest", "daily_limit": 3},
    )
    assert res2.status_code == 200

    with patch("core.channel_feed.run_channel_feed", return_value={"status": "disabled"}):
        res3 = test_client.post("/api/feed/run", data={"force": "false"})
    assert res3.status_code == 200

    with patch(
        "core.channel_feed.run_channel_feed",
        return_value={
            "status": "busy",
            "message": "Feed đang chạy (Dáng Đẹp Mỗi Ngày).",
            "busy_channel": "Dáng Đẹp Mỗi Ngày",
        },
    ):
        busy = test_client.post("/api/feed/run", data={"force": "true"})
    assert busy.status_code == 409
    body = busy.json()
    assert "Dáng" in body["detail"]["message"]


def test_library_move_and_delete(client) -> None:
    test_client, jobs, out = client

    # Create a dummy completed job
    job_id = "test_job_123"
    (jobs / job_id).mkdir(parents=True, exist_ok=True)
    out_video = out / f"{job_id}.mp4"
    out_video.write_bytes(b"dummy mp4 content")
    status = JobStatus(
        job_id=job_id,
        status="done",
        stage="done",
        progress=100.0,
        input="dummy.mp4",
        output=str(out_video),
        artifacts={"channel_id": "ch_a", "channel_name": "Channel A", "douyin_title": "Video 1"},
    )
    write_status(jobs / job_id / "status.json", status)

    # Check list library
    res = test_client.get("/api/library")
    assert res.status_code == 200
    items = res.json()["items"]
    assert any(x["job_id"] == job_id for x in items)

    # Filter by channel
    res_ch_a = test_client.get("/api/library?channel_id=ch_a")
    assert len(res_ch_a.json()["items"]) == 1

    res_ch_b = test_client.get("/api/library?channel_id=ch_b")
    assert len(res_ch_b.json()["items"]) == 0

    # Move to channel B
    res_move = test_client.post(
        f"/api/library/{job_id}/move",
        json={"channel_id": "ch_b", "channel_name": "Channel B"},
    )
    assert res_move.status_code == 200
    assert res_move.json()["channel_id"] == "ch_b"

    res_ch_b2 = test_client.get("/api/library?channel_id=ch_b")
    assert len(res_ch_b2.json()["items"]) == 1

    # Delete library item
    res_del = test_client.delete(f"/api/library/{job_id}")
    assert res_del.status_code == 200
    assert not (jobs / job_id).exists()
    assert not out_video.exists()


def test_html_routes(client) -> None:
    test_client, _, _ = client
    for path in ["/", "/dich-le", "/kenh", "/kho-video"]:
        res = test_client.get(path)
        assert res.status_code == 200
        assert "<html" in res.text.lower()


