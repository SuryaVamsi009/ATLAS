"""StrategySpec per ATLAS Research Playbook §6.1.

Every idea must take this form before it can be backtested.
Specs are versioned: any change creates a new version and restarts validation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any, Literal, Optional


class StrategyFamily(Enum):
    """Strategy family per playbook §6.2."""

    DEBIT_SPREAD = "debit_spread"
    CREDIT_SPREAD = "credit_spread"
    CREDIT_CONDOR = "credit_condor"
    BUY_CALL = "buy_call"
    BUY_PUT = "buy_put"
    EVENT_STRADDLE = "event_straddle"
    EVENT_STRANGLE = "event_strangle"


class OptionType(Enum):
    CALL = "CE"
    PUT = "PE"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    SL = "SL"          # Stop-loss limit
    SL_M = "SL-M"      # Stop-loss market (NOT allowed on options per NSE)


class ProductType(Enum):
    MIS = "MIS"        # Intraday, squared off same day
    CNC = "CNC"        # Delivery
    NRML = "NRML"      # Normal (overnight for F&O)


@dataclass
class LegSpec:
    """Single leg of an option strategy."""

    option_type: OptionType
    strike: float
    expiry: date
    action: Literal["BUY", "SELL"]
    quantity: int = 1
    # Target delta for selection (e.g., 0.40 for long leg of bull spread)
    target_delta: Optional[float] = None
    # Selection rule: "atm", "otm", "itm", "delta", "strike"
    selection_rule: str = "delta"


@dataclass
class StrategySpec:
    """Complete strategy specification per playbook §6.1.

    All fields are explicit rules — no discretionary interpretation.
    Versioned: any change creates new version and restarts validation.
    """

    # Identity
    name: str
    version: int = 1
    family: StrategyFamily = StrategyFamily.DEBIT_SPREAD

    # Setup conditions (all must be true to consider entry)
    setup: str = ""  # Human-readable, also parsed for backtest
    # Examples: "NIFTY above 50 EMA", "3-day pullback", "IV rank below 50", "put OI rising"

    # Structure definition
    legs: list[LegSpec] = field(default_factory=list)
    # For spreads: which leg is long vs short determines debit/credit
    # Debit spread: long premium > short premium (net debit paid)
    # Credit spread: short premium > long premium (net credit received)

    # Liquidity filters (applied at entry time)
    min_oi_per_leg: int = 1000
    min_volume_per_leg: int = 500
    max_spread_bps: int = 200  # Max bid-ask spread in basis points

    # Entry rules
    entry_time: Literal["next_session_open", "market_open", "immediate"] = "next_session_open"
    entry_price_type: Literal["open", "limit", "mid"] = "open"
    # For limit entry: max slippage from mid in bps
    entry_limit_slippage_bps: int = 50

    # Exit rules
    exit_target_pct: float = 0.60  # 60% of max profit (debit) or 60% of credit (credit)
    stop_loss_pct: float = 0.50    # 50% of debit paid or 50% of credit received
    stop_type: OrderType = OrderType.SL  # Stop-limit (SL-M not allowed on options)
    stop_limit_slippage_bps: int = 100  # Gap slippage buffer for stop-limit

    # Time exit
    time_exit_dte: int = 2        # Exit 2 days before expiry
    time_exit_max_days: int = 5   # Or max 5 days from entry, whichever first

    # Extension rule (optional)
    extension_rule: Optional[str] = None
    # Example: "if close above 20-day high and ADX above 25, trail stop instead of exiting"

    # Sizing
    risk_per_trade_pct: float = 0.01  # 1% of capital at risk
    max_concurrent_trades: int = 3

    # Regime tags (for validation battery §6.5)
    regime_tags: list[str] = field(default_factory=list)
    # Examples: "trend_up", "trend_down", "range", "iv_high", "iv_low", "era_2024", "era_2025_weekly_tue"

    # Metadata
    description: str = ""
    created_at: str = ""
    created_by: str = ""
    spec_hash: str = ""  # SHA256 of canonical spec for registry

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict for storage/registry."""
        return {
            "name": self.name,
            "version": self.version,
            "family": self.family.value,
            "setup": self.setup,
            "legs": [
                {
                    "option_type": leg.option_type.value,
                    "strike": leg.strike,
                    "expiry": leg.expiry.isoformat(),
                    "action": leg.action,
                    "quantity": leg.quantity,
                    "target_delta": leg.target_delta,
                    "selection_rule": leg.selection_rule,
                }
                for leg in self.legs
            ],
            "min_oi_per_leg": self.min_oi_per_leg,
            "min_volume_per_leg": self.min_volume_per_leg,
            "max_spread_bps": self.max_spread_bps,
            "entry_time": self.entry_time,
            "entry_price_type": self.entry_price_type,
            "entry_limit_slippage_bps": self.entry_limit_slippage_bps,
            "exit_target_pct": self.exit_target_pct,
            "stop_loss_pct": self.stop_loss_pct,
            "stop_type": self.stop_type.value,
            "stop_limit_slippage_bps": self.stop_limit_slippage_bps,
            "time_exit_dte": self.time_exit_dte,
            "time_exit_max_days": self.time_exit_max_days,
            "extension_rule": self.extension_rule,
            "risk_per_trade_pct": self.risk_per_trade_pct,
            "max_concurrent_trades": self.max_concurrent_trades,
            "regime_tags": self.regime_tags,
            "description": self.description,
            "created_at": self.created_at,
            "created_by": self.created_by,
            "spec_hash": self.spec_hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StrategySpec":
        """Deserialize from dict."""
        legs = [
            LegSpec(
                option_type=OptionType(leg["option_type"]),
                strike=leg["strike"],
                expiry=date.fromisoformat(leg["expiry"]),
                action=leg["action"],
                quantity=leg.get("quantity", 1),
                target_delta=leg.get("target_delta"),
                selection_rule=leg.get("selection_rule", "delta"),
            )
            for leg in data.get("legs", [])
        ]
        return cls(
            name=data["name"],
            version=data.get("version", 1),
            family=StrategyFamily(data.get("family", "debit_spread")),
            setup=data.get("setup", ""),
            legs=legs,
            min_oi_per_leg=data.get("min_oi_per_leg", 1000),
            min_volume_per_leg=data.get("min_volume_per_leg", 500),
            max_spread_bps=data.get("max_spread_bps", 200),
            entry_time=data.get("entry_time", "next_session_open"),
            entry_price_type=data.get("entry_price_type", "open"),
            entry_limit_slippage_bps=data.get("entry_limit_slippage_bps", 50),
            exit_target_pct=data.get("exit_target_pct", 0.60),
            stop_loss_pct=data.get("stop_loss_pct", 0.50),
            stop_type=OrderType(data.get("stop_type", "SL")),
            stop_limit_slippage_bps=data.get("stop_limit_slippage_bps", 100),
            time_exit_dte=data.get("time_exit_dte", 2),
            time_exit_max_days=data.get("time_exit_max_days", 5),
            extension_rule=data.get("extension_rule"),
            risk_per_trade_pct=data.get("risk_per_trade_pct", 0.01),
            max_concurrent_trades=data.get("max_concurrent_trades", 3),
            regime_tags=data.get("regime_tags", []),
            description=data.get("description", ""),
            created_at=data.get("created_at", ""),
            created_by=data.get("created_by", ""),
            spec_hash=data.get("spec_hash", ""),
        )


# Example: Playbook §6.1 illustrative spec
def create_example_bull_call_spread() -> StrategySpec:
    """Create the example spec from playbook §6.1."""
    from datetime import date, timedelta

    # Next Tuesday expiry (weekly)
    today = date.today()
    days_until_tue = (1 - today.weekday()) % 7  # Tuesday = 1
    if days_until_tue == 0:
        days_until_tue = 7
    expiry = today + timedelta(days=days_until_tue)

    return StrategySpec(
        name="trend_pullback_bull_spread",
        version=1,
        family=StrategyFamily.DEBIT_SPREAD,
        setup="NIFTY above 50 EMA, 3-day pullback, IV rank below 50, put OI rising",
        legs=[
            LegSpec(
                option_type=OptionType.CALL,
                strike=0,  # Will be selected at runtime: nearest strike to 0.40 delta
                expiry=expiry,
                action="BUY",
                quantity=1,
                target_delta=0.40,
                selection_rule="delta",
            ),
            LegSpec(
                option_type=OptionType.CALL,
                strike=0,  # Second-nearest weekly expiry (7-13 DTE at entry)
                expiry=expiry,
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
        created_by="playbook_example",
    )


if __name__ == "__main__":
    # Test serialization
    spec = create_example_bull_call_spread()
    print("Example StrategySpec:")
    print(f"  Name: {spec.name} v{spec.version}")
    print(f"  Family: {spec.family.value}")
    print(f"  Setup: {spec.setup}")
    print(f"  Legs: {len(spec.legs)}")
    for i, leg in enumerate(spec.legs):
        print(f"    Leg {i+1}: {leg.action} {leg.option_type.value} delta={leg.target_delta} expiry={leg.expiry}")
    print(f"  Entry: {spec.entry_time} at {spec.entry_price_type}")
    print(f"  Exit target: {spec.exit_target_pct*100:.0f}%")
    print(f"  Stop: {spec.stop_loss_pct*100:.0f}% ({spec.stop_type.value})")
    print(f"  Time exit: DTE={spec.time_exit_dte} or max {spec.time_exit_max_days} days")
    print(f"  Extension: {spec.extension_rule}")
    print(f"  Risk/trade: {spec.risk_per_trade_pct*100:.1f}%")
    print(f"  Max concurrent: {spec.max_concurrent_trades}")
    print(f"  Regime tags: {spec.regime_tags}")

    # Test round-trip
    d = spec.to_dict()
    spec2 = StrategySpec.from_dict(d)
    assert spec2.name == spec.name
    assert spec2.version == spec.version
    assert len(spec2.legs) == len(spec.legs)
    print("\nRound-trip serialization: OK")