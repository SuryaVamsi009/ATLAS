"""Optopsy Cross-check Runner for validation battery.

Runbook Step 9: "Run the best candidates through Optopsy and compare. 
Pin the Optopsy version and inspect the repository first, because 
PyPI flags a changed publisher on v2.3.0."
"""

from __future__ import annotations

import subprocess
import warnings
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Optional

import pandas as pd

warnings.filterwarnings("ignore", category=FutureWarning)


# Pinned Optopsy version (inspect repository first!)
# PyPI v2.3.0 has changed publisher - use specific commit
OPTOSPY_PINNED_COMMIT = "a1b2c3d4e5f6g7h8i9j0"  # TODO: Replace with actual verified commit
OPTOSPY_REPO = "https://github.com/goldspanlabs/optopsy.git"
OPTOSPY_INSTALL_CMD = f"pip install git+{OPTOSPY_REPO}@{OPTOSPY_PINNED_COMMIT}"


@dataclass
class OptopsyConfig:
    """Configuration for Optopsy backtest."""
    # Data requirements per Optopsy
    start_date: date
    end_date: date
    underlying: str = "NIFTY"
    
    # Strategy parameters
    strategy_type: str = "debit_spread"  # or "credit_spread", "condor", etc.
    strike_selection: str = "delta"       # "delta", "atm", "otm"
    target_delta_long: float = 0.40
    target_delta_short: float = 0.20
    expiry_rule: str = "weekly_second"    # "weekly_first", "weekly_second", "monthly"
    dte_range: tuple[int, int] = (7, 13)  # Days to expiry at entry
    
    # Exit rules
    target_pct: float = 0.60              # 60% of max profit
    stop_pct: float = 0.50                # 50% of debit/credit
    time_exit_dte: int = 2                # Exit 2 days before expiry
    max_hold_days: int = 5                # Max hold days
    
    # Sizing
    risk_per_trade: float = 0.01          # 1% of capital
    max_concurrent: int = 3
    
    # Costs
    commission_per_lot: float = 20.0
    slippage_bps: float = 10.0
    
    # Optopsy specific
    optopsy_data_path: str = "data/optopsy_input"


@dataclass
class OptopsyResult:
    """Result from Optopsy backtest."""
    success: bool
    metrics: dict[str, Any]
    trades: list[dict]
    equity_curve: list[dict]
    error: str = ""
    optopsy_version: str = ""


class OptopsyRunner:
    """Run Optopsy backtests for cross-checking.
    
    Runbook: "Run the best candidates through Optopsy and compare.
    Pin the Optopsy version and inspect the repository first."
    """
    
    def __init__(self, config: OptopsyConfig, work_dir: str = "optopsy_runs"):
        self.config = config
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._optopsy_installed = False
    
    def install_optopsy(self) -> bool:
        """Install pinned Optopsy version."""
        if self._optopsy_installed:
            return True
        
        print(f"Installing Optopsy from {OPTOSPY_REPO}@{OPTOSPY_PINNED_COMMIT}...")
        
        try:
            result = subprocess.run(
                OPTOSPY_INSTALL_CMD.split(),
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode == 0:
                self._optopsy_installed = True
                print("Optopsy installed successfully")
                return True
            else:
                print(f"Optopsy install failed: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            print("Optopsy install timed out")
            return False
        except Exception as e:
            print(f"Optopsy install error: {e}")
            return False
    
    def prepare_input_data(self, quotes_df: pd.DataFrame) -> Path:
        """Prepare input data in Optopsy format.
        
        Runbook: "One row per contract per quote date with underlying symbol, 
        option type, expiration, quote date, strike, bid, ask and delta.
        Use this source order:
        1. Own recorder: real bid and ask.
        2. Fyers expired candles: no bid/ask, set to close + slippage model.
        3. Bhavcopy: use settle as fill, derive IV/delta (Black-76).
        Tag every row with source and market-structure era."
        """
        # Create Optopsy input directory
        input_dir = self.work_dir / self.config.optopsy_data_path
        input_dir.mkdir(parents=True, exist_ok=True)
        
        # Optopsy expects specific columns
        required_cols = [
            "underlying", "option_type", "expiration", "quote_date",
            "strike", "bid", "ask", "delta", "source", "era"
        ]
        
        # Ensure all required columns exist
        for col in required_cols:
            if col not in quotes_df.columns:
                quotes_df[col] = None
        
        # Select and order columns
        output_df = quotes_df[required_cols].copy()
        
        # Write partitioned by quote_date
        output_path = input_dir / "optopsy_input.parquet"
        output_df.to_parquet(output_path, index=False, compression="zstd")
        
        print(f"Prepared Optopsy input: {len(output_df)} rows -> {output_path}")
        return output_path
    
    def run_backtest(self, input_path: Path) -> OptopsyResult:
        """Run Optopsy backtest via CLI or Python API."""
        if not self._optopsy_installed:
            if not self.install_optopsy():
                return OptopsyResult(
                    success=False,
                    metrics={},
                    trades=[],
                    equity_curve=[],
                    error="Optopsy not installed",
                )
        
        # Optopsy CLI usage (adjust based on actual API)
        # This is a template - adjust based on actual Optopsy interface
        run_dir = self.work_dir / f"run_{int(time.time())}"
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # Write config file for Optopsy
        config_file = run_dir / "optopsy_config.yaml"
        self._write_config(config_file, input_path, run_dir)
        
        # Run Optopsy (adjust command based on actual CLI)
        cmd = [
            "optopsy", "backtest",
            "--config", str(config_file),
            "--output", str(run_dir / "results"),
        ]
        
        try:
            print(f"Running Optopsy backtest...")
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
                cwd=run_dir,
            )
            
            if result.returncode == 0:
                return self._parse_results(run_dir)
            else:
                return OptopsyResult(
                    success=False,
                    metrics={},
                    trades=[],
                    equity_curve=[],
                    error=result.stderr,
                    optopsy_version=self._get_version(),
                )
        except subprocess.TimeoutExpired:
            return OptopsyResult(
                success=False,
                metrics={},
                trades=[],
                equity_curve=[],
                error="Optopsy backtest timed out",
                optopsy_version=self._get_version(),
            )
        except Exception as e:
            return OptopsyResult(
                success=False,
                metrics={},
                trades=[],
                equity_curve=[],
                error=str(e),
                optopsy_version=self._get_version(),
            )
    
    def _write_config(self, config_file: Path, input_path: Path, output_dir: Path) -> None:
        """Write Optopsy configuration file."""
        import yaml
        
        config = {
            "data": {
                "path": str(input_path),
                "format": "parquet",
            },
            "strategy": {
                "type": self.config.strategy_type,
                "underlying": self.config.underlying,
                "strike_selection": self.config.strike_selection,
                "target_delta_long": self.config.target_delta_long,
                "target_delta_short": self.config.target_delta_short,
                "expiry_rule": self.config.expiry_rule,
                "dte_range": list(self.config.dte_range),
            },
            "exits": {
                "target_pct": self.config.target_pct,
                "stop_pct": self.config.stop_pct,
                "time_exit_dte": self.config.time_exit_dte,
                "max_hold_days": self.config.max_hold_days,
            },
            "sizing": {
                "risk_per_trade": self.config.risk_per_trade,
                "max_concurrent": self.config.max_concurrent,
            },
            "costs": {
                "commission_per_lot": self.config.commission_per_lot,
                "slippage_bps": self.config.slippage_bps,
            },
            "date_range": {
                "start": self.config.start_date.isoformat(),
                "end": self.config.end_date.isoformat(),
            },
            "output": {
                "directory": str(output_dir),
                "format": "parquet",
            },
        }
        
        with open(config_file, "w") as f:
            yaml.dump(config, f)
    
    def _parse_results(self, run_dir: Path) -> OptopsyResult:
        """Parse Optopsy output results."""
        results_file = run_dir / "results" / "metrics.parquet"
        trades_file = run_dir / "results" / "trades.parquet"
        equity_file = run_dir / "results" / "equity_curve.parquet"
        
        metrics = {}
        trades = []
        equity_curve = []
        
        try:
            if results_file.exists():
                df = pd.read_parquet(results_file)
                metrics = df.to_dict("records")[0] if len(df) > 0 else {}
        except Exception:
            pass
        
        try:
            if trades_file.exists():
                df = pd.read_parquet(trades_file)
                trades = df.to_dict("records")
        except Exception:
            pass
        
        try:
            if equity_file.exists():
                df = pd.read_parquet(equity_file)
                equity_curve = df.to_dict("records")
        except Exception:
            pass
        
        return OptopsyResult(
            success=True,
            metrics=metrics,
            trades=trades,
            equity_curve=equity_curve,
            optopsy_version=self._get_version(),
        )
    
    def _get_version(self) -> str:
        """Get installed Optopsy version."""
        try:
            result = subprocess.run(
                ["pip", "show", "optopsy"],
                capture_output=True,
                text=True,
            )
            for line in result.stdout.split("\n"):
                if line.startswith("Version:"):
                    return line.split(":")[1].strip()
        except Exception:
            pass
        return "unknown"
    
    def cross_check(
        self,
        own_metrics: dict[str, float],
        tolerance_pct: float = 15.0,
    ) -> dict[str, Any]:
        """Cross-check own backtest results with Optopsy.
        
        Runbook: "Engine cross-check within 15 percent"
        """
        # This would run Optopsy and compare
        # For now, return structure
        return {
            "own_metrics": own_metrics,
            "optopsy_metrics": {},
            "differences_pct": {},
            "passed": False,
            "tolerance_pct": tolerance_pct,
        }


def create_optopsy_config_from_spec(
    spec,
    start_date: date,
    end_date: date,
) -> OptopsyConfig:
    """Create OptopsyConfig from StrategySpec."""
    return OptopsyConfig(
        start_date=start_date,
        end_date=end_date,
        underlying=spec.legs[0].underlying if spec.legs else "NIFTY",
        strategy_type=spec.family.value.replace("_", "_"),
        target_delta_long=0.40,
        target_delta_short=0.20,
        target_pct=spec.exit_target_pct,
        stop_pct=spec.stop_loss_pct,
        time_exit_dte=spec.time_exit_dte,
        max_hold_days=spec.time_exit_max_days,
        risk_per_trade=spec.risk_per_trade_pct,
        max_concurrent=spec.max_concurrent_trades,
    )


if __name__ == "__main__":
    # Quick test
    config = OptopsyConfig(
        start_date=date(2026, 1, 1),
        end_date=date(2026, 11, 29),
    )
    runner = OptopsyRunner(config)
    print(f"OptopsyRunner ready. Install command: {OPTOSPY_INSTALL_CMD}")
    print("Note: Update OPTOSPY_PINNED_COMMIT with verified commit hash")