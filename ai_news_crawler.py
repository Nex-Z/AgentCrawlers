#!/usr/bin/env python3
"""
AI 资讯聚合爬虫
一键抓取以下 4 个渠道的 AI 资讯：
1. Import AI Newsletter (jack-clark.net)
2. Hacker News Top Stories (news.ycombinator.com)
3. arXiv Latest AI Papers (export.arxiv.org)
4. 雷锋网 RSS (leiphone.com)

输出格式：统一 JSON，按渠道分组
"""

import argparse
import json
import os
import sys
from datetime import datetime

from crawlers.import_ai_crawler import ImportAICrawler
from crawlers.hackernews_crawler import HackerNewsCrawler
from crawlers.arxiv_crawler import ArxivCrawler
from crawlers.leiphone_crawler import LeiphoneCrawler


def run_all(output_dir: str = "output", import_limit: int = 5, hn_limit: int = 30, arxiv_limit: int = 20, leiphone_limit: int = 20):
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {
        "meta": {
            "crawled_at": datetime.now().isoformat(),
            "sources": ["import_ai", "hackernews", "arxiv", "leiphone"],
        },
        "data": {},
    }

    print("\n" + "=" * 80)
    print("  AI 资讯聚合爬虫启动")
    print("=" * 80)

    # 1. Import AI
    print("\n[1/4] 正在抓取 Import AI Newsletter...")
    try:
        crawler = ImportAICrawler()
        entries = crawler.fetch_with_detail(limit=import_limit)
        results["data"]["import_ai"] = [e.__dict__ for e in entries]
        print(f"  [OK] 成功抓取 {len(entries)} 期")
    except Exception as e:
        print(f"  [FAIL] 失败: {e}")
        results["data"]["import_ai"] = []

    # 2. Hacker News
    print("\n[2/4] 正在抓取 Hacker News Top Stories...")
    try:
        crawler = HackerNewsCrawler()
        entries = crawler.fetch_top(limit=hn_limit)
        results["data"]["hackernews"] = [e.__dict__ for e in entries]
        print(f"  [OK] 成功抓取 {len(entries)} 条")
    except Exception as e:
        print(f"  [FAIL] 失败: {e}")
        results["data"]["hackernews"] = []

    # 3. arXiv
    print("\n[3/4] 正在抓取 arXiv 最新 AI 论文...")
    try:
        crawler = ArxivCrawler()
        papers = crawler.fetch_latest(limit=arxiv_limit)
        results["data"]["arxiv"] = [p.__dict__ for p in papers]
        print(f"  [OK] 成功抓取 {len(papers)} 篇")
    except Exception as e:
        print(f"  [FAIL] 失败: {e}")
        results["data"]["arxiv"] = []

    # 4. 雷锋网
    print("\n[4/4] 正在抓取雷锋网 AI 资讯...")
    try:
        crawler = LeiphoneCrawler()
        entries = crawler.fetch_latest(limit=leiphone_limit)
        results["data"]["leiphone"] = [e.__dict__ for e in entries]
        print(f"  [OK] 成功抓取 {len(entries)} 条")
    except Exception as e:
        print(f"  [FAIL] 失败: {e}")
        results["data"]["leiphone"] = []

    # Save
    output_file = os.path.join(output_dir, f"ai_news_{timestamp}.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 80)
    print(f"  全部完成！数据已保存到: {output_file}")
    print("=" * 80)
    return results


def main():
    parser = argparse.ArgumentParser(description="AI 资讯聚合爬虫")
    parser.add_argument("--output-dir", "-d", default="output", help="输出目录 (默认: output)")
    parser.add_argument("--import-limit", type=int, default=5, help="Import AI 期数 (默认: 5)")
    parser.add_argument("--hn-limit", type=int, default=30, help="HN 条数 (默认: 30)")
    parser.add_argument("--arxiv-limit", type=int, default=20, help="arXiv 篇数 (默认: 20)")
    parser.add_argument("--leiphone-limit", type=int, default=20, help="雷锋网条数 (默认: 20)")
    args = parser.parse_args()

    run_all(
        output_dir=args.output_dir,
        import_limit=args.import_limit,
        hn_limit=args.hn_limit,
        arxiv_limit=args.arxiv_limit,
        leiphone_limit=args.leiphone_limit,
    )


if __name__ == "__main__":
    main()
