#!/usr/bin/env python3
"""
V2EX 热门/最新话题抓取爬虫 (轻量版)
使用 requests + BeautifulSoup，无需浏览器
"""

import json
import argparse
import re
import sys
from dataclasses import dataclass, asdict
from typing import List

import requests
from bs4 import BeautifulSoup

# Windows 终端 UTF-8 编码支持
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")


@dataclass
class V2exTopic:
    """V2EX 话题数据模型"""
    title: str
    url: str
    node: str
    author: str
    replies: str
    info: str


class V2exCrawler:
    """V2EX 轻量级爬虫"""

    BASE_URL = "https://www.v2ex.com"
    HOT_URL = f"{BASE_URL}/?tab=hot"
    LATEST_URL = f"{BASE_URL}/recent"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })

    def fetch_hot(self) -> List[V2exTopic]:
        """抓取热门话题"""
        return self._fetch_page(self.HOT_URL)

    def fetch_latest(self) -> List[V2exTopic]:
        """抓取最新话题"""
        return self._fetch_page(self.LATEST_URL)

    def _fetch_page(self, url: str) -> List[V2exTopic]:
        """抓取指定页面的话题列表"""
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        topics = []

        for item in soup.select(".cell.item"):
            title_a = item.select_one(".item_title a")
            if not title_a:
                continue

            title = title_a.get_text(strip=True)
            href = title_a.get("href", "")
            url = href if href.startswith("http") else f"{self.BASE_URL}{href}"

            node_el = item.select_one(".node")
            node = node_el.get_text(strip=True) if node_el else ""

            # 作者取 strong > a
            author_el = item.select_one("strong a")
            author = author_el.get_text(strip=True) if author_el else ""

            # 回复数
            reply_el = item.select_one(".count_livid, .count_orange")
            replies = reply_el.get_text(strip=True) if reply_el else "0"

            # 额外信息（节点、作者、时间、最后回复）
            info_el = item.select_one(".topic_info, .small")
            info = ""
            if info_el:
                info = " ".join(info_el.stripped_strings)
                info = re.sub(r"\s+", " ", info)

            topics.append(V2exTopic(
                title=title,
                url=url,
                node=node,
                author=author,
                replies=replies,
                info=info,
            ))

        return topics


def print_topics(topics: List[V2exTopic], title: str):
    """打印话题列表"""
    print(f"\n{'=' * 80}")
    print(f"  {title} (共 {len(topics)} 条)")
    print(f"{'=' * 80}")

    for i, topic in enumerate(topics, 1):
        print(f"\n[{i}] {topic.title}")
        print(f"    节点: {topic.node} | 作者: {topic.author} | 回复: {topic.replies}")
        print(f"    链接: {topic.url}")
        print(f"    信息: {topic.info}")


def main():
    parser = argparse.ArgumentParser(description="V2EX 话题抓取爬虫 (轻量版)")
    parser.add_argument(
        "--type",
        choices=["hot", "latest", "all"],
        default="all",
        help="抓取类型: hot=热门, latest=最新, all=全部 (默认: all)",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="输出 JSON 文件路径",
    )
    args = parser.parse_args()

    crawler = V2exCrawler()
    result = {}

    if args.type in ("hot", "all"):
        print("正在抓取热门话题...")
        hot_topics = crawler.fetch_hot()
        print_topics(hot_topics, "热门话题")
        result["hot"] = [asdict(t) for t in hot_topics]

    if args.type in ("latest", "all"):
        print("正在抓取最新话题...")
        latest_topics = crawler.fetch_latest()
        print_topics(latest_topics, "最新话题")
        result["latest"] = [asdict(t) for t in latest_topics]

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return result


if __name__ == "__main__":
    main()
