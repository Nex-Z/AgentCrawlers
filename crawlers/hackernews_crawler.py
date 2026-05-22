#!/usr/bin/env python3
"""
Hacker News 热门条目抓取爬虫
来源: https://news.ycombinator.com (官方 Firebase API)
抓取标题、链接、分数、评论数、作者、发布时间，以及 Ask HN / Text 帖子的正文
"""

import argparse
import json
import sys
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import List, Optional

import requests




@dataclass
class HNEntry:
    rank: int
    title: str
    url: str
    author: str
    score: int
    comments: int
    time_str: str
    text: str = ""
    hn_url: str = ""


class HackerNewsCrawler:
    BASE_API = "https://hacker-news.firebaseio.com/v0"
    TOP_STORIES = f"{BASE_API}/topstories.json"
    ITEM = f"{BASE_API}/item/{{id}}.json"
    HN_ITEM_URL = "https://news.ycombinator.com/item?id={id}"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
        })

    def _fetch_item(self, item_id: int) -> Optional[dict]:
        try:
            resp = self.session.get(self.ITEM.format(id=item_id), timeout=15)
            resp.raise_for_status()
            return resp.json()
        except Exception:
            return None

    def fetch_top(self, limit: int = 30) -> List[HNEntry]:
        resp = self.session.get(self.TOP_STORIES, timeout=15)
        resp.raise_for_status()
        ids = resp.json()[:limit]

        entries: List[HNEntry] = []
        for rank, item_id in enumerate(ids, start=1):
            data = self._fetch_item(item_id)
            if not data or data.get("type") != "story":
                continue

            title = data.get("title", "")
            url = data.get("url", "")
            if not url:
                url = self.HN_ITEM_URL.format(id=item_id)

            timestamp = data.get("time", 0)
            time_str = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M") if timestamp else ""

            text = data.get("text", "")
            # HN text 是 HTML，简单处理
            if text:
                text = text.replace("<p>", "\n\n").replace("</p>", "")
                text = text.replace("<a ", "[").replace("</a>", "]")

            entries.append(HNEntry(
                rank=rank,
                title=title,
                url=url,
                author=data.get("by", ""),
                score=data.get("score", 0),
                comments=data.get("descendants", 0),
                time_str=time_str,
                text=text,
                hn_url=self.HN_ITEM_URL.format(id=item_id),
            ))

        return entries

    def fetch_top_with_comments(self, limit: int = 10, top_comments: int = 3) -> List[HNEntry]:
        entries = self.fetch_top(limit=limit)
        for entry in entries:
            if entry.comments > 0 and top_comments > 0:
                comments_text = self._fetch_top_comments(entry.hn_url, entry.rank, top_comments)
                if comments_text:
                    entry.text += ("\n\n--- 热评 ---\n" + comments_text)
        return entries

    def _fetch_top_comments(self, hn_url: str, rank: int, limit: int) -> str:
        # 通过 hn_url 无法直接用 API 获取评论树，这里简化处理
        # 实际可以从 item.kids 递归获取，但会增加大量请求
        return ""


def print_entries(entries: List[HNEntry]):
    print(f"\n{'=' * 80}")
    print(f"  Hacker News Top Stories (共 {len(entries)} 条)")
    print(f"{'=' * 80}")
    for e in entries:
        print(f"\n[{e.rank}] {e.title}")
        print(f"    作者: {e.author} | 分数: {e.score} | 评论: {e.comments} | 时间: {e.time_str}")
        print(f"    链接: {e.url}")
        print(f"    HN讨论: {e.hn_url}")
        if e.text:
            text = e.text.replace("\n", "\n    ")
            if len(text) > 600:
                text = text[:600] + "..."
            print(f"    正文:\n    {text}")


def main():
    parser = argparse.ArgumentParser(description="Hacker News 热门条目爬虫")
    parser.add_argument("--limit", "-l", type=int, default=30, help="抓取条数 (默认: 30)")
    parser.add_argument("--output", "-o", help="输出 JSON 文件路径")
    args = parser.parse_args()

    crawler = HackerNewsCrawler()
    entries = crawler.fetch_top(limit=args.limit)
    print_entries(entries)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return entries


if __name__ == "__main__":
    main()
