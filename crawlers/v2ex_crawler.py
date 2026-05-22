#!/usr/bin/env python3
"""
V2EX 热门/最新话题抓取爬虫
使用 Playwright 通过真实浏览器环境访问，绕过反爬
支持抓取帖子正文内容
"""

import asyncio
import json
import argparse
import sys
from dataclasses import dataclass, asdict, field
from typing import List, Dict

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
    content: str = ""


@dataclass
class V2exReply:
    """V2EX 回复数据模型"""
    author: str
    content: str
    time: str
    floor: int


@dataclass
class V2exTopicDetail:
    """V2EX 话题详情（正文 + 回复）"""
    title: str = ""
    author: str = ""
    node: str = ""
    content: str = ""
    replies: List[V2exReply] = field(default_factory=list)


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

    async def fetch_topic_detail(self, url: str) -> V2exTopicDetail:
        """抓取单个话题的详情（正文 + 回复）"""
        page = await self.context.new_page()
        try:
            await page.goto(url, wait_until="networkidle")
            await page.wait_for_selector(".topic_content, .header", timeout=10000)

            detail_data = await page.evaluate(
                """
                () => {
                    const result = {
                        title: '',
                        author: '',
                        node: '',
                        content: '',
                        replies: []
                    };

                    const header = document.querySelector('.header');
                    if (header) {
                        const h1 = header.querySelector('h1');
                        result.title = h1 ? h1.textContent.trim() : '';
                        const authorEl = header.querySelector("small a[href^='/member/'], strong a[href^='/member/']");
                        result.author = authorEl ? authorEl.textContent.trim() : '';
                        const nodeEl = header.querySelector('a.node');
                        result.node = nodeEl ? nodeEl.textContent.trim() : '';
                    }

                    const contentEl = document.querySelector('.topic_content');
                    if (contentEl) {
                        // 克隆元素避免修改 DOM
                        const clone = contentEl.cloneNode(true);
                        clone.querySelectorAll('br').forEach(br => br.replaceWith('\\n'));
                        clone.querySelectorAll('p').forEach(p => p.append('\\n'));
                        result.content = clone.textContent.trim();
                    }

                    document.querySelectorAll('.box .cell').forEach(cell => {
                        const replyContent = cell.querySelector('.reply_content');
                        if (!replyContent) return;

                        const userEl = cell.querySelector("strong a[href^='/member/']");
                        const author = userEl ? userEl.textContent.trim() : '';

                        const timeEl = cell.querySelector('.ago, .fade.small');
                        const timeStr = timeEl ? timeEl.textContent.trim() : '';

                        const floorEl = cell.querySelector('.no, .fade');
                        let floor = 0;
                        if (floorEl) {
                            const m = floorEl.textContent.trim().match(/(\\d+)/);
                            if (m) floor = parseInt(m[1], 10);
                        }

                        const clone = replyContent.cloneNode(true);
                        clone.querySelectorAll('br').forEach(br => br.replaceWith('\\n'));
                        clone.querySelectorAll('p').forEach(p => p.append('\\n'));
                        const text = clone.textContent.trim();

                        result.replies.push({ author, content: text, time: timeStr, floor });
                    });

                    return result;
                }
                """
            )

            detail = V2exTopicDetail(
                title=detail_data.get("title", ""),
                author=detail_data.get("author", ""),
                node=detail_data.get("node", ""),
                content=detail_data.get("content", ""),
            )
            for r in detail_data.get("replies", []):
                detail.replies.append(V2exReply(**r))
            return detail
        finally:
            await page.close()

    async def fetch_hot_with_content(
        self,
        content_limit: int | None = None,
        reply_limit: int = 5,
    ) -> List[V2exTopic]:
        """抓取热门话题并获取正文内容"""
        topics = await self.fetch_hot()
        return await self._attach_content(topics, content_limit, reply_limit)

    async def fetch_latest_with_content(
        self,
        content_limit: int | None = None,
        reply_limit: int = 5,
    ) -> List[V2exTopic]:
        """抓取最新话题并获取正文内容"""
        topics = await self.fetch_latest()
        return await self._attach_content(topics, content_limit, reply_limit)

    async def _attach_content(
        self,
        topics: List[V2exTopic],
        content_limit: int | None,
        reply_limit: int,
    ) -> List[V2exTopic]:
        """并发抓取话题详情并附加到列表"""
        if not topics:
            return topics

        targets = topics[:content_limit]

        # 使用 asyncio.gather 并发打开多个页面
        async def fetch_with_fallback(url: str) -> V2exTopicDetail:
            try:
                return await self.fetch_topic_detail(url)
            except Exception:
                return V2exTopicDetail()

        details = await asyncio.gather(
            *[fetch_with_fallback(t.url) for t in targets]
        )

        for topic, detail in zip(targets, details):
            topic.content = detail.content
            if detail.replies and reply_limit > 0:
                reply_texts = []
                for r in detail.replies[:reply_limit]:
                    reply_texts.append(f"[{r.floor}楼] {r.author}: {r.content}")
                topic.content += "\n\n--- 精选回复 ---\n" + "\n\n".join(reply_texts)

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
        if topic.content:
            content = topic.content.replace("\n", "\n    ")
            if len(content) > 800:
                content = content[:800] + "..."
            print(f"    内容:\n    {content}")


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
    parser.add_argument(
        "--content-limit",
        type=int,
        default=None,
        help="仅对前 N 条帖子抓取正文（默认: 全部）",
    )
    parser.add_argument(
        "--reply-limit",
        type=int,
        default=5,
        help="正文后附带的精选回复数（默认: 5，0=不附回复）",
    )
    args = parser.parse_args()

    async with V2exCrawler(headless=not args.visible) as crawler:
        result = {}

        if args.type in ("hot", "all"):
            print("正在抓取热门话题...")
            limit_hint = f"前 {args.content_limit} 条" if args.content_limit else "全部"
            print(f"  同时抓取 {limit_hint} 正文...")
            hot_topics = await crawler.fetch_hot_with_content(
                content_limit=args.content_limit,
                reply_limit=args.reply_limit,
            )
            print_topics(hot_topics, "热门话题")
            result["hot"] = [asdict(t) for t in hot_topics]

        if args.type in ("latest", "all"):
            print("正在抓取最新话题...")
            limit_hint = f"前 {args.content_limit} 条" if args.content_limit else "全部"
            print(f"  同时抓取 {limit_hint} 正文...")
            latest_topics = await crawler.fetch_latest_with_content(
                content_limit=args.content_limit,
                reply_limit=args.reply_limit,
            )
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
