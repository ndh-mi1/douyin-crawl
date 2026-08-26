"""Tests for Phase 10 local web UI (mocked pipeline)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

import config
from core.pipeline import JobStatus, write_status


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
    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)

    app = webui.create_app()
    with TestClient(app) as test_client:
        yield test_client, jobs, out


def test_health(client) -> None:
    test_client, *_ = client
    res = test_client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_index_html(client) -> None:
    test_client, *_ = client
    res = test_client.get("/")
    assert res.status_code == 200
    body = res.text.lower()
    assert "dịch video" in body
    assert "lồng tiếng" in body
    assert "bắt đầu dịch video" in body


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
                input=str(video_path),
                output=str(output),
            ),
        )

    with patch("webui.run_pipeline", side_effect=fake_run):
        res = test_client.post(
            "/api/jobs",
            data={"dub": "false", "model": "tiny", "device": "cpu"},
            files={"video": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
        )
    assert res.status_code == 200
    job_id = res.json()["job_id"]
    # Wait briefly for background thread
    import time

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


def test_reject_bad_extension(client) -> None:
    test_client, *_ = client
    res = test_client.post(
        "/api/jobs",
        data={"dub": "false"},
        files={"video": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400
