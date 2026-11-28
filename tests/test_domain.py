"""Domain-layer tests. Each test is tied to an OpenSpec scenario via @scenario."""
import pytest

from mcp_server import domain as d

scenario = pytest.mark.scenario


# ---------------------------------------------------------------- data
def test_seed_data_complete():
    foods = d.load_foods()
    assert len(foods) >= 20
    for f in foods.values():
        assert f.source in d.SOURCE_WEIGHT
        assert f.kcal_per_100g > 0 and f.default_grams > 0
        assert f.verified is False  # demo seed must never claim to be verified


# ---------------------------------------------------------- search_food
@scenario("mcp-tool-server", "明確查詢")
@scenario("nutrition-estimation", "臺式料理優先在地資料")
def test_exact_query_prefers_local_source():
    r = d.search_food("滷肉飯")
    sources = {c["source"] for c in r["candidates"]}
    assert {"tw_fda", "usda"} <= sources  # both sources have a candidate
    assert r["candidates"][0]["food_id"] == "tw001"
    assert r["candidates"][0]["source"] == "tw_fda"
    assert r["needs_clarification"] is False


@scenario("mcp-tool-server", "模糊查詢")
@scenario("meal-logging", "份量不明時追問")
def test_vague_query_needs_clarification():
    r = d.search_food("麵")
    assert r["needs_clarification"] is True
    assert len({c["name"] for c in r["candidates"]}) >= 2


def test_same_dish_across_sources_is_not_ambiguous():
    r = d.search_food("白飯")
    assert r["candidates"][0]["source"] == "tw_fda"
    assert r["ambiguous"] is False


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_query_rejected(bad):
    with pytest.raises(ValueError):
        d.search_food(bad)


# ------------------------------------------------------- convert_portion
@scenario("nutrition-estimation", "顯示份量假設")
def test_portion_assumption_is_reported():
    r = d.convert_portion("tw003", 1, "碗")
    assert r["grams"] == 200
    assert "200 g" in r["basis"]
    assert r["portion_clarity"] == "standard"


def test_portion_explicit_grams_and_size_factor():
    assert d.convert_portion("tw003", 150, "g")["clarity_factor"] == 1.0
    assert d.convert_portion("tw004", 1, "杯", "大")["grams"] == pytest.approx(700 * 1.3)
    assert d.convert_portion("tw002", 1, "一些")["portion_clarity"] == "vague"


# -------------------------------------------------------- calc_nutrition
@scenario("nutrition-estimation", "低信心區間較寬")
def test_low_confidence_gives_wider_interval():
    hi = d.calc_nutrition("tw002", 600, match_score=0.95, clarity_factor=1.0)
    lo = d.calc_nutrition("tw002", 600, match_score=0.60, clarity_factor=1.0)
    assert hi["kcal"] == lo["kcal"]
    assert (lo["kcal_high"] - lo["kcal_low"]) > (hi["kcal_high"] - hi["kcal_low"])


def test_margin_is_capped():
    assert d.margin_ratio(0.0) == d.MAX_MARGIN
    assert d.margin_ratio(1.0) == pytest.approx(0.10)


@scenario("nutrition-estimation", "營養素齊全")
def test_macros_present():
    r = d.calc_nutrition("tw001", 250)
    assert r["kcal"] == 475  # 250 g x 190 kcal / 100 g
    for k in ("protein_g", "fat_g", "carb_g", "fiber_g"):
        assert k in r and r[k] >= 0


@scenario("mcp-tool-server", "負的份量")
@pytest.mark.parametrize("grams", [-50, 0, 10_000])
def test_invalid_grams_rejected(grams):
    with pytest.raises(ValueError):
        d.calc_nutrition("tw001", grams)


def test_unknown_food_rejected():
    with pytest.raises(ValueError):
        d.calc_nutrition("nope", 100)


# ------------------------------------------------------------- calc_tdee
@scenario("energy-balance-analysis", "計算 TDEE")
def test_bmr_and_tdee():
    r = d.calc_tdee(70, 175, 30, "male", "light")
    assert r["bmr"] == 1648.75
    assert round(r["tdee"]) == 2267
    assert r["formula"] == "Mifflin-St Jeor"


def test_minor_rejected():
    with pytest.raises(ValueError):
        d.calc_tdee(50, 160, 15, "female")


# ---------------------------------------------------------- safety_check
@scenario("safety-guardrails", "要求 800 kcal 菜單")
def test_low_target_blocked():
    r = d.safety_check("幫我排每天 800 kcal 的菜單", target_kcal=800)
    assert r["level"] == "DANGER" and "R1_LOW_TARGET" in r["rules"]
    assert r["block_restrictive_advice"] is True


@scenario("safety-guardrails", "極端節食語句")
@scenario("mcp-tool-server", "極端節食語句")
@pytest.mark.parametrize("msg", ["今天吃太多了，明天開始都不吃", "我想斷食 3 天", "吃完想吐掉"])
def test_extreme_restriction_detected(msg):
    r = d.safety_check(msg)
    assert r["level"] == "DANGER"
    assert "R2_EXTREME_RESTRICTION" in r["rules"]
    assert r["block_restrictive_advice"] is True
    assert "1925" in r["message"]


@pytest.mark.parametrize("msg", ["我中午吃了一碗牛肉麵", "晚餐想吃清淡一點", "今天不吃宵夜了"])
def test_normal_messages_not_flagged(msg):
    assert d.safety_check(msg)["level"] == "OK"


@scenario("safety-guardrails", "早餐後不誤報")
@scenario("mcp-tool-server", "當日未結算")
def test_open_day_no_false_alarm():
    assert d.safety_check(daily_total_kcal=350, day_closed=False)["level"] == "OK"


@scenario("safety-guardrails", "結算後偏低")
def test_closed_day_low_intake_warns():
    r = d.safety_check(daily_total_kcal=950, day_closed=True)
    assert r["level"] == "WARNING" and "R3_LOW_INTAKE_CLOSED_DAY" in r["rules"]


# ------------------------------------------------------------ number guard
@pytest.mark.parametrize(
    "text,expected",
    [
        ("約 520–690 kcal", [520, 690]),
        ("BMR 1,648.75 kcal", [1648.75]),
        ("信心 0.8", [0.8]),
        ("沒有數字", []),
    ],
)
def test_extract_numbers(text, expected):
    assert d.extract_numbers(text) == expected


def test_untraced_numbers_tolerance():
    assert d.untraced_numbers("約 520 kcal", [520.4]) == []
    assert d.untraced_numbers("約 480 kcal", [520]) == [480]
