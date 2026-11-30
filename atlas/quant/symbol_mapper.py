"""Symbol Mapper for unified broker symbols.

Runbook Step 2: "Each morning, download both brokers' instrument files.
Build one table keyed by underlying, expiry, strike, call/put and lot size,
mapped to each broker's symbol. Everything else uses this key."
"""

from __future__ import annotations

import asyncio
import gzip
import io
import os
import warnings
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import pandas as pd

from atlas.quant.reference_data import get_reference_manager

warnings.filterwarnings("ignore", category=FutureWarning)


@dataclass
class UnifiedSymbol:
    """Unified symbol key across brokers."""
    underlying: str          # e.g., "NIFTY", "BANKNIFTY"
    expiry: date             # Expiry date
    strike: float            # Strike price
    option_type: str         # "CE" or "PE"
    lot_size: int            # Lot size
    
    # Broker-specific symbols
    upstox_symbol: str = ""   # Upstox instrument key
    fyers_symbol: str = ""    # Fyers symbol (e.g., "NSE:NIFTY26D0125350CE")
    
    def key(self) -> tuple:
        """Unique key for this contract."""
        return (self.underlying, self.expiry, self.strike, self.option_type)


class SymbolMapper:
    """Maps unified symbols to broker-specific symbols."""
    
    def __init__(self, cache_dir: str = "data/symbol_maps"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        self._map: dict[tuple, UnifiedSymbol] = {}
        self._upstox_to_unified: dict[str, tuple] = {}
        self._fyers_to_unified: dict[str, tuple] = {}
        
        self.ref_manager = get_reference_manager()
    
    def load_upstox_instruments(self, url: str | None = None) -> pd.DataFrame:
        """Download and parse Upstox instrument file."""
        if url is None:
            # Upstox instrument file URL (changes occasionally)
            url = "https://api.upstox.com/v2/option/instrument"
        
        headers = {"Accept": "application/json"}
        req = Request(url, headers=headers)
        
        with urlopen(req, timeout=30) as resp:
            data = resp.read().decode("utf-8")
        
        # Upstox returns JSON with instrument list
        import json
        instruments = json.loads(data)
        df = pd.DataFrame(instruments)
        return df
    
    def load_fyers_instruments(self, url: str | None = None) -> pd.DataFrame:
        """Download and parse Fyers instrument file."""
        if url is None:
            url = "https://public.fyers.in/sym_details/NSE_FO.csv"
        
        # Fyers provides CSV (sometimes gzipped)
        req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        
        with urlopen(req, timeout=30) as resp:
            content = resp.read()
        
        # Try gzip decompression
        try:
            content = gzip.decompress(content)
        except:
            pass  # Not gzipped
        
        df = pd.read_csv(io.StringIO(content.decode("utf-8")))
        return df
    
    def build_map(self, upstox_df: pd.DataFrame, fyers_df: pd.DataFrame) -> None:
        """Build unified symbol map from both broker DataFrames."""
        self._map.clear()
        self._upstox_to_unified.clear()
        self._fyers_to_unified.clear()
        
        # Process Upstox instruments
        for _, row in upstox_df.iterrows():
            try:
                unified = self._parse_upstox_row(row)
                if unified and unified.upstox_symbol:
                    key = unified.key()
                    if key not in self._map:
                        self._map[key] = unified
                    else:
                        self._map[key].upstox_symbol = unified.upstox_symbol
                    self._upstox_to_unified[unified.upstox_symbol] = key
            except Exception:
                continue
        
        # Process Fyers instruments
        for _, row in fyers_df.iterrows():
            try:
                unified = self._parse_fyers_row(row)
                if unified and unified.fyers_symbol:
                    key = unified.key()
                    if key not in self._map:
                        self._map[key] = unified
                    else:
                        self._map[key].fyers_symbol = unified.fyers_symbol
                    self._fyers_to_unified[unified.fyers_symbol] = key
            except Exception:
                continue
        
        print(f"Built symbol map: {len(self._map)} unified contracts")
        print(f"  Upstox mapped: {len(self._upstox_to_unified)}")
        print(f"  Fyers mapped: {len(self._fyers_to_unified)}")
    
    def _parse_upstox_row(self, row: pd.Series) -> UnifiedSymbol | None:
        """Parse Upstox instrument row into UnifiedSymbol."""
        # Upstox columns (example): instrument_key, trading_symbol, name, exchange, 
        # instrument_type, segment, lot_size, tick_size, expiry, strike, option_type
        
        trading_symbol = str(row.get("trading_symbol", ""))
        instrument_key = str(row.get("instrument_key", ""))
        exchange = str(row.get("exchange", "NSE"))
        instrument_type = str(row.get("instrument_type", ""))
        segment = str(row.get("segment", ""))
        
        # Skip non-F&O
        if "OPT" not in instrument_type and "FUT" not in instrument_type:
            return None
        if segment not in ["NSE_FO", "NFO"]:
            return None
        
        # Parse expiry
        expiry_str = str(row.get("expiry", ""))
        if not expiry_str:
            return None
        try:
            expiry = datetime.strptime(expiry_str, "%Y-%m-%d").date()
        except:
            return None
        
        # Parse strike
        try:
            strike = float(row.get("strike", 0))
        except:
            strike = 0.0
        
        # Parse option type
        option_type = str(row.get("option_type", "")).upper()
        if option_type not in ["CE", "PE"]:
            return None
        
        # Parse lot size
        try:
            lot_size = int(row.get("lot_size", 0))
        except:
            lot_size = 0
        
        # Determine underlying from trading symbol
        underlying = self._extract_underlying(trading_symbol, instrument_type)
        
        return UnifiedSymbol(
            underlying=underlying,
            expiry=expiry,
            strike=strike,
            option_type=option_type,
            lot_size=lot_size,
            upstox_symbol=instrument_key,
            fyers_symbol="",
        )
    
    def _parse_fyers_row(self, row: pd.Series) -> UnifiedSymbol | None:
        """Parse Fyers instrument row into UnifiedSymbol."""
        # Fyers CSV columns: fyToken, symbol, description, exchange, 
        # instrument_type, segment, lot_size, tick_size, expiry, strike, option_type
        
        symbol = str(row.get("symbol", ""))
        fy_token = str(row.get("fyToken", ""))
        exchange = str(row.get("exchange", "NSE"))
        instrument_type = str(row.get("instrument_type", ""))
        segment = str(row.get("segment", ""))
        
        if "OPT" not in instrument_type and "FUT" not in instrument_type:
            return None
        if segment not in ["NSE_FO", "NFO"]:
            return None
        
        # Parse expiry
        expiry_str = str(row.get("expiry", ""))
        if not expiry_str:
            return None
        try:
            # Fyers format: DD-MM-YYYY or YYYY-MM-DD
            if "-" in expiry_str and len(expiry_str) == 10:
                expiry = datetime.strptime(expiry_str, "%Y-%m-%d").date()
            else:
                expiry = datetime.strptime(expiry_str, "%d-%m-%Y").date()
        except:
            return None
        
        # Parse strike
        try:
            strike = float(row.get("strike", 0))
        except:
            strike = 0.0
        
        # Parse option type
        option_type = str(row.get("option_type", "")).upper()
        if option_type not in ["CE", "PE"]:
            return None
        
        # Parse lot size
        try:
            lot_size = int(row.get("lot_size", 0))
        except:
            lot_size = 0
        
        # Fyers symbol format: NSE:NIFTY26D0125350CE
        fyers_symbol = symbol
        
        underlying = self._extract_underlying(symbol, instrument_type)
        
        return UnifiedSymbol(
            underlying=underlying,
            expiry=expiry,
            strike=strike,
            option_type=option_type,
            lot_size=lot_size,
            upstox_symbol="",
            fyers_symbol=fyers_symbol,
        )
    
    def _extract_underlying(self, symbol: str, instrument_type: str) -> str:
        """Extract underlying from symbol."""
        # NIFTY26D0125350CE -> NIFTY
        # BANKNIFTY26D0152000PE -> BANKNIFTY
        for underlying in ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"]:
            if symbol.startswith(underlying):
                return underlying
        
        # Stock options: RELIANCE26JAN2500CE -> RELIANCE
        # Try to find known underlyings
        known = ["RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", 
                 "HINDUNILVR", "ITC", "SBIN", "BHARTIARTL", "KOTAKBANK"]
        for u in known:
            if symbol.startswith(u):
                return u
        
        return "UNKNOWN"
    
    def get_by_upstox(self, upstox_symbol: str) -> UnifiedSymbol | None:
        """Get unified symbol by Upstox symbol."""
        key = self._upstox_to_unified.get(upstox_symbol)
        if key:
            return self._map.get(key)
        return None
    
    def get_by_fyers(self, fyers_symbol: str) -> UnifiedSymbol | None:
        """Get unified symbol by Fyers symbol."""
        key = self._fyers_to_unified.get(fyers_symbol)
        if key:
            return self._map.get(key)
        return None
    
    def get_by_key(self, underlying: str, expiry: date, strike: float, option_type: str) -> UnifiedSymbol | None:
        """Get unified symbol by components."""
        key = (underlying, expiry, strike, option_type.upper())
        return self._map.get(key)
    
    def get_options_for_underlying(self, underlying: str, expiry: date | None = None) -> list[UnifiedSymbol]:
        """Get all option contracts for an underlying (optionally filtered by expiry)."""
        results = []
        for sym in self._map.values():
            if sym.underlying == underlying:
                if expiry is None or sym.expiry == expiry:
                    results.append(sym)
        return results
    
    def save_cache(self, date_str: str | None = None) -> None:
        """Save symbol map to cache."""
        if date_str is None:
            date_str = date.today().isoformat()
        
        cache_file = self.cache_dir / f"symbol_map_{date_str}.parquet"
        
        # Convert to DataFrame
        data = []
        for sym in self._map.values():
            data.append({
                "underlying": sym.underlying,
                "expiry": sym.expiry.isoformat(),
                "strike": sym.strike,
                "option_type": sym.option_type,
                "lot_size": sym.lot_size,
                "upstox_symbol": sym.upstox_symbol,
                "fyers_symbol": sym.fyers_symbol,
            })
        
        df = pd.DataFrame(data)
        df.to_parquet(cache_file, index=False)
        print(f"Saved symbol map to {cache_file}")
    
    def load_cache(self, date_str: str | None = None) -> bool:
        """Load symbol map from cache."""
        if date_str is None:
            date_str = date.today().isoformat()
        
        cache_file = self.cache_dir / f"symbol_map_{date_str}.parquet"
        if not cache_file.exists():
            return False
        
        try:
            df = pd.read_parquet(cache_file)
            self._map.clear()
            self._upstox_to_unified.clear()
            self._fyers_to_unified.clear()
            
            for _, row in df.iterrows():
                sym = UnifiedSymbol(
                    underlying=row["underlying"],
                    expiry=date.fromisoformat(row["expiry"]),
                    strike=row["strike"],
                    option_type=row["option_type"],
                    lot_size=row["lot_size"],
                    upstox_symbol=row["upstox_symbol"],
                    fyers_symbol=row["fyers_symbol"],
                )
                key = sym.key()
                self._map[key] = sym
                if sym.upstox_symbol:
                    self._upstox_to_unified[sym.upstox_symbol] = key
                if sym.fyers_symbol:
                    self._fyers_to_unified[sym.fyers_symbol] = key
            
            print(f"Loaded symbol map from cache: {len(self._map)} contracts")
            return True
        except Exception as e:
            print(f"Failed to load symbol map cache: {e}")
            return False


async def build_daily_symbol_map() -> SymbolMapper:
    """Build symbol map for the current trading day."""
    mapper = SymbolMapper()
    
    # Try to load from cache first
    if mapper.load_cache():
        return mapper
    
    # Download instrument files
    print("Downloading instrument files...")
    
    # Run in thread pool to avoid blocking
    loop = asyncio.get_event_loop()
    
    upstox_df = await loop.run_in_executor(None, mapper.load_upstox_instruments)
    fyers_df = await loop.run_in_executor(None, mapper.load_fyers_instruments)
    
    print(f"Upstox instruments: {len(upstox_df)}")
    print(f"Fyers instruments: {len(fyers_df)}")
    
    # Build map
    mapper.build_map(upstox_df, fyers_df)
    
    # Save cache
    mapper.save_cache()
    
    return mapper


if __name__ == "__main__":
    # Quick test
    mapper = SymbolMapper()
    
    # Test with mock data
    mock_upstox = pd.DataFrame([{
        "instrument_key": "NSE_FO|12345",
        "trading_symbol": "NIFTY26DEC25000CE",
        "exchange": "NSE",
        "instrument_type": "OPTIDX",
        "segment": "NSE_FO",
        "lot_size": 65,
        "expiry": "2026-12-29",
        "strike": 25000,
        "option_type": "CE",
    }])
    
    mock_fyers = pd.DataFrame([{
        "fyToken": "12345",
        "symbol": "NSE:NIFTY26DEC25000CE",
        "exchange": "NSE",
        "instrument_type": "OPTIDX",
        "segment": "NSE_FO",
        "lot_size": 65,
        "expiry": "29-12-2026",
        "strike": 25000,
        "option_type": "CE",
    }])
    
    mapper.build_map(mock_upstox, mock_fyers)
    
    # Test lookups
    sym = mapper.get_by_upstox("NSE_FO|12345")
    print(f"Upstox lookup: {sym}")
    
    sym = mapper.get_by_fyers("NSE:NIFTY26DEC25000CE")
    print(f"Fyers lookup: {sym}")
    
    sym = mapper.get_by_key("NIFTY", date(2026, 12, 29), 25000, "CE")
    print(f"Key lookup: {sym}")