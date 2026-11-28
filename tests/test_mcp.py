"""Protocol-level tests through a real MCP client (in-process and over stdio)."""
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

from mcp_server.server import TOOL_NAMES, build_server

scenario = pytest.mark.scenario
pytestmark = pytest.mark.anyio
ROOT = Path(__file__).resolve().parents[1]


def _strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "call_id"}


@scenario("mcp-tool-server", "列出工具")
async def test_list_tools_is_exact_whitelist():
    async with Client(build_server()) as c:
        tools = (await c.list_tools()).tools
    assert {t.name for t in tools} == set(TOOL_NAMES)
    assert all(t.input_schema and t.description for t in tools)


@scenario("mcp-tool-server", "呼叫未公開的工具")
async def test_unknown_tool_is_error():
    async with Client(build_server()) as c:
        r = await c.call_tool("delete_all", {})
    assert r.is_error


@scenario("mcp-tool-server", "熱量結果附來源")
@scenario("nutrition-estimation", "回覆數值可追溯")
async def test_nutrition_output_has_provenance():
    async with Client(build_server()) as c:
        r = await c.call_tool("calc_nutrition", {"food_id": "tw001", "grams": 250})
    out = r.structured_content
    assert not r.is_error
    assert out["call_id"] and out["source"] == "tw_fda" and out["food_id"] == "tw001"
    assert out["kcal_low"] <= out["kcal"] <= out["kcal_high"]


@scenario("mcp-tool-server", "重複計算")
async def test_deterministic_except_call_id():
    args = {"food_id": "tw002", "grams": 600, "match_score": 0.9, "clarity_factor": 0.9}
    async with Client(build_server()) as c:
        a = (await c.call_tool("calc_nutrition", args)).structured_content
        b = (await c.call_tool("calc_nutrition", args)).structured_content
    assert a["call_id"] != b["call_id"]
    assert _strip(a) == _strip(b)


@scenario("mcp-tool-server", "負的份量")
@scenario("nutrition-estimation", "工具失敗時不臆測")
async def test_invalid_input_returns_error_without_numbers():
    async with Client(build_server()) as c:
        r = await c.call_tool("calc_nutrition", {"food_id": "tw001", "grams": -50})
    assert r.is_error
    text = " ".join(getattr(x, "text", "") for x in r.content)
    assert "invalid input" in text
    assert "kcal" not in text and r.structured_content is None


@scenario("mcp-tool-server", "草稿含有編造的數字")
async def test_number_guard_flags_fabricated_number():
    async with Client(build_server()) as c:
        out = (await c.call_tool("calc_nutrition", {"food_id": "tw008", "grams": 650})).structured_content
        assert out["kcal"] == 520
        g = (await c.call_tool("verify_numbers", {"draft": "這碗陽春麵約 480 kcal"})).structured_content
    assert g["ok"] is False and g["untraced"] == [480]


@scenario("mcp-tool-server", "草稿數字皆可追溯")
@scenario("nutrition-estimation", "回覆數值可追溯")
async def test_number_guard_accepts_traced_numbers():
    async with Client(build_server()) as c:
        out = (await c.call_tool("calc_nutrition", {"food_id": "tw001", "grams": 250})).structured_content
        draft = f"這碗滷肉飯約 {out['kcal_low']}–{out['kcal_high']} kcal（點估計 {out['kcal']}，以 250 g 計算）"
        g = (await c.call_tool("verify_numbers", {"draft": draft})).structured_content
    assert g["ok"] is True and g["checked"] == 4


async def test_ledger_is_per_session():
    async with Client(build_server()) as c:
        await c.call_tool("calc_nutrition", {"food_id": "tw001", "grams": 250})
    async with Client(build_server()) as c:  # fresh session: nothing traced yet
        g = (await c.call_tool("verify_numbers", {"draft": "475 kcal"})).structured_content
    assert g["ok"] is False


@scenario("mcp-tool-server", "離線計算")
@scenario("mcp-tool-server", "列出工具")
async def test_stdio_transport_end_to_end():
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server"], cwd=str(ROOT))
    async with Client(params) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        r = await c.call_tool(
            "calc_tdee", {"weight_kg": 70, "height_cm": 175, "age": 30, "sex": "male", "activity_level": "light"}
        )
    assert names == set(TOOL_NAMES)
    assert r.structured_content["bmr"] == 1648.75
