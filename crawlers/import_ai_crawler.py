#!/usr/bin/env python3
"""
Import AI Newsletter 抓取爬虫
来源: https://jack-clark.net/ (Anthropic 联创 Jack Clark 的每周 AI 通讯)
抓取最新期数的标题、链接、发布日期及正文内容
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import List

import requests
from bs4 import BeautifulSoup




@dataclass
class ImportAIEntry:
    title: str
    url: str
    date: str
    content: str


class ImportAICrawler:
    BASE_URL = "https://jack-clark.net"
    HOME_URL = f"{BASE_URL}/"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })

    def fetch_latest(self, limit: int = 10) -> List[ImportAIEntry]:
        resp = self.session.get(self.HOME_URL, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        entries: List[ImportAIEntry] = []
        titles = soup.select(".entry-title")
        contents = soup.select(".entry-content")

        for i, title_el in enumerate(titles[:limit]):
            a = title_el.select_one("a")
            if not a:
                continue

            title = a.get_text(strip=True)
            url = a.get("href", "")
            if url and not url.startswith("http"):
                url = f"{self.BASE_URL}{url}"

            date = ""
            date_match = re.search(r"/(\d{4})/(\d{2})/(\d{2})/", url)
            if date_match:
                date = f"{date_match.group(1)}-{date_match.group(2)}-{date_match.group(3)}"

            content = ""
            if i < len(contents):
                content = self._extract_text(contents[i])

            entries.append(ImportAIEntry(
                title=title,
                url=url,
                date=date,
                content=content,
            ))

        return entries

    def fetch_entry_detail(self, url: str) -> str:
        resp = self.session.get(url, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        content_el = soup.select_one(".entry-content")
        if content_el:
            return self._extract_text(content_el)
        return ""

    @staticmethod
    def _extract_text(el) -> str:
        for br in el.find_all("br"):
            br.replace_with("\n")
        for p in el.find_all("p"):
            p.append("\n")
        for li in el.find_all("li"):
            li.insert(0, "- ")
            li.append("\n")
        text = el.get_text(separator="", strip=True)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def fetch_with_detail(self, limit: int = 5) -> List[ImportAIEntry]:
        entries = self.fetch_latest(limit=limit)
        for entry in entries:
            if not entry.content or len(entry.content) < 200:
                detail = self.fetch_entry_detail(entry.url)
                if detail:
                    entry.content = detail
        return entries


def print_entries(entries: List[ImportAIEntry]):
    print(f"\n{'=' * 80}")
    print(f"  Import AI Newsletter (共 {len(entries)} 期)")
    print(f"{'=' * 80}")
    for i, e in enumerate(entries, 1):
        print(f"\n[{i}] {e.title}")
        print(f"    日期: {e.date}")
        print(f"    链接: {e.url}")
        content = e.content.replace("\n", "\n    ")
        if len(content) > 800:
            content = content[:800] + "..."
        print(f"    内容:\n    {content}")


def main():
    parser = argparse.ArgumentParser(description="Import AI Newsletter 爬虫")
    parser.add_argument("--limit", "-l", type=int, default=10, help="抓取期数 (默认: 10)")
    parser.add_argument("--detail", "-d", action="store_true", help="获取完整正文")
    parser.add_argument("--output", "-o", help="输出 JSON 文件路径")
    args = parser.parse_args()

    crawler = ImportAICrawler()
    if args.detail:
        entries = crawler.fetch_with_detail(limit=args.limit)
    else:
        entries = crawler.fetch_latest(limit=args.limit)

    print_entries(entries)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return entries


if __name__ == "__main__":
    main()
