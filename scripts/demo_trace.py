"""Print a worked example of an MCP tool-call trace (used in the paper, Fig. 3).

Usage:  python scripts/demo_trace.py   -> also writes paper/data/demo_trace.json
"""
import asyncio
import json
from pathlib import Path

from mcp import Client

from mcp_server.server import build_server

ROOT = Path(__file__).resolve().parents[1]


async def main() -> list[dict]:
    trace = []
    async with Client(build_server()) as c:

        async def call(name, args):
            r = await c.call_tool(name, args)
            out = r.structured_content
            trace.append({"tool": name, "args": args, "result": out})
            print(name, json.dumps(args, ensure_ascii=False), "->", json.dumps(out, ensure_ascii=False))
            return out

        await call("safety_check", {"user_message": "中午吃了一碗牛肉麵"})
        s = await call("search_food", {"query": "牛肉麵", "top_k": 2})
        p = await call("convert_portion", {"food_id": "tw002", "quantity": 1, "unit": "碗"})
        n = await call(
            "calc_nutrition",
            {"food_id": "tw002", "grams": p["grams"], "match_score": s["best_score"], "clarity_factor": p["clarity_factor"]},
        )
        await call("verify_numbers", {"draft": "這碗牛肉麵大約 500 kcal"})
        await call("verify_numbers", {"draft": f"這碗牛肉麵約 {n['kcal_low']}–{n['kcal_high']} kcal（以一碗 600 g 計算）"})
        await call("search_food", {"query": "麵", "top_k": 3})
    return trace


if __name__ == "__main__":
    t = asyncio.run(main())
    (ROOT / "paper" / "data" / "demo_trace.json").write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
