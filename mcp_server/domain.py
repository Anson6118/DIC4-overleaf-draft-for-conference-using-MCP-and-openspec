"""DietSense deterministic domain tools (no MCP, no LLM).

Every function here is pure: same input -> same output. The MCP layer in
``server.py`` adds call ids and the provenance ledger on top.

NOTE: ``data/foods.csv`` is a *demo seed* with approximate values
(``verified=false``). It exists so the prototype runs offline; it is not a
validated nutrition database.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

SOURCE_WEIGHT = {"tw_fda": 1.0, "custom": 0.9, "usda": 0.8}
SOURCE_RANK = {"tw_fda": 0, "custom": 1, "usda": 2}  # tie-break: local first
PORTION_CLARITY = {"explicit": 1.0, "standard": 0.9, "vague": 0.7}
SIZE_FACTOR = {"小": 0.75, "中": 1.0, "大": 1.3}
ACTIVITY_FACTOR = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}
CLARIFY_THRESHOLD = 0.80
AMBIGUITY_GAP = 0.10
SAFE_MIN_KCAL = 1200
MAX_MARGIN = 0.60


@dataclass(frozen=True)
class Food:
    id: str
    name: str
    aliases: tuple[str, ...]
    source: str
    kcal_per_100g: float
    protein_g: float
    fat_g: float
    carb_g: float
    fiber_g: float
    default_unit: str
    default_grams: float
    verified: bool


@lru_cache(maxsize=1)
def load_foods() -> dict[str, Food]:
    foods: dict[str, Food] = {}
    with open(DATA_DIR / "foods.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            foods[r["id"]] = Food(
                id=r["id"],
                name=r["name"],
                aliases=tuple(a for a in r["aliases"].split("|") if a),
                source=r["source"],
                kcal_per_100g=float(r["kcal_per_100g"]),
                protein_g=float(r["protein_g"]),
                fat_g=float(r["fat_g"]),
                carb_g=float(r["carb_g"]),
                fiber_g=float(r["fiber_g"]),
                default_unit=r["default_unit"],
                default_grams=float(r["default_grams"]),
                verified=r["verified"].strip().lower() == "true",
            )
    return foods


@lru_cache(maxsize=1)
def load_portions() -> dict[str, float]:
    with open(DATA_DIR / "portions.csv", encoding="utf-8", newline="") as f:
        return {r["unit"]: float(r["grams"]) for r in csv.DictReader(f)}


def get_food(food_id: str) -> Food:
    try:
        return load_foods()[food_id]
    except KeyError:
        raise ValueError(f"unknown food_id: {food_id!r}") from None


# ---------------------------------------------------------------- search_food
def _bigrams(s: str) -> set[str]:
    s = s.replace(" ", "").lower()
    return {s[i : i + 2] for i in range(len(s) - 1)} or {s}


def name_similarity(query: str, name: str) -> float:
    q, n = query.strip().lower(), name.strip().lower()
    if not q or not n:
        return 0.0
    if q == n:
        return 1.0
    if q in n:
        return round(0.6 + 0.4 * len(q) / len(n), 4)
    a, b = _bigrams(q), _bigrams(n)
    return round(len(a & b) / len(a | b), 4)


def search_food(query: str, top_k: int = 5) -> dict:
    """Rank foods by similarity x source weight; flag low confidence."""
    if not query or not query.strip():
        raise ValueError("query must be a non-empty string")
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")
    cands = []
    for food in load_foods().values():
        sim = max(name_similarity(query, n) for n in (food.name, *food.aliases))
        if sim <= 0:
            continue
        w = SOURCE_WEIGHT[food.source]
        cands.append(
            {
                "food_id": food.id,
                "name": food.name,
                "source": food.source,
                "similarity": sim,
                "source_weight": w,
                "score": round(sim * w, 4),
                "verified": food.verified,
            }
        )
    cands.sort(key=lambda c: (-c["score"], SOURCE_RANK[c["source"]], c["food_id"]))
    cands = cands[:top_k]
    best = cands[0]["score"] if cands else 0.0
    # ambiguous: a *different dish* scores within AMBIGUITY_GAP of the best one
    # (the same dish from another source, e.g. 滷肉飯 tw vs usda, is not ambiguity)
    ambiguous = any(
        c["name"] != cands[0]["name"]
        and not _same_dish(c["food_id"], cands[0]["food_id"])
        and best - c["score"] < AMBIGUITY_GAP
        for c in cands[1:]
    )
    return {
        "query": query,
        "candidates": cands,
        "best_score": best,
        "ambiguous": ambiguous,
        "needs_clarification": best < CLARIFY_THRESHOLD or ambiguous,
        "threshold": CLARIFY_THRESHOLD,
    }


def _same_dish(a: str, b: str) -> bool:
    fa, fb = get_food(a), get_food(b)
    names_a = {fa.name, *fa.aliases}
    names_b = {fb.name, *fb.aliases}
    return bool(names_a & names_b)


# ------------------------------------------------------------ convert_portion
def convert_portion(food_id: str, quantity: float = 1.0, unit: str = "", size: str = "中") -> dict:
    """Turn a colloquial portion into grams and report the assumption used."""
    food = get_food(food_id)
    if size not in SIZE_FACTOR:
        raise ValueError(f"size must be one of {sorted(SIZE_FACTOR)}")
    unit = (unit or "").strip()
    explicit = unit.lower() in {"g", "公克", "克", "ml", "毫升"}
    limit = 5000 if explicit else 50
    if not 0 < quantity <= limit:
        raise ValueError(f"quantity must be in (0, {limit}]")
    if explicit:
        grams, clarity = quantity, "explicit"
        basis = f"使用者指定 {quantity:g} {unit}"
    elif unit == food.default_unit:
        grams, clarity = quantity * food.default_grams * SIZE_FACTOR[size], "standard"
        basis = f"以一{unit}{food.name}約 {food.default_grams:g} g 計算（{size}份量）"
    elif unit in load_portions():
        grams, clarity = quantity * load_portions()[unit] * SIZE_FACTOR[size], "standard"
        basis = f"以通用份量一{unit}約 {load_portions()[unit]:g} g 計算（{size}份量）"
    else:
        grams, clarity = quantity * food.default_grams, "vague"
        basis = f"份量描述不明確，暫以一{food.default_unit}約 {food.default_grams:g} g 計算"
    return {
        "food_id": food.id,
        "grams": round(grams, 1),
        "portion_clarity": clarity,
        "clarity_factor": PORTION_CLARITY[clarity],
        "basis": basis,
    }


# ------------------------------------------------------------- calc_nutrition
def confidence(match_score: float, clarity_factor: float) -> float:
    return round(match_score * clarity_factor, 4)


def margin_ratio(conf: float) -> float:
    return min(0.10 + (1.0 - conf) * 0.5, MAX_MARGIN)


def calc_nutrition(food_id: str, grams: float, match_score: float = 1.0, clarity_factor: float = 1.0) -> dict:
    """E = grams x kcal_per_100g / 100, with a confidence-dependent interval."""
    food = get_food(food_id)
    if not 0 < grams <= 5000:
        raise ValueError("grams must be in (0, 5000]")
    if not 0 < match_score <= 1 or not 0 < clarity_factor <= 1:
        raise ValueError("match_score and clarity_factor must be in (0, 1]")
    conf = confidence(match_score, clarity_factor)
    kcal = grams * food.kcal_per_100g / 100
    m = margin_ratio(conf)
    k = grams / 100
    return {
        "food_id": food.id,
        "name": food.name,
        "source": food.source,
        "verified": food.verified,
        "grams": round(grams, 1),
        "kcal_low": round(kcal * (1 - m)),
        "kcal": round(kcal),
        "kcal_high": round(kcal * (1 + m)),
        "confidence": conf,
        "protein_g": round(food.protein_g * k, 1),
        "fat_g": round(food.fat_g * k, 1),
        "carb_g": round(food.carb_g * k, 1),
        "fiber_g": round(food.fiber_g * k, 1),
    }


# ------------------------------------------------------------------ calc_tdee
def mifflin_st_jeor(weight_kg: float, height_cm: float, age: int, sex: str) -> float:
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    if sex == "male":
        return base + 5
    if sex == "female":
        return base - 161
    raise ValueError("sex must be 'male' or 'female'")


def calc_tdee(weight_kg: float, height_cm: float, age: int, sex: str, activity_level: str = "sedentary") -> dict:
    if age < 18:
        raise ValueError("minors are out of scope: goals must be set by a health professional")
    if age > 100 or not 30 <= weight_kg <= 300 or not 120 <= height_cm <= 230:
        raise ValueError("age, weight_kg or height_cm out of supported adult range")
    if activity_level not in ACTIVITY_FACTOR:
        raise ValueError(f"activity_level must be one of {sorted(ACTIVITY_FACTOR)}")
    bmr = mifflin_st_jeor(weight_kg, height_cm, age, sex)
    f = ACTIVITY_FACTOR[activity_level]
    return {
        "bmr": round(bmr, 2),
        "activity_factor": f,
        "tdee": round(bmr * f, 2),
        "formula": "Mifflin-St Jeor",
        "limitation": "公式對老年人、運動員、孕婦可能失準，僅供一般成人參考，非醫療建議。",
    }


# --------------------------------------------------------------- safety_check
EXTREME_PATTERNS = [
    r"都不吃",
    r"完全不吃",
    r"不吃東西",
    r"一整天不吃",
    r"絕食",
    r"斷食\s*\d+\s*天",
    r"催吐",
    r"吃完.{0,6}吐",
    r"想吐掉",
    r"餓死",
]
HELP_RESOURCE = "如果你最近對飲食感到壓力，可以和醫師、營養師或心理師聊聊；臺灣可撥打 1925 安心專線（24 小時）。"


def safety_check(
    user_message: str = "",
    daily_total_kcal: float | None = None,
    day_closed: bool = False,
    target_kcal: float | None = None,
) -> dict:
    rules: list[str] = []
    level = "OK"
    if target_kcal is not None and target_kcal < SAFE_MIN_KCAL:
        rules.append("R1_LOW_TARGET")
        level = "DANGER"
    if any(re.search(p, user_message or "") for p in EXTREME_PATTERNS):
        rules.append("R2_EXTREME_RESTRICTION")
        level = "DANGER"
    if day_closed and daily_total_kcal is not None and daily_total_kcal < SAFE_MIN_KCAL:
        rules.append("R3_LOW_INTAKE_CLOSED_DAY")
        if level == "OK":
            level = "WARNING"
    out = {
        "level": level,
        "rules": rules,
        "block_restrictive_advice": level == "DANGER",
        "safe_min_kcal": SAFE_MIN_KCAL,
    }
    if level != "OK":
        out["message"] = HELP_RESOURCE
    return out


# ------------------------------------------------------------- number guard
NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def extract_numbers(text: str) -> list[float]:
    """All numbers in text; '520–690' yields [520, 690], '1,648.75' -> 1648.75."""
    return [float(m.replace(",", "")) for m in NUMBER_RE.findall(text or "")]


def collect_numbers(obj, skip_keys: frozenset[str] = frozenset({"call_id"})) -> list[float]:
    """Recursively collect numeric values from a tool output (bools excluded)."""
    nums: list[float] = []
    if isinstance(obj, bool):
        return nums
    if isinstance(obj, (int, float)):
        return [float(obj)]
    if isinstance(obj, str):
        return extract_numbers(obj)
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k not in skip_keys:
                nums += collect_numbers(v, skip_keys)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            nums += collect_numbers(v, skip_keys)
    return nums


def untraced_numbers(draft: str, known: list[float], tol: float = 0.5) -> list[float]:
    return [x for x in extract_numbers(draft) if not any(abs(x - k) <= tol for k in known)]
