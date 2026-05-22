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
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from typing import List, Dict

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
    summary: str = ""


def _clean_summary(text: str) -> str:
    """清理微博文本，提取可用摘要"""
    if not text:
        return ""
    # 去除零宽字符
    text = text.replace("​", "").replace("‌", "").replace("‍", "")
    # 去除话题标签 #xxx#
    text = re.sub(r"#.*?#", "", text)
    # 去除短链接
    text = re.sub(r"http://t\.cn/\w+", "", text)
    text = re.sub(r"https?://\S+", "", text)
    # 去除 @用户名
    text = re.sub(r"@[\w\-]+", "", text)
    # 去除【】包裹的空内容或多余符号
    text = re.sub(r"[\[【](.*?)[\]】]", r"\1", text)
    # 合并多余空白
    text = re.sub(r"\s+", " ", text).strip()
    # 去除尾部 "…" 或省略号（长文本截断标记）
    text = re.sub(r"[…\.]+$", "", text).strip()
    return text


def _parse_total_cnt(counter: dict) -> int:
    total_cnt = counter.get("total_cnt", 0)
    if isinstance(total_cnt, str):
        total_cnt = total_cnt.replace(",", "")
        if "万" in total_cnt:
            total_cnt = total_cnt.replace("万", "")
            try:
                total_cnt = int(float(total_cnt) * 10000)
            except ValueError:
                total_cnt = 0
        else:
            try:
                total_cnt = int(total_cnt)
            except ValueError:
                total_cnt = 0
    return total_cnt


def _extract_keywords(query: str) -> list:
    """从搜索词中提取候选关键词（3-4字中文窗口 + 英文词 + 数字）"""
    keywords = []
    if len(query) <= 4:
        keywords = [query]
    else:
        for length in (3, 4):
            for i in range(len(query) - length + 1):
                substr = query[i : i + length]
                if all("一" <= c <= "鿿" for c in substr):
                    keywords.append(substr)
    keywords += re.findall(r"[a-zA-Z]{2,}", query)
    keywords += re.findall(r"\d+", query)
    seen = set()
    result = []
    for k in keywords:
        if k not in seen:
            seen.add(k)
            result.append(k)
    return result


def _relevance_score(status: dict, query: str) -> int:
    """返回微博与搜索词的相关性得分：2=正文强相关且未蹭话题，1=正文含词但蹭话题/话题匹配，0=不相关"""
    text_raw = status.get("text_raw", "")
    topic_struct = status.get("topic_struct", [])
    topic_count = len(topic_struct)

    # 去掉话题标签后的正文
    text_without_topics = re.sub(r"#.*?#", "", text_raw)

    # 强相关：去掉话题标签后的正文包含搜索词中的核心关键词，且未大量蹭其他话题
    keywords = _extract_keywords(query)
    if any(kw in text_without_topics for kw in keywords) and topic_count <= 3:
        return 2

    # 中相关：原始正文中包含搜索词（可能在话题标签中）
    if query in text_raw:
        return 1

    # 弱相关：话题标签匹配
    for topic in topic_struct:
        topic_title = topic.get("topic_title", "")
        if query in topic_title or topic_title in query:
            return 1

    # 兜底：关键词字符重叠率
    query_chars = set(ch for ch in query if len(ch.encode("utf-8")) > 1)
    text_chars = set(ch for ch in text_raw if len(ch.encode("utf-8")) > 1)
    if len(query_chars) > 2:
        overlap = len(query_chars & text_chars) / len(query_chars)
        if overlap > 0.5:
            return 1
    return 0


def _pick_best_status(statuses: list, query: str) -> dict | None:
    """从搜索结果中选择最佳摘要候选，优先选取与搜索词相关且来源权威的微博"""
    if not statuses:
        return None

    candidates = []
    for s in statuses:
        user = s.get("user", {})
        verified_type = user.get("verified_type", -1)
        total_cnt = _parse_total_cnt(user.get("status_total_counter", {}))
        text_raw = s.get("text_raw", "")
        if not text_raw or len(text_raw) < 10:
            continue

        rel = _relevance_score(s, query)
        if rel == 0:
            continue

        # 优先级：蓝V3 > 其他认证 > 普通
        if verified_type == 3:
            priority = 3
        elif verified_type in (0, 1, 2):
            priority = 2
        else:
            priority = 1

        candidates.append({
            "relevance": rel,
            "priority": priority,
            "total_cnt": total_cnt,
            "text_raw": text_raw,
        })

    if not candidates:
        return None

    # 相关性 > 认证优先级 > 互动量
    candidates.sort(key=lambda x: (x["relevance"], x["priority"], x["total_cnt"]), reverse=True)
    return candidates[0]


def _get_visitor_cookies() -> Dict[str, str]:
    """独立获取一套新的微博访客 cookies（供并发线程内部刷新用）"""
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://weibo.com/hot/search",
    })
    try:
        r1 = session.get(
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
            return {}
        tid = tid_match.group(1)
        session.get(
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
        return dict(session.cookies)
    except Exception:
        return {}


def _fetch_summary_for_word(cookies_dict: Dict[str, str], word: str) -> str:
    """获取单个词条的摘要，支持 cookie 过期自动刷新重试一次。"""

    def _do_search(cookies: Dict[str, str]) -> dict | None:
        session = requests.Session()
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://weibo.com/hot/search",
        })
        for name, value in cookies.items():
            session.cookies.set(name, value)

        resp = session.get(
            "https://weibo.com/ajax/statuses/search",
            params={"q": word},
            timeout=15,
            impersonate="chrome136",
        )
        # 检测 cookie 是否过期（403 或返回访客系统 HTML）
        if resp.status_code == 403 or "Sina Visitor System" in resp.text:
            return None
        try:
            return resp.json()
        except Exception:
            return None

    # 第一次尝试
    data = _do_search(cookies_dict)

    # 如果失败，独立刷新 cookie 重试一次
    if data is None:
        fresh_cookies = _get_visitor_cookies()
        data = _do_search(fresh_cookies)

    if data is None:
        return ""

    # 优先取 topicHeads.object.summary
    topic_heads = data.get("topicHeads", {})
    official_summary = topic_heads.get("object", {}).get("summary", "")
    if official_summary:
        return _clean_summary(official_summary)

    # fallback：从搜索结果中选最佳微博
    best = _pick_best_status(data.get("statuses", []), word)
    if best:
        return _clean_summary(best["text_raw"])

    return ""


class WeiboHotSearchCrawler:
    """微博热搜爬虫"""

    API_URL = "https://weibo.com/ajax/side/hotSearch"
    WEB_URL = "https://s.weibo.com/weibo"
    SEARCH_API = "https://weibo.com/ajax/statuses/search"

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

    def fetch_summary(self, word: str) -> str:
        """通过搜索 API 获取热搜词条的官方摘要（包装器，调用独立函数）"""
        return _fetch_summary_for_word(dict(self.session.cookies), word)

    def fetch(self, fetch_summary: bool = False, summary_limit: int = 20, workers: int = 3) -> List[WeiboHotItem]:
        """抓取微博热搜排行榜。若启用摘要，使用线程池并发获取。"""
        self._ensure_cookies()

        resp = self.session.get(self.API_URL, timeout=15, impersonate="chrome136")
        resp.raise_for_status()

        data = resp.json()
        if data.get("ok") != 1:
            raise RuntimeError(f"API 返回错误: {data}")

        realtime = data.get("data", {}).get("realtime", [])
        items: List[WeiboHotItem] = []
        words_to_fetch: List[str] = []

        for i, item in enumerate(realtime, 1):
            word = item.get("word", "") or item.get("note", "")
            if not word:
                continue

            hot = item.get("num", 0)
            label = item.get("label_name", "") or item.get("icon_desc", "")
            if not label and item.get("flag") == 1:
                label = "热"
            category = item.get("category", "")
            url = f"{self.WEB_URL}?q={requests.utils.quote(word)}"

            items.append(WeiboHotItem(
                rank=i,
                word=word,
                raw_hot=int(hot) if hot else 0,
                category=category,
                label=label,
                url=url,
                summary="",
            ))

            if fetch_summary and i <= summary_limit:
                words_to_fetch.append(word)

        # 并发抓取摘要
        if words_to_fetch:
            base_cookies = dict(self.session.cookies)
            summary_map: Dict[str, str] = {}
            with ThreadPoolExecutor(max_workers=workers) as executor:
                future_to_word = {
                    executor.submit(_fetch_summary_for_word, base_cookies, word): word
                    for word in words_to_fetch
                }
                for future in as_completed(future_to_word):
                    word = future_to_word[future]
                    try:
                        summary_map[word] = future.result()
                    except Exception:
                        summary_map[word] = ""

            # 回填摘要
            for item in items:
                if item.word in summary_map:
                    item.summary = summary_map[item.word]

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
        if item.summary:
            # 摘要缩进显示，自动换行
            summary = item.summary.replace("\n", " ")
            if len(summary) > 200:
                summary = summary[:200] + "..."
            print(f"      ↳ {summary}")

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
    parser.add_argument(
        "--summary",
        "-s",
        action="store_true",
        help="抓取每条热搜的官方摘要（通过搜索 API 获取权威微博内容）",
    )
    parser.add_argument(
        "--summary-limit",
        type=int,
        default=20,
        help="仅对前 N 条热搜抓取摘要（默认: 20，避免请求过多）",
    )
    parser.add_argument(
        "--workers",
        "-w",
        type=int,
        default=3,
        help="并发抓取摘要的线程数（默认: 3）",
    )
    args = parser.parse_args()

    crawler = WeiboHotSearchCrawler()

    print("正在抓取微博热搜排行榜...")
    if args.summary:
        print(f"同时抓取前 {args.summary_limit} 条热搜的摘要（并发 {args.workers} 线程），请稍候...")
    items = crawler.fetch(
        fetch_summary=args.summary,
        summary_limit=args.summary_limit,
        workers=args.workers,
    )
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
