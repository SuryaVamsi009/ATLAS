"""Integration test: Full backtest + validation battery with data adapter."""

from __future__ import annotations

from datetime import date

from atlas.backtest.data_adapter import create_backtest_adapter
from atlas.backtest.engine import DEFAULT_COST_CONFIG
from atlas.backtest.engine_adapter import AdaptiveBacktestEngine
from atlas.backtest.validation import run_full_validation
from atlas.quant.experiment_registry import get_registry
from atlas.quant.strategy_spec import LegSpec, OptionType, OrderType, StrategyFamily, StrategySpec


def create_test_bull_call_spread() -> StrategySpec:
    """Create a bull call spread spec with expiries during test period (Jan-Mar 2026)."""
    return StrategySpec(
        name="trend_pullback_bull_spread",
        version=1,
        family=StrategyFamily.DEBIT_SPREAD,
        setup="NIFTY above 50 EMA, 3-day pullback, IV rank below 50, put OI rising",
        legs=[
            LegSpec(
                option_type=OptionType.CALL,
                strike=0,  # Will be selected at runtime
                expiry=date(2026, 1, 13),  # First Tuesday in Jan 2026
                action="BUY",
                quantity=1,
                target_delta=0.40,
                selection_rule="delta",
            ),
            LegSpec(
                option_type=OptionType.CALL,
                strike=0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
                target_delta=0.20,
                selection_rule="delta",
            ),
        ],
        min_oi_per_leg=2000,
        min_volume_per_leg=1000,
        max_spread_bps=150,
        entry_time="next_session_open",
        entry_price_type="mid",
        entry_limit_slippage_bps=30,
        exit_target_pct=0.60,
        stop_loss_pct=0.50,
        stop_type=OrderType.SL,
        stop_limit_slippage_bps=100,
        time_exit_dte=2,
        time_exit_max_days=5,
        extension_rule="if close above 20-day high and ADX above 25, trail stop instead of exiting",
        risk_per_trade_pct=0.01,
        max_concurrent_trades=3,
        regime_tags=["trend_up", "iv_medium", "era_2025_weekly_tue"],
        description="Bull call spread on NIFTY weekly in trending market with pullback entry",
        created_at="2026-11-28",
        created_by="integration_test",
    )


def run_integration_test() -> bool:
    """Run complete integration test."""
    print("=" * 60)
    print("ATLAS Integration Test: Backtest + Validation")
    print("=" * 60)

    # 1. Create strategy spec
    spec = create_test_bull_call_spread()
    print(f"\n1. Strategy: {spec.name} v{spec.version}")
    print(f"   Family: {spec.family.value}")
    print(f"   Setup: {spec.setup}")
    print(f"   Legs: {len(spec.legs)}")
    for i, leg in enumerate(spec.legs):
        print(
            f"     Leg {i + 1}: {leg.action} {leg.option_type.value} expiry={leg.expiry} delta={leg.target_delta}"
        )

    # 2. Create data adapter (mock mode)
    adapter = create_backtest_adapter(use_mock=True)

    # 3. Run backtest
    print("\n2. Running backtest...")
    start_date = date(2026, 1, 1)
    end_date = date(2026, 3, 31)  # 3 months

    engine = AdaptiveBacktestEngine(spec, adapter, DEFAULT_COST_CONFIG, initial_capital=10_00_000)
    result = engine.run(start_date, end_date)

    print(f"   Run ID: {result.run_id}")
    print(f"   Data range: {result.data_start} to {result.data_end}")
    print(f"   Trades: {len(result.trades)}")
    print("   Metrics:")
    for k, v in result.metrics.items():
        if isinstance(v, float):
            print(f"     {k}: {v:.4f}")
        else:
            print(f"     {k}: {v}")

    # 4. Register in experiment registry
    print("\n3. Registering in experiment registry...")
    registry = get_registry("data_test/experiments_integration.db")

    idea_id = registry.register_idea(
        spec=spec,
        data_start=start_date,
        data_end=end_date,
        era_rules=["2026_jan_onward"],
        created_by="integration_test",
        code_commit="test_commit",
    )
    print(f"   Idea ID: {idea_id}")

    run_id = registry.record_run(
        idea_id=idea_id,
        spec_version=spec.version,
        data_start=start_date,
        data_end=end_date,
        config_hash="cost_config_v1",
        metrics=result.metrics,
        equity_curve=result.equity_curve,
        trades=[
            {
                "entry_date": t.entry_date.isoformat(),
                "exit_date": t.exit_date.isoformat(),
                "exit_reason": t.exit_reason,
                "net_pnl": t.net_pnl,
                "regime_tag": t.regime_tag,
            }
            for t in result.trades
        ],
        code_commit="test_commit",
    )
    print(f"   Run recorded: {run_id}")

    # 5. Run validation battery
    print("\n4. Running validation battery...")
    registry_trial_count = registry.get_trial_count() + 1  # Include this trial
    print(f"   Registry trial count: {registry_trial_count}")

    # Create data_loader wrapper for validation
    def validation_data_loader(symbol, timeframe, start, end):
        return adapter.load_underlying_bars(symbol, timeframe, start, end)

    validation_report = run_full_validation(
        spec=spec,
        data_loader=validation_data_loader,
        start_date=start_date,
        end_date=end_date,
        registry_trial_count=registry_trial_count,
        cost_config=DEFAULT_COST_CONFIG,
        optopsy_engine=None,  # No Optopsy for now
    )

    print(f"   Gate R1 Passed: {validation_report.gate_r1_passed}")
    print("   Gate R1 Details:")
    if validation_report.gate_r1_details:
        for criterion, passed in validation_report.gate_r1_details.items():
            status = "✓" if passed else "✗"
            print(f"     {status} {criterion}: {passed}")

    # Update idea with validation results
    registry.update_idea_metrics(
        idea_id=idea_id,
        trials=registry_trial_count,
        metrics=result.metrics,
        deflated_sharpe=validation_report.deflated_sharpe[0]
        if validation_report.deflated_sharpe
        else None,
        pbo=validation_report.deflated_sharpe[1] if validation_report.deflated_sharpe else None,
        null_test={
            "percentile": validation_report.null_test.null_percentile
            if validation_report.null_test
            else None,
            "beats_null": validation_report.null_test.beats_null
            if validation_report.null_test
            else None,
        }
        if validation_report.null_test
        else None,
        engine_cross_check={
            "diff_pct": validation_report.cross_check.diff_pct
            if validation_report.cross_check
            else None,
            "passed": validation_report.cross_check.passed
            if validation_report.cross_check
            else None,
        }
        if validation_report.cross_check
        else None,
        status="holdout_pending" if validation_report.gate_r1_passed else "rejected",
        reason="Passed R1, awaiting holdout test"
        if validation_report.gate_r1_passed
        else "Failed R1 criteria",
    )
    print("   Idea updated with validation results")

    # 6. Test regime tagging
    print("\n5. Regime tagging per trade:")
    regime_counts: dict[str, int] = {}
    for trade in result.trades:
        regime_counts[trade.regime_tag] = regime_counts.get(trade.regime_tag, 0) + 1
        print(
            f"   {trade.entry_date} -> {trade.exit_date}: {trade.regime_tag} (PnL: {trade.net_pnl:.0f})"
        )

    print(f"\n   Regime distribution: {regime_counts}")

    # 7. Test data adapter features
    print("\n6. Data adapter features:")
    expiries = adapter.get_expiries("NIFTY", date(2026, 1, 1), date(2026, 3, 31))
    print(f"   Weekly expiries Jan-Mar 2026: {len(expiries)}")
    for exp in expiries[:5]:
        print(f"     {exp}")

    strikes = adapter.get_strikes_for_delta(
        "NIFTY", date(2026, 1, 13), 0.40, "CE", date(2026, 1, 5)
    )
    print(f"   Strikes near 0.40 delta CE: {strikes}")

    lot_size = adapter.get_lot_size("NIFTY", date(2026, 1, 15))
    print(f"   Lot size (2026): {lot_size}")

    # 8. Summary
    print("\n" + "=" * 60)
    print("INTEGRATION TEST SUMMARY")
    print("=" * 60)
    print(f"Strategy: {spec.name} v{spec.version}")
    print(f"Backtest period: {start_date} to {end_date}")
    print(f"Total trades: {len(result.trades)}")
    print(f"Net expectancy: {result.metrics.get('net_expectancy', 0):.2f}")
    print(f"Profit factor: {result.metrics.get('profit_factor', 0):.2f}")
    print(f"Max drawdown: {result.metrics.get('max_drawdown', 0):.2%}")
    print(f"Win rate: {result.metrics.get('win_rate', 0):.2%}")
    print(f"Sharpe: {result.metrics.get('sharpe', 0):.2f}")
    print(
        f"Deflated Sharpe: {validation_report.deflated_sharpe[0]:.2f}"
        if validation_report.deflated_sharpe
        else "Deflated Sharpe: N/A"
    )
    print(
        f"PBO: {validation_report.deflated_sharpe[1]:.4f}"
        if validation_report.deflated_sharpe
        else "PBO: N/A"
    )
    print(f"Gate R1: {'PASSED' if validation_report.gate_r1_passed else 'FAILED'}")
    print(f"Idea ID: {idea_id}")
    print("=" * 60)

    return validation_report.gate_r1_passed


if __name__ == "__main__":
    passed = run_integration_test()
    exit(0 if passed else 1)
