"""Measure round-trip latency of MCP tool calls over stdio (tasks 4.2).

Usage:  python scripts/bench_latency.py [N]
Writes paper/data/latency.json
"""
import asyncio
import json
import platform
import statistics
import sys
import time
from importlib.metadata import version
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
CALLS = {
    "calc_nutrition": {"food_id": "tw002", "grams": 600, "match_score": 0.9, "clarity_factor": 0.9},
    "search_food": {"query": "牛肉麵"},
    "safety_check": {"user_message": "我中午吃了一碗牛肉麵", "daily_total_kcal": 660, "day_closed": False},
    "verify_numbers": {"draft": "這碗牛肉麵約 475–713 kcal"},
}


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p / 100 * (len(xs) - 1)))]


async def main(n: int) -> dict:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server"], cwd=str(ROOT))
    t0 = time.perf_counter()
    async with Client(params) as c:
        startup_ms = (time.perf_counter() - t0) * 1000
        results = {}
        for name, args in CALLS.items():
            for _ in range(5):  # warm-up
                await c.call_tool(name, args)
            xs = []
            for _ in range(n):
                t = time.perf_counter()
                r = await c.call_tool(name, args)
                xs.append((time.perf_counter() - t) * 1000)
                assert not r.is_error
            results[name] = {
                "n": n,
                "median_ms": round(statistics.median(xs), 2),
                "p95_ms": round(pct(xs, 95), 2),
                "max_ms": round(max(xs), 2),
            }
    return {
        "transport": "stdio",
        "startup_ms": round(startup_ms, 1),
        "tools": results,
        "env": {
            "python": platform.python_version(),
            "mcp_sdk": version("mcp"),
            "os": f"{platform.system()} {platform.release()}",
            "cpu": platform.processor(),
        },
    }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    out = asyncio.run(main(n))
    path = ROOT / "paper" / "data" / "latency.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
