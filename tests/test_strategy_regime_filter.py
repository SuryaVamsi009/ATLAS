"""Regime filter tests for atlas.quant.strategies.

Covers the additive regime filter on the Strategy base class:
- off by default (permissive)
- _regime_allowed parsing of era_<name>_trend_<trend>_vol_<vol> tags
- gating inside generate_signal for concrete strategies
- DebitSpreadStrategy regime check
"""

import numpy as np
import pandas as pd
import pytest

from atlas.quant.strategies import (
    DebitSpreadStrategy,
    Direction,
    Horizon,
    ORBStrategy,
    Signal,
    Strategy,
    VWAPReversionStrategy,
)


def _orb_long_bars() -> list:
    """Synthetic bars that produce an ORB long breakout signal.

    First 15 bars define the opening range (high 101, low 99).
    The last bar breaks above the OR high with elevated volume.
    """
    import numpy as np

    rng = np.random.default_rng(7)
    base_time = pd.Timestamp("2026-11-01 09:15", tz="Asia/Kolkata").timestamp() * 1000
    bars = []
    price = 100.0
    for i in range(60):
        change = rng.normal() * 0.5
        price = max(price + change, 1.0)
        bars.append([base_time + i * 60000, price, price + 0.3, price - 0.3, price, 1000.0])

    # Opening range (first 15 bars)
    for i in range(15):
        bars[i][2] = 101.0  # high
        bars[i][3] = 99.0  # low
        bars[i][5] = 1000.0  # volume

    # Breakout on the last bar: high above OR high with volume
    bars[-1][2] = 102.0  # high > or_high (101)
    bars[-1][4] = 101.5  # close
    bars[-1][5] = 2000.0  # elevated volume
    return bars


class TestRegimeFilterInit:
    def test_defaults_are_permissive(self):
        strat = ORBStrategy()
        assert strat.regime_filter is False
        assert strat.allowed_regime_trends == ("up", "chop")
        assert strat.allowed_regime_vols == ("low", "med")
        assert strat.regime_tag is None

    def test_configurable_params(self):
        strat = ORBStrategy(
            regime_filter=True,
            allowed_regime_trends=("up",),
            allowed_regime_vols=("low",),
            regime_tag="era_x_trend_up_vol_low",
        )
        assert strat.regime_filter is True
        assert strat.allowed_regime_trends == ("up",)
        assert strat.allowed_regime_vols == ("low",)
        assert strat.regime_tag == "era_x_trend_up_vol_low"

    def test_accepts_list_for_allowed_sets(self):
        strat = ORBStrategy(
            regime_filter=True,
            allowed_regime_trends=["up"],
            allowed_regime_vols=["low"],
        )
        assert strat.allowed_regime_trends == ("up",)
        assert strat.allowed_regime_vols == ("low",)


class TestRegimeAllowed:
    def test_filter_off_is_permissive(self):
        strat = ORBStrategy(regime_filter=False)
        assert strat._regime_allowed("era_x_trend_down_vol_high") is True
        assert strat._regime_allowed(None) is True

    def test_allowed_trend_and_vol(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed("era_2026_trend_up_vol_low") is True
        assert strat._regime_allowed("era_2026_trend_chop_vol_med") is True

    def test_disallowed_trend_blocked(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed("era_2026_trend_down_vol_low") is False

    def test_disallowed_vol_blocked(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed("era_2026_trend_up_vol_high") is False

    def test_none_tag_permissive(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed(None) is True

    def test_empty_tag_permissive(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed("") is True

    def test_malformed_tag_permissive(self):
        strat = ORBStrategy(regime_filter=True)
        assert strat._regime_allowed("garbage") is True
        assert strat._regime_allowed("era_x") is True
        assert strat._regime_allowed("era_x_trend_up") is True  # missing vol
        assert strat._regime_allowed("era_x_vol_low") is True  # missing trend

    def test_custom_allowed_sets(self):
        strat = ORBStrategy(
            regime_filter=True,
            allowed_regime_trends=("up",),
            allowed_regime_vols=("low",),
        )
        assert strat._regime_allowed("era_x_trend_up_vol_low") is True
        assert strat._regime_allowed("era_x_trend_chop_vol_low") is False
        assert strat._regime_allowed("era_x_trend_up_vol_high") is False


class TestRegimeFilterGenerateSignal:
    def test_filter_off_signal_regardless_of_regime(self):
        strat = ORBStrategy(range_minutes=15, min_volume_ratio=1.0, min_conviction=0.5)
        # Default: regime_filter=False -> disallowed tag still yields a signal.
        strat.regime_tag = "era_2026_trend_down_vol_high"
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is not None
        assert signal.direction == Direction.LONG

    def test_filter_on_allowed_regime_signal(self):
        strat = ORBStrategy(
            range_minutes=15,
            min_volume_ratio=1.0,
            min_conviction=0.5,
            regime_filter=True,
            regime_tag="era_2026_trend_up_vol_low",
        )
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is not None
        assert signal.direction == Direction.LONG

    def test_filter_on_disallowed_trend_blocks(self):
        strat = ORBStrategy(
            range_minutes=15,
            min_volume_ratio=1.0,
            min_conviction=0.5,
            regime_filter=True,
            regime_tag="era_2026_trend_down_vol_low",
        )
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is None

    def test_filter_on_disallowed_vol_blocks(self):
        strat = ORBStrategy(
            range_minutes=15,
            min_volume_ratio=1.0,
            min_conviction=0.5,
            regime_filter=True,
            regime_tag="era_2026_trend_up_vol_high",
        )
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is None

    def test_filter_on_none_tag_permissive(self):
        strat = ORBStrategy(
            range_minutes=15,
            min_volume_ratio=1.0,
            min_conviction=0.5,
            regime_filter=True,
            regime_tag=None,
        )
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is not None

    def test_filter_on_malformed_tag_permissive(self):
        strat = ORBStrategy(
            range_minutes=15,
            min_volume_ratio=1.0,
            min_conviction=0.5,
            regime_filter=True,
            regime_tag="nonsense",
        )
        signal = strat.generate_signal("RELIANCE.NS", _orb_long_bars(), current_position=0)
        assert signal is not None


class TestDebitSpreadRegime:
    def test_debit_spread_blocks_disallowed_regime(self):
        strat = DebitSpreadStrategy(regime_filter=True, regime_tag="era_2026_trend_down_vol_high")
        signal = strat.generate_signal("NIFTY", [], current_position=0)
        assert signal is None

    def test_debit_spread_defaults_permissive(self):
        strat = DebitSpreadStrategy()
        assert strat.regime_filter is False
        assert strat.regime_tag is None
