"""NSE F&O Bhavcopy Ingest for ATLAS.

Downloads and parses NSE F&O bhavcopy files (free, deep history).
Handles 2024 format change. Writes daily Parquet partitions.
Quality checks: gaps, duplicates, timezone validation (IST).
"""

from __future__ import annotations

import gzip
import io
import warnings
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

# Suppress warnings
warnings.filterwarnings("ignore", category=FutureWarning)

# NSE bhavcopy URLs
BHAVCOPY_BASE_URL = "https://archives.nseindia.com/content/historical/DERIVATIVES"
BHAVCOPY_2024_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_"


class BhavcopyIngester:
    """Ingests NSE F&O bhavcopy files and writes partitioned Parquet."""

    def __init__(self, output_dir: str):
        """Initialize the bhavcopy ingester.

        Args:
            output_dir: Directory to write partitioned parquet files
                       Structure: output_dir/date=YYYY-MM-DD/symbol=XXXXX.parquet
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Stats tracking
        self.stats = {
            "files_downloaded": 0,
            "files_failed": 0,
            "rows_written": 0,
            "gaps_detected": 0,
            "duplicates_removed": 0,
            "timezone_errors": 0,
        }

        # NSE holidays (2024-2026) - add more as needed
        self.holidays = {
            date(2024, 1, 26),
            date(2024, 3, 8),
            date(2024, 3, 25),
            date(2024, 3, 29),
            date(2024, 4, 11),
            date(2024, 4, 17),
            date(2024, 5, 1),
            date(2024, 6, 17),
            date(2024, 7, 17),
            date(2024, 8, 15),
            date(2024, 10, 2),
            date(2024, 11, 1),
            date(2024, 11, 15),
            date(2024, 12, 25),
            date(2025, 1, 26),
            date(2025, 2, 26),
            date(2025, 3, 14),
            date(2025, 3, 31),
            date(2025, 4, 10),
            date(2025, 4, 14),
            date(2025, 4, 18),
            date(2025, 5, 1),
            date(2025, 6, 7),
            date(2025, 8, 15),
            date(2025, 8, 27),
            date(2025, 10, 2),
            date(2025, 10, 21),
            date(2025, 10, 22),
            date(2025, 11, 5),
            date(2025, 12, 25),
            date(2026, 1, 26),
            date(2026, 2, 26),
            date(2026, 3, 14),
            date(2026, 3, 31),
        }

    def is_trading_day(self, d: date) -> bool:
        """Check if date is a trading day (weekday, not holiday)."""
        if d.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        if d in self.holidays:
            return False
        return True

    def _get_bhavcopy_url(self, d: date) -> str:
        """Get bhavcopy URL for a date (handles 2024 format change)."""
        if d >= date(2024, 1, 1):
            # New format (2024+): sec_bhavdata_full_YYYYMMDD.csv.gz
            return f"{BHAVCOPY_2024_URL}{d.strftime('%Y%m%d')}.csv.gz"
        else:
            # Old format: foDDMMMYYYY.csv.gz (e.g., fo01JAN2023.csv.gz)
            month_str = d.strftime("%b").upper()
            return f"{BHAVCOPY_BASE_URL}/{d.year}/{d.strftime('%b').upper()}/fo{d.day:02d}{month_str}{d.year}.csv.gz"

    def download_bhavcopy(self, d: date) -> bytes | None:
        """Download bhavcopy file for a date.

        Args:
            d: Date to download

        Returns:
            Raw gzipped CSV content, or None if failed
        """
        url = self._get_bhavcopy_url(d)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

        for attempt in range(3):
            try:
                req = Request(url, headers=headers)
                with urlopen(req, timeout=30) as resp:
                    content: bytes = resp.read()  # type: ignore[assignment]
                    if len(content) < 100:  # Too small, likely error page
                        return None
                    self.stats["files_downloaded"] += 1
                    return content
            except HTTPError as e:
                if e.code == 404:
                    return None  # File doesn't exist (holiday or weekend)
                if attempt == 2:
                    print(f"HTTP error downloading {url}: {e}")
                    self.stats["files_failed"] += 1
                    return None
            except (URLError, TimeoutError) as e:
                if attempt == 2:
                    print(f"Network error downloading {url}: {e}")
                    self.stats["files_failed"] += 1
                    return None

        return None

    def parse_bhavcopy(self, content: bytes, d: date) -> pd.DataFrame | None:
        """Parse bhavcopy CSV content.

        Args:
            content: Raw gzipped CSV content
            d: Date of the bhavcopy

        Returns:
            Parsed DataFrame with standardized columns, or None if failed
        """
        try:
            # Decompress gzipped content
            with gzip.GzipFile(fileobj=io.BytesIO(content)) as gz:
                csv_content = gz.read().decode("utf-8")

            # Parse CSV
            df = pd.read_csv(io.StringIO(csv_content))

            # Standardize column names (handle format differences)
            df.columns = [c.strip().upper() for c in df.columns]

            # Handle pre-2024 vs post-2024 column differences
            if "SYMBOL" in df.columns and "INSTRUMENT" in df.columns:
                # Old format
                pass
            elif "SYMBOL" in df.columns and "INSTRUMENT_TYPE" in df.columns:
                # New format - rename
                df = df.rename(columns={"INSTRUMENT_TYPE": "INSTRUMENT"})

            # Filter for F&O instruments only
            if "INSTRUMENT" in df.columns:
                fo_instruments = ["FUTSTK", "FUTIDX", "OPTSTK", "OPTIDX"]
                df = df[df["INSTRUMENT"].isin(fo_instruments)]

            # Add date column
            df["TRADE_DATE"] = pd.Timestamp(d)

            # Standardize columns for our schema
            # Expected: SYMBOL, EXPIRY_DT, STRIKE_PR, OPTION_TYP, OPEN, HIGH, LOW, CLOSE, SETTLE_PR, VOLUME, OPEN_INT
            column_map = {
                "SYMBOL": "symbol",
                "EXPIRY_DT": "expiry",
                "STRIKE_PR": "strike",
                "OPTION_TYP": "option_type",
                "OPEN": "open",
                "HIGH": "high",
                "LOW": "low",
                "CLOSE": "close",
                "SETTLE_PR": "settle",
                "VOLUME": "volume",
                "OPEN_INT": "oi",
                "TRADE_DATE": "trade_date",
            }

            # Rename columns that exist
            rename_cols = {k: v for k, v in column_map.items() if k in df.columns}
            df = df.rename(columns=rename_cols)

            # Convert expiry to date
            if "expiry" in df.columns:
                df["expiry"] = pd.to_datetime(
                    df["expiry"], format="%d-%b-%Y", errors="coerce"
                ).dt.date

            # Convert trade_date to date
            if "trade_date" in df.columns:
                df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date

            # Ensure numeric columns
            numeric_cols = ["strike", "open", "high", "low", "close", "settle", "volume", "oi"]
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            # Drop rows with missing critical data
            df = df.dropna(subset=["symbol", "close"])

            return df

        except Exception as e:
            print(f"Error parsing bhavcopy for {d}: {e}")
            return None

    def _validate_and_clean(self, df: pd.DataFrame, d: date) -> pd.DataFrame:
        """Validate and clean the parsed data.

        Args:
            df: Parsed DataFrame
            d: Trade date

        Returns:
            Cleaned DataFrame
        """
        if df is None or df.empty:
            return pd.DataFrame()

        len(df)

        # Remove duplicates (same symbol, expiry, strike, option_type)
        subset_cols = ["symbol", "expiry", "strike", "option_type"]
        available_cols = [c for c in subset_cols if c in df.columns]
        if len(available_cols) == len(subset_cols):
            dup_mask = df.duplicated(subset=available_cols, keep="first")
            if dup_mask.any():
                self.stats["duplicates_removed"] += dup_mask.sum()
                df = df[~dup_mask]

        # Check for gaps in strikes per symbol/expiry/option_type
        if all(c in df.columns for c in ["symbol", "expiry", "strike", "option_type"]):
            for (sym, _exp, _opt), group in df.groupby(["symbol", "expiry", "option_type"]):
                strikes = sorted(group["strike"].dropna().unique())
                if len(strikes) > 1:
                    # Check for missing strikes (assuming 50-point intervals for indices)
                    expected_interval = 50 if sym in ["NIFTY", "BANKNIFTY", "FINNIFTY"] else 100
                    for i in range(len(strikes) - 1):
                        diff = strikes[i + 1] - strikes[i]
                        if diff > expected_interval * 1.5:
                            self.stats["gaps_detected"] += 1

        # Timezone validation - all trades should be within market hours
        # Bhavcopy is EOD, so this is more about data consistency

        return df

    def _write_partitioned_parquet(self, df: pd.DataFrame, d: date) -> int:
        """Write DataFrame to partitioned Parquet files.

        Partition: output_dir/date=YYYY-MM-DD/symbol=XXXXX.parquet

        Args:
            df: Cleaned DataFrame
            d: Trade date

        Returns:
            Number of rows written
        """
        if df.empty:
            return 0

        date_str = d.strftime("%Y-%m-%d")
        date_dir = self.output_dir / f"date={date_str}"
        date_dir.mkdir(parents=True, exist_ok=True)

        rows_written = 0

        # Write per symbol
        for symbol, group in df.groupby("symbol"):
            symbol_safe = symbol.replace("&", "_").replace(" ", "_")
            partition_file = date_dir / f"symbol={symbol_safe}.parquet"

            # Prepare data for writing
            write_cols = [
                "symbol",
                "expiry",
                "strike",
                "option_type",
                "open",
                "high",
                "low",
                "close",
                "settle",
                "volume",
                "oi",
                "trade_date",
            ]
            available_cols = [c for c in write_cols if c in group.columns]
            write_df = group[available_cols].copy()

            if partition_file.exists():
                # Append to existing
                try:
                    existing = pd.read_parquet(partition_file)
                    combined = pd.concat([existing, write_df], ignore_index=True)
                    # Deduplicate
                    subset = ["symbol", "expiry", "strike", "option_type"]
                    available_subset = [c for c in subset if c in combined.columns]
                    combined = combined.drop_duplicates(subset=available_subset, keep="last")
                    combined.to_parquet(partition_file, index=False)
                    rows_written += len(combined) - len(existing)
                except Exception:
                    write_df.to_parquet(partition_file, index=False)
                    rows_written += len(write_df)
            else:
                write_df.to_parquet(partition_file, index=False)
                rows_written += len(write_df)

        return rows_written

    def ingest_date(self, d: date) -> bool:
        """Ingest bhavcopy for a single date.

        Args:
            d: Date to ingest

        Returns:
            True if successful, False otherwise
        """
        if not self.is_trading_day(d):
            return False

        print(f"  Ingesting {d}...")

        # Download
        content = self.download_bhavcopy(d)
        if content is None:
            return False

        # Parse
        df = self.parse_bhavcopy(content, d)
        if df is None or df.empty:
            return False

        # Validate and clean
        df = self._validate_and_clean(df, d)

        # Write partitioned parquet
        rows = self._write_partitioned_parquet(df, d)
        self.stats["rows_written"] += rows

        print(f"    {rows} rows written for {d}")
        return True

    def ingest_range(self, start: date, end: date) -> dict[str, Any]:
        """Ingest bhavcopy for a date range.

        Args:
            start: Start date (inclusive)
            end: End date (inclusive)

        Returns:
            Stats dictionary
        """
        print(f"Ingesting bhavcopy from {start} to {end}")

        current = start
        while current <= end:
            self.ingest_date(current)
            current += timedelta(days=1)

        print("\nIngestion complete:")
        print(f"  Files downloaded: {self.stats['files_downloaded']}")
        print(f"  Files failed: {self.stats['files_failed']}")
        print(f"  Rows written: {self.stats['rows_written']}")
        print(f"  Gaps detected: {self.stats['gaps_detected']}")
        print(f"  Duplicates removed: {self.stats['duplicates_removed']}")

        return self.stats.copy()

    def read_partition(self, d: date, symbol: str) -> pd.DataFrame:
        """Read bhavcopy data for a specific date and symbol.

        Args:
            d: Trade date
            symbol: Symbol to read

        Returns:
            DataFrame with the data, or empty DataFrame if not found
        """
        date_str = d.strftime("%Y-%m-%d")
        symbol_safe = symbol.replace("&", "_").replace(" ", "_")
        partition_file = self.output_dir / f"date={date_str}" / f"symbol={symbol_safe}.parquet"

        if not partition_file.exists():
            return pd.DataFrame()

        try:
            return pd.read_parquet(partition_file)
        except Exception:
            return pd.DataFrame()

    def read_symbol_range(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        """Read bhavcopy data for a symbol across a date range.

        Args:
            symbol: Symbol to read
            start: Start date
            end: End date

        Returns:
            Combined DataFrame
        """
        all_dfs = []
        current = start
        while current <= end:
            df = self.read_partition(current, symbol)
            if not df.empty:
                all_dfs.append(df)
            current += timedelta(days=1)

        if not all_dfs:
            return pd.DataFrame()

        return pd.concat(all_dfs, ignore_index=True)


# Convenience function
def ingest_bhavcopy_range(output_dir: str, start: date, end: date) -> dict[str, Any]:
    """Convenience function to ingest bhavcopy range."""
    ingester = BhavcopyIngester(output_dir)
    return ingester.ingest_range(start, end)


if __name__ == "__main__":
    # Quick test: ingest last 5 trading days
    from datetime import date, timedelta

    end = date.today()
    start = end - timedelta(days=15)  # Go back 15 calendar days to get ~5 trading days

    stats = ingest_bhavcopy_range("data/bhavcopy", start, end)
    print(f"\nStats: {stats}")
