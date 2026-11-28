"""DietSense MCP server: exposes the six whitelisted deterministic tools.

Run with:  python -m mcp_server            (stdio transport)
"""
from __future__ import annotations

import uuid
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import domain

TOOL_NAMES = (
    "search_food",
    "convert_portion",
    "calc_nutrition",
    "calc_tdee",
    "safety_check",
    "verify_numbers",
)

INSTRUCTIONS = (
    "DietSense domain tools. Never state a calorie, nutrient or energy number that "
    "did not come from one of these tools. Call safety_check before and after drafting "
    "advice, and call verify_numbers on every draft reply before sending it."
)


class Ledger:
    """Numbers emitted by tool calls in this server session (number guard)."""

    def __init__(self) -> None:
        self.calls: dict[str, list[float]] = {}

    def run(self, fn, *args) -> dict[str, Any]:
        """Run a domain function; invalid input becomes an MCP tool error with no numbers."""
        try:
            out = fn(*args)
        except ValueError as exc:
            raise ToolError(f"invalid input: {exc}") from None
        return self.record(out)

    def record(self, out: dict) -> dict[str, Any]:
        call_id = uuid.uuid4().hex[:12]
        self.calls[call_id] = domain.collect_numbers(out)
        return {"call_id": call_id, **out}

    @property
    def known(self) -> list[float]:
        return [x for nums in self.calls.values() for x in nums]


def build_server() -> MCPServer:
    """Create a fresh server with its own session ledger."""
    mcp = MCPServer("dietsense-tools", instructions=INSTRUCTIONS, version="0.1.0")
    ledger = Ledger()

    @mcp.tool(structured_output=True)
    def search_food(query: str, top_k: int = 5) -> dict[str, Any]:
        """Search the nutrition tables (local sources first). Returns ranked candidates with
        similarity, source weight and score; needs_clarification=true when best score < 0.80."""
        return ledger.run(domain.search_food, query, top_k)

    @mcp.tool(structured_output=True)
    def convert_portion(food_id: str, quantity: float = 1.0, unit: str = "", size: Literal["小", "中", "大"] = "中") -> dict[str, Any]:
        """Convert a colloquial portion (e.g. 1 碗, 大杯, 200 g) into grams and report the
        assumption used and a clarity factor for calc_nutrition."""
        return ledger.run(domain.convert_portion, food_id, quantity, unit, size)

    @mcp.tool(structured_output=True)
    def calc_nutrition(food_id: str, grams: float, match_score: float = 1.0, clarity_factor: float = 1.0) -> dict[str, Any]:
        """Compute kcal (low / point / high) and macronutrients for a food item. match_score
        comes from search_food, clarity_factor from convert_portion. Output carries its source."""
        return ledger.run(domain.calc_nutrition, food_id, grams, match_score, clarity_factor)

    @mcp.tool(structured_output=True)
    def calc_tdee(
        weight_kg: float,
        height_cm: float,
        age: int,
        sex: Literal["male", "female"],
        activity_level: Literal["sedentary", "light", "moderate", "active", "very_active"] = "sedentary",
    ) -> dict[str, Any]:
        """Estimate BMR (Mifflin-St Jeor) and TDEE for an adult. Inputs are not stored."""
        return ledger.run(domain.calc_tdee, weight_kg, height_cm, age, sex, activity_level)

    @mcp.tool(structured_output=True)
    def safety_check(
        user_message: str = "",
        daily_total_kcal: float | None = None,
        day_closed: bool = False,
        target_kcal: float | None = None,
    ) -> dict[str, Any]:
        """Rule-based safety gate (OK / WARNING / DANGER). Call before and after drafting advice;
        when block_restrictive_advice is true, give no calorie-restricting advice."""
        return ledger.run(domain.safety_check, user_message, daily_total_kcal, day_closed, target_kcal)

    @mcp.tool(structured_output=True)
    def verify_numbers(draft: str) -> dict[str, Any]:
        """Number guard: list numbers in a draft reply that no earlier tool call in this
        session produced. ok=true only when every number is traceable."""
        untraced = domain.untraced_numbers(draft, ledger.known)
        return {
            "ok": not untraced,
            "untraced": untraced,
            "checked": len(domain.extract_numbers(draft)),
            "traced_calls": len(ledger.calls),
        }

    return mcp


def main() -> None:
    build_server().run("stdio")
