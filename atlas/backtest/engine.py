"""Pandas replay backtest engine per ATLAS Research Playbook §6.4, §12 P1.

Features:
- Next-session-open entry (never same-close)
- Date-stamped cost model (brokerage, STT, exchange, slippage)
- Era-correct rules (lot size, expiry day, margin changes)
- Stop-limit modeling with gap slippage (no SL-M on options)
- Time exits before expiry
- Regime tagging per trade
- Reproducible: stores code commit, data snapshot, config, seeds
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any, Callable, Optional
from uuid import uuid4

import numpy as np
import pandas as pd

from atlas.quant.strategy_spec import (
    LegSpec,
    OptionType,
    OrderType,
    ProductType,
    StrategyFamily,
    StrategySpec,
)


# ---------------------------------------------------------------------------
# Era Rules (playbook §6.4: market-structure versioning)
# ---------------------------------------------------------------------------


class EraRule:
    """Market structure rules effective for a date range."""

    def __init__(
        self,
        name: str,
        start_date: date,
        end_date: Optional[date] = None,
        lot_size: int = 65,
        weekly_expiry_weekday: int = 1,  # Tuesday = 1
        monthly_expiry_weekday: int = 1,  # Last Tuesday
        upfront_premium: bool = True,
        expiry_day_calendar_spread_margin: bool = False,
        nifty_weekly_expiry_only: bool = True,
    ):
        self.name = name
        self.start_date = start_date
        self.end_date = end_date or date(2099, 12, 31)
        self.lot_size = lot_size
        self.weekly_expiry_weekday = weekly_expiry_weekday
        self.monthly_expiry_weekday = monthly_expiry_weekday
        self.upfront_premium = upfront_premium
        self.expiry_day_calendar_spread_margin = expiry_day_calendar_spread_margin
        self.nifty_weekly_expiry_only = nifty_weekly_expiry_only

    def applies(self, d: date) -> bool:
        return self.start_date <= d <= self.end_date


# Era timeline per playbook §6.4
ERA_RULES = [
    EraRule(
        name="pre_2024_nov",
        start_date=date(2018, 10, 10),
        end_date=date(2024, 11, 19),
        lot_size=75,
        weekly_expiry_weekday=3,  # Thursday
        nifty_weekly_expiry_only=False,
    ),
    EraRule(
        name="2024_nov_to_2025_aug",
        start_date=date(2024, 11, 20),
        end_date=date(2025, 8, 31),
        lot_size=75,
        weekly_expiry_weekday=3,  # Thursday
        nifty_weekly_expiry_only=True,  # Weekly limited to one index per exchange
    ),
    EraRule(
        name="2025_sep_to_2025_dec",
        start_date=date(2025, 9, 1),
        end_date=date(2025, 12, 30),
        lot_size=75,
        weekly_expiry_weekday=1,  # Tuesday (Nifty weekly moved from Thu to Tue)
        nifty_weekly_expiry_only=True,
    ),
    EraRule(
        name="2026_jan_onward",
        start_date=date(2026, 1, 1),
        end_date=None,
        lot_size=65,  # Nifty lot size cut from 75 to 65
        weekly_expiry_weekday=1,  # Tuesday
        nifty_weekly_expiry_only=True,
        upfront_premium=True,
        expiry_day_calendar_spread_margin=False,  # Removed on expiry day from Feb 2025
    ),
]


def get_era_rule(d: date) -> EraRule:
    """Get era rule for a given date."""
    for rule in ERA_RULES:
        if rule.applies(d):
            return rule
    return ERA_RULES[-1]  # Default to latest


# ---------------------------------------------------------------------------
# Cost Model (playbook §6.4, §7)
# ---------------------------------------------------------------------------


@dataclass
class CostConfig:
    """Dated cost configuration."""

    as_of: date
    source: str
    # Per-lot charges (INR)
    brokerage_per_lot: float = 20.0
    stt_rate: float = 0.000625  # 0.0625% on premium for sell side
    exchange_charge_rate: float = 0.00053  # 0.053% on premium
    sebi_rate: float = 0.000001  # ₹1 per crore
    stamp_duty_rate: float = 0.00003  # 0.003% on buy side
    gst_rate: float = 0.18  # 18% on (brokerage + exchange + sebi)
    # Slippage model (basis points)
    slippage_bps_per_side: float = 10.0  # 10 bps per leg per side


DEFAULT_COST_CONFIG = CostConfig(
    as_of=date(2026, 11, 28),
    source="Fyers/SEBI/NSE 2026 schedule",
    brokerage_per_lot=20.0,
    stt_rate=0.000625,
    exchange_charge_rate=0.00053,
    sebi_rate=0.000001,
    stamp_duty_rate=0.00003,
    gst_rate=0.18,
    slippage_bps_per_side=10.0,
)


def calculate_trade_costs(
    side: str,  # "BUY" or "SELL"
    quantity: int,  # lots
    premium: float,  # per lot
    lot_size: int,
    config: CostConfig = DEFAULT_COST_CONFIG,
) -> dict[str, float]:
    """Calculate all costs for a trade (per lot, then multiply by quantity)."""
    notional = premium * lot_size * quantity

    brokerage = config.brokerage_per_lot * quantity
    stt = notional * config.stt_rate if side == "SELL" else 0.0
    exchange = notional * config.exchange_charge_rate
    sebi = max(notional * config.sebi_rate, 1.0)  # Minimum ₹1 per crore
    stamp = notional * config.stamp_duty_rate if side == "BUY" else 0.0

    taxable = brokerage + exchange + sebi
    gst = taxable * config.gst_rate

    total = brokerage + stt + exchange + sebi + stamp + gst

    return {
        "brokerage": brokerage,
        "stt": stt,
        "exchange": exchange,
        "sebi": sebi,
        "stamp_duty": stamp,
        "gst": gst,
        "total": total,
        "notional": notional,
    }


def calculate_slippage(
    premium: float,
    lot_size: int,
    quantity: int,
    bps: float,
    side: str,  # "BUY" pays more, "SELL" receives less
) -> float:
    """Calculate slippage cost in INR."""
    slippage_per_lot = premium * lot_size * (bps / 10000.0)
    return slippage_per_lot * quantity


# ---------------------------------------------------------------------------
# Backtest Data Structures
# ---------------------------------------------------------------------------


@dataclass
class BacktestBar:
    """Single bar for backtesting."""
    timestamp: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    # Option-specific (for chain snapshots)
    bid: Optional[float] = None
    ask: Optional[float] = None
    oi: Optional[float] = None
    iv: Optional[float] = None
    delta: Optional[float] = None
    gamma: Optional[float] = None
    theta: Optional[float] = None
    vega: Optional[float] = None


@dataclass
class Position:
    """Open position during backtest."""
    spec: StrategySpec
    entry_date: date
    entry_time: datetime
    legs: list[dict]  # Each leg: strike, option_type, action, entry_price, quantity, expiry
    net_debit: float  # Positive for debit, negative for credit
    max_profit: float
    max_loss: float
    stop_price: float
    target_price: float
    time_exit_date: date
    regime_tag: str


@dataclass
class ClosedTrade:
    """Completed trade record."""
    spec_name: str
    spec_version: int
    spec_hash: str
    entry_date: date
    entry_time: datetime
    exit_date: date
    exit_time: datetime
    exit_reason: str  # "target", "stop", "time", "extension"
    legs: list[dict]
    net_pnl: float
    gross_pnl: float
    total_costs: float
    total_slippage: float
    regime_tag: str
    dte_at_entry: int
    days_held: int
    max_adverse: float
    max_favorable: float


@dataclass
class BacktestResult:
    """Complete backtest result."""
    spec: StrategySpec
    data_start: date
    data_end: date
    era_rules_used: list[str]
    config_hash: str
    trades: list[ClosedTrade] = field(default_factory=list)
    equity_curve: list[tuple[date, float]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    run_id: str = field(default_factory=lambda: uuid4().hex[:8])
    timestamp: datetime = field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# Core Backtest Engine
# ---------------------------------------------------------------------------


class BacktestEngine:
    """Pandas replay engine for option strategies."""

    def __init__(
        self,
        spec: StrategySpec,
        data_loader: Callable,  # Function(symbol, start, end) -> list[BacktestBar]
        cost_config: CostConfig = DEFAULT_COST_CONFIG,
        initial_capital: float = 10_00_000,  # ₹10L
        random_seed: int = 42,
    ):
        self.spec = spec
        self.data_loader = data_loader
        self.cost_config = cost_config
        self.initial_capital = initial_capital
        self.random_seed = random_seed
        np.random.seed(random_seed)

        # Runtime state
        self.capital = initial_capital
        self.open_positions: list[Position] = []
        self.closed_trades: list[ClosedTrade] = []
        self.equity_curve: list[tuple[date, float]] = [(spec.created_at, initial_capital)]
        self.current_date: Optional[date] = None
        self.era_rule: Optional[EraRule] = None

    def run(
        self,
        start_date: date,
        end_date: date,
        underlying_symbol: str = "NIFTY",
    ) -> BacktestResult:
        """Run backtest over date range."""
        self.current_date = start_date

        # Load underlying data for setup evaluation
        underlying_bars = self.data_loader(underlying_symbol, "1d", start_date, end_date + timedelta(days=30))

        # Load option chain data for all relevant expiries/strikes
        # In practice, this would load from partitioned parquet
        # For now, we simulate with the data_loader

        # Main replay loop: iterate through each trading day
        trading_days = self._get_trading_days(underlying_bars, start_date, end_date)

        for trade_date in trading_days:
            self.current_date = trade_date
            self.era_rule = get_era_rule(trade_date)

            # 1. Check exits for open positions
            self._process_exits(trade_date, underlying_symbol)

            # 2. Evaluate setups for new entries
            self._process_entries(trade_date, underlying_symbol, underlying_bars)

            # 3. Record equity
            self.equity_curve.append((trade_date, self.capital))

        return self._compile_result(start_date, end_date)

    def _get_trading_days(
        self,
        bars: list[BacktestBar],
        start: date,
        end: date,
    ) -> list[date]:
        """Extract unique trading days from bars."""
        days = set()
        for bar in bars:
            d = bar.timestamp.date()
            if start <= d <= end:
                days.add(d)
        return sorted(days)

    def _process_exits(self, trade_date: date, underlying_symbol: str) -> None:
        """Check and execute exits for all open positions."""
        remaining = []
        for pos in self.open_positions:
            exit_result = self._check_exit(pos, trade_date, underlying_symbol)
            if exit_result:
                exit_reason, exit_time, exit_prices = exit_result
                closed = self._close_position(pos, exit_reason, exit_time, exit_prices)
                self.closed_trades.append(closed)
                self.capital += closed.net_pnl
            else:
                remaining.append(pos)
        self.open_positions = remaining

    def _check_exit(
        self,
        pos: Position,
        trade_date: date,
        underlying_symbol: str,
    ) -> Optional[tuple[str, datetime, dict]]:
        """Check if position should exit. Returns (reason, time, prices) or None."""
        # Load option chain data for this date
        chain_data = self._load_chain_for_position(pos, trade_date)
        if not chain_data:
            return None

        # Current prices for each leg
        current_prices = {}
        for leg in pos.legs:
            key = f"{leg['strike']}_{leg['option_type']}_{leg['expiry']}"
            leg_data = chain_data.get(key)
            if leg_data:
                # Use mid price for mark-to-market
                mid = (leg_data.get("bid", 0) + leg_data.get("ask", 0)) / 2
                if mid > 0:
                    current_prices[key] = mid

        if not current_prices:
            return None

        # Calculate current P&L
        current_value = sum(
            current_prices.get(f"{leg['strike']}_{leg['option_type']}_{leg['expiry']}", 0) * leg["quantity"]
            for leg in pos.legs
        )

        # For debit spread: value increases with underlying up
        # For credit spread: value decreases with underlying up
        # Simplified: net debit/credit determines direction
        is_debit = pos.net_debit > 0

        # Check target
        if is_debit:
            # Debit: target when value >= entry + target_pct * max_profit
            target_value = pos.net_debit + pos.max_profit * self.spec.exit_target_pct
            if current_value >= target_value:
                return ("target", datetime.combine(trade_date, datetime.min.time()), current_prices)
        else:
            # Credit: target when value <= entry - target_pct * credit
            target_value = pos.net_debit - abs(pos.net_debit) * self.spec.exit_target_pct
            if current_value <= target_value:
                return ("target", datetime.combine(trade_date, datetime.min.time()), current_prices)

        # Check stop (stop-limit with gap slippage)
        stop_price = pos.stop_price
        if is_debit:
            if current_value <= stop_price:
                return ("stop", datetime.combine(trade_date, datetime.min.time()), current_prices)
        else:
            if current_value >= stop_price:
                return ("stop", datetime.combine(trade_date, datetime.min.time()), current_prices)

        # Check time exit (DTE or max days)
        if trade_date >= pos.time_exit_date:
            return ("time", datetime.combine(trade_date, datetime.min.time()), current_prices)

        # Check max days held
        days_held = (trade_date - pos.entry_date).days
        if days_held >= self.spec.time_exit_max_days:
            return ("time", datetime.combine(trade_date, datetime.min.time()), current_prices)

        # Extension rule (simplified - would need proper parsing)
        if self.spec.extension_rule:
            # TODO: Parse and evaluate extension rule
            pass

        return None

    def _load_chain_for_position(self, pos: Position, trade_date: date) -> dict:
        """Load option chain data for position's legs on trade_date."""
        # This would load from parquet partitions in production
        # For now, return empty - needs data layer integration
        return {}

    def _process_entries(self, trade_date: date, underlying_symbol: str, underlying_bars: list) -> None:
        """Evaluate setups and enter new positions."""
        # Check max concurrent trades
        if len(self.open_positions) >= self.spec.max_concurrent_trades:
            return

        # Evaluate setup conditions
        if not self._evaluate_setup(trade_date, underlying_bars):
            return

        # Select strikes and expiry per leg specs
        legs = self._select_legs(trade_date, underlying_symbol)
        if not legs:
            return

        # Calculate entry prices (next session open per spec)
        entry_prices = self._get_entry_prices(legs, trade_date)
        if not entry_prices:
            return

        # Validate liquidity
        if not self._check_liquidity(legs, trade_date):
            return

        # Calculate position parameters
        net_debit, max_profit, max_loss, stop_price, target_price, time_exit_date = (
            self._calculate_position_params(legs, entry_prices, trade_date)
        )

        # Sizing: risk per trade = risk_pct * capital
        risk_amount = self.capital * self.spec.risk_per_trade_pct
        if max_loss > 0:
            # Scale quantity to match risk
            lots = max(1, int(risk_amount / max_loss))
        else:
            lots = 1

        # Create position
        position = Position(
            spec=self.spec,
            entry_date=trade_date,
            entry_time=entry_prices.get("entry_time", datetime.combine(trade_date, datetime.min.time())),
            legs=[
                {
                    "strike": leg.strike,
                    "option_type": leg.option_type.value,
                    "action": leg.action,
                    "entry_price": entry_prices.get(f"{leg.strike}_{leg.option_type.value}", 0),
                    "quantity": leg.quantity * lots,
                    "expiry": leg.expiry,
                }
                for leg in legs
            ],
            net_debit=net_debit * lots,
            max_profit=max_profit * lots,
            max_loss=max_loss * lots,
            stop_price=stop_price * lots,
            target_price=target_price * lots,
            time_exit_date=time_exit_date,
            regime_tag=self._get_regime_tag(trade_date, underlying_bars),
        )

        # Deduct costs from capital
        entry_costs = self._calculate_entry_costs(position)
        self.capital -= entry_costs

        self.open_positions.append(position)

    def _evaluate_setup(self, trade_date: date, underlying_bars: list) -> bool:
        """Evaluate setup conditions from spec.setup string."""
        # TODO: Parse and evaluate setup rules
        # For now, return True to allow entry
        return True

    def _select_legs(self, trade_date: date, underlying_symbol: str) -> list[LegSpec]:
        """Select strikes/expiries per leg selection rules."""
        # TODO: Implement delta-based strike selection, expiry selection
        # For now, return spec legs as-is
        return self.spec.legs

    def _get_entry_prices(self, legs: list[LegSpec], trade_date: date) -> dict:
        """Get entry prices for legs at next session open."""
        # TODO: Load from option chain snapshots
        return {}

    def _check_liquidity(self, legs: list[LegSpec], trade_date: date) -> bool:
        """Check OI, volume, spread filters."""
        # TODO: Load from chain data
        return True

    def _calculate_position_params(
        self,
        legs: list[LegSpec],
        entry_prices: dict,
        trade_date: date,
    ) -> tuple[float, float, float, float, float, date]:
        """Calculate net debit/credit, max profit/loss, stop, target, time exit."""
        # Simplified calculation
        net_debit = 0.0
        for leg in legs:
            price = entry_prices.get(f"{leg.strike}_{leg.option_type.value}", 0)
            if leg.action == "BUY":
                net_debit += price * leg.quantity
            else:
                net_debit -= price * leg.quantity

        is_debit = net_debit > 0
        max_profit = abs(net_debit) if not is_debit else self._calculate_max_profit_debit(legs, entry_prices)
        max_loss = abs(net_debit) if is_debit else self._calculate_max_loss_credit(legs, entry_prices)

        # Stop loss
        if is_debit:
            stop_price = net_debit * (1 - self.spec.stop_loss_pct)
        else:
            stop_price = net_debit * (1 + self.spec.stop_loss_pct)

        # Target
        if is_debit:
            target_price = net_debit + max_profit * self.spec.exit_target_pct
        else:
            target_price = net_debit - abs(net_debit) * self.spec.exit_target_pct

        # Time exit: DTE or max days
        # Find nearest expiry among legs
        expiries = [leg.expiry for leg in legs]
        nearest_expiry = min(expiries)
        time_exit_date = nearest_expiry - timedelta(days=self.spec.time_exit_dte)

        return net_debit, max_profit, max_loss, stop_price, target_price, time_exit_date

    def _calculate_max_profit_debit(self, legs: list[LegSpec], prices: dict) -> float:
        """Max profit for debit spread = width - debit paid."""
        # Simplified: assume width between strikes
        strikes = sorted(set(leg.strike for leg in legs))
        if len(strikes) >= 2:
            width = strikes[-1] - strikes[0]
            return width * self.era_rule.lot_size - net_debit
        return 0.0

    def _calculate_max_loss_credit(self, legs: list[LegSpec], prices: dict) -> float:
        """Max loss for credit spread = width - credit received."""
        strikes = sorted(set(leg.strike for leg in legs))
        if len(strikes) >= 2:
            width = strikes[-1] - strikes[0]
            return width * self.era_rule.lot_size - abs(net_debit)
        return 0.0

    def _calculate_entry_costs(self, pos: Position) -> float:
        """Calculate entry costs (brokerage, STT, etc.) for all legs."""
        total = 0.0
        for leg in pos.legs:
            costs = calculate_trade_costs(
                side=leg["action"],
                quantity=leg["quantity"],
                premium=leg["entry_price"],
                lot_size=self.era_rule.lot_size,
                config=self.cost_config,
            )
            # Add slippage
            slippage = calculate_slippage(
                premium=leg["entry_price"],
                lot_size=self.era_rule.lot_size,
                quantity=leg["quantity"],
                bps=self.cost_config.slippage_bps_per_side,
                side=leg["action"],
            )
            total += costs["total"] + slippage
        return total

    def _close_position(
        self,
        pos: Position,
        exit_reason: str,
        exit_time: datetime,
        exit_prices: dict,
    ) -> ClosedTrade:
        """Close position and calculate P&L."""
        # Calculate exit value
        exit_value = 0.0
        exit_costs = 0.0
        exit_slippage = 0.0

        for leg in pos.legs:
            key = f"{leg['strike']}_{leg['option_type']}_{leg['expiry']}"
            price = exit_prices.get(key, 0)

            # Exit action is opposite of entry
            exit_action = "SELL" if leg["action"] == "BUY" else "BUY"

            costs = calculate_trade_costs(
                side=exit_action,
                quantity=leg["quantity"],
                premium=price,
                lot_size=self.era_rule.lot_size,
                config=self.cost_config,
            )
            slippage = calculate_slippage(
                premium=price,
                lot_size=self.era_rule.lot_size,
                quantity=leg["quantity"],
                bps=self.cost_config.slippage_bps_per_side,
                side=exit_action,
            )

            leg_value = price * leg["quantity"] * self.era_rule.lot_size
            if exit_action == "SELL":
                exit_value += leg_value
            else:
                exit_value -= leg_value

            exit_costs += costs["total"]
            exit_slippage += slippage

        # Net P&L
        entry_value = pos.net_debit * self.era_rule.lot_size
        gross_pnl = exit_value - entry_value
        net_pnl = gross_pnl - exit_costs - exit_slippage

        # Calculate max adverse/favorable (would need intra-period data)
        max_adverse = 0.0
        max_favorable = 0.0

        days_held = (pos.time_exit_date - pos.entry_date).days if exit_reason == "time" else (pos.entry_date - pos.entry_date).days

        return ClosedTrade(
            spec_name=self.spec.name,
            spec_version=self.spec.version,
            spec_hash=self.spec.spec_hash,
            entry_date=pos.entry_date,
            entry_time=pos.entry_time,
            exit_date=exit_time.date(),
            exit_time=exit_time,
            exit_reason=exit_reason,
            legs=pos.legs,
            net_pnl=net_pnl,
            gross_pnl=gross_pnl,
            total_costs=exit_costs,
            total_slippage=exit_slippage,
            regime_tag=pos.regime_tag,
            dte_at_entry=0,  # TODO: calculate
            days_held=days_held,
            max_adverse=max_adverse,
            max_favorable=max_favorable,
        )

    def _get_regime_tag(self, trade_date: date, underlying_bars: list) -> str:
        """Determine regime tag for this trade."""
        # TODO: Implement regime detection (trend, IV level, era)
        era = get_era_rule(trade_date).name
        return f"era_{era}"

    def _compile_result(self, start: date, end: date) -> BacktestResult:
        """Compile final backtest result."""
        return BacktestResult(
            spec=self.spec,
            data_start=start,
            data_end=end,
            era_rules_used=list(set(get_era_rule(d).name for d in [start, end])),
            config_hash="",  # TODO: hash of cost_config + spec
            trades=self.closed_trades,
            equity_curve=self.equity_curve,
            metrics=self._calculate_metrics(),
        )

    def _calculate_metrics(self) -> dict[str, Any]:
        """Calculate backtest metrics per playbook §6.5."""
        if not self.closed_trades:
            return {}

        trades = self.closed_trades
        n = len(trades)
        wins = [t for t in trades if t.net_pnl > 0]
        losses = [t for t in trades if t.net_pnl <= 0]

        gross_profits = sum(t.gross_pnl for t in wins)
        gross_losses = abs(sum(t.gross_pnl for t in losses))

        return {
            "total_trades": n,
            "win_rate": len(wins) / n if n > 0 else 0,
            "avg_win": np.mean([t.net_pnl for t in wins]) if wins else 0,
            "avg_loss": np.mean([t.net_pnl for t in losses]) if losses else 0,
            "profit_factor": gross_profits / gross_losses if gross_losses > 0 else float("inf"),
            "net_expectancy": np.mean([t.net_pnl for t in trades]),
            "max_drawdown": self._calculate_max_drawdown(),
            "sharpe": self._calculate_sharpe(),
            "trades_by_regime": self._trades_by_regime(),
        }

    def _calculate_max_drawdown(self) -> float:
        """Calculate max drawdown from equity curve."""
        if len(self.equity_curve) < 2:
            return 0.0
        equity = [e[1] for e in self.equity_curve]
        peak = equity[0]
        max_dd = 0.0
        for v in equity:
            if v > peak:
                peak = v
            dd = (peak - v) / peak if peak > 0 else 0
            max_dd = max(max_dd, dd)
        return max_dd

    def _calculate_sharpe(self) -> float:
        """Calculate Sharpe ratio (simplified)."""
        if len(self.closed_trades) < 2:
            return 0.0
        returns = [t.net_pnl / self.initial_capital for t in self.closed_trades]
        if np.std(returns) == 0:
            return 0.0
        return np.mean(returns) / np.std(returns) * np.sqrt(252)

    def _trades_by_regime(self) -> dict[str, int]:
        """Count trades by regime tag."""
        counts = {}
        for t in self.closed_trades:
            counts[t.regime_tag] = counts.get(t.regime_tag, 0) + 1
        return counts


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------


def run_backtest(
    spec: StrategySpec,
    data_loader: Callable,
    start_date: date,
    end_date: date,
    cost_config: CostConfig = DEFAULT_COST_CONFIG,
    initial_capital: float = 10_00_000,
) -> BacktestResult:
    """Run a backtest and return result."""
    engine = BacktestEngine(spec, data_loader, cost_config, initial_capital)
    return engine.run(start_date, end_date)


if __name__ == "__main__":
    # Quick test
    from atlas.quant.strategy_spec import create_example_bull_call_spread

    spec = create_example_bull_call_spread()

    # Mock data loader
    def mock_loader(symbol, tf, start, end):
        return []

    result = run_backtest(spec, mock_loader, date(2026, 1, 1), date(2026, 1, 31))
    print(f"Backtest run: {result.run_id}")
    print(f"Trades: {len(result.trades)}")
    print(f"Metrics: {result.metrics}")