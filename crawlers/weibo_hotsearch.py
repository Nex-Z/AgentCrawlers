#!/usr/bin/env python3
"""
微博热搜排行榜抓取爬虫
纯 API 请求版本，无需浏览器
"""

import json
import argparse
import re
import sys
import time
from dataclasses import dataclass, asdict
from typing import List

from curl_cffi import requests

# Windows 终端 UTF-8 编码支持
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")


@dataclass
class WeiboHotItem:
    """微博热搜条目数据模型"""
    rank: int
    word: str
    raw_hot: int
    category: str
    label: str
    url: str


class WeiboHotSearchCrawler:
    """微博热搜爬虫"""

    API_URL = "https://weibo.com/ajax/side/hotSearch"
    WEB_URL = "https://s.weibo.com/weibo"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://weibo.com/hot/search",
        })

    def _ensure_cookies(self):
        """
        微博热搜 API 需要访客认证 cookies（SUBP）。
        curl_cffi 不会执行 JS，需要手动模拟访客系统流程。
        """
        try:
            # Step 1: 生成访客 tid
            r1 = self.session.get(
                "https://passport.weibo.com/visitor/genvisitor",
                params={
                    "cb": "visitor_gen_callback",
                    "entry": "miniblog",
                    "_rand": str(time.time()),
                },
                timeout=10,
                impersonate="chrome136",
            )
            tid_match = re.search(r'"tid":"([^"]+)"', r1.text)
            if not tid_match:
                return
            tid = tid_match.group(1)

            # Step 2: 用 tid 获取 SUB / SUBP
            self.session.get(
                "https://passport.weibo.com/visitor/visitor",
                params={
                    "a": "incarnate",
                    "t": tid,
                    "w": "2",
                    "c": "100",
                    "cb": "visitor_incarnate_callback",
                    "_rand": str(time.time()),
                },
                timeout=10,
                impersonate="chrome136",
            )
        except Exception:
            pass

    def fetch(self) -> List[WeiboHotItem]:
        """抓取微博热搜排行榜"""
        self._ensure_cookies()

        resp = self.session.get(self.API_URL, timeout=15, impersonate="chrome136")
        resp.raise_for_status()

        data = resp.json()
        if data.get("ok") != 1:
            raise RuntimeError(f"API 返回错误: {data}")

        realtime = data.get("data", {}).get("realtime", [])
        items = []

        for i, item in enumerate(realtime, 1):
            word = item.get("word", "") or item.get("note", "")
            if not word:
                continue

            # 热度值: API 字段名为 num
            hot = item.get("num", 0)

            # 标签: 优先用 label_name / icon_desc
            label = item.get("label_name", "") or item.get("icon_desc", "")
            # fallback: flag 为 1 表示有标签
            if not label and item.get("flag") == 1:
                label = "热"

            # 分类（微博热搜 API 通常没有分类字段）
            category = item.get("category", "")

            # 构造搜索链接
            url = f"{self.WEB_URL}?q={requests.utils.quote(word)}"

            items.append(WeiboHotItem(
                rank=i,
                word=word,
                raw_hot=int(hot) if hot else 0,
                category=category,
                label=label,
                url=url,
            ))

        return items


def format_hot_number(num: int) -> str:
    """格式化热度数字"""
    if num >= 100000000:
        return f"{num / 100000000:.1f}亿"
    elif num >= 10000:
        return f"{num / 10000:.0f}万"
    return str(num)


def get_label_emoji(label: str) -> str:
    """获取标签对应的标识"""
    if not label:
        return ""
    return f"[{label}]"


def print_hot_search(items: List[WeiboHotItem], limit: int = 50):
    """打印热搜列表"""
    print(f"\n{'=' * 80}")
    print(f"  微博热搜排行榜 (共 {len(items)} 条)")
    print(f"{'=' * 80}\n")

    for item in items[:limit]:
        label_str = get_label_emoji(item.label)
        hot_str = format_hot_number(item.raw_hot)
        cat_str = f"[{item.category}]" if item.category else ""

        print(f"  {item.rank:>3}. {label_str:<6} {item.word:<28} 热度: {hot_str:<10} {cat_str}")

    print()


def main():
    parser = argparse.ArgumentParser(description="微博热搜排行榜抓取爬虫")
    parser.add_argument(
        "--limit",
        "-l",
        type=int,
        default=50,
        help="显示条数限制 (默认: 50)",
    )
    parser.add_argument(
        "--output",
        "-o",
        help="输出 JSON 文件路径",
    )
    args = parser.parse_args()

    crawler = WeiboHotSearchCrawler()

    print("正在抓取微博热搜排行榜...")
    items = crawler.fetch()
    print_hot_search(items, limit=args.limit)

    if args.output:
        result = {
            "total": len(items),
            "items": [asdict(item) for item in items],
        }
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"数据已保存到: {args.output}")

    return items


if __name__ == "__main__":
    main()
