"""Tests for forward-only regime computation in atlas.backtest.engine.

Covers Q-2: regime tag = era + trend + vol, computed from past-and-present
bars only (no future-bar leakage).
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from atlas.backtest.engine import BacktestBar, BacktestEngine
from atlas.quant.strategy_spec import StrategyFamily, StrategySpec


def make_engine() -> BacktestEngine:
    """Build a BacktestEngine wired to a dummy (unused) data loader.

    Only the regime helpers (_regime_from_bars / _get_regime_tag) are
    exercised here, so the loader is never invoked.
    """
    spec = StrategySpec(
        name="regime_test",
        family=StrategyFamily.DEBIT_SPREAD,
        setup="regime forward-only test",
    )
    return BacktestEngine(spec, data_loader=lambda *args, **kwargs: [])


def make_bars(
    closes: list[float],
    ranges: list[float] | None = None,
    start: date = date(2026, 1, 5),
) -> list[BacktestBar]:
    """Build daily weekday BacktestBar list.

    ``ranges`` (half-range added to close for high/low) controls ATR so vol
    regimes can be isolated from trend.
    """
    bars: list[BacktestBar] = []
    d = start
    for i, px in enumerate(closes):
        while d.weekday() >= 5:  # skip weekends -> weekday daily bars
            d += timedelta(days=1)
        r = ranges[i] if ranges else 10.0
        bars.append(
            BacktestBar(
                timestamp=datetime.combine(d, datetime.min.time()),
                symbol="NIFTY",
                open=px,
                high=px + r,
                low=px - r,
                close=px,
                volume=1000.0,
            )
        )
        d += timedelta(days=1)
    return bars


TAG_RE = re.compile(r"era_.+_trend_(up|down|chop)_vol_(low|med|high)$")


class TestRegimeForwardOnly:
    def test_tag_format_includes_era_trend_and_vol(self):
        engine = make_engine()
        closes = [20000.0 + i * 60.0 for i in range(40)]  # clear uptrend
        bars = make_bars(closes)
        tag = engine._get_regime_tag(bars[-1].timestamp.date(), bars)

        # era name preserved for backward compatibility
        assert tag.startswith("era_2026_jan_onward_")
        # full format: era + trend + vol
        assert TAG_RE.fullmatch(tag) is not None
        assert "_trend_up" in tag

    def test_regime_at_bar_i_excludes_future_bars(self):
        engine = make_engine()
        # 25 flat bars, then a massive price spike *after* bar i
        base = make_bars([20000.0] * 25)
        i = 12
        trade_date = base[i].timestamp.date()

        # Regime at bar i using only bars 0..i
        regime_at_i = engine._get_regime_tag(trade_date, base[: i + 1])

        # Same first i+1 bars, but with extreme future bars appended.
        # The engine slices to i+1, so the future spike must not affect bar i.
        shock = make_bars([40000.0] * 10, start=base[-1].timestamp.date() + timedelta(days=1))
        extended = base + shock
        regime_at_i_extended = engine._get_regime_tag(trade_date, extended[: i + 1])
        assert regime_at_i == regime_at_i_extended

        # An (incorrect) unsliced computation would see the future and differ.
        regime_unsliced = engine._regime_from_bars(extended)
        assert regime_unsliced != regime_at_i

    def test_future_shock_does_not_leak_backward(self):
        engine = make_engine()
        # bars 0..19 flat; bars 20..39 strong uptrend (a future shock relative to 19)
        closes = [20000.0] * 20 + [20000.0 + (i + 1) * 100.0 for i in range(20)]
        bars = make_bars(closes)

        tag_pre = engine._get_regime_tag(bars[19].timestamp.date(), bars[:20])
        assert "_trend_chop" in tag_pre
        assert "_trend_up" not in tag_pre  # future uptrend must not leak to bar 19

        tag_post = engine._get_regime_tag(bars[30].timestamp.date(), bars[:31])
        assert "_trend_up" in tag_post  # bar 30 correctly sees the uptrend

    def test_trend_detection_up_down_chop(self):
        engine = make_engine()
        up = make_bars([20000.0 + i * 60.0 for i in range(40)])
        assert "trend_up" in engine._regime_from_bars(up)

        down = make_bars([20000.0 - i * 60.0 for i in range(40)])
        assert "trend_down" in engine._regime_from_bars(down)

        flat = make_bars([20000.0] * 40)
        assert "trend_chop" in engine._regime_from_bars(flat)

    def test_vol_regime_high_after_expansion_low_after_contraction(self):
        engine = make_engine()
        closes = [20000.0] * 40  # flat closes -> isolate vol from trend

        expanding = [10.0 + i * 3.0 for i in range(40)]  # range grows -> current ATR highest
        assert "_vol_high" in engine._regime_from_bars(make_bars(closes, expanding))

        contracting = [100.0 - i * 2.0 for i in range(40)]  # range shrinks -> current ATR lowest
        assert "_vol_low" in engine._regime_from_bars(make_bars(closes, contracting))

    def test_deterministic_same_input_same_regime(self):
        engine = make_engine()
        bars = make_bars([20000.0 + i * 5.0 for i in range(40)])
        trade_date = bars[-1].timestamp.date()

        t1 = engine._get_regime_tag(trade_date, bars)
        t2 = engine._get_regime_tag(trade_date, bars)
        assert t1 == t2

        # Independent engine instances agree
        engine2 = make_engine()
        assert engine2._get_regime_tag(trade_date, bars) == t1

    def test_no_index_error_with_insufficient_bars(self):
        engine = make_engine()

        # Empty and single-bar inputs must not raise
        assert engine._regime_from_bars([]) == "trend_chop_vol_med"
        assert engine._regime_from_bars(make_bars([20000.0])) == "trend_chop_vol_med"

        # _get_regime_tag with no bars still yields an era-prefixed neutral tag
        tag = engine._get_regime_tag(date(2026, 1, 5), [])
        assert tag == "era_2026_jan_onward_trend_chop_vol_med"
