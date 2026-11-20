#!/usr/bin/env python3
"""Generate the noon briefing (每日简报).

Output format:
    每日简报 | YYYY年M月D日 星期X
    🌤 荆门天气：...
    💻 显卡日报：
    1. ...
    🌍 头条焦点：
    1. ...

Sources: Open-Meteo (Jingmen weather, no key) with wttr.in fallback;
Tavily search API (TAVILY_API_KEY) for GPU news + headlines. Without a
Tavily key the news sections say so and the agent fills them by searching.
Run by the noon cron job; the agent sends the printed text to izumi.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import date

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
# Jingmen, Hubei
LAT, LON = 31.04, 112.20


def _get_json(url: str, timeout: int = 15) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "nanobot-daily-brief/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _post_json(url: str, payload: dict, timeout: int = 20) -> dict | None:
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json", "User-Agent": "nanobot-daily-brief/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def weather_section() -> str:
    data = _get_json(
        "https://api.open-meteo.com/v1/forecast?latitude=31.04&longitude=112.20"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&timezone=Asia%2FShanghai&forecast_days=1"
    )
    if data and data.get("daily"):
        d = data["daily"]
        hi = d["temperature_2m_max"][0]
        lo = d["temperature_2m_min"][0]
        pop = d["precipitation_probability_max"][0]
        return f"荆门今日 {lo}~{hi}°C，降水概率 {pop}%。"
    fallback = _get_json(f"https://wttr.in/{urllib.parse.quote('荆门')}?format=j1")
    if fallback and fallback.get("current_condition"):
        c = fallback["current_condition"][0]
        return (f"荆门现在 {c.get('weatherDesc', [{}])[0].get('value', '')}，"
                f"{c.get('temp_C', '?')}°C，体感 {c.get('FeelsLikeC', '?')}°C，"
                f"湿度 {c.get('humidity', '?')}%。")
    return "荆门天气暂时查不到，稍后再看。"


def tavily_search(query: str, max_results: int = 5) -> list[dict]:
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return []
    res = _post_json("https://api.tavily.com/search", {
        "api_key": key,
        "query": query,
        "search_depth": "basic",
        "max_results": max_results,
    })
    if not res:
        return []
    return res.get("results", [])


def news_section(title: str, query: str) -> str:
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return f"{title}：\n（未配置 TAVILY_API_KEY，请机器人自己联网搜一下。）"
    results = tavily_search(query)
    if not results:
        return f"{title}：\n（今天没搜到相关内容。）"
    lines = [title + "："]
    for i, r in enumerate(results[:5], 1):
        summary = (r.get("content", "") or "").strip().replace("\n", " ")
        lines.append(f"{i}. {r.get('title', '')}：{summary[:80]}")
    return "\n".join(lines)


def main() -> None:
    today = date.today()
    header = f"每日简报 | {today.year}年{today.month}月{today.day}日 {WEEKDAYS[today.weekday()]}"
    print(header)
    print(f"🌤 荆门天气：{weather_section()}")
    print(news_section("💻 显卡日报", "GPU 显卡 新闻 今日"))
    print(news_section("🌍 头条焦点", "今日头条 新闻"))


if __name__ == "__main__":
    main()
