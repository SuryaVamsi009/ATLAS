"""Daily Routine Scheduler for Runbook.

Runbook Daily Routine (IST):
- 08:30: refresh instrument files and log in
- 09:15 to 15:30: recorder runs
- 15:45: flush, then check row counts per contract
- 16:30: bhavcopy download and conversion
- Night: Fyers backfill slice, then backup
"""

from __future__ import annotations

import asyncio
import warnings
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from atlas.quant.bhavcopy import BhavcopyIngester, ingest_bhavcopy_range
from atlas.quant.fyers_loader import FyersLoader
from atlas.quant.option_chain import OptionChainCollector, collect_once
from atlas.quant.reference_data import get_reference_manager
from atlas.quant.symbol_mapper import SymbolMapper, build_daily_symbol_map
from atlas.quant.storage import get_storage
from atlas.quant.upstox_recorder import UpstoxAuth, UpstoxRecorder

warnings.filterwarnings("ignore", category=FutureWarning)

IST = ZoneInfo("Asia/Kolkata")


class DailyRoutine:
    """Manages the daily routine per runbook."""
    
    def __init__(
        self,
        base_dir: str = "data",
        upstox_auth: Any = None,
        symbol_mapper: SymbolMapper | None = None,
    ):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        self.upstox_auth = upstox_auth
        self.symbol_mapper = symbol_mapper
        
        # Components
        self.fyers = FyersLoader()
        self.bhavcopy = BhavcopyIngester(str(self.base_dir / "bhavcopy"))
        self.option_chain = OptionChainCollector(str(self.base_dir / "option_chains"))
        self.storage = get_storage(str(self.base_dir))
        self.ref_manager = get_reference_manager()
        
        # Upstox recorder (optional)
        self.upstox_recorder: UpstoxRecorder | None = None
        if upstox_auth and symbol_mapper:
            self.upstox_recorder = UpstoxRecorder(upstox_auth, symbol_mapper, str(self.base_dir / "upstox_feed"))
        
        # State
        self.current_date: date | None = None
        self.is_running = False
    
    async def run_morning_prep(self) -> bool:
        """08:30 IST: Refresh instrument files and log in."""
        print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Starting morning prep...")
        self.current_date = datetime.now(IST).date()
        
        # 1. Build symbol map for today
        print("  Building symbol map...")
        self.symbol_mapper = await build_daily_symbol_map()
        
        # 2. Update F&O ban list (would fetch from NSE)
        # self.ref_manager.update_fo_ban_list(ban_list)
        
        # 3. Refresh Upstox token if needed
        if self.upstox_recorder and self.upstox_recorder.feed.auth:
            if not self.upstox_recorder.feed.auth.access_token:
                print("  Upstox token missing - run OAuth flow")
                return False
        
        # 4. Verify Fyers connection
        try:
            quotes = self.fyers.get_quotes(["^NSEI"])
            if quotes.get("s") == "ok":
                print("  Fyers connection verified")
            else:
                print("  Fyers connection issue")
        except Exception as e:
            print(f"  Fyers check failed: {e}")
        
        print("  Morning prep complete")
        return True
    
    async def run_market_recorder(self) -> None:
        """09:15-15:30 IST: Run Upstox recorder."""
        if not self.upstox_recorder:
            print("Upstox recorder not configured, skipping market recording")
            return
        
        print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Starting market recorder...")
        
        # Run until market close or stop
        await self.upstox_recorder.start_market_hours()
        
        print("Market recorder stopped")
    
    async def run_afternoon_wrapup(self) -> bool:
        """15:45 IST: Flush buffers, check row counts."""
        print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Starting afternoon wrapup...")
        
        # 1. Flush Upstox buffer
        if self.upstox_recorder:
            await self.upstox_recorder.feed._flush_buffer()
            stats = self.upstox_recorder.feed.get_stats()
            print(f"  Upstox stats: {stats}")
        
        # 2. Flush option chain collector
        self.option_chain.collect_snapshot()  # Final snapshot
        
        # 3. Check row counts per contract
        await self._verify_row_counts()
        
        # 4. Save symbol map cache
        if self.symbol_mapper:
            self.symbol_mapper.save_cache()
        
        print("Afternoon wrapup complete")
        return True
    
    async def _verify_row_counts(self) -> None:
        """Verify row counts per contract."""
        print("  Verifying row counts...")
        
        # Check Upstox feed
        upstox_dir = self.base_dir / "upstox_feed"
        if upstox_dir.exists():
            for date_dir in upstox_dir.glob("date=*"):
                for underlying_dir in date_dir.glob("underlying=*"):
                    files = list(underlying_dir.glob("*.parquet"))
                    total_rows = sum(pd.read_parquet(f).shape[0] for f in files)
                    print(f"    {date_dir.name} {underlying_dir.name}: {len(files)} files, {total_rows} rows")
        
        # Check option chains
        oc_dir = self.base_dir / "option_chains"
        if oc_dir.exists():
            for date_dir in oc_dir.glob("date=*"):
                for expiry_dir in date_dir.glob("expiry=*"):
                    files = list(expiry_dir.glob("strike=*.parquet"))
                    total_rows = sum(pd.read_parquet(f).shape[0] for f in files)
                    print(f"    {date_dir.name} {expiry_dir.name}: {len(files)} strikes, {total_rows} rows")
    
    async def run_bhavcopy_download(self) -> bool:
        """16:30 IST: Download and convert bhavcopy."""
        print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Downloading bhavcopy...")
        
        # Download for today (previous trading day)
        target_date = self.current_date or date.today()
        if self.ref_manager.is_trading_day(target_date):
            stats = self.bhavcopy.ingest_date(target_date)
            if stats:
                print(f"  Bhavcopy ingested for {target_date}")
                return True
        
        print("  Bhavcopy not needed (non-trading day)")
        return True
    
    async def run_night_backfill(self) -> bool:
        """Night: Fyers backfill slice, then backup."""
        print(f"[{datetime.now(IST).strftime('%H:%M:%S')}] Starting night backfill...")
        
        # Fyers backfill: run a slice (respecting 10 intraday calls/day limit)
        # This would be implemented as a slow job over several days
        await self._run_fyers_backfill_slice()
        
        # Backup (copy to off-machine storage)
        await self._backup_data()
        
        return True
    
    async def _run_fyers_backfill_slice(self) -> None:
        """Run a slice of Fyers historical backfill."""
        print("  Running Fyers backfill slice...")
        
        # Get expiries and symbols to backfill
        # Prioritize most valuable contracts
        # Respect 10 intraday calls/day limit
        
        # This is a placeholder - implement based on specific needs
        pass
    
    async def _backup_data(self) -> None:
        """Backup data to off-machine storage."""
        print("  Backing up data...")
        
        # This would use rsync, rclone, or similar to copy data
        # to off-machine storage (S3, GCS, remote server, etc.)
        # For now, just note it
        pass
    
    async def run_full_day(self) -> None:
        """Run the complete daily routine."""
        self.is_running = True
        
        try:
            # Morning prep
            await self.run_morning_prep()
            
            # Wait until market open (09:15)
            await self._wait_until(time(9, 15))
            
            # Market hours recording
            await self.run_market_recorder()
            
            # Afternoon wrapup
            await self.run_afternoon_wrapup()
            
            # Bhavcopy download
            await self.run_bhavcopy_download()
            
            # Night backfill
            await self.run_night_backfill()
            
        except Exception as e:
            print(f"Daily routine error: {e}")
        finally:
            self.is_running = False
    
    async def _wait_until(self, target_time: time) -> None:
        """Wait until target time today."""
        now = datetime.now(IST)
        target = datetime.combine(now.date(), target_time, tzinfo=IST)
        
        if now >= target:
            # Already past target time
            return
        
        wait_seconds = (target - now).total_seconds()
        print(f"Waiting {wait_seconds:.0f}s until {target_time} IST...")
        await asyncio.sleep(wait_seconds)


async def run_scheduler() -> None:
    """Run the daily routine scheduler continuously."""
    routine = DailyRoutine()
    
    while True:
        try:
            await routine.run_full_day()
        except Exception as e:
            print(f"Scheduler error: {e}")
        
        # Wait until next day 08:30
        now = datetime.now(IST)
        next_run = datetime.combine(now.date() + timedelta(days=1), time(8, 30), tzinfo=IST)
        wait_seconds = (next_run - now).total_seconds()
        
        if wait_seconds > 0:
            print(f"Sleeping until next run at {next_run} ({wait_seconds:.0f}s)")
            await asyncio.sleep(wait_seconds)


if __name__ == "__main__":
    # Run once for testing
    asyncio.run(DailyRoutine().run_morning_prep())