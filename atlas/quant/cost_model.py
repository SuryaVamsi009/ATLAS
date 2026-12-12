"""Cost Model for ATLAS - standalone module.

Calculates Indian charges: brokerage, STT, exchange, SEBI, stamp duty, GST.
Includes slippage model and double-cost check.

Cost hardening (additive; defaults preserve existing behavior):

* Bid-ask model: ``calculate()`` accepts optional ``bid``/``ask``. When both are
  provided, ``spread_bps = (ask - bid) / mid * 10000`` is computed
  (mid = (bid + ask) / 2) and slippage uses the bid for BUY legs and the ask
  for SELL legs instead of the single premium. Results expose ``bid``, ``ask``
  and ``spread_bps``.
* STT premium vs exercise: with ``stt_mode="exercise"`` and ``is_exercise=True``,
  STT is charged on the intrinsic (strike-based) value at the exercise rate
  (``stt_rate_exercise`` = 0.125%) instead of the premium-side rate
  (``stt_rate`` = 0.0625%), and is reported in ``stt_on_exercise``; premium-side
  STT is reported in ``stt_on_premium``. ``exercise_assignment_cost`` holds the
  exercise/assignment path cost.
* Double-cost check: ``DOUBLE_COST_THRESHOLD_PCT = 25.0`` documents the guideline
  that 2x slippage cost should not exceed ~25% of premium. ``double_cost_check()``
  still runs ``calculate()`` with 2x slippage; behavior is unchanged.
* Multi-leg legging slippage: ``calculate_round_trip()`` accepts per-leg
  ``leg1_bid/leg1_ask`` and ``leg2_bid/leg2_ask`` so each leg models its own
  bid-ask slippage.

All new parameters and fields are optional with defaults that preserve the
original cost behavior exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from atlas.quant.reference_data import ReferenceDataManager

#: Double-cost check guideline: 2x slippage cost should not exceed this % of premium.
DOUBLE_COST_THRESHOLD_PCT = 25.0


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
    bid: float | None = None
    ask: float | None = None
    spread_bps: float | None = None
    stt_on_premium: float = 0.0
    stt_on_exercise: float = 0.0
    exercise_assignment_cost: float = 0.0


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
        bid: float | None = None,
        ask: float | None = None,
        stt_mode: str = "premium",
        is_exercise: bool = False,
        strike: float | None = None,
    ) -> CostResult:
        """Calculate all costs for a trade.

        Args:
            side: "BUY" or "SELL"
            quantity: Number of lots
            premium: Premium per lot
            lot_size: Contract lot size
            trade_date: Trade date (defaults to today)
            slippage_bps: Slippage in basis points per side (None = use reference)
            bid: Optional bid price (per lot). With ``ask``, enables bid-ask slippage.
            ask: Optional ask price (per lot). With ``bid``, enables bid-ask slippage.
            stt_mode: "premium" (default, current behavior) or "exercise".
            is_exercise: Whether this is an exercise/assignment leg.
            strike: Optional strike price; used for strike-based STT in exercise mode.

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
        exchange = notional * charges.exchange_charge_rate
        sebi = max(notional * charges.sebi_rate, 1.0)  # Minimum ₹1 per crore
        stamp = notional * charges.stamp_duty_rate if side == "BUY" else 0.0

        # GST on (brokerage + exchange + sebi)
        taxable = brokerage + exchange + sebi
        gst = taxable * charges.gst_rate

        # STT: premium side (current default) vs exercise/intrinsic side.
        # When stt_mode="exercise" and is_exercise=True with a strike given,
        # STT is charged on the intrinsic (strike-based) value at the exercise
        # rate (0.125%); the premium-side rate (0.0625%) is unchanged.
        stt_on_premium = 0.0
        stt_on_exercise = 0.0
        if is_exercise and stt_mode == "exercise" and strike is not None:
            stt_on_exercise = strike * lot_size * quantity * charges.stt_rate_exercise
            stt = stt_on_exercise
        elif side == "SELL":
            stt_on_premium = notional * charges.stt_rate
            stt = stt_on_premium
        else:
            stt = 0.0

        # Cost of the exercise/assignment path (zero for normal premium legs).
        exercise_assignment_cost = stt_on_exercise if is_exercise else 0.0

        statutory_total = brokerage + stt + exchange + sebi + stamp + gst

        # Slippage: bid-ask aware when bid/ask are provided.
        bps = slippage_bps if slippage_bps is not None else charges.slippage_bps_per_side
        slippage_price = premium
        spread_bps = None
        if bid is not None and ask is not None and bid > 0 and ask > 0:
            mid = (bid + ask) / 2.0
            if mid > 0:
                spread_bps = (ask - bid) / mid * 10000.0
            # BUY pays ask (crosses spread), SELL receives bid.
            slippage_price = ask if side == "BUY" else bid
        slippage = self._calculate_slippage(slippage_price, lot_size, quantity, bps, side)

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
            bid=bid,
            ask=ask,
            spread_bps=spread_bps,
            stt_on_premium=stt_on_premium,
            stt_on_exercise=stt_on_exercise,
            exercise_assignment_cost=exercise_assignment_cost,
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
        """Run cost calculation with 2x slippage (double-cost check).

        Uses the module-level guideline DOUBLE_COST_THRESHOLD_PCT (= 25.0%):
        2x slippage cost should not exceed ~25% of premium. Calculation behavior
        is unchanged (2x slippage).
        """
        return self.calculate(
            side=side,
            quantity=quantity,
            premium=premium,
            lot_size=lot_size,
            trade_date=trade_date,
            slippage_bps=self.ref_manager.get_charges(
                trade_date or date.today()
            ).slippage_bps_per_side
            * 2,
        )

    def calculate_round_trip(
        self,
        entry_side: str,
        entry_premium: float,
        exit_premium: float,
        quantity: int,
        lot_size: int,
        trade_date: date | None = None,
        leg1_bid: float | None = None,
        leg1_ask: float | None = None,
        leg2_bid: float | None = None,
        leg2_ask: float | None = None,
    ) -> dict[str, CostResult]:
        """Calculate costs for round-trip (entry + exit).

        Args:
            entry_side: "BUY" for long, "SELL" for short
            entry_premium: Entry premium per lot
            exit_premium: Exit premium per lot
            quantity: Number of lots
            lot_size: Contract lot size
            trade_date: Trade date
            leg1_bid: Optional entry-leg bid price (per lot) for legging slippage.
            leg1_ask: Optional entry-leg ask price (per lot) for legging slippage.
            leg2_bid: Optional exit-leg bid price (per lot) for legging slippage.
            leg2_ask: Optional exit-leg ask price (per lot) for legging slippage.

        Returns:
            Dict with 'entry', 'exit', 'total' CostResults
        """
        exit_side = "SELL" if entry_side == "BUY" else "BUY"

        entry_costs = self.calculate(
            entry_side,
            quantity,
            entry_premium,
            lot_size,
            trade_date,
            bid=leg1_bid,
            ask=leg1_ask,
        )
        exit_costs = self.calculate(
            exit_side,
            quantity,
            exit_premium,
            lot_size,
            trade_date,
            bid=leg2_bid,
            ask=leg2_ask,
        )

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
