#!/usr/bin/env python3
"""
V2EX 热门/最新话题抓取爬虫 (轻量版)
使用 requests + BeautifulSoup，无需浏览器
支持抓取帖子正文内容
"""

import json
import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict, field
from typing import List, Dict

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

    def fetch_topic_detail(self, url: str) -> V2exTopicDetail:
        """抓取单个话题的详情（正文 + 回复）"""
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        detail = V2exTopicDetail()

        # 标题
        header_h1 = soup.select_one(".header h1")
        if header_h1:
            detail.title = header_h1.get_text(strip=True)

        # 作者（header 区域 small > a 或 strong > a）
        header = soup.select_one(".header")
        if header:
            author_el = header.select_one("small a[href^='/member/'], strong a[href^='/member/']")
            detail.author = author_el.get_text(strip=True) if author_el else ""
            node_el = header.select_one("a.node")
            detail.node = node_el.get_text(strip=True) if node_el else ""

        # 正文
        content_el = soup.select_one(".topic_content")
        if content_el:
            # 提取纯文本，保留段落结构
            detail.content = self._extract_text(content_el)

        # 回复列表
        for cell in soup.select(".box .cell"):
            reply_content = cell.select_one(".reply_content")
            if not reply_content:
                continue

            # 回复者
            user_el = cell.select_one("strong a[href^='/member/']")
            author = user_el.get_text(strip=True) if user_el else ""

            # 时间
            time_el = cell.select_one(".ago, .fade.small")
            time_str = time_el.get_text(strip=True) if time_el else ""

            # 楼层
            floor_el = cell.select_one(".no, .fade")
            floor = 0
            if floor_el:
                m = re.search(r"(\d+)", floor_el.get_text(strip=True))
                if m:
                    floor = int(m.group(1))

            detail.replies.append(V2exReply(
                author=author,
                content=self._extract_text(reply_content),
                time=time_str,
                floor=floor,
            ))

        return detail

    @staticmethod
    def _extract_text(el) -> str:
        """从 BeautifulSoup 元素中提取格式化文本"""
        # 将 <br>, <br/> 等替换为换行
        for br in el.find_all("br"):
            br.replace_with("\n")
        for p in el.find_all("p"):
            p.append("\n")
        text = el.get_text(separator="", strip=True)
        # 合并多余空行
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def fetch_hot_with_content(
        self,
        content_limit: int | None = None,
        workers: int = 3,
        reply_limit: int = 5,
    ) -> List[V2exTopic]:
        """抓取热门话题并获取正文内容（并发）"""
        topics = self.fetch_hot()
        return self._attach_content(topics, content_limit, workers, reply_limit)

    def fetch_latest_with_content(
        self,
        content_limit: int | None = None,
        workers: int = 3,
        reply_limit: int = 5,
    ) -> List[V2exTopic]:
        """抓取最新话题并获取正文内容（并发）"""
        topics = self.fetch_latest()
        return self._attach_content(topics, content_limit, workers, reply_limit)

    def _attach_content(
        self,
        topics: List[V2exTopic],
        content_limit: int | None,
        workers: int,
        reply_limit: int,
    ) -> List[V2exTopic]:
        """并发抓取话题详情并附加到列表"""
        if not topics:
            return topics

        targets = topics[:content_limit]
        detail_map: Dict[str, V2exTopicDetail] = {}

        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_url = {
                executor.submit(self.fetch_topic_detail, t.url): t.url
                for t in targets
            }
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    detail_map[url] = future.result()
                except Exception:
                    detail_map[url] = V2exTopicDetail()

        for topic in targets:
            detail = detail_map.get(topic.url)
            if not detail:
                continue
            topic.content = detail.content
            # 把前几楼回复拼接到 content 后面（便于整体阅读）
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
            # 缩进显示内容，限制长度
            content = topic.content.replace("\n", "\n    ")
            if len(content) > 800:
                content = content[:800] + "..."
            print(f"    内容:\n    {content}")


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
    parser.add_argument(
        "--content-limit",
        type=int,
        default=None,
        help="仅对前 N 条帖子抓取正文（默认: 全部）",
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=3,
        help="并发抓取正文的线程数（默认: 3）",
    )
    parser.add_argument(
        "--reply-limit",
        type=int,
        default=5,
        help="正文后附带的精选回复数（默认: 5，0=不附回复）",
    )
    args = parser.parse_args()

    crawler = V2exCrawler()
    result = {}

    if args.type in ("hot", "all"):
        print("正在抓取热门话题...")
        limit_hint = f"前 {args.content_limit} 条" if args.content_limit else "全部"
        print(f"  同时抓取 {limit_hint} 正文（并发 {args.workers} 线程）...")
        hot_topics = crawler.fetch_hot_with_content(
            content_limit=args.content_limit,
            workers=args.workers,
            reply_limit=args.reply_limit,
        )
        print_topics(hot_topics, "热门话题")
        result["hot"] = [asdict(t) for t in hot_topics]

    if args.type in ("latest", "all"):
        print("正在抓取最新话题...")
        limit_hint = f"前 {args.content_limit} 条" if args.content_limit else "全部"
        print(f"  同时抓取 {limit_hint} 正文（并发 {args.workers} 线程）...")
        latest_topics = crawler.fetch_latest_with_content(
            content_limit=args.content_limit,
            workers=args.workers,
            reply_limit=args.reply_limit,
        )
        print_topics(latest_topics, "最新话题")
        result["latest"] = [asdict(t) for t in latest_topics]

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return result


if __name__ == "__main__":
    main()
