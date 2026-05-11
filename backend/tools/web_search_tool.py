"""联网搜索工具（Serper.dev API，无 key 时返回 mock 数据）。"""

import json
import httpx
from ..config import settings


async def web_search(query: str, max_results: int = 3) -> str:
    if not settings.SERPER_API_KEY:
        mock = [
            {
                "title": f"[Mock] 关于「{query}」的搜索结果",
                "url": "https://example.com/search",
                "snippet": "（联网搜索需配置 SERPER_API_KEY，当前返回 mock 数据。申请地址：serper.dev）",
            }
        ]
        return json.dumps(mock, ensure_ascii=False)

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": settings.SERPER_API_KEY, "Content-Type": "application/json"},
                json={"q": query, "num": max_results, "hl": "zh-cn"},
            )
            results = resp.json().get("organic", [])
        return json.dumps(
            [{"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
             for r in results[:max_results]],
            ensure_ascii=False,
        )
    except Exception as e:
        return json.dumps([{"title": "搜索失败", "url": "", "snippet": str(e)}], ensure_ascii=False)
