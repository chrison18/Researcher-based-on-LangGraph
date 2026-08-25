"""
工具层：封装 AnySearch 网页搜索工具。

【我方改造】原模板使用 TavilySearchResults，此处替换为 AnySearch REST API。
通过环境变量 ANYSEARCH_API_KEY 配置密钥（支持匿名免费额度，不填也可用）。
使用 httpx 直接调用 REST API，零额外 SDK 依赖，符合 KISS 原则。

接口保持不变：search_web(query) -> list[dict]，每条结果含 title/url/content。
"""
import httpx

from app.config import settings

# AnySearch REST API 端点
ANYSEARCH_API_URL = "https://api.anysearch.com/v1/search"
# 请求超时（秒）
REQUEST_TIMEOUT = 30


def search_web(query: str) -> list[dict]:
    """
    执行一次网页搜索，返回结构化结果列表。

    每条结果包含：
      - title: 网页标题
      - url: 网页链接
      - content: 内容摘要

    Args:
        query: 搜索关键词

    Returns:
        搜索结果列表，格式统一为 [{title, url, content}, ...]
    """
    headers = {"Content-Type": "application/json"}
    # 支持匿名访问：有密钥则带上，没有则匿名（免费额度）
    if settings.search.api_key:
        headers["Authorization"] = f"Bearer {settings.search.api_key}"

    payload = {
        "query": query,
        "max_results": settings.search.max_results,
        "search_type": "web",
    }

    # 调用 AnySearch REST API
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        response = client.post(ANYSEARCH_API_URL, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    # 解析搜索结果，兼容多种可能的响应结构
    raw_results = _extract_results(data)

    # 统一格式为 {title, url, content}
    normalized = []
    for item in raw_results:
        normalized.append({
            "title": item.get("title", "") or item.get("name", ""),
            "url": item.get("url", "") or item.get("link", ""),
            "content": item.get("content", "") or item.get("snippet", "") or item.get("description", ""),
        })

    return normalized


def _extract_results(data: dict) -> list[dict]:
    """
    从 AnySearch 响应中提取搜索结果列表。

    兼容多种可能的响应结构：
      1. {"results": [...]}
      2. {"data": {"results": [...]}}
      3. {"data": [...]}
      4. 顶层就是数组
    """
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "results" in data and isinstance(data["results"], list):
            return data["results"]
        if "data" in data:
            inner = data["data"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict) and "results" in inner:
                return inner["results"]
    # 无法识别的结构，返回空列表
    return []
