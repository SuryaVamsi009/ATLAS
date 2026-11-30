#!/usr/bin/env python3
"""Rank signals from features JSON and output JSON for Lobster pipeline."""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from atlas.quant.strategies import list_strategies, get_strategy, Signal
from datetime import datetime

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    
    # Read JSON from stdin
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"Error parsing stdin JSON: {e}", file=sys.stderr)
        sys.exit(1)
    
    # For each symbol, run each strategy and collect signals
    output = {
        'timestamp': data.get('timestamp'),
        'signals': []
    }
    
    features = data.get('features', {})
    for sym, feat in features.items():
        # Create mock bars for strategy (they need bars, not just features)
        # For now, create a simple signal based on features
        # In production, we'd pass actual bars to strategies
        rsi_val = feat.get('rsi_14')
        ema_9 = feat.get('ema_9')
        ema_21 = feat.get('ema_21')
        
        signal_info = {
            'symbol': sym,
            'strategies': {}
        }
        
        # Simple rule-based signals based on features
        if rsi_val is not None and ema_9 is not None and ema_21 is not None:
            if rsi_val < 35 and ema_9 > ema_21:
                signal_info['strategies']['orb'] = {
                    'direction': 'LONG',
                    'conviction': 0.65,
                    'reason': 'RSI oversold + bullish EMA crossover'
                }
            elif rsi_val > 65 and ema_9 < ema_21:
                signal_info['strategies']['orb'] = {
                    'direction': 'SHORT',
                    'conviction': 0.65,
                    'reason': 'RSI overbought + bearish EMA crossover'
                }
            elif ema_9 > ema_21 and rsi_val > 50:
                signal_info['strategies']['vwap_reversion'] = {
                    'direction': 'LONG',
                    'conviction': 0.55,
                    'reason': 'Bullish trend + RSI above 50'
                }
        
        if signal_info['strategies']:
            output['signals'].append(signal_info)
    
    # Sort by max conviction
    output['signals'].sort(key=lambda x: max(s['conviction'] for s in x['strategies'].values()), reverse=True)
    
    if args.json:
        print(json.dumps(output))
    else:
        print(f"Generated signals for {len(output['signals'])} symbols")

if __name__ == "__main__":
    main()