# 微博 / V2EX 热搜爬虫

纯 API 请求版本的热搜数据抓取工具，无需浏览器。

## 微博热搜 `weibo_hotsearch.py`

### 功能

- **抓取微博热搜排行榜**（实时 Top 50）
- **智能摘要抓取**：对每个热搜词条，通过微博搜索 API 获取最具代表性的微博内容作为"官方摘要"
- **并发抓取**：使用线程池并行获取多条热搜的摘要，默认 3 线程
- **Cookie 过期自动重试**：每个线程独立处理，遇到 403 / 访客系统拦截时自动刷新 Cookie 重试
- **相关性过滤**：自动过滤蹭话题的汇总帖，优先选择认证媒体/机构蓝V 发布的实质内容
- **文本清洗**：自动去除话题标签 `#xxx#`、短链接、`@用户名`、零宽字符等

### 使用方法

```bash
# 基础抓取（仅热搜列表）
python crawlers/weibo_hotsearch.py

# 抓取并获取摘要（默认前 20 条）
python crawlers/weibo_hotsearch.py --summary

# 调整摘要条数和并发线程数
python crawlers/weibo_hotsearch.py --summary --summary-limit 30 --workers 5

# 保存为 JSON
python crawlers/weibo_hotsearch.py --summary --summary-limit 20 --output weibo.json
```

### 命令行参数

| 参数 | 说明 |
|------|------|
| `-l, --limit` | 终端显示条数限制（默认 50） |
| `-o, --output` | 输出 JSON 文件路径 |
| `-s, --summary` | 开启摘要抓取 |
| `--summary-limit` | 仅对前 N 条热搜抓摘要（默认 20） |
| `-w, --workers` | 并发线程数（默认 3） |

### 摘要获取逻辑

1. 对每个热搜词条调用 `weibo.com/ajax/statuses/search` 搜索相关微博
2. 优先检查 `topicHeads.object.summary`（微博官方导语字段）
3. 从搜索结果中智能筛选最佳微博：
   - 过滤掉正文为空或纯蹭话题标签的微博
   - 优先选择 `verified_type == 3`（政府/媒体蓝V）的账号
   - 优先选择正文实质提及该话题（而非仅在话题标签中出现）的微博
   - 按 `(相关性 > 认证优先级 > 互动量)` 排序，取最佳一条
4. 清理文本后作为摘要输出

### 输出示例

```json
{
  "total": 52,
  "items": [
    {
      "rank": 1,
      "word": "女子捡到金项链发现异常立马扔掉",
      "raw_hot": 1263450,
      "category": "",
      "label": "",
      "url": "https://s.weibo.com/weibo?q=...",
      "summary": "5月19日（报道），内蒙古。女子下雨天在路边水坑里发现一条"金项链"，捡起后发现异常又赶紧扔掉，发视频提醒：遇到这种情况千万不要捡。（洛阳网）"
    }
  ]
}
```

## V2EX 热帖 `v2ex_crawler.py`

```bash
# 抓取最热和最新帖子
python crawlers/v2ex_crawler.py
```

## 依赖

```bash
pip install curl-cffi beautifulsoup4
```

或使用 [uv](https://docs.astral.sh/uv/)：

```bash
uv sync
```
