#!/usr/bin/env python3
"""Collect data and output JSON for Lobster pipeline."""

import json
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta

from atlas.quant.data import YFinanceLoader


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    end = datetime.now()
    start = end - timedelta(days=5)

    # Load Nifty 50 daily bars
    loader = YFinanceLoader()
    nifty_bars = loader.load("^NSEI", "1d", start, end)

    # Load some stock bars (top N by volume/market cap)
    symbols = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS"]
    stock_data = {}
    for sym in symbols[: args.limit]:
        bars = loader.load(sym, "1h", start, end)
        if bars:
            stock_data[sym] = bars

    {
        "nifty_daily": nifty_bars,
        "stocks_hourly": stock_data,
        "timestamp": datetime.now().isoformat(),
    }

    if args.json:
        # Convert to format expected by features: {symbol: [bars...]}
        print(
            json.dumps(
                {
                    "nifty_daily": nifty_bars,
                    "stocks_hourly": stock_data,
                    "timestamp": datetime.now().isoformat(),
                }
            )
        )
    else:
        print(f"Loaded {len(nifty_bars)} Nifty daily bars")
        for sym, bars in stock_data.items():
            print(f"Loaded {len(bars)} hourly bars for {sym}")


if __name__ == "__main__":
    main()
