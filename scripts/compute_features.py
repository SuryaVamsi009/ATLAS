#!/usr/bin/env python3
"""Compute features from stdin JSON and output JSON for Lobster pipeline."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from atlas.quant.features import atr, ema, rsi, vwap


def compute_features_for_symbol(bars):
    """Compute features for a symbol's bars."""
    if not bars or len(bars) < 20:
        return None

    # Feature functions expect bars in format [timestamp_ms, open, high, low, close, volume]
    # Pass bars directly, not pandas Series
    rsi_values = rsi(bars, 14)
    ema_9_values = ema(bars, 9)
    ema_21_values = ema(bars, 21)
    atr_values = atr(bars, 14)  # atr expects bars
    vwap_values = vwap(bars)  # vwap expects bars

    # Get last values (these functions return arrays same length as bars)
    last_bar = bars[-1]
    last_timestamp = last_bar[0]
    last_close = last_bar[4]

    return {
        "rsi_14": float(rsi_values[-1])
        if len(rsi_values) > 0 and not np.isnan(rsi_values[-1])
        else None,
        "ema_9": float(ema_9_values[-1])
        if len(ema_9_values) > 0 and not np.isnan(ema_9_values[-1])
        else None,
        "ema_21": float(ema_21_values[-1])
        if len(ema_21_values) > 0 and not np.isnan(ema_21_values[-1])
        else None,
        "atr_14": float(atr_values[-1])
        if len(atr_values) > 0 and not np.isnan(atr_values[-1])
        else None,
        "vwap": float(vwap_values[-1])
        if len(vwap_values) > 0 and not np.isnan(vwap_values[-1])
        else None,
        "close": float(last_close),
        "timestamp": int(last_timestamp),
    }


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    # Read JSON from stdin
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"Error parsing stdin JSON: {e}", file=sys.stderr)
        sys.exit(1)

    # Compute features for each symbol - handle both formats
    output = {"timestamp": data.get("timestamp"), "features": {}}

    stocks_hourly = data.get("stocks_hourly", {})
    # If stocks_hourly is a dict of symbol -> bars, use it directly
    # If it's the old format with nested structure, handle that too
    if isinstance(stocks_hourly, dict):
        for sym, bars in stocks_hourly.items():
            if isinstance(bars, list) and bars and isinstance(bars[0], list):
                # Direct format: symbol -> [bars...]
                features = compute_features_for_symbol(bars)
                if features:
                    output["features"][sym] = features
            elif isinstance(bars, dict) and "bars" in bars:
                # Nested format: symbol -> {bars: [...]}
                features = compute_features_for_symbol(bars["bars"])
                if features:
                    output["features"][sym] = features

    if args.json:
        print(json.dumps(output))
    else:
        print(f"Computed features for {len(output['features'])} symbols")


if __name__ == "__main__":
    main()
