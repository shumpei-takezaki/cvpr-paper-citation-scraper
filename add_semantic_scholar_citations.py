#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Semantic Scholar API で CSV に引用数を追加する。

入力CSV:
    title, paper_url

出力CSV:
    元の列 + citation_count, citation_lookup_status,
    semantic_scholar_paper_id, semantic_scholar_title

API key は SEMANTIC_SCHOLAR_API_KEY 環境変数、または --api-key で指定する。
"""

import argparse
import csv
import os
import re
import time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests


API_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
DEFAULT_FIELDS = "paperId,title,year,venue,citationCount,url"
OUTPUT_DIR = Path("output")
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def normalize_title(title: str) -> str:
    """照合用にタイトルをゆるく正規化する。"""
    title = title.lower()
    title = re.sub(r"[^a-z0-9]+", " ", title)
    return " ".join(title.split())


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()


def request_with_retries(
    session: requests.Session,
    params: Dict[str, str],
    max_retries: int,
    timeout: float,
) -> requests.Response:
    """429/5xx は待ってリトライする。"""
    for attempt in range(max_retries + 1):
        response = session.get(API_URL, params=params, timeout=timeout)
        if response.status_code not in RETRYABLE_STATUS_CODES:
            return response

        if attempt == max_retries:
            return response

        retry_after = response.headers.get("Retry-After")
        if retry_after and retry_after.isdigit():
            wait_seconds = float(retry_after)
        else:
            wait_seconds = min(60.0, 2.0 ** attempt)
        print(f"  [wait] API制限/一時エラー({response.status_code})のため {wait_seconds:.1f} 秒待機")
        time.sleep(wait_seconds)

    return response


def search_citation_count(
    title: str,
    session: requests.Session,
    year: Optional[str],
    min_similarity: float,
    max_retries: int,
    timeout: float,
) -> Tuple[str, str, str, str]:
    """
    返り値:
        citation_count, status, semantic_scholar_paper_id, semantic_scholar_title
    """
    if not title.strip():
        return "", "missing_title", "", ""

    params = {
        "query": title,
        "fields": DEFAULT_FIELDS,
        "limit": "5",
    }
    if year:
        params["year"] = year

    try:
        response = request_with_retries(session, params, max_retries, timeout)
    except requests.RequestException as exc:
        return "", f"request_error:{exc.__class__.__name__}", "", ""

    if response.status_code == 401:
        return "", "unauthorized_check_api_key", "", ""
    if response.status_code == 403:
        return "", "forbidden_check_api_key", "", ""
    if response.status_code == 429:
        return "", "rate_limited_retry_later", "", ""
    if response.status_code != 200:
        return "", f"api_error:{response.status_code}", "", ""

    data = response.json().get("data", [])
    if not data:
        return "", "not_found", "", ""

    exact_title = normalize_title(title)
    best = None
    best_score = 0.0
    for paper in data:
        candidate_title = paper.get("title") or ""
        score = 1.0 if normalize_title(candidate_title) == exact_title else title_similarity(title, candidate_title)
        if score > best_score:
            best = paper
            best_score = score

    if not best:
        return "", "not_found", "", ""

    paper_id = best.get("paperId") or ""
    matched_title = best.get("title") or ""
    citation_count = best.get("citationCount")

    if best_score < min_similarity:
        return "", f"low_confidence_match:{best_score:.3f}", paper_id, matched_title

    if citation_count is None:
        return "", "matched_without_citation_count", paper_id, matched_title

    status = "ok" if best_score == 1.0 else f"fuzzy_match:{best_score:.3f}"
    return str(citation_count), status, paper_id, matched_title


def default_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}_with_citations{input_path.suffix}")


def main():
    parser = argparse.ArgumentParser(description="Add Semantic Scholar citation counts to a paper CSV")
    parser.add_argument("input_csv", help="入力CSVファイル(title,paper_url列を含む)")
    parser.add_argument("--out", default="", help="出力CSVファイル名またはパス")
    parser.add_argument("--api-key", default="", help="Semantic Scholar API key")
    parser.add_argument("--year", default="", help="Semantic Scholar検索で絞り込む出版年。例: 2025")
    parser.add_argument("--limit", type=int, default=0, help="処理する行数の上限（0で全件）")
    parser.add_argument("--sleep", type=float, default=1.0, help="API呼び出し間隔(秒)")
    parser.add_argument("--timeout", type=float, default=30.0, help="APIタイムアウト(秒)")
    parser.add_argument("--max-retries", type=int, default=3, help="429/5xx時の最大リトライ回数")
    parser.add_argument("--min-similarity", type=float, default=0.88,
                        help="タイトル照合を採用する最小類似度")
    args = parser.parse_args()

    input_path = Path(args.input_csv)
    if not input_path.exists():
        raise SystemExit(f"入力CSVが見つかりません: {input_path}")

    out_path = Path(args.out) if args.out else default_output_path(input_path)
    if args.out and len(out_path.parts) == 1:
        out_path = OUTPUT_DIR / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    api_key = args.api_key or os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "")
    if not api_key:
        raise SystemExit(
            "Semantic Scholar API key が未指定です。"
            " SEMANTIC_SCHOLAR_API_KEY 環境変数、または --api-key で指定してください。"
        )

    session = requests.Session()
    session.headers.update({"x-api-key": api_key})

    with open(input_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    if args.limit:
        rows = rows[: args.limit]

    fieldnames = list(rows[0].keys()) if rows else ["title", "paper_url"]
    extra_fields = ["citation_count", "citation_lookup_status",
                    "semantic_scholar_paper_id", "semantic_scholar_title"]
    for field in extra_fields:
        if field not in fieldnames:
            fieldnames.append(field)

    cache: Dict[str, Tuple[str, str, str, str]] = {}
    print(f"入力: {input_path}")
    print(f"出力: {out_path}")
    print(f"処理件数: {len(rows)}")

    for i, row in enumerate(rows, 1):
        title = row.get("title", "")
        cache_key = normalize_title(title)
        if cache_key not in cache:
            cache[cache_key] = search_citation_count(
                title=title,
                session=session,
                year=args.year or None,
                min_similarity=args.min_similarity,
                max_retries=args.max_retries,
                timeout=args.timeout,
            )
            time.sleep(args.sleep)

        citation_count, status, paper_id, matched_title = cache[cache_key]
        row["citation_count"] = citation_count
        row["citation_lookup_status"] = status
        row["semantic_scholar_paper_id"] = paper_id
        row["semantic_scholar_title"] = matched_title
        print(f"  [{i}/{len(rows)}] {status}: {title[:70]}")

    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n完了: {len(rows)} 件を {out_path} に書き出しました。")


if __name__ == "__main__":
    main()
