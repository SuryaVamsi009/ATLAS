"""Cost Model for ATLAS - standalone module.

Calculates Indian charges: brokerage, STT, exchange, SEBI, stamp duty, GST.
Includes slippage model and double-cost check.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from atlas.quant.reference_data import ReferenceDataManager, ChargeConfig


@dataclass
class CostResult:
    """Result of cost calculation."""
    brokerage: float
    stt: float
    exchange: float
    sebi: float
    stamp_duty: float
    gst: float
    total: float
    notional: float
    slippage: float
    grand_total: float  # total + slippage


class CostModel:
    """Cost model for Indian F&O trades."""

    def __init__(self, ref_manager: ReferenceDataManager | None = None):
        """Initialize cost model.

        Args:
            ref_manager: Reference data manager (creates default if None)
        """
        self.ref_manager = ref_manager or ReferenceDataManager()

    def calculate(
        self,
        side: str,  # "BUY" or "SELL"
        quantity: int,  # lots
        premium: float,  # per lot
        lot_size: int,
        trade_date: date | None = None,
        slippage_bps: float | None = None,
    ) -> CostResult:
        """Calculate all costs for a trade.

        Args:
            side: "BUY" or "SELL"
            quantity: Number of lots
            premium: Premium per lot
            lot_size: Contract lot size
            trade_date: Trade date (defaults to today)
            slippage_bps: Slippage in basis points per side (None = use reference)

        Returns:
            CostResult with all cost components
        """
        if trade_date is None:
            trade_date = date.today()

        # Get charges from reference manager
        charges = self.ref_manager.get_charges(trade_date)

        notional = premium * lot_size * quantity

        # Statutory charges
        brokerage = charges.brokerage_per_lot * quantity
        stt = notional * charges.stt_rate if side == "SELL" else 0.0
        exchange = notional * charges.exchange_charge_rate
        sebi = max(notional * charges.sebi_rate, 1.0)  # Minimum ₹1 per crore
        stamp = notional * charges.stamp_duty_rate if side == "BUY" else 0.0

        # GST on (brokerage + exchange + sebi)
        taxable = brokerage + exchange + sebi
        gst = taxable * charges.gst_rate

        statutory_total = brokerage + stt + exchange + sebi + stamp + gst

        # Slippage
        bps = slippage_bps if slippage_bps is not None else charges.slippage_bps_per_side
        slippage = self._calculate_slippage(premium, lot_size, quantity, bps, side)

        return CostResult(
            brokerage=brokerage,
            stt=stt,
            exchange=exchange,
            sebi=sebi,
            stamp_duty=stamp,
            gst=gst,
            total=statutory_total,
            notional=notional,
            slippage=slippage,
            grand_total=statutory_total + slippage,
        )

    def _calculate_slippage(
        self,
        premium: float,
        lot_size: int,
        quantity: int,
        bps: float,
        side: str,
    ) -> float:
        """Calculate slippage cost in INR.

        Args:
            premium: Premium per lot
            lot_size: Contract lot size
            quantity: Number of lots
            bps: Basis points per side
            side: "BUY" or "SELL" (BUY pays more, SELL receives less)

        Returns:
            Slippage cost in INR
        """
        slippage_per_lot = premium * lot_size * (bps / 10000.0)
        return slippage_per_lot * quantity

    def double_cost_check(
        self,
        side: str,
        quantity: int,
        premium: float,
        lot_size: int,
        trade_date: date | None = None,
    ) -> CostResult:
        """Run cost calculation with 2x slippage (double-cost check)."""
        return self.calculate(
            side=side,
            quantity=quantity,
            premium=premium,
            lot_size=lot_size,
            trade_date=trade_date,
            slippage_bps=self.ref_manager.get_charges(trade_date or date.today()).slippage_bps_per_side * 2,
        )

    def calculate_round_trip(
        self,
        entry_side: str,
        entry_premium: float,
        exit_premium: float,
        quantity: int,
        lot_size: int,
        trade_date: date | None = None,
    ) -> dict[str, CostResult]:
        """Calculate costs for round-trip (entry + exit).

        Args:
            entry_side: "BUY" for long, "SELL" for short
            entry_premium: Entry premium per lot
            exit_premium: Exit premium per lot
            quantity: Number of lots
            lot_size: Contract lot size
            trade_date: Trade date

        Returns:
            Dict with 'entry', 'exit', 'total' CostResults
        """
        exit_side = "SELL" if entry_side == "BUY" else "BUY"

        entry_costs = self.calculate(entry_side, quantity, entry_premium, lot_size, trade_date)
        exit_costs = self.calculate(exit_side, quantity, exit_premium, lot_size, trade_date)

        total = CostResult(
            brokerage=entry_costs.brokerage + exit_costs.brokerage,
            stt=entry_costs.stt + exit_costs.stt,
            exchange=entry_costs.exchange + exit_costs.exchange,
            sebi=entry_costs.sebi + exit_costs.sebi,
            stamp_duty=entry_costs.stamp_duty + exit_costs.stamp_duty,
            gst=entry_costs.gst + exit_costs.gst,
            total=entry_costs.total + exit_costs.total,
            notional=entry_costs.notional + exit_costs.notional,
            slippage=entry_costs.slippage + exit_costs.slippage,
            grand_total=entry_costs.grand_total + exit_costs.grand_total,
        )

        return {
            "entry": entry_costs,
            "exit": exit_costs,
            "total": total,
        }


# Convenience functions
def calculate_costs(
    side: str,
    quantity: int,
    premium: float,
    lot_size: int,
    trade_date: date | None = None,
) -> CostResult:
    """Convenience function to calculate costs."""
    model = CostModel()
    return model.calculate(side, quantity, premium, lot_size, trade_date)


def double_cost_check(
    side: str,
    quantity: int,
    premium: float,
    lot_size: int,
    trade_date: date | None = None,
) -> CostResult:
    """Convenience function for double-cost check."""
    model = CostModel()
    return model.double_cost_check(side, quantity, premium, lot_size, trade_date)


if __name__ == "__main__":
    from datetime import date

    model = CostModel()

    # Test buy
    result = model.calculate("BUY", 1, 100.0, 65, date(2026, 11, 28))
    print("Buy costs:")
    print(f"  Brokerage: ₹{result.brokerage:.2f}")
    print(f"  STT: ₹{result.stt:.2f}")
    print(f"  Exchange: ₹{result.exchange:.2f}")
    print(f"  SEBI: ₹{result.sebi:.2f}")
    print(f"  Stamp: ₹{result.stamp_duty:.2f}")
    print(f"  GST: ₹{result.gst:.2f}")
    print(f"  Statutory Total: ₹{result.total:.2f}")
    print(f"  Slippage: ₹{result.slippage:.2f}")
    print(f"  Grand Total: ₹{result.grand_total:.2f}")

    # Double cost check
    double = model.double_cost_check("BUY", 1, 100.0, 65, date(2026, 11, 28))
    print(f"\nDouble-cost check Grand Total: ₹{double.grand_total:.2f}")

    # Round trip
    rt = model.calculate_round_trip("BUY", 100.0, 120.0, 1, 65, date(2026, 11, 28))
    print(f"\nRound-trip Grand Total: ₹{rt['total'].grand_total:.2f}")