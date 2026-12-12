"""Option Chain Snapshot Collector for ATLAS.

CRITICAL: Own snapshots are the ONLY source for bid/ask, spreads, slippage.
Collects every few minutes during market hours (09:15-15:30 IST).
Captures: symbol, expiry, strike, option_type, bid, ask, bid_qty, ask_qty,
LTP, IV, delta, gamma, theta, vega, OI, volume.
Writes partitioned: data/option_chains/date=YYYY-MM-DD/expiry=YYYY-MM-DD/strike=XXXXX.parquet
Runs as background process during market hours.
"""

from __future__ import annotations

import threading
import time
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from atlas.quant.fyers_loader import FyersLoader

# Suppress warnings
warnings.filterwarnings("ignore", category=FutureWarning)

IST = ZoneInfo("Asia/Kolkata")

# Market hours
MARKET_OPEN = 9 * 60 + 15  # 09:15
MARKET_CLOSE = 15 * 60 + 30  # 15:30

# Collection interval (seconds)
COLLECTION_INTERVAL = 300  # 5 minutes


class OptionChainCollector:
    """Collects option chain snapshots during market hours."""

    def __init__(
        self,
        output_dir: str,
        underlying_symbols: list[str] | None = None,
        interval_seconds: int = COLLECTION_INTERVAL,
    ):
        """Initialize the option chain collector.

        Args:
            output_dir: Directory to write partitioned parquet files
            underlying_symbols: List of underlying symbols to collect (default: NIFTY, BANKNIFTY)
            interval_seconds: Collection interval in seconds
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.underlying_symbols = underlying_symbols or ["NSE:NIFTY50-INDEX", "NSE:NIFTYBANK-INDEX"]
        self.interval = interval_seconds

        self.loader = FyersLoader()
        self.running = False
        self.thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        # Stats
        self.stats: dict[str, int | str | None] = {
            "collections_completed": 0,
            "collections_failed": 0,
            "total_snapshots": 0,
            "last_collection": None,
        }

    def _is_market_hours(self) -> bool:
        """Check if current time is within market hours (IST)."""
        now = datetime.now(IST)
        if now.weekday() >= 5:  # Weekend
            return False
        current_minutes = now.hour * 60 + now.minute
        return MARKET_OPEN <= current_minutes <= MARKET_CLOSE

    def _get_expiries_for_underlying(self, underlying: str) -> list[date]:
        """Get list of expiries for an underlying (next 3 expiries)."""
        try:
            # Get quotes to find underlying price
            quotes = self.loader.get_quotes([underlying])
            if quotes.get("s") != "ok" or not quotes.get("d"):
                return []

            # For NIFTY, weekly expiries every Tuesday
            # Get next 3 Tuesdays
            today = date.today()
            expiries: list[date] = []
            current = today
            while len(expiries) < 3:
                if current.weekday() == 1:  # Tuesday
                    expiries.append(current)
                current += timedelta(days=1)
            return expiries
        except Exception:
            return []

    def collect_snapshot(self) -> int:
        """Collect one snapshot for all configured underlyings.

        Returns:
            Number of option contracts captured
        """
        total_snapshots = 0
        now = datetime.now(IST)
        date_str = now.date().isoformat()
        timestamp_ms = int(now.timestamp() * 1000)

        for underlying in self.underlying_symbols:
            try:
                # Get expiries
                expiries = self._get_expiries_for_underlying(underlying)
                if not expiries:
                    continue

                for expiry in expiries:
                    # Get option chain
                    chain = self.loader.get_option_chain(underlying, strike_count=20)
                    if chain.get("s") != "ok" or "d" not in chain:
                        continue

                    # Process each option contract
                    for option in chain["d"]:
                        # Extract contract details
                        symbol = option.get("symbol", "")
                        strike = option.get("strike_price", 0)
                        option_type = "CE" if "CE" in symbol else "PE" if "PE" in symbol else ""

                        if not symbol or strike == 0 or not option_type:
                            continue

                        # Build snapshot record
                        record = {
                            "timestamp": timestamp_ms,
                            "timestamp_iso": now.isoformat(),
                            "underlying": underlying,
                            "symbol": symbol,
                            "expiry": expiry.isoformat(),
                            "strike": strike,
                            "option_type": option_type,
                            "bid": option.get("bid_price", 0),
                            "ask": option.get("ask_price", 0),
                            "bid_qty": option.get("bid_qty", 0),
                            "ask_qty": option.get("ask_qty", 0),
                            "ltp": option.get("ltp", 0),
                            "iv": option.get("iv", 0),
                            "delta": option.get("delta", 0),
                            "gamma": option.get("gamma", 0),
                            "theta": option.get("theta", 0),
                            "vega": option.get("vega", 0),
                            "oi": option.get("oi", 0),
                            "volume": option.get("volume", 0),
                            "underlying_price": option.get("underlying_price", 0),
                        }

                        # Write partitioned parquet
                        # Structure: date=YYYY-MM-DD/expiry=YYYY-MM-DD/strike=XXXXX.parquet
                        expiry_dir = (
                            self.output_dir / f"date={date_str}" / f"expiry={expiry.isoformat()}"
                        )
                        expiry_dir.mkdir(parents=True, exist_ok=True)

                        strike_file = expiry_dir / f"strike={int(strike)}.parquet"

                        record_df = pd.DataFrame([record])

                        if strike_file.exists():
                            try:
                                existing = pd.read_parquet(strike_file)
                                combined = pd.concat([existing, record_df], ignore_index=True)
                                combined = combined.drop_duplicates(
                                    subset=["timestamp", "symbol"], keep="last"
                                )
                                combined.to_parquet(strike_file, index=False)
                            except Exception:
                                record_df.to_parquet(strike_file, index=False)
                        else:
                            record_df.to_parquet(strike_file, index=False)

                        total_snapshots += 1

            except Exception as e:
                print(f"Error collecting snapshot for {underlying}: {e}")
                self.stats["collections_failed"] += 1  # type: ignore[operator]
                continue

        if total_snapshots > 0:
            self.stats["collections_completed"] += 1  # type: ignore[operator]
            self.stats["total_snapshots"] += total_snapshots  # type: ignore[operator]
            self.stats["last_collection"] = now.isoformat()

        return total_snapshots

    def _run_loop(self) -> None:
        """Main collection loop."""
        print(
            f"Option chain collector started. Market hours: 09:15-15:30 IST. Interval: {self.interval}s"
        )

        while not self._stop_event.is_set():
            if self._is_market_hours():
                print(
                    f"[{datetime.now(IST).strftime('%H:%M:%S')}] Collecting option chain snapshots..."
                )
                count = self.collect_snapshot()
                if count > 0:
                    print(f"  Collected {count} option contracts")
            else:
                if datetime.now(IST).hour < 9 or (
                    datetime.now(IST).hour == 9 and datetime.now(IST).minute < 15
                ):
                    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Pre-market, waiting...")
                else:
                    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Post-market, waiting...")

            # Wait for interval or stop event
            self._stop_event.wait(self.interval)

        print("Option chain collector stopped")

    def start(self) -> None:
        """Start the collector in background thread."""
        if self.running:
            return

        self.running = True
        self._stop_event.clear()
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        print("Option chain collector thread started")

    def stop(self) -> None:
        """Stop the collector."""
        if not self.running:
            return

        self._stop_event.set()
        if self.thread:
            self.thread.join(timeout=10)
        self.running = False
        print("Option chain collector stopped")

    def get_stats(self) -> dict[str, Any]:
        """Get collector statistics."""
        return self.stats.copy()


# Convenience function for manual collection
def collect_once(output_dir: str, symbols: list[str] | None = None) -> int:
    """Collect a single snapshot (for testing/cron)."""
    collector = OptionChainCollector(output_dir, symbols)
    return collector.collect_snapshot()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "once":
        # Single collection for testing
        count = collect_once("data/option_chains")
        print(f"Collected {count} option contracts")
    else:
        # Run continuously
        collector = OptionChainCollector("data/option_chains")
        try:
            collector.start()
            # Keep main thread alive
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            collector.stop()
