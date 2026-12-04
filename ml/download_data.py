"""Reproducible real dataset downloader for MedMCQA, MedQA, PubMedQA, and MedlinePlus."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

HEADERS = {"User-Agent": "ConfiRoute-Academic-MiniProject/1.0 (Educational Research)"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download_medmcqa(out_dir: Path, max_train_rows: int | None = None) -> dict:
    """Download MedMCQA from HuggingFace openlifescienceai/medmcqa."""
    from datasets import load_dataset

    out_dir.mkdir(parents=True, exist_ok=True)
    ds = load_dataset("openlifescienceai/medmcqa")

    counts = {}
    files = {}
    for split in ("train", "validation"):
        if split not in ds:
            continue
        split_ds = ds[split]
        if split == "train" and max_train_rows is not None and max_train_rows < len(split_ds):
            split_ds = split_ds.select(range(max_train_rows))
        out_path = out_dir / f"{split}.jsonl"
        with out_path.open("w", encoding="utf-8") as f:
            for row in split_ds:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        counts[split] = len(split_ds)
        files[split] = {"path": str(out_path.relative_to(PROJECT_ROOT)), "sha256": sha256_file(out_path)}

    return {
        "name": "MedMCQA",
        "source_url": "https://huggingface.co/datasets/openlifescienceai/medmcqa",
        "official_repo": "https://github.com/medmcqa/medmcqa",
        "license": "Apache-2.0",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "files": files,
    }


def download_medqa(out_dir: Path) -> dict:
    """Download English 4-option MedQA USMLE dataset."""
    from datasets import load_dataset

    out_dir.mkdir(parents=True, exist_ok=True)
    source_used = "https://huggingface.co/datasets/GBaker/MedQA-USMLE-4-options"
    try:
        ds = load_dataset("GBaker/MedQA-USMLE-4-options")
    except Exception:
        source_used = "https://huggingface.co/datasets/bigbio/med_qa"
        ds = load_dataset("bigbio/med_qa", "med_qa_en_4options_source", trust_remote_code=True)

    counts = {}
    files = {}
    for split in ds.keys():
        out_path = out_dir / f"{split}.jsonl"
        with out_path.open("w", encoding="utf-8") as f:
            for row in ds[split]:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        counts[split] = len(ds[split])
        files[split] = {"path": str(out_path.relative_to(PROJECT_ROOT)), "sha256": sha256_file(out_path)}

    return {
        "name": "MedQA (English 4-option)",
        "source_url": source_used,
        "official_repo": "https://github.com/jind11/MedQA",
        "license": "MIT",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "files": files,
    }


def download_pubmedqa(out_dir: Path) -> dict:
    """Download PubMedQA expert-labelled dataset (PQA-L) from official GitHub."""
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = {
        "ori_pqal.json": "https://raw.githubusercontent.com/pubmedqa/pubmedqa/master/data/ori_pqal.json",
        "test_ground_truth.json": "https://raw.githubusercontent.com/pubmedqa/pubmedqa/master/data/test_ground_truth.json",
    }
    files = {}
    counts = {}
    for fname, url in urls.items():
        resp = requests.get(url, headers=HEADERS, timeout=60)
        resp.raise_for_status()
        out_path = out_dir / fname
        out_path.write_bytes(resp.content)
        parsed = json.loads(resp.text)
        counts[fname] = len(parsed) if isinstance(parsed, dict) else 0
        files[fname] = {"path": str(out_path.relative_to(PROJECT_ROOT)), "sha256": sha256_file(out_path)}

    return {
        "name": "PubMedQA (PQA-L)",
        "source_url": "https://github.com/pubmedqa/pubmedqa",
        "license": "MIT",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "files": files,
    }


def download_medlineplus(out_dir: Path) -> dict:
    """Download latest MedlinePlus English Health Topics XML dataset."""
    out_dir.mkdir(parents=True, exist_ok=True)
    index_url = "https://medlineplus.gov/xml.html"
    resp = requests.get(index_url, headers=HEADERS, timeout=60)
    resp.raise_for_status()

    matches = re.findall(r'(?:https://medlineplus\.gov)?(/xml/mplus_topics_\d{4}-\d{2}-\d{2}\.xml)', resp.text)
    if not matches:
        # Also allow compressed zip if xml link format changes
        matches = re.findall(r'(https://medlineplus\.gov/xml/mplus_topics_[^"\'\s]+\.xml)', resp.text)
    if not matches:
        raise RuntimeError("Could not locate mplus_topics XML link on https://medlineplus.gov/xml.html")

    rel_or_abs = sorted(set(matches))[-1]
    xml_url = rel_or_abs if rel_or_abs.startswith("http") else f"https://medlineplus.gov{rel_or_abs}"

    xml_resp = requests.get(xml_url, headers=HEADERS, timeout=120)
    xml_resp.raise_for_status()
    xml_path = out_dir / "mplus_topics.xml"
    xml_path.write_bytes(xml_resp.content)

    # Parse XML to JSONL for fast downstream indexing
    root = ET.fromstring(xml_resp.content)
    records = []
    for topic in root.findall(".//health-topic"):
        lang = topic.attrib.get("language", "English")
        if lang.lower() != "english":
            continue
        title = (topic.attrib.get("title") or "").strip()
        url = (topic.attrib.get("url") or "").strip()
        meta_desc = (topic.attrib.get("meta-desc") or "").strip()
        date_created = (topic.attrib.get("date-created") or "").strip()
        summary_el = topic.find("full-summary")
        summary_html = ET.tostring(summary_el, encoding="unicode", method="text") if summary_el is not None else ""
        summary = " ".join(summary_html.split())
        also_called = [el.text.strip() for el in topic.findall("also-called") if el.text]
        groups = [el.text.strip() for el in topic.findall("group") if el.text]
        related = [el.attrib.get("url", "").strip() for el in topic.findall("related-topic") if el.attrib.get("url")]
        if title and (summary or meta_desc):
            records.append(
                {
                    "id": topic.attrib.get("id", ""),
                    "title": title,
                    "url": url,
                    "meta_desc": meta_desc,
                    "summary": summary,
                    "also_called": also_called,
                    "groups": groups,
                    "related_urls": related,
                    "date_created": date_created,
                }
            )

    jsonl_path = out_dir / "medlineplus_topics.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    return {
        "name": "MedlinePlus Health Topics (English XML)",
        "source_url": xml_url,
        "index_url": index_url,
        "license": "U.S. National Library of Medicine (Public Domain / Attribution requested)",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"english_topics": len(records)},
        "files": {
            "xml": {"path": str(xml_path.relative_to(PROJECT_ROOT)), "sha256": sha256_file(xml_path)},
            "jsonl": {"path": str(jsonl_path.relative_to(PROJECT_ROOT)), "sha256": sha256_file(jsonl_path)},
        },
    }


def write_data_sources_md(manifest: dict) -> None:
    lines = [
        "# ConfiRoute Data Sources & Provenance",
        "",
        f"Last downloaded: {manifest['generated_at']}",
        "",
    ]
    for key, info in manifest["datasets"].items():
        lines.append(f"## {info.get('name', key)}")
        lines.append(f"- **Status**: {info.get('status', 'ok')}")
        if info.get("error"):
            lines.append(f"- **Error**: {info['error']}")
            lines.append("")
            continue
        lines.append(f"- **Source URL**: {info['source_url']}")
        if info.get("official_repo"):
            lines.append(f"- **Official Repository**: {info['official_repo']}")
        lines.append(f"- **License**: {info['license']}")
        lines.append(f"- **Downloaded At**: {info['downloaded_at']}")
        lines.append(f"- **Counts**: `{json.dumps(info['counts'])}`")
        lines.append("")
    out_md = PROJECT_ROOT / "data" / "DATA_SOURCES.md"
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download real medical QA datasets for ConfiRoute.")
    parser.add_argument("--full-medmcqa", action="store_true", help="Download entire MedMCQA train split instead of 50k cap.")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "datasets": {}}

    tasks = [
        ("medmcqa", lambda: download_medmcqa(RAW_DIR / "medmcqa", max_train_rows=None if args.full_medmcqa else 50000)),
        ("medqa", lambda: download_medqa(RAW_DIR / "medqa")),
        ("pubmedqa", lambda: download_pubmedqa(RAW_DIR / "pubmedqa")),
        ("medlineplus", lambda: download_medlineplus(RAW_DIR / "medlineplus")),
    ]

    for key, fn in tasks:
        print(f"[download_data] Fetching {key}...")
        try:
            info = fn()
            info["status"] = "ok"
            manifest["datasets"][key] = info
            print(f"[download_data] {key} complete: {info['counts']}")
        except Exception as exc:
            print(f"[download_data] WARNING: {key} failed: {exc}")
            manifest["datasets"][key] = {"name": key, "status": "unavailable", "error": str(exc)}

    manifest_path = RAW_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_data_sources_md(manifest)
    print(f"[download_data] Wrote manifest to {manifest_path}")


if __name__ == "__main__":
    main()
