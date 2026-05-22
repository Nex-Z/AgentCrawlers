#!/usr/bin/env python3
"""
V2EX 热门/最新话题抓取爬虫
使用 Playwright 通过真实浏览器环境访问，绕过反爬
"""

import asyncio
import json
import argparse
import sys
from dataclasses import dataclass, asdict
from typing import List, Optional

from playwright.async_api import async_playwright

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
    """V2EX 爬虫"""

    BASE_URL = "https://www.v2ex.com"
    HOT_URL = f"{BASE_URL}/?tab=hot"
    LATEST_URL = f"{BASE_URL}/recent"

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.browser = None
        self.context = None
        self.page = None

    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=self.headless)
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
        )
        self.page = await self.context.new_page()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def fetch_hot(self) -> List[V2exTopic]:
        """抓取热门话题"""
        return await self._fetch_page(self.HOT_URL)

    async def fetch_latest(self) -> List[V2exTopic]:
        """抓取最新话题"""
        return await self._fetch_page(self.LATEST_URL)

    async def _fetch_page(self, url: str) -> List[V2exTopic]:
        """抓取指定页面的话题列表"""
        await self.page.goto(url, wait_until="networkidle")

        # 等待话题列表加载
        await self.page.wait_for_selector(".cell.item", timeout=10000)

        # 使用 JavaScript 提取数据
        topics_data = await self.page.evaluate(
            """
            () => {
                const topics = [];
                const items = document.querySelectorAll('.cell.item');
                items.forEach((item) => {
                    const titleEl = item.querySelector('.item_title a');
                    const nodeEl = item.querySelector('.node');
                    const userEl = item.querySelector('strong a');
                    const replyEl = item.querySelector('.count_livid, .count_orange');
                    const timeEl = item.querySelector('.topic_info, .small');

                    if (titleEl) {
                        topics.push({
                            title: titleEl.textContent.trim(),
                            url: titleEl.href,
                            node: nodeEl ? nodeEl.textContent.trim() : '',
                            author: userEl ? userEl.textContent.trim() : '',
                            replies: replyEl ? replyEl.textContent.trim() : '0',
                            info: timeEl ? timeEl.textContent.trim().replace(/\\s+/g, ' ') : ''
                        });
                    }
                });
                return topics;
            }
            """
        )

        return [V2exTopic(**t) for t in topics_data]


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


async def main():
    parser = argparse.ArgumentParser(description="V2EX 话题抓取爬虫")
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
    parser.add_argument(
        "--visible",
        action="store_true",
        help="显示浏览器窗口 (非 headless 模式)",
    )
    args = parser.parse_args()

    async with V2exCrawler(headless=not args.visible) as crawler:
        result = {}

        if args.type in ("hot", "all"):
            print("正在抓取热门话题...")
            hot_topics = await crawler.fetch_hot()
            print_topics(hot_topics, "热门话题")
            result["hot"] = [asdict(t) for t in hot_topics]

        if args.type in ("latest", "all"):
            print("正在抓取最新话题...")
            latest_topics = await crawler.fetch_latest()
            print_topics(latest_topics, "最新话题")
            result["latest"] = [asdict(t) for t in latest_topics]

        # 保存到文件
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"\n数据已保存到: {args.output}")

        # 返回结果供其他代码调用
        return result


if __name__ == "__main__":
    asyncio.run(main())
