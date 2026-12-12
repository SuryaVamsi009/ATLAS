"""Quant package for ATLAS - data, features, strategies, and backtesting.

Modules:
- data: Loader interface with swappable sources (yfinance, Fyers) and 1-minute
  collector for Nifty 50 with gap/duplicate/timezone checks
- features: Pure functions on bars (RSI, EMA, ATR, VWAP, opening range, gap)
- strategies: Each strategy emits Signal(symbol, direction, conviction, horizon, stop_distance)
- bhavcopy: NSE F&O bhavcopy ingestion with 2024 format handling
- option_chain: Background option chain snapshot collector
- fyers_loader: Fyers API loader for live/historical data
- reference_data: Versioned contracts, charges, holidays, events, F&O ban list
- cost_model: Indian charges, slippage, double-cost check
- storage: Parquet partitions + SQLite registry (ideas, runs, trades, orders, fills)
- symbol_mapper: Unified broker symbol mapping (Upstox + Fyers)
- rate_limiter: Token-bucket rate limiters per broker
- upstox_recorder: Upstox WebSocket recorder for live bid/ask/Greeks
- daily_routine: Runbook daily routine scheduler
- strategy_spec: Playbook §6.1 StrategySpec dataclass
- backtest: Engine, validation, Optopsy cross-check
"""

from __future__ import annotations

__version__ = "0.2.0"

# Re-export key classes for convenience
from atlas.quant.bhavcopy import BhavcopyIngester, ingest_bhavcopy_range
from atlas.quant.cost_model import CostModel, CostResult, calculate_costs, double_cost_check
from atlas.quant.daily_routine import DailyRoutine, run_scheduler
from atlas.quant.data import DataLoader, ParquetCollector, YFinanceLoader
from atlas.quant.features import atr, compute_all_features, ema, gap, opening_range, rsi, vwap
from atlas.quant.fyers_loader import FyersLoader, load_fyers_bars
from atlas.quant.option_chain import OptionChainCollector, collect_once
from atlas.quant.rate_limiter import RateLimitConfig, TokenBucket, fyers_limits, upstox_limits
from atlas.quant.reference_data import (
    ChargeConfig,
    Holiday,
    ReferenceDataManager,
    get_reference_manager,
)
from atlas.quant.storage import StorageManager, get_storage, init_storage
from atlas.quant.strategies import (
    DebitSpreadStrategy,
    GapFadeStrategy,
    ORBStrategy,
    Signal,
    Strategy,
    VWAPReversionStrategy,
)
from atlas.quant.strategy_spec import (
    LegSpec,
    OptionType,
    OrderType,
    ProductType,
    StrategyFamily,
    StrategySpec,
    create_example_bull_call_spread,
)
from atlas.quant.symbol_mapper import SymbolMapper, UnifiedSymbol, build_daily_symbol_map
from atlas.quant.upstox_recorder import QuoteData, UpstoxAuth, UpstoxFeed, UpstoxRecorder

__all__ = [
    # Core data
    "DataLoader",
    "YFinanceLoader",
    "ParquetCollector",
    "FyersLoader",
    "load_fyers_bars",
    "BhavcopyIngester",
    "ingest_bhavcopy_range",
    "OptionChainCollector",
    "collect_once",
    "SymbolMapper",
    "UnifiedSymbol",
    "build_daily_symbol_map",
    # Features
    "rsi",
    "ema",
    "atr",
    "vwap",
    "opening_range",
    "gap",
    "compute_all_features",
    # Strategies
    "Signal",
    "Strategy",
    "ORBStrategy",
    "VWAPReversionStrategy",
    "GapFadeStrategy",
    "DebitSpreadStrategy",
    # Strategy Spec
    "StrategySpec",
    "LegSpec",
    "StrategyFamily",
    "OptionType",
    "OrderType",
    "ProductType",
    "create_example_bull_call_spread",
    # Reference & Costs
    "ReferenceDataManager",
    "ChargeConfig",
    "Holiday",
    "get_reference_manager",
    "CostModel",
    "CostResult",
    "calculate_costs",
    "double_cost_check",
    # Storage
    "StorageManager",
    "get_storage",
    "init_storage",
    # Rate limiting
    "TokenBucket",
    "RateLimitConfig",
    "upstox_limits",
    "fyers_limits",
    # Upstox
    "UpstoxAuth",
    "UpstoxFeed",
    "UpstoxRecorder",
    "QuoteData",
    # Daily routine
    "DailyRoutine",
    "run_scheduler",
]
