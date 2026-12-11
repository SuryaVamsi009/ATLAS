"""Reference Data for ATLAS - versioned with effective dates.

Contract master, lot sizes, expiries, holidays, charges, event calendar, F&O ban list.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

warnings.filterwarnings("ignore", category=FutureWarning)


@dataclass
class ContractSpec:
    """Contract specification with effective date range."""

    symbol: str
    exchange: str
    instrument_type: str  # FUTSTK, FUTIDX, OPTSTK, OPTIDX
    lot_size: int
    tick_size: float
    expiry_day: str  # "weekly_tuesday", "monthly_last_thursday", etc.
    underlying: str | None = None
    strike_interval: int | None = None
    effective_from: date = field(default_factory=date.today)
    effective_to: date | None = None

    def is_effective(self, d: date) -> bool:
        if d < self.effective_from:
            return False
        if self.effective_to and d > self.effective_to:
            return False
        return True


@dataclass
class ChargeConfig:
    """Charge configuration with effective date."""

    as_of: date
    source: str
    brokerage_per_lot: float = 20.0
    stt_rate: float = 0.000625  # 0.0625% on premium for sell side
    stt_rate_exercise: float = 0.00125  # 0.125% on intrinsic (strike-based) value at exercise
    exchange_charge_rate: float = 0.00053  # 0.053% on premium
    sebi_rate: float = 0.000001  # ₹1 per crore
    stamp_duty_rate: float = 0.00003  # 0.003% on buy side
    gst_rate: float = 0.18  # 18% on (brokerage + exchange + sebi)
    slippage_bps_per_side: float = 10.0


@dataclass
class Holiday:
    """Trading holiday."""

    date: date
    name: str
    type: str  # "trading", "settlement"


class ReferenceDataManager:
    """Manages versioned reference data for ATLAS."""

    def __init__(self, data_dir: str = "data/reference"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # In-memory caches
        self._contracts: list[ContractSpec] = []
        self._charges: list[ChargeConfig] = []
        self._holidays: list[Holiday] = []
        self._events: list[dict] = []
        self._fo_ban_list: set[str] = set()

        # Initialize default data
        self._load_defaults()

    def _load_defaults(self) -> None:
        """Load default reference data."""

        # Contract specifications with version history
        self._contracts = [
            # NIFTY Index Options - current (2026+)
            ContractSpec(
                symbol="NIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=65,
                tick_size=0.05,
                expiry_day="weekly_tuesday",
                underlying="NIFTY 50",
                strike_interval=50,
                effective_from=date(2026, 1, 1),
            ),
            # NIFTY Index Options - 2025 Sep to Dec
            ContractSpec(
                symbol="NIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=75,
                tick_size=0.05,
                expiry_day="weekly_tuesday",
                underlying="NIFTY 50",
                strike_interval=50,
                effective_from=date(2025, 9, 1),
                effective_to=date(2025, 12, 31),
            ),
            # NIFTY Index Options - 2024 Nov to 2025 Aug
            ContractSpec(
                symbol="NIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=75,
                tick_size=0.05,
                expiry_day="weekly_thursday",
                underlying="NIFTY 50",
                strike_interval=50,
                effective_from=date(2024, 11, 20),
                effective_to=date(2025, 8, 31),
            ),
            # NIFTY Index Options - pre 2024 Nov
            ContractSpec(
                symbol="NIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=75,
                tick_size=0.05,
                expiry_day="weekly_thursday",
                underlying="NIFTY 50",
                strike_interval=50,
                effective_from=date(2018, 10, 10),
                effective_to=date(2024, 11, 19),
            ),
            # BANKNIFTY Index Options - current
            ContractSpec(
                symbol="BANKNIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=15,
                tick_size=0.05,
                expiry_day="weekly_wednesday",
                underlying="NIFTY BANK",
                strike_interval=100,
                effective_from=date(2024, 1, 1),
            ),
            # FINNIFTY Index Options
            ContractSpec(
                symbol="FINNIFTY",
                exchange="NSE",
                instrument_type="OPTIDX",
                lot_size=40,
                tick_size=0.05,
                expiry_day="weekly_tuesday",
                underlying="NIFTY FINANCIAL SERVICES",
                strike_interval=50,
                effective_from=date(2023, 1, 1),
            ),
            # Stock Futures/Options (examples)
            ContractSpec(
                symbol="RELIANCE",
                exchange="NSE",
                instrument_type="FUTSTK",
                lot_size=250,
                tick_size=0.05,
                expiry_day="monthly_last_thursday",
                underlying="RELIANCE",
                effective_from=date(2020, 1, 1),
            ),
        ]

        # Charge configurations
        self._charges = [
            ChargeConfig(
                as_of=date(2026, 11, 28),
                source="Fyers/SEBI/NSE 2026 schedule",
                brokerage_per_lot=20.0,
                stt_rate=0.000625,
                stt_rate_exercise=0.00125,
                exchange_charge_rate=0.00053,
                sebi_rate=0.000001,
                stamp_duty_rate=0.00003,
                gst_rate=0.18,
                slippage_bps_per_side=10.0,
            ),
        ]

        # Holidays (2024-2026)
        holiday_data = [
            (date(2024, 1, 26), "Republic Day", "trading"),
            (date(2024, 3, 8), "Mahashivratri", "trading"),
            (date(2024, 3, 25), "Holi", "trading"),
            (date(2024, 3, 29), "Good Friday", "trading"),
            (date(2024, 4, 11), "Id-Ul-Fitr", "trading"),
            (date(2024, 4, 17), "Ram Navami", "trading"),
            (date(2024, 5, 1), "Maharashtra Day", "trading"),
            (date(2024, 6, 17), "Bakri Id", "trading"),
            (date(2024, 7, 17), "Muharram", "trading"),
            (date(2024, 8, 15), "Independence Day", "trading"),
            (date(2024, 10, 2), "Gandhi Jayanti", "trading"),
            (date(2024, 11, 1), "Diwali", "trading"),
            (date(2024, 11, 15), "Guru Nanak Jayanti", "trading"),
            (date(2024, 12, 25), "Christmas", "trading"),
            (date(2025, 1, 26), "Republic Day", "trading"),
            (date(2025, 2, 26), "Mahashivratri", "trading"),
            (date(2025, 3, 14), "Holi", "trading"),
            (date(2025, 3, 31), "Id-Ul-Fitr", "trading"),
            (date(2025, 4, 10), "Mahavir Jayanti", "trading"),
            (date(2025, 4, 14), "Dr. Ambedkar Jayanti", "trading"),
            (date(2025, 4, 18), "Good Friday", "trading"),
            (date(2025, 5, 1), "Maharashtra Day", "trading"),
            (date(2025, 6, 7), "Bakri Id", "trading"),
            (date(2025, 8, 15), "Independence Day", "trading"),
            (date(2025, 8, 27), "Ganesh Chaturthi", "trading"),
            (date(2025, 10, 2), "Gandhi Jayanti", "trading"),
            (date(2025, 10, 21), "Diwali", "trading"),
            (date(2025, 10, 22), "Balipratipada", "trading"),
            (date(2025, 11, 5), "Guru Nanak Jayanti", "trading"),
            (date(2025, 12, 25), "Christmas", "trading"),
            (date(2026, 1, 26), "Republic Day", "trading"),
            (date(2026, 2, 26), "Mahashivratri", "trading"),
            (date(2026, 3, 14), "Holi", "trading"),
            (date(2026, 3, 31), "Id-Ul-Fitr", "trading"),
        ]
        self._holidays = [Holiday(d, n, t) for d, n, t in holiday_data]

        # Events calendar (Budget, RBI policy, major earnings)
        self._events = [
            {"date": date(2026, 2, 1), "name": "Union Budget", "type": "budget", "impact": "high"},
            {
                "date": date(2026, 4, 1),
                "name": "RBI Monetary Policy",
                "type": "rbi_policy",
                "impact": "high",
            },
            {
                "date": date(2026, 6, 1),
                "name": "RBI Monetary Policy",
                "type": "rbi_policy",
                "impact": "high",
            },
            {
                "date": date(2026, 8, 1),
                "name": "RBI Monetary Policy",
                "type": "rbi_policy",
                "impact": "high",
            },
            {
                "date": date(2026, 10, 1),
                "name": "RBI Monetary Policy",
                "type": "rbi_policy",
                "impact": "high",
            },
            {
                "date": date(2026, 12, 1),
                "name": "RBI Monetary Policy",
                "type": "rbi_policy",
                "impact": "high",
            },
        ]

    # --- Contract Master ---
    def get_contract(self, symbol: str, instrument_type: str, d: date) -> ContractSpec | None:
        """Get contract spec for a symbol/type on a given date."""
        for c in self._contracts:
            if c.symbol == symbol and c.instrument_type == instrument_type and c.is_effective(d):
                return c
        return None

    def get_lot_size(self, symbol: str, instrument_type: str, d: date) -> int:
        """Get lot size for a symbol/type on a given date."""
        c = self.get_contract(symbol, instrument_type, d)
        return c.lot_size if c else 75  # Default

    def get_tick_size(self, symbol: str, instrument_type: str, d: date) -> float:
        """Get tick size for a symbol/type on a given date."""
        c = self.get_contract(symbol, instrument_type, d)
        return c.tick_size if c else 0.05

    def get_strike_interval(self, symbol: str, instrument_type: str, d: date) -> int:
        """Get strike interval for a symbol/type on a given date."""
        c = self.get_contract(symbol, instrument_type, d)
        return c.strike_interval if c and c.strike_interval else 50

    # --- Charges ---
    def get_charges(self, d: date) -> ChargeConfig:
        """Get charge config for a date (latest effective on or before date)."""
        applicable = [c for c in self._charges if c.as_of <= d]
        if not applicable:
            return self._charges[0]  # Default
        return max(applicable, key=lambda c: c.as_of)

    def calculate_costs(
        self,
        side: str,  # "BUY" or "SELL"
        quantity: int,  # lots
        premium: float,  # per lot
        lot_size: int,
        d: date,
    ) -> dict[str, float]:
        """Calculate all costs for a trade."""
        config = self.get_charges(d)
        notional = premium * lot_size * quantity

        brokerage = config.brokerage_per_lot * quantity
        stt = notional * config.stt_rate if side == "SELL" else 0.0
        exchange = notional * config.exchange_charge_rate
        sebi = max(notional * config.sebi_rate, 1.0)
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
        self,
        premium: float,
        lot_size: int,
        quantity: int,
        bps: float | None = None,
        side: str = "BUY",
    ) -> float:
        """Calculate slippage cost."""
        config = self.get_charges(date.today())
        bps = bps if bps is not None else config.slippage_bps_per_side
        slippage_per_lot = premium * lot_size * (bps / 10000.0)
        return slippage_per_lot * quantity

    # --- Holidays ---
    def is_trading_day(self, d: date) -> bool:
        """Check if date is a trading day."""
        if d.weekday() >= 5:
            return False
        return not any(h.date == d for h in self._holidays)

    def get_holidays(self, start: date, end: date) -> list[Holiday]:
        """Get holidays in date range."""
        return [h for h in self._holidays if start <= h.date <= end]

    def next_trading_day(self, d: date) -> date:
        """Get next trading day after given date."""
        next_d = d + timedelta(days=1)
        while not self.is_trading_day(next_d):
            next_d += timedelta(days=1)
        return next_d

    def previous_trading_day(self, d: date) -> date:
        """Get previous trading day before given date."""
        prev_d = d - timedelta(days=1)
        while not self.is_trading_day(prev_d):
            prev_d -= timedelta(days=1)
        return prev_d

    # --- Events ---
    def get_events(self, start: date, end: date) -> list[dict]:
        """Get events in date range."""
        return [e for e in self._events if start <= e["date"] <= end]

    def has_high_impact_event(self, d: date) -> bool:
        """Check if date has high-impact event."""
        events = self.get_events(d, d)
        return any(e["impact"] == "high" for e in events)

    # --- F&O Ban List ---
    def update_fo_ban_list(self, symbols: list[str]) -> None:
        """Update F&O ban list (call daily)."""
        self._fo_ban_list = set(symbols)

    def is_fo_banned(self, symbol: str) -> bool:
        """Check if symbol is in F&O ban list."""
        return symbol in self._fo_ban_list

    def get_fo_ban_list(self) -> list[str]:
        """Get current F&O ban list."""
        return list(self._fo_ban_list)

    # --- Expiry Calculation ---
    def get_weekly_expiry(self, d: date, underlying: str = "NIFTY") -> date:
        """Get next weekly expiry for underlying."""
        # NIFTY weekly: Tuesday (previous trading day on holiday)
        # BANKNIFTY weekly: Wednesday
        weekday = 1 if underlying == "NIFTY" else 2  # Tuesday=1, Wednesday=2

        # Find next weekday
        days_ahead = (weekday - d.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        expiry = d + timedelta(days=days_ahead)

        # Adjust for holidays
        while not self.is_trading_day(expiry):
            expiry -= timedelta(days=1)
        return expiry

    def get_monthly_expiry(self, d: date) -> date:
        """Get monthly expiry (last Thursday of month)."""
        # Last Thursday
        next_month = d.replace(day=28) + timedelta(days=4)
        last_day = next_month - timedelta(days=next_month.day)
        # Find last Thursday
        days_back = (last_day.weekday() - 3) % 7  # Thursday=3
        expiry = last_day - timedelta(days=days_back)

        # Adjust for holidays
        while not self.is_trading_day(expiry):
            expiry -= timedelta(days=1)
        return expiry

    def get_expiries(
        self, underlying: str, from_date: date, to_date: date | None = None
    ) -> list[date]:
        """Get list of weekly expiries in date range for underlying."""
        to_date = to_date or (from_date + timedelta(days=90))
        expiries = []
        current = from_date
        while current <= to_date:
            exp = self.get_weekly_expiry(current, underlying)
            if exp > to_date:
                break
            if exp not in expiries:
                expiries.append(exp)
            # Move to next week
            current = exp + timedelta(days=1)
        return expiries

    # --- Persistence ---
    def save(self) -> None:
        """Save reference data to disk."""
        # Save contracts
        contracts_data = []
        for c in self._contracts:
            contracts_data.append(
                {
                    "symbol": c.symbol,
                    "exchange": c.exchange,
                    "instrument_type": c.instrument_type,
                    "lot_size": c.lot_size,
                    "tick_size": c.tick_size,
                    "expiry_day": c.expiry_day,
                    "underlying": c.underlying,
                    "strike_interval": c.strike_interval,
                    "effective_from": c.effective_from.isoformat(),
                    "effective_to": c.effective_to.isoformat() if c.effective_to else None,
                }
            )
        with open(self.data_dir / "contracts.json", "w") as f:
            json.dump(contracts_data, f, indent=2)

        # Save charges
        charges_data = []
        for charge in self._charges:
            charges_data.append(
                {
                    "as_of": charge.as_of.isoformat(),
                    "source": charge.source,
                    "brokerage_per_lot": charge.brokerage_per_lot,
                    "stt_rate": charge.stt_rate,
                    "stt_rate_exercise": charge.stt_rate_exercise,
                    "exchange_charge_rate": charge.exchange_charge_rate,
                    "sebi_rate": charge.sebi_rate,
                    "stamp_duty_rate": charge.stamp_duty_rate,
                    "gst_rate": charge.gst_rate,
                    "slippage_bps_per_side": charge.slippage_bps_per_side,
                }
            )
        with open(self.data_dir / "charges.json", "w") as f:
            json.dump(charges_data, f, indent=2)

        # Save holidays
        holidays_data = [
            {"date": h.date.isoformat(), "name": h.name, "type": h.type} for h in self._holidays
        ]
        with open(self.data_dir / "holidays.json", "w") as f:
            json.dump(holidays_data, f, indent=2)

        # Save events (dates serialized as ISO strings)
        events_data = [
            {**e, "date": e["date"].isoformat()} if isinstance(e.get("date"), date) else e
            for e in self._events
        ]
        with open(self.data_dir / "events.json", "w") as f:
            json.dump(events_data, f, indent=2)

        # Save F&O ban list
        with open(self.data_dir / "fo_ban_list.json", "w") as f:
            json.dump(list(self._fo_ban_list), f, indent=2)

    def load(self) -> None:
        """Load reference data from disk."""
        # Load contracts
        contracts_file = self.data_dir / "contracts.json"
        if contracts_file.exists():
            with open(contracts_file) as f:
                data = json.load(f)
            self._contracts = []
            for c in data:
                self._contracts.append(
                    ContractSpec(
                        symbol=c["symbol"],
                        exchange=c["exchange"],
                        instrument_type=c["instrument_type"],
                        lot_size=c["lot_size"],
                        tick_size=c["tick_size"],
                        expiry_day=c["expiry_day"],
                        underlying=c.get("underlying"),
                        strike_interval=c.get("strike_interval"),
                        effective_from=date.fromisoformat(c["effective_from"]),
                        effective_to=date.fromisoformat(c["effective_to"])
                        if c.get("effective_to")
                        else None,
                    )
                )

        # Load charges
        charges_file = self.data_dir / "charges.json"
        if charges_file.exists():
            with open(charges_file) as f:
                data = json.load(f)
            self._charges = []
            for c in data:
                self._charges.append(
                    ChargeConfig(
                        as_of=date.fromisoformat(c["as_of"]),
                        source=c["source"],
                        brokerage_per_lot=c["brokerage_per_lot"],
                        stt_rate=c["stt_rate"],
                        stt_rate_exercise=c.get("stt_rate_exercise", 0.00125),
                        exchange_charge_rate=c["exchange_charge_rate"],
                        sebi_rate=c["sebi_rate"],
                        stamp_duty_rate=c["stamp_duty_rate"],
                        gst_rate=c["gst_rate"],
                        slippage_bps_per_side=c["slippage_bps_per_side"],
                    )
                )

        # Load holidays
        holidays_file = self.data_dir / "holidays.json"
        if holidays_file.exists():
            with open(holidays_file) as f:
                data = json.load(f)
            self._holidays = [
                Holiday(date.fromisoformat(h["date"]), h["name"], h["type"]) for h in data
            ]

        # Load events (restore date objects from ISO strings)
        events_file = self.data_dir / "events.json"
        if events_file.exists():
            with open(events_file) as f:
                self._events = json.load(f)
            for e in self._events:
                if isinstance(e.get("date"), str):
                    e["date"] = date.fromisoformat(e["date"])

        # Load F&O ban list
        ban_file = self.data_dir / "fo_ban_list.json"
        if ban_file.exists():
            with open(ban_file) as f:
                self._fo_ban_list = set(json.load(f))


# Convenience functions
def get_reference_manager(data_dir: str = "data/reference") -> ReferenceDataManager:
    """Get or create reference data manager."""
    manager = ReferenceDataManager(data_dir)
    manager.load()
    return manager


def calculate_trade_costs(
    side: str,
    quantity: int,
    premium: float,
    lot_size: int,
    d: date,
    data_dir: str = "data/reference",
) -> dict[str, float]:
    """Convenience function to calculate trade costs."""
    manager = get_reference_manager(data_dir)
    return manager.calculate_costs(side, quantity, premium, lot_size, d)


if __name__ == "__main__":
    # Quick test
    manager = get_reference_manager()

    print(
        "NIFTY lot size (2026-11-28):", manager.get_lot_size("NIFTY", "OPTIDX", date(2026, 11, 28))
    )
    print("NIFTY lot size (2025-6-15):", manager.get_lot_size("NIFTY", "OPTIDX", date(2025, 6, 15)))
    print("NIFTY lot size (2024-1-1):", manager.get_lot_size("NIFTY", "OPTIDX", date(2024, 1, 1)))

    print("\nIs 2026-11-28 trading day?", manager.is_trading_day(date(2026, 11, 28)))
    print("Is 2026-10-2 (Gandhi Jayanti) trading day?", manager.is_trading_day(date(2026, 10, 2)))

    print("\nNext weekly expiry for NIFTY:", manager.get_weekly_expiry(date(2026, 11, 28)))
    print("Monthly expiry:", manager.get_monthly_expiry(date(2026, 11, 28)))

    costs = manager.calculate_costs("BUY", 1, 100.0, 65, date(2026, 11, 28))
    print(f"\nTrade costs: {costs}")

    # Save to disk
    manager.save()
    print("\nReference data saved to data/reference/")
