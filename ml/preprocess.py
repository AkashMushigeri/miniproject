"""Reusable, leak-free preprocessing pipeline for MedMCQA, MedQA, PubMedQA, and MedlinePlus."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from ml.text_cleaning import parse_medlineplus_html

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"

RANDOM_SEED = 42

SUBJECT_MAP = {
    "medicine": "Medicine",
    "general medicine": "Medicine",
    "pharmacology": "Pharmacology",
    "surgery": "Surgery",
    "pediatrics": "Pediatrics",
    "paediatrics": "Pediatrics",
    "anatomy": "Anatomy",
    "physiology": "Physiology",
    "biochemistry": "Physiology",
    "pathology": "Medicine",
    "microbiology": "Medicine",
    "obstetrics & gynaecology": "Medicine",
    "gynaecology & obstetrics": "Medicine",
    "social & preventive medicine": "General",
    "preventive & social medicine": "General",
    "forensic medicine": "General",
    "dental": "General",
    "ophthalmology": "Surgery",
    "ent": "Surgery",
    "orthopaedics": "Surgery",
    "psychiatry": "Medicine",
    "radiology": "Medicine",
    "anaesthesia": "Surgery",
    "skin": "Medicine",
}


def normalize_text(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(str(text).split()).strip()


def fingerprint_question(question: str) -> str:
    """Normalized question fingerprint for exact and near-duplicate detection."""
    cleaned = re.sub(r"[^a-z0-9\s]", "", question.lower())
    cleaned = " ".join(cleaned.split())
    return hashlib.sha1(cleaned.encode("utf-8")).hexdigest()


def normalize_subject(raw_subject: str | None) -> str:
    s = normalize_text(raw_subject).lower()
    if s in SUBJECT_MAP:
        return SUBJECT_MAP[s]
    for k, v in SUBJECT_MAP.items():
        if k in s:
            return v
    return "General"


def _normalize_cop(raw_cop) -> int | None:
    """Validate MedMCQA answer index encoding (0..3 or 1..4 depending on source)."""
    if raw_cop is None:
        return None
    try:
        idx = int(raw_cop)
    except (TypeError, ValueError):
        return None
    if idx in (0, 1, 2, 3):
        return idx
    if idx in (1, 2, 3, 4):
        return idx - 1
    return None


def _detect_medmcqa_index_base(rows: list[dict]) -> int:
    """Check whether MedMCQA cop uses 0-indexed (0..3) or 1-indexed (1..4)."""
    vals = [r.get("cop") for r in rows[:500] if r.get("cop") is not None]
    if any(v == 0 for v in vals):
        return 0
    if any(v == 4 for v in vals) and not any(v == 0 for v in vals):
        return 1
    return 0


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def save_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def preprocess_medmcqa(subset_size: int = 25000, use_full: bool = False) -> tuple[dict[str, list[dict]], dict]:
    """Clean, deduplicate, validate, and partition MedMCQA into train / val / cal / test."""
    raw_train = load_jsonl(RAW_DIR / "medmcqa" / "train.jsonl")
    raw_val = load_jsonl(RAW_DIR / "medmcqa" / "validation.jsonl")

    base_train = _detect_medmcqa_index_base(raw_train)
    base_val = _detect_medmcqa_index_base(raw_val)

    def clean_rows(raw_rows: list[dict], base: int, split_name: str) -> list[dict]:
        cleaned = []
        for i, r in enumerate(raw_rows):
            choice_type = normalize_text(r.get("choice_type", "single")).lower()
            if choice_type and choice_type not in ("single", "single_choice", ""):
                continue
            q = normalize_text(r.get("question"))
            opts = [normalize_text(r.get("opa")), normalize_text(r.get("opb")), normalize_text(r.get("opc")), normalize_text(r.get("opd"))]
            if len(q) < 10 or any(len(o) == 0 for o in opts):
                continue
            raw_cop = r.get("cop")
            if raw_cop is None:
                continue
            try:
                cop_int = int(raw_cop) - base
            except (TypeError, ValueError):
                continue
            if cop_int not in (0, 1, 2, 3):
                continue
            # Ensure options are distinct
            if len({o.lower() for o in opts}) < 3:
                continue
            fp = fingerprint_question(q)
            cleaned.append(
                {
                    "id": str(r.get("id") or f"medmcqa_{split_name}_{i}"),
                    "dataset": "medmcqa",
                    "question": q,
                    "fingerprint": fp,
                    "options": {"A": opts[0], "B": opts[1], "C": opts[2], "D": opts[3]},
                    "correct_idx": cop_int,
                    "correct_letter": "ABCD"[cop_int],
                    "explanation": normalize_text(r.get("exp")),
                    "subject": normalize_subject(r.get("subject_name")),
                    "raw_subject": normalize_text(r.get("subject_name")),
                    "topic": normalize_text(r.get("topic_name")),
                    "choice_type": choice_type or "single",
                }
            )
        return cleaned

    train_pool = clean_rows(raw_train, base_train, "train")
    official_val = clean_rows(raw_val, base_val, "val")

    # Group-aware deduplication: first keep unique fingerprints in official_val (held-out test)
    seen_fps: set[str] = set()
    heldout_test: list[dict] = []
    for row in official_val:
        if row["fingerprint"] not in seen_fps:
            seen_fps.add(row["fingerprint"])
            heldout_test.append(row)

    # Deduplicate train_pool and guarantee zero overlap with heldout_test
    dedup_train: list[dict] = []
    for row in train_pool:
        if row["fingerprint"] not in seen_fps:
            seen_fps.add(row["fingerprint"])
            dedup_train.append(row)

    rng = np.random.default_rng(RANDOM_SEED)

    # Stratified subsample for CPU-friendly profile
    if not use_full and len(dedup_train) > subset_size:
        df = pd.DataFrame(dedup_train)
        sampled_indices: list[int] = []
        subject_counts = df["subject"].value_counts()
        for subj, cnt in subject_counts.items():
            take = max(1, int(round(subset_size * (cnt / len(df)))))
            idx = df.index[df["subject"] == subj].to_numpy()
            rng.shuffle(idx)
            sampled_indices.extend(idx[: min(take, len(idx))].tolist())
        if len(sampled_indices) > subset_size:
            rng.shuffle(sampled_indices)
            sampled_indices = sampled_indices[:subset_size]
        dedup_train = [dedup_train[i] for i in sorted(sampled_indices)]

    # Split dedup_train reproducibly into train (75%), validation (12.5%), calibration (12.5%)
    indices = np.arange(len(dedup_train))
    rng.shuffle(indices)
    n_train = int(0.75 * len(indices))
    n_val = int(0.125 * len(indices))

    train_split = [dedup_train[i] for i in indices[:n_train]]
    val_split = [dedup_train[i] for i in indices[n_train : n_train + n_val]]
    cal_split = [dedup_train[i] for i in indices[n_train + n_val :]]

    # Use up to 2500 official validation items as medmcqa_test (or all if smaller)
    splits = {
        "medmcqa_train": train_split,
        "medmcqa_val": val_split,
        "medmcqa_cal": cal_split,
        "medmcqa_test": heldout_test,
    }
    stats = {
        "raw_train": len(raw_train),
        "raw_validation": len(raw_val),
        "train": len(train_split),
        "val": len(val_split),
        "cal": len(cal_split),
        "heldout_test": len(heldout_test),
        "subject_distribution_train": dict(Counter(r["subject"] for r in train_split)),
    }
    return splits, stats


def preprocess_medqa() -> tuple[dict[str, list[dict]], dict]:
    """Process English 4-option MedQA preserving its official test split."""
    medqa_dir = RAW_DIR / "medqa"
    if not medqa_dir.exists():
        return {}, {"status": "missing"}

    splits: dict[str, list[dict]] = {}
    stats: dict[str, int] = {}
    seen_test_fps: set[str] = set()

    for split_name in ("test", "dev", "validation", "train"):
        p = medqa_dir / f"{split_name}.jsonl"
        if not p.exists():
            continue
        raw_rows = load_jsonl(p)
        cleaned: list[dict] = []
        for i, r in enumerate(raw_rows):
            q = normalize_text(r.get("question"))
            opts_raw = r.get("options") or {}
            if isinstance(opts_raw, dict):
                opts = {k: normalize_text(opts_raw.get(k)) for k in ("A", "B", "C", "D")}
            elif isinstance(opts_raw, list) and len(opts_raw) >= 4:
                opts = {k: normalize_text(opts_raw[idx]) for idx, k in enumerate(("A", "B", "C", "D"))}
            else:
                continue
            if len(q) < 10 or any(len(v) == 0 for v in opts.values()):
                continue
            ans_idx_raw = r.get("answer_idx") or r.get("answer")
            letter = None
            if isinstance(ans_idx_raw, str) and ans_idx_raw.strip().upper() in ("A", "B", "C", "D"):
                letter = ans_idx_raw.strip().upper()
            elif isinstance(ans_idx_raw, str):
                for k, v in opts.items():
                    if v.lower() == normalize_text(ans_idx_raw).lower():
                        letter = k
                        break
            if letter is None:
                continue
            fp = fingerprint_question(q)
            if split_name == "test":
                seen_test_fps.add(fp)
            elif fp in seen_test_fps:
                continue
            cleaned.append(
                {
                    "id": f"medqa_{split_name}_{i}",
                    "dataset": "medqa",
                    "question": q,
                    "fingerprint": fp,
                    "options": opts,
                    "correct_idx": "ABCD".index(letter),
                    "correct_letter": letter,
                    "explanation": "",
                    "subject": "Medicine",
                }
            )
        out_key = f"medqa_{split_name}"
        splits[out_key] = cleaned
        stats[out_key] = len(cleaned)
    return splits, stats


def preprocess_pubmedqa() -> tuple[dict[str, list[dict]], dict]:
    """Process PubMedQA PQA-L into train and official test splits (yes/no/maybe)."""
    pq_path = RAW_DIR / "pubmedqa" / "ori_pqal.json"
    gt_path = RAW_DIR / "pubmedqa" / "test_ground_truth.json"
    if not pq_path.exists():
        return {}, {"status": "missing"}

    raw_pq = json.loads(pq_path.read_text(encoding="utf-8"))
    test_ids: set[str] = set()
    if gt_path.exists():
        test_gt = json.loads(gt_path.read_text(encoding="utf-8"))
        if isinstance(test_gt, dict):
            test_ids = set(test_gt.keys())

    train_rows: list[dict] = []
    test_rows: list[dict] = []

    for pmid, item in raw_pq.items():
        q = normalize_text(item.get("QUESTION"))
        ctxs = item.get("CONTEXTS") or []
        context = normalize_text(" ".join(ctxs)) if isinstance(ctxs, list) else normalize_text(ctxs)
        label = normalize_text(item.get("final_decision")).lower()
        long_ans = normalize_text(item.get("LONG_ANSWER"))
        if not q or not context or label not in ("yes", "no", "maybe"):
            continue
        rec = {
            "id": f"pubmedqa_{pmid}",
            "pmid": str(pmid),
            "dataset": "pubmedqa",
            "question": q,
            "fingerprint": fingerprint_question(q),
            "context": context,
            "label": label,
            "long_answer": long_ans,
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        }
        if str(pmid) in test_ids:
            test_rows.append(rec)
        else:
            train_rows.append(rec)

    return {"pubmedqa_train": train_rows, "pubmedqa_test": test_rows}, {
        "train": len(train_rows),
        "test": len(test_rows),
        "label_distribution_train": dict(Counter(r["label"] for r in train_rows)),
        "label_distribution_test": dict(Counter(r["label"] for r in test_rows)),
    }


def preprocess_medlineplus() -> tuple[list[dict], dict]:
    """Load and clean MedlinePlus English topics (strip HTML and preserve sections) for the local medical KB."""
    p = RAW_DIR / "medlineplus" / "medlineplus_topics.jsonl"
    if not p.exists():
        return [], {"status": "missing"}
    raw = load_jsonl(p)
    cleaned: list[dict] = []
    seen_titles: set[str] = set()
    for r in raw:
        title = normalize_text(r.get("title"))
        raw_summary = r.get("summary") or ""
        meta_desc = normalize_text(r.get("meta_desc"))
        url = normalize_text(r.get("url"))
        if not title or not url:
            continue
        key = title.lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)

        clean_summary, sections = parse_medlineplus_html(raw_summary)
        text = clean_summary if len(clean_summary) >= len(meta_desc) else meta_desc
        if not sections and meta_desc:
            sections = [{"heading": f"What is {title.lower()}?", "body": meta_desc, "bullets": [], "text": meta_desc}]
        if len(text) < 20:
            continue
        cleaned.append(
            {
                "doc_id": f"medlineplus_{r.get('id') or len(cleaned)}",
                "title": title,
                "url": url,
                "source": "MedlinePlus (NLM)",
                "text": text,
                "meta_desc": meta_desc,
                "sections": sections,
                "also_called": r.get("also_called", []),
                "groups": r.get("groups", []),
                "date_created": r.get("date_created", ""),
            }
        )
    return cleaned, {"topics_cleaned": len(cleaned)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Preprocess real medical QA datasets.")
    parser.add_argument("--subset-size", type=int, default=25000, help="Stratified MedMCQA train-pool size.")
    parser.add_argument("--full", action="store_true", help="Use all valid MedMCQA records.")
    args = parser.parse_args()

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    report: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "seed": RANDOM_SEED, "datasets": {}}

    medmcqa_splits, medmcqa_stats = preprocess_medmcqa(subset_size=args.subset_size, use_full=args.full)
    for name, rows in medmcqa_splits.items():
        save_jsonl(PROCESSED_DIR / f"{name}.jsonl", rows)
    report["datasets"]["medmcqa"] = medmcqa_stats

    medqa_splits, medqa_stats = preprocess_medqa()
    for name, rows in medqa_splits.items():
        save_jsonl(PROCESSED_DIR / f"{name}.jsonl", rows)
    report["datasets"]["medqa"] = medqa_stats

    pq_splits, pq_stats = preprocess_pubmedqa()
    for name, rows in pq_splits.items():
        save_jsonl(PROCESSED_DIR / f"{name}.jsonl", rows)
    report["datasets"]["pubmedqa"] = pq_stats

    mlp_docs, mlp_stats = preprocess_medlineplus()
    save_jsonl(PROCESSED_DIR / "medlineplus_kb.jsonl", mlp_docs)
    report["datasets"]["medlineplus"] = mlp_stats

    stats_path = REPORTS_DIR / "dataset_statistics.json"
    stats_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("[preprocess] Saved processed splits to", PROCESSED_DIR)
    print("[preprocess] Dataset statistics:", json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
