"""Idempotent, atomic ML artifact downloader for ephemeral cloud deployments."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import sys
from typing import Any

import httpx

from backend.app.config import get_settings

logger = logging.getLogger(__name__)

REQUIRED_ARTIFACTS: tuple[str, ...] = (
    "kb_docs.joblib",
    "tfidf_index.joblib",
    "bm25_index.joblib",
    "tier1_mcq_model.joblib",
    "tier2_mcq_model.joblib",
)

OPTIONAL_ARTIFACTS: tuple[str, ...] = (
    "calibrators.joblib",
    "pubmedqa_model.joblib",
    "semantic_index.joblib",
    "nlp_models.joblib",
)

ALL_ARTIFACTS: tuple[str, ...] = REQUIRED_ARTIFACTS + OPTIONAL_ARTIFACTS


def _is_present(path: Path) -> bool:
    """Return True if an artifact file exists and is non-empty."""
    return path.is_file() and path.stat().st_size > 0


def _download_file(
    client: httpx.Client,
    url: str,
    dest_path: Path,
    headers: dict[str, str],
) -> int:
    """Stream-download a single file atomically via a .tmp sibling file."""
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".tmp")
    bytes_written = 0
    try:
        with client.stream("GET", url, headers=headers) as resp:
            resp.raise_for_status()
            expected_len_raw = resp.headers.get("Content-Length")
            expected_len = int(expected_len_raw) if expected_len_raw and expected_len_raw.isdigit() else None

            with tmp_path.open("wb") as f:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
                        bytes_written += len(chunk)

        if bytes_written <= 0:
            raise ValueError(f"Downloaded empty response from {url}")
        if expected_len is not None and bytes_written != expected_len:
            raise ValueError(
                f"Incomplete download for {dest_path.name}: got {bytes_written} bytes, expected {expected_len}"
            )

        os.replace(tmp_path, dest_path)
        return bytes_written
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def ensure_artifacts(
    artifacts_dir: str | Path,
    base_url: str = "",
    auth_token: str = "",
    timeout_seconds: float = 120.0,
) -> dict[str, Any]:
    """
    Ensure required (and optional) .joblib artifacts exist in artifacts_dir.
    Skips files that already exist and are non-empty; downloads missing ones
    from base_url when configured. Never raises on network/HTTP failures so the
    caller can surface readiness status gracefully.
    """
    target_dir = Path(artifacts_dir)
    base = (base_url or "").strip().rstrip("/")

    present = [name for name in ALL_ARTIFACTS if _is_present(target_dir / name)]
    missing = [name for name in ALL_ARTIFACTS if name not in present]

    if not missing or not base:
        return {
            "artifacts_dir": str(target_dir),
            "downloaded": [],
            "skipped": present,
            "missing": missing,
            "errors": {},
        }

    target_dir.mkdir(parents=True, exist_ok=True)
    headers: dict[str, str] = {"User-Agent": "ConfiRoute-Backend/1.0"}
    token = (auth_token or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    downloaded: list[str] = []
    errors: dict[str, str] = {}

    with httpx.Client(timeout=timeout_seconds, follow_redirects=True) as client:
        for name in missing:
            dest_path = target_dir / name
            url = f"{base}/{name}"
            try:
                nbytes = _download_file(client, url, dest_path, headers)
                downloaded.append(name)
                logger.info("Downloaded ML artifact %s (%d bytes)", name, nbytes)
            except Exception as exc:
                errors[name] = str(exc)
                if name in REQUIRED_ARTIFACTS:
                    logger.error("Failed to download required ML artifact %s: %s", name, exc)
                else:
                    logger.warning("Failed to download optional ML artifact %s: %s", name, exc)

    still_missing = [name for name in ALL_ARTIFACTS if not _is_present(target_dir / name)]
    return {
        "artifacts_dir": str(target_dir),
        "downloaded": downloaded,
        "skipped": present,
        "missing": still_missing,
        "errors": errors,
    }


def main() -> int:
    """CLI entry point for optional build-time artifact fetching."""
    logging.basicConfig(level=logging.INFO, format="[artifacts] %(levelname)s %(message)s")
    settings = get_settings()
    if not settings.ARTIFACTS_BASE_URL.strip():
        logger.info("ARTIFACTS_BASE_URL is not set; skipping build-time artifact download.")
        return 0

    result = ensure_artifacts(
        artifacts_dir=settings.ARTIFACTS_DIR,
        base_url=settings.ARTIFACTS_BASE_URL,
        auth_token=settings.ARTIFACTS_AUTH_TOKEN,
    )
    logger.info(
        "Summary: downloaded=%d skipped=%d missing=%d",
        len(result["downloaded"]),
        len(result["skipped"]),
        len(result["missing"]),
    )
    missing_required = [name for name in REQUIRED_ARTIFACTS if name in result["missing"]]
    return 1 if missing_required else 0


if __name__ == "__main__":
    sys.exit(main())
