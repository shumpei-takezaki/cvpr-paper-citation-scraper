#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CVPR Accepted Papers スクレイパー（年度指定対応）
==============================================
一覧ページ https://cvpr.thecvf.com/Conferences/{year}/AcceptedPapers から
  - 論文タイトル
  - 論文ページまたはプロジェクトページへのリンク
を取得して CSV に保存します。

CSV の列:
    title, paper_url

リンクがない場合、paper_url は空欄にします。

【事前準備】
    pip install requests beautifulsoup4

【使い方】
    python cvpr_scraper.py                          # 2025年、一覧のみ
    python cvpr_scraper.py --year 2024              # 2024年
    python cvpr_scraper.py --limit 20               # 20件でテスト
"""

import argparse
import csv
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = "https://cvpr.thecvf.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; cvpr-scraper/1.2; research use)"
}
OUTPUT_DIR = Path("output")


def get_soup(url: str, session: requests.Session) -> BeautifulSoup:
    """URL を取得して BeautifulSoup を返す。"""
    resp = session.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def scrape_list(soup: BeautifulSoup, year: int):
    """一覧ページから論文の (title, paper_url) を抽出する。"""
    papers = []
    seen = set()

    # 方法1: 詳細ページ (/virtual/{year}/poster/ 等) へのアンカーを直接探す
    virtual_prefix = f"/virtual/{year}/"
    for a in soup.find_all("a", href=True):
        href = a["href"]
        parsed_path = urlparse(urljoin(BASE, href)).path
        if (parsed_path.startswith(virtual_prefix)
                and ("/poster/" in parsed_path or "/oral/" in parsed_path or "/paper" in parsed_path)):
            title = a.get_text(" ", strip=True)
            url = urljoin(BASE, href)
            if title and url not in seen:
                seen.add(url)
                papers.append({"title": title, "paper_url": url})
    if papers:
        return papers

    # 方法2(フォールバック): テーブル行を直接パース
    for row in soup.select("table tr"):
        cells = row.find_all("td")
        if not cells:
            continue
        first = cells[0]
        title_tag = first.find(["strong", "b"]) or first.find("a")
        if not title_tag:
            continue
        title = title_tag.get_text(" ", strip=True)
        if not title:
            continue
        a = first.find("a", href=True)
        url = urljoin(BASE, a["href"]) if a else ""
        key = (title, url)
        if key not in seen:
            seen.add(key)
            papers.append({"title": title, "paper_url": url})
    return papers


def main():
    parser = argparse.ArgumentParser(description="CVPR Accepted Papers scraper")
    parser.add_argument("--year", type=int, default=2025,
                        help="対象年度（デフォルト: 2025）")
    parser.add_argument("--limit", type=int, default=0,
                        help="処理する論文数の上限（0 で全件）")
    parser.add_argument("--out", default="",
                        help="出力 CSV ファイル名またはパス（省略時: output/cvpr{year}_papers.csv）")
    args = parser.parse_args()

    list_url = f"{BASE}/Conferences/{args.year}/AcceptedPapers"
    out_path = Path(args.out) if args.out else OUTPUT_DIR / f"cvpr{args.year}_papers.csv"
    if args.out and len(out_path.parts) == 1:
        out_path = OUTPUT_DIR / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    session = requests.Session()

    print(f"一覧ページを取得中: {list_url}")
    list_soup = get_soup(list_url, session)
    papers = scrape_list(list_soup, args.year)
    print(f"  → {len(papers)} 件の論文を検出")

    if args.limit:
        papers = papers[: args.limit]
        print(f"  → {len(papers)} 件に制限")

    columns = ["title", "paper_url"]
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for p in papers:
            row = [p["title"], p["paper_url"]]
            writer.writerow(row)

    print(f"\n完了: {len(papers)} 件を {out_path} に書き出しました。")


if __name__ == "__main__":
    main()
