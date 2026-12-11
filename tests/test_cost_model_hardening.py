"""Hardening tests for atlas.quant.cost_model (Phase 3 item Q-4).

Covers the additive bid-ask model, STT premium vs exercise distinction,
double-cost-check threshold, and multi-leg legging slippage.

Defaults preserve existing cost behavior; these tests assert both the
unchanged default path and the new optional-parameter paths.
"""

from datetime import date

import pytest

from atlas.quant.cost_model import (
    DOUBLE_COST_THRESHOLD_PCT,
    CostModel,
    CostResult,
    calculate_costs,
    double_cost_check,
)
from atlas.quant.reference_data import ReferenceDataManager

TRADE_DATE = date(2026, 11, 28)
LOT_SIZE = 65
QUANTITY = 1
PREMIUM = 100.0

# ChargeConfig defaults effective 2026-11-28 (see reference_data.py).
BROKERAGE_PER_LOT = 20.0
STT_RATE = 0.000625
STT_RATE_EXERCISE = 0.00125  # 0.125% on intrinsic value at exercise
EXCHANGE_RATE = 0.00053
SEBI_RATE = 0.000001
STAMP_DUTY_RATE = 0.00003
GST_RATE = 0.18
SLIPPAGE_BPS = 10.0


def base_expected(side: str) -> dict:
    """Expected CostResult for the default (no new params) path."""
    notional = PREMIUM * LOT_SIZE * QUANTITY
    brokerage = BROKERAGE_PER_LOT * QUANTITY
    stt = notional * STT_RATE if side == "SELL" else 0.0
    exchange = notional * EXCHANGE_RATE
    sebi = max(notional * SEBI_RATE, 1.0)
    stamp = notional * STAMP_DUTY_RATE if side == "BUY" else 0.0
    gst = (brokerage + exchange + sebi) * GST_RATE
    total = brokerage + stt + exchange + sebi + stamp + gst
    slippage = PREMIUM * LOT_SIZE * (SLIPPAGE_BPS / 10000.0) * QUANTITY
    return {
        "notional": notional,
        "brokerage": brokerage,
        "stt": stt,
        "exchange": exchange,
        "sebi": sebi,
        "stamp_duty": stamp,
        "gst": gst,
        "total": total,
        "slippage": slippage,
        "grand_total": total + slippage,
    }


def assert_cost_result(result: CostResult, expected: dict) -> None:
    for key, value in expected.items():
        assert getattr(result, key) == pytest.approx(value, rel=1e-6), key


class TestDefaultsPreserveExistingBehavior:
    def test_buy_default_matches_original(self):
        model = CostModel()
        result = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert_cost_result(result, base_expected("BUY"))
        # New fields default to neutral values.
        assert result.bid is None
        assert result.ask is None
        assert result.spread_bps is None
        assert result.stt_on_premium == 0.0
        assert result.stt_on_exercise == 0.0
        assert result.exercise_assignment_cost == 0.0

    def test_sell_default_matches_original(self):
        model = CostModel()
        result = model.calculate("SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert_cost_result(result, base_expected("SELL"))
        assert result.stt > 0
        assert result.stamp_duty == 0.0

    def test_convenience_functions_unchanged(self):
        direct = CostModel().calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        via_fn = calculate_costs("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert via_fn.grand_total == direct.grand_total
        dc = double_cost_check("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert dc.slippage == pytest.approx(direct.slippage * 2, rel=1e-6)


class TestBidAskModel:
    def test_spread_bps_computed(self):
        model = CostModel()
        bid, ask = 99.0, 101.0  # mid = 100, spread = 2 pts = 200 bps
        result = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, bid=bid, ask=ask)
        assert result.bid == bid
        assert result.ask == ask
        assert result.spread_bps == pytest.approx((ask - bid) / ((bid + ask) / 2) * 10000.0)

    def test_buy_uses_ask_for_slippage(self):
        model = CostModel()
        base = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        bid, ask = 90.0, 110.0  # BUY slippage priced off ask (110 > premium 100)
        result = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, bid=bid, ask=ask)
        assert result.slippage > base.slippage
        assert result.slippage == pytest.approx(
            ask * LOT_SIZE * (SLIPPAGE_BPS / 10000.0) * QUANTITY
        )

    def test_sell_uses_bid_for_slippage(self):
        model = CostModel()
        base = model.calculate("SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        bid, ask = 90.0, 110.0  # SELL slippage priced off bid (90 < premium 100)
        result = model.calculate("SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, bid=bid, ask=ask)
        assert result.slippage < base.slippage
        assert result.slippage == pytest.approx(
            bid * LOT_SIZE * (SLIPPAGE_BPS / 10000.0) * QUANTITY
        )

    def test_notional_still_uses_premium(self):
        model = CostModel()
        result = model.calculate(
            "BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, bid=99.0, ask=101.0
        )
        assert result.notional == pytest.approx(PREMIUM * LOT_SIZE * QUANTITY)


class TestSTTPremiumVsExercise:
    def test_premium_mode_stt_on_premium(self):
        model = CostModel()
        result = model.calculate(
            "SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, stt_mode="premium"
        )
        assert result.stt_on_premium == pytest.approx(base_expected("SELL")["stt"])
        assert result.stt_on_exercise == 0.0
        assert result.stt == result.stt_on_premium

    def test_exercise_mode_stt_on_intrinsic_strike_based(self):
        model = CostModel()
        strike = 22000.0
        result = model.calculate(
            "BUY",
            QUANTITY,
            PREMIUM,
            LOT_SIZE,
            TRADE_DATE,
            stt_mode="exercise",
            is_exercise=True,
            strike=strike,
        )
        expected_exercise_stt = strike * LOT_SIZE * QUANTITY * STT_RATE_EXERCISE
        assert result.stt_on_exercise == pytest.approx(expected_exercise_stt)
        assert result.stt_on_premium == 0.0
        assert result.stt == pytest.approx(expected_exercise_stt)
        assert result.exercise_assignment_cost == pytest.approx(expected_exercise_stt)

    def test_exercise_mode_without_strike_falls_back_to_premium(self):
        model = CostModel()
        result = model.calculate(
            "SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE, stt_mode="exercise", is_exercise=True
        )
        # No strike -> cannot do strike-based STT; fall back to premium side.
        assert result.stt_on_premium == pytest.approx(base_expected("SELL")["stt"])
        assert result.stt_on_exercise == 0.0
        assert result.exercise_assignment_cost == 0.0

    def test_exercise_assignment_cost_zero_for_normal_leg(self):
        model = CostModel()
        result = model.calculate("SELL", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert result.exercise_assignment_cost == 0.0
        assert result.stt_on_exercise == 0.0


class TestReferenceDataExerciseSTTRate:
    """ChargeConfig must expose a distinct exercise STT rate (0.125%)."""

    def test_charge_config_has_distinct_exercise_rate(self):
        charges = ReferenceDataManager().get_charges(TRADE_DATE)
        # Premium-side STT stays at 0.0625%; exercise STT is 0.125%.
        assert charges.stt_rate == pytest.approx(0.000625)
        assert charges.stt_rate_exercise == pytest.approx(0.00125)

    def test_exercise_rate_is_double_premium_rate(self):
        charges = ReferenceDataManager().get_charges(TRADE_DATE)
        assert charges.stt_rate_exercise == pytest.approx(charges.stt_rate * 2)

    def test_save_load_round_trip_preserves_exercise_rate(self, tmp_path):
        manager = ReferenceDataManager(data_dir=str(tmp_path))
        manager.save()
        reloaded = ReferenceDataManager(data_dir=str(tmp_path))
        reloaded.load()
        charges = reloaded.get_charges(TRADE_DATE)
        assert charges.stt_rate_exercise == pytest.approx(STT_RATE_EXERCISE)


class TestDoubleCostCheckThreshold:
    def test_threshold_constant_published(self):
        assert DOUBLE_COST_THRESHOLD_PCT == 25.0

    def test_double_cost_check_is_2x_slippage(self):
        model = CostModel()
        direct = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        doubled = model.double_cost_check("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        assert doubled.slippage == pytest.approx(direct.slippage * 2, rel=1e-6)
        # All statutory components identical; only slippage doubles.
        assert doubled.total == direct.total
        assert doubled.stt == direct.stt
        assert doubled.grand_total == pytest.approx(direct.total + direct.slippage * 2)

    def test_double_cost_check_threshold_guideline(self):
        model = CostModel()
        direct = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        doubled = model.double_cost_check("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        extra_slippage_cost = doubled.slippage - direct.slippage
        pct_of_premium = extra_slippage_cost / PREMIUM * 100.0
        # 2x slippage incremental cost should be well within the 25% guideline.
        assert pct_of_premium <= DOUBLE_COST_THRESHOLD_PCT


class TestRoundTripLeggingSlippage:
    def test_round_trip_without_leg_bid_ask_matches_default(self):
        model = CostModel()
        rt = model.calculate_round_trip("BUY", PREMIUM, 120.0, QUANTITY, LOT_SIZE, TRADE_DATE)
        entry = model.calculate("BUY", QUANTITY, PREMIUM, LOT_SIZE, TRADE_DATE)
        exit_ = model.calculate("SELL", QUANTITY, 120.0, LOT_SIZE, TRADE_DATE)
        assert rt["entry"].grand_total == entry.grand_total
        assert rt["exit"].grand_total == exit_.grand_total
        assert rt["total"].slippage == entry.slippage + exit_.slippage

    def test_round_trip_per_leg_bid_ask(self):
        model = CostModel()
        leg1_bid, leg1_ask = 99.0, 101.0
        leg2_bid, leg2_ask = 119.0, 121.0
        rt = model.calculate_round_trip(
            "BUY",
            PREMIUM,
            120.0,
            QUANTITY,
            LOT_SIZE,
            TRADE_DATE,
            leg1_bid=leg1_bid,
            leg1_ask=leg1_ask,
            leg2_bid=leg2_bid,
            leg2_ask=leg2_ask,
        )
        assert rt["entry"].bid == leg1_bid and rt["entry"].ask == leg1_ask
        assert rt["exit"].bid == leg2_bid and rt["exit"].ask == leg2_ask
        # Entry BUY slippage off leg1 ask (101), exit SELL slippage off leg2 bid (119).
        assert rt["entry"].slippage == pytest.approx(
            leg1_ask * LOT_SIZE * (SLIPPAGE_BPS / 10000.0) * QUANTITY
        )
        assert rt["exit"].slippage == pytest.approx(
            leg2_bid * LOT_SIZE * (SLIPPAGE_BPS / 10000.0) * QUANTITY
        )
