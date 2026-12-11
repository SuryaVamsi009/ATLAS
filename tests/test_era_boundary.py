"""Tests for per-era metrics and era-boundary handling in atlas.backtest.engine.

Covers Q-3: per-era metrics computed separately from trades per era, no
cross-era leakage across era boundaries, and the 2026-01-01 lot-size change
(75 -> 65) handled correctly. Aggregate metrics remain present alongside
per-era metrics.

Uses constructed ClosedTrade records only (no live data, no daily_market_scan).
"""

from __future__ import annotations

from datetime import date, datetime

from atlas.backtest.engine import (
    BacktestEngine,
    ClosedTrade,
    get_era_rule,
)
from atlas.quant.strategy_spec import StrategyFamily, StrategySpec


def make_engine() -> BacktestEngine:
    """Build a BacktestEngine wired to a dummy (unused) data loader."""
    spec = StrategySpec(
        name="era_test",
        family=StrategyFamily.DEBIT_SPREAD,
        setup="era boundary test",
    )
    return BacktestEngine(spec, data_loader=lambda *args, **kwargs: [])


def make_trade(
    entry_date: date,
    era_name: str,
    net_pnl: float,
    gross_pnl: float | None = None,
    regime_suffix: str = "trend_up_vol_med",
) -> ClosedTrade:
    """Build a ClosedTrade tagged with the given era."""
    if gross_pnl is None:
        gross_pnl = net_pnl
    return ClosedTrade(
        spec_name="era_test",
        spec_version=1,
        spec_hash="h",
        entry_date=entry_date,
        entry_time=datetime.combine(entry_date, datetime.min.time()),
        exit_date=entry_date,
        exit_time=datetime.combine(entry_date, datetime.min.time()),
        exit_reason="target",
        legs=[],
        net_pnl=net_pnl,
        gross_pnl=gross_pnl,
        total_costs=0.0,
        total_slippage=0.0,
        regime_tag=f"era_{era_name}_{regime_suffix}",
        dte_at_entry=0,
        days_held=1,
        max_adverse=0.0,
        max_favorable=0.0,
    )


class TestEraBoundaryLotSize:
    def test_lot_size_switches_at_2026_jan_01(self):
        """Trades before 2026-01-01 use lot 75; on/after use lot 65."""
        for d in [date(2025, 12, 29), date(2025, 12, 30)]:
            rule = get_era_rule(d)
            assert rule.name == "2025_sep_to_2025_dec"
            assert rule.lot_size == 75
        for d in [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 15)]:
            rule = get_era_rule(d)
            assert rule.name == "2026_jan_onward"
            assert rule.lot_size == 65
        assert get_era_rule(date(2025, 12, 30)).lot_size == 75
        assert get_era_rule(date(2026, 1, 1)).lot_size == 65

    def test_all_four_eras_defined(self):
        names = [
            r.name for r in __import__("atlas.backtest.engine", fromlist=["ERA_RULES"]).ERA_RULES
        ]
        assert names == [
            "pre_2024_nov",
            "2024_nov_to_2025_aug",
            "2025_sep_to_2025_dec",
            "2026_jan_onward",
        ]


class TestPerEraMetrics:
    def test_per_era_metrics_computed_separately(self):
        """Each era has its own trade count and metrics."""
        engine = make_engine()
        engine.closed_trades = [
            make_trade(date(2024, 10, 5), "pre_2024_nov", 1000.0),
            make_trade(date(2024, 10, 6), "pre_2024_nov", -400.0),
            make_trade(date(2026, 1, 15), "2026_jan_onward", 200.0),
        ]
        per_era = engine._per_era_metrics()

        assert set(per_era) == {"pre_2024_nov", "2026_jan_onward"}
        assert per_era["pre_2024_nov"]["total_trades"] == 2
        assert per_era["2026_jan_onward"]["total_trades"] == 1

    def test_no_cross_era_leakage(self):
        """A trade's PnL counts only in its own era's metrics."""
        engine = make_engine()
        # Era A: one win, one large loss.
        # Era B: one small win. Era B's expectancy must be 200, unaffected by A.
        engine.closed_trades = [
            make_trade(date(2024, 10, 5), "pre_2024_nov", 1000.0),
            make_trade(date(2024, 10, 6), "pre_2024_nov", -400.0),
            make_trade(date(2026, 1, 15), "2026_jan_onward", 200.0),
        ]
        per_era = engine._per_era_metrics()

        assert per_era["pre_2024_nov"]["total_trades"] == 2
        assert abs(per_era["pre_2024_nov"]["net_expectancy"] - 300.0) < 1e-9
        assert per_era["2026_jan_onward"]["total_trades"] == 1
        assert per_era["2026_jan_onward"]["net_expectancy"] == 200.0
        assert per_era["2026_jan_onward"]["win_rate"] == 1.0
        # Era A's large loss must not reduce era B's win rate or expectancy.

    def test_profit_factor_and_expectancy_per_era(self):
        engine = make_engine()
        engine.closed_trades = [
            make_trade(date(2024, 10, 5), "pre_2024_nov", 1000.0),
            make_trade(date(2024, 10, 6), "pre_2024_nov", -400.0),
        ]
        per_era = engine._per_era_metrics()
        m = per_era["pre_2024_nov"]
        assert abs(m["profit_factor"] - 2.5) < 1e-9
        assert abs(m["net_expectancy"] - 300.0) < 1e-9
        assert abs(m["win_rate"] - 0.5) < 1e-9

    def test_single_trade_era_sharpe_and_drawdown(self):
        engine = make_engine()
        engine.closed_trades = [
            make_trade(date(2026, 1, 15), "2026_jan_onward", 200.0),
        ]
        per_era = engine._per_era_metrics()
        m = per_era["2026_jan_onward"]
        assert m["total_trades"] == 1
        assert m["sharpe"] == 0.0  # < 2 trades
        assert m["max_drawdown"] == 0.0  # monotonic single win

    def test_empty_trades_yields_empty_per_era(self):
        engine = make_engine()
        assert engine._per_era_metrics() == {}


class TestAggregateAlongsidePerEra:
    def test_compile_result_has_both_metrics_and_per_era(self):
        engine = make_engine()
        engine.closed_trades = [
            make_trade(date(2024, 10, 5), "pre_2024_nov", 1000.0),
            make_trade(date(2026, 1, 15), "2026_jan_onward", 200.0),
        ]
        engine.equity_curve = [(date(2026, 1, 1), 1_000_000.0)]
        result = engine._compile_result(date(2025, 12, 29), date(2026, 1, 5))

        # Aggregate metrics still present.
        assert "total_trades" in result.metrics
        assert result.metrics["total_trades"] == 2
        assert "win_rate" in result.metrics

        # Per-era metrics present alongside aggregate.
        assert result.per_era_metrics["pre_2024_nov"]["total_trades"] == 1
        assert result.per_era_metrics["2026_jan_onward"]["total_trades"] == 1
