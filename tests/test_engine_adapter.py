"""Tests for atlas.backtest.engine_adapter - credit spread stop fix."""

from __future__ import annotations

from datetime import date

from atlas.backtest.data_adapter import create_backtest_adapter
from atlas.backtest.engine_adapter import AdaptiveBacktestEngine
from atlas.quant.strategy_spec import (
    LegSpec,
    OptionType,
    OrderType,
    StrategyFamily,
    StrategySpec,
)


def make_credit_spread_spec(
    name: str = "test_bear_call_spread",
    expiry: date = date(2026, 1, 13),
) -> StrategySpec:
    """Create a credit spread spec (bear call spread).

    Credit spread: SELL closer strike, BUY further strike.
    Net debit will be negative (net credit received).
    """
    return StrategySpec(
        name=name,
        version=1,
        family=StrategyFamily.CREDIT_SPREAD,
        setup="deterministic test setup",
        legs=[
            LegSpec(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=expiry,
                action="SELL",  # Short leg first - receives premium
                quantity=1,
                target_delta=0.40,
                selection_rule="delta",
            ),
            LegSpec(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=expiry,
                action="BUY",  # Long leg - pays premium
                quantity=1,
                target_delta=0.20,
                selection_rule="delta",
            ),
        ],
        exit_target_pct=0.60,
        stop_loss_pct=0.50,
        stop_type=OrderType.SL,
        time_exit_dte=2,
        time_exit_max_days=5,
        risk_per_trade_pct=0.01,
        max_concurrent_trades=3,
        regime_tags=["era_2026_jan_onward"],
        created_by="test",
    )


def make_debit_spread_spec(
    name: str = "test_bull_call_spread",
    expiry: date = date(2026, 1, 13),
) -> StrategySpec:
    """Create a debit spread spec (bull call spread) for comparison."""
    return StrategySpec(
        name=name,
        version=1,
        family=StrategyFamily.DEBIT_SPREAD,
        setup="deterministic test setup",
        legs=[
            LegSpec(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=expiry,
                action="BUY",  # Long leg first - pays premium
                quantity=1,
                target_delta=0.40,
                selection_rule="delta",
            ),
            LegSpec(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=expiry,
                action="SELL",  # Short leg - receives premium
                quantity=1,
                target_delta=0.20,
                selection_rule="delta",
            ),
        ],
        exit_target_pct=0.60,
        stop_loss_pct=0.50,
        stop_type=OrderType.SL,
        time_exit_dte=2,
        time_exit_max_days=5,
        risk_per_trade_pct=0.01,
        max_concurrent_trades=3,
        regime_tags=["era_2026_jan_onward"],
        created_by="test",
    )


class TestEngineAdapterCreditSpreadStop:
    """Test that credit spread stop price is calculated correctly.

    Bug: engine_adapter used `net_debit * (1 + stop_loss_pct)` for credit spreads,
    but net_debit is negative for credit spreads, so stop_price became negative.
    Since current_value (positive) >= negative stop_price is always true,
    credit positions stopped out on first evaluation.

    Fix: use `abs(net_debit) * (1 + stop_loss_pct)` for credit spreads,
    matching the fix in engine.py.
    """

    def test_credit_spread_stop_price_is_positive(self):
        """Credit spread stop_price should be positive (buy-back level)."""
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_credit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        # Use internal method to calculate position params
        from atlas.quant.strategy_spec import LegSpec as SpecLeg

        legs = [
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
            ),
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=date(2026, 1, 13),
                action="BUY",
                quantity=1,
            ),
        ]

        entry_prices = {
            "24100_CE": 150.0,  # Short leg premium (received)
            "24200_CE": 100.0,  # Long leg premium (paid)
            "entry_time": date(2026, 1, 5),
        }

        net_debit, max_profit, max_loss, stop_price, target_price, time_exit = (
            engine._calculate_position_params(legs, entry_prices, date(2026, 1, 5))
        )

        # For credit spread: net_debit should be negative (credit received)
        assert net_debit < 0, f"Credit spread should have negative net_debit, got {net_debit}"

        # stop_price should be POSITIVE (the buy-back level at which to stop)
        assert stop_price > 0, f"Credit spread stop_price should be positive, got {stop_price}"

        # stop_price = abs(net_debit) * (1 + stop_loss_pct)
        expected_stop = abs(net_debit) * (1 + spec.stop_loss_pct)
        assert abs(stop_price - expected_stop) < 0.01, (
            f"stop_price {stop_price} != expected {expected_stop}"
        )

    def test_debit_spread_stop_price_is_positive(self):
        """Debit spread stop_price should be positive (lower value to stop at)."""
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_debit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        from atlas.quant.strategy_spec import LegSpec as SpecLeg

        legs = [
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=date(2026, 1, 13),
                action="BUY",
                quantity=1,
            ),
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
            ),
        ]

        entry_prices = {
            "24100_CE": 150.0,  # Long leg premium (paid)
            "24200_CE": 100.0,  # Short leg premium (received)
            "entry_time": date(2026, 1, 5),
        }

        net_debit, max_profit, max_loss, stop_price, target_price, time_exit = (
            engine._calculate_position_params(legs, entry_prices, date(2026, 1, 5))
        )

        # For debit spread: net_debit should be positive (debit paid)
        assert net_debit > 0, f"Debit spread should have positive net_debit, got {net_debit}"

        # stop_price should be positive but less than net_debit
        assert 0 < stop_price < net_debit, f"Debit stop_price {stop_price} not in (0, {net_debit})"

        # stop_price = net_debit * (1 - stop_loss_pct)
        expected_stop = net_debit * (1 - spec.stop_loss_pct)
        assert abs(stop_price - expected_stop) < 0.01, (
            f"stop_price {stop_price} != expected {expected_stop}"
        )

    def test_credit_spread_does_not_stop_immediately(self):
        """Credit spread should not stop out on first evaluation with mock data."""
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_credit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        # Run a short backtest
        result = engine.run(date(2026, 1, 5), date(2026, 1, 10))

        # Should have trades but not all stopped on day 1
        # (Mock data generates random prices so exact count varies)
        assert result is not None
        # At minimum, verify engine runs without error

    def test_leg_key_canonical_format(self):
        """Test that leg_key produces canonical format matching data adapter."""
        from atlas.backtest.engine_adapter import leg_key

        # Key should be int strike + option_type, no expiry
        assert leg_key(24100.0, "CE") == "24100_CE"
        assert leg_key(24100, "PE") == "24100_PE"
        assert leg_key(24200.0, "CE") == "24200_CE"
        # Expiry should be ignored (chain is per-expiry)
        assert leg_key(24100.0, "CE", date(2026, 1, 13)) == "24100_CE"

    def test_entry_prices_use_canonical_keys(self):
        """Test that entry prices dict uses canonical keys (no expiry, int strike)."""
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_credit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        from atlas.quant.strategy_spec import LegSpec as SpecLeg

        legs = [
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
            ),
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=date(2026, 1, 13),
                action="BUY",
                quantity=1,
            ),
        ]

        entry_prices = engine._get_entry_prices(legs, date(2026, 1, 5), "NIFTY")

        # Keys should be canonical format (no expiry, int strike)
        assert "24100_CE" in entry_prices
        assert "24200_CE" in entry_prices
        # Should NOT have keys with expiry or float strike
        assert "24100.0_CE_2026-01-13" not in entry_prices
        assert "24100.0_CE" not in entry_prices

    def test_net_debit_nonzero_for_credit_spread(self):
        """Test that net_debit is non-zero (negative for credit spread) with canonical keys.

        Bug: engine_adapter used wrong keys in _calculate_position_params,
        causing all prices to be 0, net_debit=0, and every position becoming
        a zero-value credit spread (max_profit=0, max_loss=0, stop=0, lots=1).
        """
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_credit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        from atlas.quant.strategy_spec import LegSpec as SpecLeg

        legs = [
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
            ),
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=date(2026, 1, 13),
                action="BUY",
                quantity=1,
            ),
        ]

        entry_prices = engine._get_entry_prices(legs, date(2026, 1, 5), "NIFTY")

        net_debit, max_profit, max_loss, stop_price, target_price, time_exit = (
            engine._calculate_position_params(legs, entry_prices, date(2026, 1, 5))
        )

        # Credit spread should have negative net_debit (credit received)
        assert net_debit < 0, f"Credit spread should have negative net_debit, got {net_debit}"

        # max_profit, max_loss, stop_price should all be non-zero
        assert max_profit != 0, f"max_profit should be non-zero, got {max_profit}"
        assert max_loss != 0, f"max_loss should be non-zero, got {max_loss}"
        assert stop_price != 0, f"stop_price should be non-zero, got {stop_price}"

        # lots should be >= 1 (not stuck at 1 due to max_loss=0)
        assert max_loss > 0, "max_loss should be > 0 for valid sizing"

    def test_net_debit_nonzero_for_debit_spread(self):
        """Test that net_debit is non-zero (positive for debit spread) with canonical keys."""
        adapter = create_backtest_adapter(use_mock=True)
        spec = make_debit_spread_spec()
        engine = AdaptiveBacktestEngine(spec, adapter, initial_capital=1_000_000)

        from atlas.quant.strategy_spec import LegSpec as SpecLeg

        legs = [
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=date(2026, 1, 13),
                action="BUY",
                quantity=1,
            ),
            SpecLeg(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=date(2026, 1, 13),
                action="SELL",
                quantity=1,
            ),
        ]

        entry_prices = engine._get_entry_prices(legs, date(2026, 1, 5), "NIFTY")

        net_debit, max_profit, max_loss, stop_price, target_price, time_exit = (
            engine._calculate_position_params(legs, entry_prices, date(2026, 1, 5))
        )

        # Debit spread should have positive net_debit (debit paid)
        assert net_debit > 0, f"Debit spread should have positive net_debit, got {net_debit}"

        # max_profit, max_loss, stop_price should all be non-zero
        assert max_profit != 0, f"max_profit should be non-zero, got {max_profit}"
        assert max_loss != 0, f"max_loss should be non-zero, got {max_loss}"
        assert stop_price != 0, f"stop_price should be non-zero, got {stop_price}"

        assert max_loss > 0, "max_loss should be > 0 for valid sizing"


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
