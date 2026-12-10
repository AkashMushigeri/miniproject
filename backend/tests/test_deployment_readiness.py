"""Tests for artifact downloader, CORS configuration, and PostgreSQL URL normalization."""

from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

from backend.app.services.artifact_service import (
    ALL_ARTIFACTS,
    OPTIONAL_ARTIFACTS,
    REQUIRED_ARTIFACTS,
    ensure_artifacts,
)


class _QuietHandler(SimpleHTTPRequestHandler):
    auth_headers_seen: list[str | None] = []

    def do_GET(self):
        self.auth_headers_seen.append(self.headers.get("Authorization"))
        super().do_GET()

    def log_message(self, format, *args):
        return


def test_artifact_downloader_skips_existing_and_downloads_missing(tmp_path):
    # Prepare fake remote artifact server directory
    remote_dir = tmp_path / "remote"
    remote_dir.mkdir()
    for name in REQUIRED_ARTIFACTS:
        (remote_dir / name).write_bytes(b"joblib-stub-" + name.encode("utf-8"))
    # Include only calibrators.joblib; omit pubmedqa_model.joblib to test optional 404 handling
    (remote_dir / "calibrators.joblib").write_bytes(b"cal-stub")

    local_dir = tmp_path / "local"
    local_dir.mkdir()
    # Pre-populate one file locally to verify it is skipped and untouched
    (local_dir / "tier1_mcq_model.joblib").write_bytes(b"already-present")

    _QuietHandler.auth_headers_seen = []
    handler = partial(_QuietHandler, directory=str(remote_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        res = ensure_artifacts(
            artifacts_dir=local_dir,
            base_url=f"http://127.0.0.1:{port}/",
            auth_token="test-token-123",
            timeout_seconds=10.0,
        )
    finally:
        server.shutdown()
        server.server_close()

    assert "tier1_mcq_model.joblib" in res["skipped"]
    assert (local_dir / "tier1_mcq_model.joblib").read_bytes() == b"already-present"
    for name in REQUIRED_ARTIFACTS:
        assert (local_dir / name).is_file()
        assert (local_dir / name).stat().st_size > 0
    assert (local_dir / "calibrators.joblib").is_file()
    assert "pubmedqa_model.joblib" in res["errors"]
    assert not any(p.name.endswith(".tmp") for p in local_dir.iterdir())
    assert all(h == "Bearer test-token-123" for h in _QuietHandler.auth_headers_seen)
    assert len(_QuietHandler.auth_headers_seen) == len(ALL_ARTIFACTS) - 1  # skipped tier1_mcq_model.joblib


def test_cors_allows_vercel_frontend(test_client):
    client, _ = test_client
    for origin in (
        "https://confiroute-miniproject.vercel.app",
        "https://miniproject-git-dev-akashmushigeri.vercel.app",
    ):
        resp = client.options(
            "/api/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization,Content-Type",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == origin


def test_requirements_txt_contains_only_valid_packages():
    req_path = Path(__file__).resolve().parents[1] / "requirements.txt"
    lines = [ln.strip() for ln in req_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    assert not any(ln.startswith("PYTHON_VERSION") for ln in lines)
    assert any(ln.startswith("fastapi") for ln in lines)
    assert any(ln.startswith("uvicorn") for ln in lines)



def test_render_deployment_structure_and_artifacts():
    root = Path(__file__).resolve().parents[2]
    req_lines = [
        ln.strip()
        for ln in (root / "backend" / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert any(ln.startswith("uvicorn[standard]") for ln in req_lines)
    assert (root / "backend" / "__init__.py").is_file()
    assert (root / "backend" / "app" / "__init__.py").is_file()
    assert (root / "backend" / ".python-version").read_text(encoding="utf-8").strip() == "3.11.11"
    render_yml = (root / "render.yaml").read_text(encoding="utf-8")
    assert "python -m uvicorn backend.app.main:app" in render_yml
    assert "--port $PORT" in render_yml
    for name in REQUIRED_ARTIFACTS:
        art_path = root / "artifacts" / name
        assert art_path.is_file() and art_path.stat().st_size > 0, f"Missing required artifact: {name}"
