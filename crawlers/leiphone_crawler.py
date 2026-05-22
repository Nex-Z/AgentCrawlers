#!/usr/bin/env python3
"""
雷锋网 AI 资讯 RSS 抓取爬虫
来源: https://www.leiphone.com/feed (RSS 2.0)
抓取最新文章标题、链接、发布时间、分类及正文内容
"""

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from typing import List

import requests




@dataclass
class LeiphoneEntry:
    title: str
    url: str
    description: str
    pub_date: str
    category: str


class LeiphoneCrawler:
    RSS_URL = "https://www.leiphone.com/feed"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
        })

    def fetch_latest(self, limit: int = 20) -> List[LeiphoneEntry]:
        resp = self.session.get(self.RSS_URL, timeout=20)
        resp.raise_for_status()
        return self._parse_rss(resp.text, limit)

    def _parse_rss(self, xml_text: str, limit: int) -> List[LeiphoneEntry]:
        # RSS may contain HTML entities; wrap in root if needed
        root = ET.fromstring(xml_text.encode("utf-8"))
        channel = root.find("channel")
        if channel is None:
            return []

        entries: List[LeiphoneEntry] = []
        for item in channel.findall("item")[:limit]:
            title = item.find("title")
            title_text = html.unescape(title.text.strip()) if title is not None and title.text else ""

            link = item.find("link")
            link_text = link.text.strip() if link is not None and link.text else ""

            desc = item.find("description")
            desc_text = ""
            if desc is not None and desc.text:
                desc_text = html.unescape(desc.text.strip())
                # Strip HTML tags for plain text preview
                desc_text = re.sub(r"<[^>]+>", "", desc_text)
                desc_text = re.sub(r"\s+", " ", desc_text).strip()

            pub_date = item.find("pubDate")
            pub_date_text = pub_date.text.strip() if pub_date is not None and pub_date.text else ""

            category = item.find("category")
            category_text = category.text.strip() if category is not None and category.text else ""

            entries.append(LeiphoneEntry(
                title=title_text,
                url=link_text,
                description=desc_text,
                pub_date=pub_date_text,
                category=category_text,
            ))

        return entries


def print_entries(entries: List[LeiphoneEntry]):
    print(f"\n{'=' * 80}")
    print(f"  雷锋网 AI 资讯 (共 {len(entries)} 条)")
    print(f"{'=' * 80}")
    for i, e in enumerate(entries, 1):
        print(f"\n[{i}] {e.title}")
        print(f"    分类: {e.category} | 时间: {e.pub_date}")
        print(f"    链接: {e.url}")
        desc = e.description.replace("\n", "\n    ")
        if len(desc) > 800:
            desc = desc[:800] + "..."
        print(f"    摘要:\n    {desc}")


def main():
    parser = argparse.ArgumentParser(description="雷锋网 RSS 爬虫")
    parser.add_argument("--limit", "-l", type=int, default=20, help="抓取条数 (默认: 20)")
    parser.add_argument("--output", "-o", help="输出 JSON 文件路径")
    args = parser.parse_args()

    crawler = LeiphoneCrawler()
    entries = crawler.fetch_latest(limit=args.limit)
    print_entries(entries)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return entries


if __name__ == "__main__":
    main()
