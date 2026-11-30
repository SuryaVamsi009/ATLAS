#!/usr/bin/env python3
"""
Publish scan results to market-scan/ directory.
Reads JSON from stdin, writes to market-scan/YYYY-MM-DD-scan.json
"""
import json
import sys
import os
from datetime import datetime
from pathlib import Path

def main():
    # Read JSON from stdin
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(f"Error parsing stdin JSON: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Create output directory
    repo_root = Path(__file__).parent.parent
    scan_dir = repo_root / "market-scan"
    scan_dir.mkdir(exist_ok=True)
    
    # Generate filename
    today = datetime.now().strftime("%Y-%m-%d")
    output_file = scan_dir / f"{today}-scan.json"
    
    # Write JSON
    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    
    print(f"Published scan to {output_file}")
    print(json.dumps(data, indent=2))

if __name__ == "__main__":
    main()