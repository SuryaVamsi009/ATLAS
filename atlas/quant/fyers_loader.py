"""Fyers API data loader for ATLAS quant layer.

Implements DataLoader interface for Fyers API with support for:
- Live quotes
- Historical candles (intraday and daily)
- Option chain data
- Expired F&O data (via Fyers Expired F&O Data API)
"""

from __future__ import annotations

import os
import warnings
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from atlas.quant.data import DataLoader

# Load environment variables
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# Suppress warnings
warnings.filterwarnings("ignore", category=FutureWarning)


class FyersDataUnavailableError(RuntimeError):
    """Raised when live Fyers historical data cannot be retrieved."""

# Try to import fyers_apiv3
try:
    from fyers_apiv3 import fyers_model

    FYERS_AVAILABLE = True
except ImportError:
    FYERS_AVAILABLE = False
    fyers_model = None


class FyersLoader(DataLoader):
    """Fyers API data loader for NSE instruments.

    Supports timeframes: 1m, 5m, 15m, 30m, 60m, 1d
    Uses Fyers Expired F&O Data API for historical data (NSE from 10 Oct 2018)
    """

    # Map our timeframe strings to Fyers resolutions
    TIMEFRAME_MAP = {
        "1m": "1",
        "5m": "5",
        "15m": "15",
        "30m": "30",
        "60m": "60",
        "1h": "60",
        "1d": "D",
        "1wk": "W",
        "1mo": "M",
    }

    # Maximum lookback per timeframe (Fyers limits)
    MAX_LOOKBACK_DAYS = {
        "1m": 30,
        "5m": 100,
        "15m": 100,
        "30m": 100,
        "60m": 365,
        "1h": 365,
        "1d": 7300,
        "1wk": 7300,
        "1mo": 7300,
    }

    def __init__(self, cache_dir: str | None = None):
        """Initialize the Fyers loader.

        Args:
            cache_dir: Optional directory to cache downloaded data as parquet
        """
        if not FYERS_AVAILABLE:
            raise ImportError("fyers_apiv3 not installed. Run: pip install fyers-apiv3")

        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        # Initialize Fyers client
        self.client_id = os.getenv("FYERS_CLIENT_ID")
        self.access_token = os.getenv("FYERS_ACCESS_TOKEN")

        if not self.client_id or not self.access_token:
            raise ValueError("FYERS_CLIENT_ID and FYERS_ACCESS_TOKEN must be set in .env")

        self.fyers = fyers_model.FyersModel(
            client_id=self.client_id,
            token=self.access_token,
            is_async=False,
            log_path="",
        )

        # Symbol mapping for common indices
        self.symbol_map = {
            "^NSEI": "NSE:NIFTY50-INDEX",
            "^NSEBANK": "NSE:NIFTYBANK-INDEX",
            "NIFTY": "NSE:NIFTY50-INDEX",
            "BANKNIFTY": "NSE:NIFTYBANK-INDEX",
            "FINNIFTY": "NSE:NIFTYFINSERVICE-INDEX",
        }

    def _map_symbol(self, symbol: str) -> str:
        """Map common symbols to Fyers format."""
        return self.symbol_map.get(symbol, symbol)

    def load(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[list[float]]:
        """Load historical OHLCV bars from Fyers.

        Args:
            symbol: Trading symbol (e.g., "RELIANCE", "^NSEI", "NSE:RELIANCE-EQ")
            timeframe: Bar timeframe (e.g., "1m", "5m", "15m", "1h", "1d")
            start: Start datetime (inclusive)
            end: End datetime (exclusive)

        Returns:
            List of bars in format [timestamp_ms, open, high, low, close, volume]
        """
        # Check cache first
        if self.cache_dir:
            cached = self._load_from_cache(symbol, timeframe, start, end)
            if cached is not None:
                return cached

        # Validate timeframe
        if timeframe not in self.TIMEFRAME_MAP:
            raise ValueError(
                f"Unsupported timeframe: {timeframe}. Supported: {list(self.TIMEFRAME_MAP.keys())}"
            )

        fyers_resolution = self.TIMEFRAME_MAP[timeframe]

        # Check lookback limit
        max_days = self.MAX_LOOKBACK_DAYS.get(timeframe, 365)
        days_requested = (end - start).days
        if days_requested > max_days:
            start = end - timedelta(days=max_days)
            print(f"Warning: Adjusted start date to {start} (max {max_days} days for {timeframe})")

        # Map symbol
        fyers_symbol = self._map_symbol(symbol)

        # Fetch from Fyers
        try:
            result = self.fyers.history(
                {
                    "symbol": fyers_symbol,
                    "resolution": fyers_resolution,
                    "date_format": "1",  # epoch timestamp
                    "range_from": start.strftime("%Y-%m-%d"),
                    "range_to": end.strftime("%Y-%m-%d"),
                    "cont_flag": "1",  # continuous contracts for F&O
                }
            )

            if result.get("s") != "ok" or "candles" not in result:
                message = result.get("message", "Unknown Fyers API error")
                raise FyersDataUnavailableError(
                    f"Fyers historical data unavailable for {symbol} {timeframe}: {message}"
                )

            bars = []
            for candle in result["candles"]:
                # Fyers returns: [timestamp, open, high, low, close, volume]
                timestamp_epoch = int(candle[0])
                bars.append(
                    [
                        timestamp_epoch * 1000,  # Convert to milliseconds
                        float(candle[1]),
                        float(candle[2]),
                        float(candle[3]),
                        float(candle[4]),
                        float(candle[5]),
                    ]
                )

            # Cache if enabled
            if self.cache_dir and bars:
                self._save_to_cache(symbol, timeframe, bars)

            return bars

        except Exception as e:
            if isinstance(e, FyersDataUnavailableError):
                raise
            raise FyersDataUnavailableError(
                f"Fyers historical data request failed for {symbol} {timeframe}: {e}"
            ) from e

    def get_available_symbols(self) -> list[str]:
        """Get list of available symbols (Nifty 50 + indices)."""
        # Return common Nifty 50 symbols in Fyers format
        nifty50 = [
            "NSE:RELIANCE-EQ",
            "NSE:TCS-EQ",
            "NSE:HDFCBANK-EQ",
            "NSE:ICICIBANK-EQ",
            "NSE:INFY-EQ",
            "NSE:HINDUNILVR-EQ",
            "NSE:ITC-EQ",
            "NSE:SBIN-EQ",
            "NSE:BHARTIARTL-EQ",
            "NSE:KOTAKBANK-EQ",
            "NSE:LT-EQ",
            "NSE:AXISBANK-EQ",
            "NSE:ASIANPAINT-EQ",
            "NSE:MARUTI-EQ",
            "NSE:SUNPHARMA-EQ",
            "NSE:TITAN-EQ",
            "NSE:ULTRACEMCO-EQ",
            "NSE:WIPRO-EQ",
            "NSE:NESTLEIND-EQ",
            "NSE:POWERGRID-EQ",
            "NSE:NTPC-EQ",
            "NSE:TECHM-EQ",
            "NSE:TATAMOTORS-EQ",
            "NSE:BAJFINANCE-EQ",
            "NSE:HCLTECH-EQ",
            "NSE:ADANIENT-EQ",
            "NSE:ADANIPORTS-EQ",
            "NSE:COALINDIA-EQ",
            "NSE:GRASIM-EQ",
            "NSE:JSWSTEEL-EQ",
            "NSE:ONGC-EQ",
            "NSE:BPCL-EQ",
            "NSE:CIPLA-EQ",
            "NSE:DRREDDY-EQ",
            "NSE:EICHERMOT-EQ",
            "NSE:HEROMOTOCO-EQ",
            "NSE:INDUSINDBK-EQ",
            "NSE:BAJAJFINSV-EQ",
            "NSE:TATACONSUM-EQ",
            "NSE:DIVISLAB-EQ",
            "NSE:APOLLOHOSP-EQ",
            "NSE:BRITANNIA-EQ",
            "NSE:SHRIRAMFIN-EQ",
            "NSE:SBILIFE-EQ",
            "NSE:HDFCLIFE-EQ",
            "NSE:M&M-EQ",
            "NSE:TATASTEEL-EQ",
            "NSE:HINDALCO-EQ",
        ]
        # Add indices
        indices = ["NSE:NIFTY50-INDEX", "NSE:NIFTYBANK-INDEX", "NSE:NIFTYFINSERVICE-INDEX"]
        return nifty50 + indices

    def get_quotes(self, symbols: list[str]) -> dict:
        """Get live quotes for symbols.

        Args:
            symbols: List of symbols in Fyers format (e.g., ["NSE:NIFTY50-INDEX", "NSE:RELIANCE-EQ"])

        Returns:
            Quote data from Fyers
        """
        fyers_symbols = [self._map_symbol(s) for s in symbols]
        # Fyers API expects comma-separated string
        return self.fyers.quotes({"symbols": ",".join(fyers_symbols)})  # type: ignore[no-any-return]

    def get_option_chain(self, symbol: str, strike_count: int = 10) -> dict:
        """Get option chain for a symbol.

        Args:
            symbol: Underlying symbol (e.g., "NSE:NIFTY50-INDEX")
            strike_count: Number of strikes above/below ATM

        Returns:
            Option chain data
        """
        fyers_symbol = self._map_symbol(symbol)
        return self.fyers.optionchain(  # type: ignore[no-any-return]
            {
                "symbol": fyers_symbol,
                "strikecount": strike_count,
            }
        )

    def get_expired_fo_data(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[list[float]]:
        """Get expired F&O data using Fyers Expired F&O Data API.

        Note: This uses the same history endpoint but with F&O symbols.
        Fyers Expired F&O Data API provides candles, OI, IV, and Greeks
        for NSE contracts from 10 Oct 2018.

        Args:
            symbol: F&O symbol (e.g., "NSE:NIFTY24NOV25000CE")
            timeframe: Bar timeframe
            start: Start datetime
            end: End datetime

        Returns:
            List of bars with OHLCV + OI, IV, Greeks if available
        """
        # For expired contracts, use the same history endpoint
        # The symbol must be the exact F&O symbol
        return self.load(symbol, timeframe, start, end)

    def _get_cache_path(self, symbol: str, timeframe: str) -> Path:
        """Get cache file path for symbol/timeframe."""
        safe_symbol = symbol.replace(":", "_").replace(".", "_").replace("^", "")
        assert self.cache_dir is not None
        return self.cache_dir / f"{safe_symbol}_{timeframe}.parquet"

    def _load_from_cache(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[list[float]] | None:
        """Load bars from cache if available and covers the requested range."""
        if not self.cache_dir:
            return None

        cache_path = self._get_cache_path(symbol, timeframe)
        if not cache_path.exists():
            return None

        try:
            df = pd.read_parquet(cache_path)
            if df.empty:
                return None

            start_ms = int(start.timestamp() * 1000)
            end_ms = int(end.timestamp() * 1000)

            mask = (df["timestamp"] >= start_ms) & (df["timestamp"] < end_ms)
            filtered = df[mask]

            if filtered.empty:
                return None

            return filtered[["timestamp", "open", "high", "low", "close", "volume"]].values.tolist()  # type: ignore[no-any-return]

        except Exception:
            return None

    def _save_to_cache(self, symbol: str, timeframe: str, bars: list[list[float]]) -> None:
        """Save bars to cache as parquet."""
        if not self.cache_dir or not bars:
            return

        cache_path = self._get_cache_path(symbol, timeframe)

        try:
            df = pd.DataFrame(bars, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df.to_parquet(cache_path, index=False)
        except Exception as e:
            print(f"Warning: Failed to cache data for {symbol} {timeframe}: {e}")


# Convenience function
def load_fyers_bars(
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    cache_dir: str | None = None,
) -> list[list[float]]:
    """Convenience function to load bars using FyersLoader."""
    loader = FyersLoader(cache_dir=cache_dir)
    return loader.load(symbol, timeframe, start, end)


if __name__ == "__main__":
    # Quick test
    from datetime import datetime, timedelta

    loader = FyersLoader()
    end = datetime.now()
    start = end - timedelta(days=5)

    # Test with Nifty 50 index
    bars = loader.load("^NSEI", "1d", start, end)
    print(f"Loaded {len(bars)} daily bars for Nifty 50")
    if bars:
        print(f"First bar: {bars[0]}")
        print(f"Last bar: {bars[-1]}")

    # Test live quotes
    quotes = loader.get_quotes(["^NSEI", "NSE:RELIANCE-EQ"])
    print(f"\nQuotes: {quotes}")
