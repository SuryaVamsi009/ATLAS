name: atlas-daily-scan
description: Daily market scan with approval gate before publishing shortlist
args:
  limit:
    default: "20"
    description: "Max symbols to rank"
steps:
  - id: collect
    command: /home/droid/.openclaw/workspace/ATLAS/.venv/bin/python /home/droid/.openclaw/workspace/ATLAS/scripts/collect_data.py --limit $LOBSTER_ARG_LIMIT --json
    description: "Fetch Nifty 50 bars from yfinance"
  - id: features
    command: /home/droid/.openclaw/workspace/ATLAS/.venv/bin/python /home/droid/.openclaw/workspace/ATLAS/scripts/compute_features.py --json
    stdin: $collect.stdout
    description: "Compute RSI, EMA, ATR, VWAP features"
  - id: signals
    command: /home/droid/.openclaw/workspace/ATLAS/.venv/bin/python /home/droid/.openclaw/workspace/ATLAS/scripts/rank_signals.py --json
    stdin: $features.stdout
    description: "Generate ranked signals"
  - id: approve
    command: cat
    stdin: $signals.stdout
    approval: required
    description: "Review shortlist before publishing"
  - id: publish
    command: /home/droid/.openclaw/workspace/ATLAS/.venv/bin/python /home/droid/.openclaw/workspace/ATLAS/scripts/publish_scan.py
    stdin: $approve.stdout
    condition: $approve.approved
    description: "Write JSON to market-scan/ and commit"