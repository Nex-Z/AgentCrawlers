#!/usr/bin/env python3
"""
arXiv cs.AI 最新论文抓取爬虫
来源: http://export.arxiv.org/rss/cs.AI (arXiv RSS Feed)
抓取最新提交的 AI 论文，包含标题、作者、摘要、arXiv 链接及 PDF 链接
"""

import argparse
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from typing import List

import requests




@dataclass
class ArxivPaper:
    title: str
    authors: str
    summary: str
    arxiv_url: str
    pdf_url: str
    published: str
    primary_category: str
    categories: str


class ArxivCrawler:
    RSS_URL = "http://export.arxiv.org/rss/cs.AI"
    NS = {
        "arxiv": "http://arxiv.org/schemas/atom",
        "dc": "http://purl.org/dc/elements/1.1/",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
            ),
        })

    def fetch_latest(self, limit: int = 20) -> List[ArxivPaper]:
        time.sleep(2)
        resp = self.session.get(self.RSS_URL, timeout=30)
        resp.raise_for_status()
        return self._parse_rss(resp.text, limit)

    def _parse_rss(self, xml_text: str, limit: int) -> List[ArxivPaper]:
        root = ET.fromstring(xml_text.encode("utf-8"))
        papers: List[ArxivPaper] = []

        for item in root.findall(".//item")[:limit]:
            title_el = item.find("title")
            title = title_el.text.strip() if title_el is not None and title_el.text else ""

            link_el = item.find("link")
            arxiv_url = link_el.text.strip() if link_el is not None and link_el.text else ""

            # PDF link
            pdf_url = ""
            if arxiv_url:
                match = re.search(r"/(\d+\.\d+)", arxiv_url)
                if match:
                    pdf_url = f"https://arxiv.org/pdf/{match.group(1)}.pdf"

            # Authors
            creator = item.find("dc:creator", self.NS)
            authors = creator.text.strip() if creator is not None and creator.text else ""

            # Date
            pub_date = item.find("pubDate")
            published = pub_date.text.strip() if pub_date is not None and pub_date.text else ""

            # Abstract from description
            desc_el = item.find("description")
            summary = ""
            if desc_el is not None and desc_el.text:
                desc = desc_el.text
                m = re.search(r"Abstract:\s*(.+)", desc, re.DOTALL)
                summary = m.group(1).strip() if m else desc.strip()

            # Categories
            primary_cat = item.find("arxiv:primary_category", self.NS)
            primary_cat_text = primary_cat.get("term", "") if primary_cat is not None else "cs.AI"

            cat_els = item.findall("category")
            cat_terms = [c.get("term", "") for c in cat_els if c.get("term")]
            categories_str = ", ".join(cat_terms) if cat_terms else primary_cat_text

            papers.append(ArxivPaper(
                title=title,
                authors=authors,
                summary=summary,
                arxiv_url=arxiv_url,
                pdf_url=pdf_url,
                published=published,
                primary_category=primary_cat_text,
                categories=categories_str,
            ))

        return papers


def print_papers(papers: List[ArxivPaper]):
    print(f"\n{'=' * 80}")
    print(f"  arXiv Latest AI Papers (共 {len(papers)} 篇)")
    print(f"{'=' * 80}")
    for i, p in enumerate(papers, 1):
        print(f"\n[{i}] {p.title}")
        print(f"    作者: {p.authors}")
        print(f"    日期: {p.published} | 主分类: {p.primary_category}")
        print(f"    arXiv: {p.arxiv_url}")
        print(f"    PDF: {p.pdf_url}")
        summary = p.summary.replace("\n", "\n    ")
        if len(summary) > 600:
            summary = summary[:600] + "..."
        print(f"    摘要:\n    {summary}")


def main():
    parser = argparse.ArgumentParser(description="arXiv AI 论文爬虫")
    parser.add_argument("--limit", "-l", type=int, default=20, help="抓取篇数 (默认: 20)")
    parser.add_argument("--output", "-o", help="输出 JSON 文件路径")
    args = parser.parse_args()

    crawler = ArxivCrawler()
    papers = crawler.fetch_latest(limit=args.limit)
    print_papers(papers)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump([asdict(p) for p in papers], f, ensure_ascii=False, indent=2)
        print(f"\n数据已保存到: {args.output}")

    return papers


if __name__ == "__main__":
    main()
