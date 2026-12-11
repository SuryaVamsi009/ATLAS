"""Experiment Registry per ATLAS Research Playbook §6.6, §12 P2.

SQLite tables for:
- ideas (idea_id, spec_hash, data_range, era_rules, trials, metrics, deflated_sharpe, null_test, engine_cross_check, status, reason)
- runs (run_id, idea_id, spec_version, data_start, data_end, config_hash, metrics, timestamp)
- decisions (decision_id, idea_id, action, reason, timestamp)
- orders (order_id, run_id, spec_name, entry/exit details)
- fills (fill_id, order_id, price, quantity, timestamp)
- positions (position_id, run_id, spec_name, legs, pnl, status)
- pnl (pnl_id, run_id, date, equity, drawdown)

Every backtest records: code commit, data snapshot id, config, random seeds
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from atlas.quant.strategy_spec import StrategySpec

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

SCHEMA = """
-- Ideas table: one row per strategy idea
CREATE TABLE IF NOT EXISTS ideas (
    idea_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    spec_hash TEXT NOT NULL,
    spec_json TEXT NOT NULL,           -- Full StrategySpec serialized
    family TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,          -- ISO8601
    created_by TEXT NOT NULL,
    data_start TEXT NOT NULL,          -- ISO date
    data_end TEXT NOT NULL,            -- ISO date
    era_rules TEXT NOT NULL,           -- JSON array of era rule names
    trials INTEGER DEFAULT 0,
    net_expectancy REAL,
    profit_factor REAL,
    max_drawdown REAL,
    win_rate REAL,
    sharpe REAL,
    deflated_sharpe REAL,
    pbo REAL,
    null_test_pct REAL,
    null_test_beats REAL,
    engine_cross_check_pct REAL,
    engine_cross_check_passed REAL,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending, rejected, holdout_pending, paper, live, retired
    reason TEXT,
    code_commit TEXT,                  -- Git commit hash
    data_snapshot_id TEXT,             -- Data snapshot identifier
    config_hash TEXT,                  -- Hash of cost config + backtest config
    random_seed INTEGER,
    updated_at TEXT                    -- ISO8601
);

-- Runs table: one row per backtest run
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    idea_id TEXT NOT NULL,
    spec_version INTEGER NOT NULL,
    data_start TEXT NOT NULL,
    data_end TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    metrics_json TEXT NOT NULL,        -- Full metrics dict
    equity_curve_json TEXT,            -- JSON array of [date, equity]
    trades_json TEXT,                  -- JSON array of closed trades
    timestamp TEXT NOT NULL,           -- ISO8601
    code_commit TEXT,
    data_snapshot_id TEXT,
    random_seed INTEGER,
    FOREIGN KEY (idea_id) REFERENCES ideas(idea_id)
);

-- Decisions table: promotion/rejection decisions
CREATE TABLE IF NOT EXISTS decisions (
    decision_id TEXT PRIMARY KEY,
    idea_id TEXT NOT NULL,
    action TEXT NOT NULL,              -- promote_r1, promote_r2, promote_r3, promote_r4, reject, retire
    reason TEXT NOT NULL,
    gate TEXT,                         -- R1, R2, R3, R4
    metrics_json TEXT,                 -- Metrics at decision time
    timestamp TEXT NOT NULL,
    decided_by TEXT NOT NULL,
    FOREIGN KEY (idea_id) REFERENCES ideas(idea_id)
);

-- Orders table: simulated orders from backtest
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    idea_id TEXT NOT NULL,
    spec_name TEXT NOT NULL,
    spec_version INTEGER NOT NULL,
    leg_index INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    option_type TEXT NOT NULL,         -- CE/PE
    strike REAL NOT NULL,
    expiry TEXT NOT NULL,              -- ISO date
    action TEXT NOT NULL,              -- BUY/SELL
    quantity INTEGER NOT NULL,
    order_type TEXT NOT NULL,          -- MARKET, LIMIT, SL
    price REAL,                        -- Limit/trigger price
    status TEXT NOT NULL,              -- pending, filled, cancelled, rejected
    timestamp TEXT NOT NULL,           -- ISO8601
    FOREIGN KEY (run_id) REFERENCES runs(run_id),
    FOREIGN KEY (idea_id) REFERENCES ideas(idea_id)
);

-- Fills table: simulated fills
CREATE TABLE IF NOT EXISTS fills (
    fill_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    price REAL NOT NULL,
    quantity INTEGER NOT NULL,
    timestamp TEXT NOT NULL,           -- ISO8601
    slippage_bps REAL,
    costs_json TEXT,                   -- Brokerage, STT, exchange, etc.
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- Positions table: open/closed positions
CREATE TABLE IF NOT EXISTS positions (
    position_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    idea_id TEXT NOT NULL,
    spec_name TEXT NOT NULL,
    spec_version INTEGER NOT NULL,
    entry_date TEXT NOT NULL,
    exit_date TEXT,                    -- NULL if open
    legs_json TEXT NOT NULL,           -- Array of leg dicts
    net_debit REAL NOT NULL,
    max_profit REAL,
    max_loss REAL,
    stop_price REAL,
    target_price REAL,
    time_exit_date TEXT,
    regime_tag TEXT,
    status TEXT NOT NULL,              -- open, closed_target, closed_stop, closed_time, closed_extension
    net_pnl REAL,
    gross_pnl REAL,
    total_costs REAL,
    total_slippage REAL,
    days_held INTEGER,
    FOREIGN KEY (run_id) REFERENCES runs(run_id),
    FOREIGN KEY (idea_id) REFERENCES ideas(idea_id)
);

-- PnL curve table: daily equity
CREATE TABLE IF NOT EXISTS pnl_curve (
    pnl_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    date TEXT NOT NULL,                -- ISO date
    equity REAL NOT NULL,
    drawdown REAL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_ideas_status ON ideas(status);
CREATE INDEX IF NOT EXISTS idx_ideas_spec_hash ON ideas(spec_hash);
CREATE INDEX IF NOT EXISTS idx_runs_idea_id ON runs(idea_id);
CREATE INDEX IF NOT EXISTS idx_decisions_idea_id ON decisions(idea_id);
CREATE INDEX IF NOT EXISTS idx_orders_run_id ON orders(run_id);
CREATE INDEX IF NOT EXISTS idx_fills_order_id ON fills(order_id);
CREATE INDEX IF NOT EXISTS idx_positions_run_id ON positions(run_id);
CREATE INDEX IF NOT EXISTS idx_pnl_curve_run_id ON pnl_curve(run_id);
"""


# ---------------------------------------------------------------------------
# Data Classes
# ---------------------------------------------------------------------------


@dataclass
class IdeaRecord:
    """Single idea registry entry."""

    idea_id: str
    name: str
    spec_hash: str
    spec_json: str
    family: str
    version: int
    created_at: str
    created_by: str
    data_start: str
    data_end: str
    era_rules: str
    trials: int = 0
    net_expectancy: float | None = None
    profit_factor: float | None = None
    max_drawdown: float | None = None
    win_rate: float | None = None
    sharpe: float | None = None
    deflated_sharpe: float | None = None
    pbo: float | None = None
    null_test_pct: float | None = None
    null_test_beats: float | None = None
    engine_cross_check_pct: float | None = None
    engine_cross_check_passed: float | None = None
    status: str = "pending"
    reason: str | None = None
    code_commit: str | None = None
    data_snapshot_id: str | None = None
    config_hash: str | None = None
    random_seed: int | None = None
    updated_at: str | None = None


@dataclass
class RunRecord:
    """Single backtest run entry."""

    run_id: str
    idea_id: str
    spec_version: int
    data_start: str
    data_end: str
    config_hash: str
    metrics_json: str
    equity_curve_json: str | None = None
    trades_json: str | None = None
    timestamp: str = ""
    code_commit: str | None = None
    data_snapshot_id: str | None = None
    random_seed: int | None = None


@dataclass
class DecisionRecord:
    """Promotion/rejection decision."""

    decision_id: str
    idea_id: str
    action: str
    reason: str
    gate: str | None = None
    metrics_json: str | None = None
    timestamp: str = ""
    decided_by: str = ""


# ---------------------------------------------------------------------------
# Registry Manager
# ---------------------------------------------------------------------------


class ExperimentRegistry:
    """SQLite-backed experiment registry."""

    def __init__(self, db_path: str = "data/experiments.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database schema."""
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        """Get database connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # -----------------------------------------------------------------------
    # Ideas
    # -----------------------------------------------------------------------

    def register_idea(
        self,
        spec: StrategySpec,
        data_start: date,
        data_end: date,
        era_rules: list[str],
        created_by: str = "system",
        code_commit: str | None = None,
        data_snapshot_id: str | None = None,
        config_hash: str | None = None,
        random_seed: int | None = None,
    ) -> str:
        """Register a new strategy idea. Returns idea_id."""
        idea_id = uuid4().hex[:12]
        now = datetime.now().isoformat()

        spec_json = json.dumps(spec.to_dict())
        spec_hash = hashlib.sha256(spec_json.encode()).hexdigest()[:16]

        record = IdeaRecord(
            idea_id=idea_id,
            name=spec.name,
            spec_hash=spec_hash,
            spec_json=spec_json,
            family=spec.family.value,
            version=spec.version,
            created_at=now,
            created_by=created_by,
            data_start=data_start.isoformat(),
            data_end=data_end.isoformat(),
            era_rules=json.dumps(era_rules),
            code_commit=code_commit,
            data_snapshot_id=data_snapshot_id,
            config_hash=config_hash,
            random_seed=random_seed,
            updated_at=now,
        )

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO ideas (idea_id, name, spec_hash, spec_json, family, version,
                                   created_at, created_by, data_start, data_end, era_rules,
                                   trials, code_commit, data_snapshot_id, config_hash, random_seed, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    record.idea_id,
                    record.name,
                    record.spec_hash,
                    record.spec_json,
                    record.family,
                    record.version,
                    record.created_at,
                    record.created_by,
                    record.data_start,
                    record.data_end,
                    record.era_rules,
                    record.trials,
                    record.code_commit,
                    record.data_snapshot_id,
                    record.config_hash,
                    record.random_seed,
                    record.updated_at,
                ),
            )

        return idea_id

    def get_idea(self, idea_id: str) -> IdeaRecord | None:
        """Get idea by ID."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM ideas WHERE idea_id = ?", (idea_id,)).fetchone()
            if row:
                return IdeaRecord(**dict(row))
            return None

    def get_idea_by_spec_hash(self, spec_hash: str) -> IdeaRecord | None:
        """Get idea by spec hash (for deduplication)."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM ideas WHERE spec_hash = ?", (spec_hash,)).fetchone()
            if row:
                return IdeaRecord(**dict(row))
            return None

    def update_idea_metrics(
        self,
        idea_id: str,
        trials: int,
        metrics: dict[str, Any],
        deflated_sharpe: float | None = None,
        pbo: float | None = None,
        null_test: dict | None = None,
        engine_cross_check: dict | None = None,
        status: str | None = None,
        reason: str | None = None,
    ) -> None:
        """Update idea with latest metrics."""
        now = datetime.now().isoformat()

        with self._conn() as conn:
            updates = ["trials = ?", "updated_at = ?"]
            params = [trials, now]

            if metrics:
                updates.extend(
                    [
                        "net_expectancy = ?",
                        "profit_factor = ?",
                        "max_drawdown = ?",
                        "win_rate = ?",
                        "sharpe = ?",
                    ]
                )
                params.extend(
                    [
                        metrics.get("net_expectancy"),
                        metrics.get("profit_factor"),
                        metrics.get("max_drawdown"),
                        metrics.get("win_rate"),
                        metrics.get("sharpe"),
                    ]
                )

            if deflated_sharpe is not None:
                updates.append("deflated_sharpe = ?")
                params.append(deflated_sharpe)
            if pbo is not None:
                updates.append("pbo = ?")
                params.append(pbo)
            if null_test:
                updates.extend(["null_test_pct = ?", "null_test_beats = ?"])
                params.extend([null_test.get("percentile"), null_test.get("beats_null")])
            if engine_cross_check:
                updates.extend(["engine_cross_check_pct = ?", "engine_cross_check_passed = ?"])
                params.extend(
                    [engine_cross_check.get("diff_pct"), engine_cross_check.get("passed")]
                )
            if status:
                updates.append("status = ?")
                params.append(status)
            if reason:
                updates.append("reason = ?")
                params.append(reason)

            params.append(idea_id)
            conn.execute(f"UPDATE ideas SET {', '.join(updates)} WHERE idea_id = ?", params)

    def list_ideas(
        self,
        status: str | None = None,
        family: str | None = None,
        limit: int = 100,
    ) -> list[IdeaRecord]:
        """List ideas with optional filters."""
        query = "SELECT * FROM ideas WHERE 1=1"
        params: list[str | int] = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if family:
            query += " AND family = ?"
            params.append(family)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            return [IdeaRecord(**dict(row)) for row in rows]

    # -----------------------------------------------------------------------
    # Runs
    # -----------------------------------------------------------------------

    def record_run(
        self,
        idea_id: str,
        spec_version: int,
        data_start: date,
        data_end: date,
        config_hash: str,
        metrics: dict[str, Any],
        equity_curve: list[tuple[date, float]] | None = None,
        trades: list[dict] | None = None,
        code_commit: str | None = None,
        data_snapshot_id: str | None = None,
        random_seed: int | None = None,
    ) -> str:
        """Record a backtest run."""
        run_id = uuid4().hex[:12]
        now = datetime.now().isoformat()

        record = RunRecord(
            run_id=run_id,
            idea_id=idea_id,
            spec_version=spec_version,
            data_start=data_start.isoformat(),
            data_end=data_end.isoformat(),
            config_hash=config_hash,
            metrics_json=json.dumps(metrics),
            equity_curve_json=json.dumps(
                [(d.isoformat() if hasattr(d, "isoformat") else str(d), v) for d, v in equity_curve]
            )
            if equity_curve
            else None,
            trades_json=json.dumps(trades) if trades else None,
            timestamp=now,
            code_commit=code_commit,
            data_snapshot_id=data_snapshot_id,
            random_seed=random_seed,
        )

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO runs (run_id, idea_id, spec_version, data_start, data_end,
                                  config_hash, metrics_json, equity_curve_json, trades_json,
                                  timestamp, code_commit, data_snapshot_id, random_seed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    record.run_id,
                    record.idea_id,
                    record.spec_version,
                    record.data_start,
                    record.data_end,
                    record.config_hash,
                    record.metrics_json,
                    record.equity_curve_json,
                    record.trades_json,
                    record.timestamp,
                    record.code_commit,
                    record.data_snapshot_id,
                    record.random_seed,
                ),
            )

        return run_id

    def get_runs(self, idea_id: str) -> list[RunRecord]:
        """Get all runs for an idea."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM runs WHERE idea_id = ? ORDER BY timestamp DESC", (idea_id,)
            ).fetchall()
            return [RunRecord(**dict(row)) for row in rows]

    # -----------------------------------------------------------------------
    # Decisions
    # -----------------------------------------------------------------------

    def record_decision(
        self,
        idea_id: str,
        action: str,
        reason: str,
        gate: str | None = None,
        metrics: dict | None = None,
        decided_by: str = "system",
    ) -> str:
        """Record a promotion/rejection decision."""
        decision_id = uuid4().hex[:12]
        now = datetime.now().isoformat()

        record = DecisionRecord(
            decision_id=decision_id,
            idea_id=idea_id,
            action=action,
            reason=reason,
            gate=gate,
            metrics_json=json.dumps(metrics) if metrics else None,
            timestamp=now,
            decided_by=decided_by,
        )

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO decisions (decision_id, idea_id, action, reason, gate,
                                       metrics_json, timestamp, decided_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    record.decision_id,
                    record.idea_id,
                    record.action,
                    record.reason,
                    record.gate,
                    record.metrics_json,
                    record.timestamp,
                    record.decided_by,
                ),
            )

        return decision_id

    def get_decisions(self, idea_id: str) -> list[DecisionRecord]:
        """Get all decisions for an idea."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM decisions WHERE idea_id = ? ORDER BY timestamp", (idea_id,)
            ).fetchall()
            return [DecisionRecord(**dict(row)) for row in rows]

    # -----------------------------------------------------------------------
    # Orders, Fills, Positions, PnL (for paper trading integration)
    # -----------------------------------------------------------------------

    def record_order(
        self,
        run_id: str,
        idea_id: str,
        spec_name: str,
        spec_version: int,
        leg_index: int,
        symbol: str,
        option_type: str,
        strike: float,
        expiry: date,
        action: str,
        quantity: int,
        order_type: str,
        price: float | None = None,
        status: str = "pending",
    ) -> str:
        """Record a simulated order."""
        order_id = uuid4().hex[:12]
        now = datetime.now().isoformat()

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO orders (order_id, run_id, idea_id, spec_name, spec_version,
                                    leg_index, symbol, option_type, strike, expiry, action,
                                    quantity, order_type, price, status, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    order_id,
                    run_id,
                    idea_id,
                    spec_name,
                    spec_version,
                    leg_index,
                    symbol,
                    option_type,
                    strike,
                    expiry.isoformat(),
                    action,
                    quantity,
                    order_type,
                    price,
                    status,
                    now,
                ),
            )

        return order_id

    def record_fill(
        self,
        order_id: str,
        run_id: str,
        price: float,
        quantity: int,
        slippage_bps: float | None = None,
        costs: dict | None = None,
    ) -> str:
        """Record a simulated fill."""
        fill_id = uuid4().hex[:12]
        now = datetime.now().isoformat()

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO fills (fill_id, order_id, run_id, price, quantity,
                                   timestamp, slippage_bps, costs_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    fill_id,
                    order_id,
                    run_id,
                    price,
                    quantity,
                    now,
                    slippage_bps,
                    json.dumps(costs) if costs else None,
                ),
            )

        return fill_id

    def record_position(
        self,
        run_id: str,
        idea_id: str,
        spec_name: str,
        spec_version: int,
        entry_date: date,
        legs: list[dict],
        net_debit: float,
        max_profit: float | None = None,
        max_loss: float | None = None,
        stop_price: float | None = None,
        target_price: float | None = None,
        time_exit_date: date | None = None,
        regime_tag: str | None = None,
    ) -> str:
        """Record a position (open)."""
        position_id = uuid4().hex[:12]

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO positions (position_id, run_id, idea_id, spec_name, spec_version,
                                       entry_date, legs_json, net_debit, max_profit, max_loss,
                                       stop_price, target_price, time_exit_date, regime_tag, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')
            """,
                (
                    position_id,
                    run_id,
                    idea_id,
                    spec_name,
                    spec_version,
                    entry_date.isoformat(),
                    json.dumps(legs),
                    net_debit,
                    max_profit,
                    max_loss,
                    stop_price,
                    target_price,
                    time_exit_date.isoformat() if time_exit_date else None,
                    regime_tag,
                ),
            )

        return position_id

    def close_position(
        self,
        position_id: str,
        exit_date: date,
        status: str,
        net_pnl: float,
        gross_pnl: float,
        total_costs: float,
        total_slippage: float,
        days_held: int,
    ) -> None:
        """Close a position."""
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE positions
                SET exit_date = ?, status = ?, net_pnl = ?, gross_pnl = ?,
                    total_costs = ?, total_slippage = ?, days_held = ?
                WHERE position_id = ?
            """,
                (
                    exit_date.isoformat(),
                    status,
                    net_pnl,
                    gross_pnl,
                    total_costs,
                    total_slippage,
                    days_held,
                    position_id,
                ),
            )

    def record_pnl(
        self, run_id: str, date_: date, equity: float, drawdown: float | None = None
    ) -> None:
        """Record daily PnL point."""
        pnl_id = uuid4().hex[:12]
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO pnl_curve (pnl_id, run_id, date, equity, drawdown)
                VALUES (?, ?, ?, ?, ?)
            """,
                (pnl_id, run_id, date_.isoformat(), equity, drawdown),
            )

    # -----------------------------------------------------------------------
    # Utility
    # -----------------------------------------------------------------------

    def get_trial_count(self) -> int:
        """Get total number of trials across all ideas (for deflated Sharpe)."""
        with self._conn() as conn:
            row = conn.execute("SELECT COALESCE(SUM(trials), 0) FROM ideas").fetchone()
            return row[0] if row else 0

    def get_spec(self, idea_id: str) -> StrategySpec | None:
        """Reconstruct StrategySpec from registry."""
        idea = self.get_idea(idea_id)
        if not idea:
            return None
        return StrategySpec.from_dict(json.loads(idea.spec_json))


# ---------------------------------------------------------------------------
# Convenience Functions
# ---------------------------------------------------------------------------


def get_registry(db_path: str = "data/experiments.db") -> ExperimentRegistry:
    """Get or create global registry instance."""
    return ExperimentRegistry(db_path)


def register_idea_from_spec(
    spec: StrategySpec,
    data_start: date,
    data_end: date,
    era_rules: list[str],
    **kwargs,
) -> str:
    """Convenience: register idea from StrategySpec."""
    registry = get_registry()
    return registry.register_idea(spec, data_start, data_end, era_rules, **kwargs)


if __name__ == "__main__":
    # Quick test
    from atlas.quant.strategy_spec import create_example_bull_call_spread

    registry = ExperimentRegistry("data_test/experiments.db")

    spec = create_example_bull_call_spread()
    idea_id = registry.register_idea(
        spec=spec,
        data_start=date(2026, 1, 1),
        data_end=date(2026, 12, 31),
        era_rules=["2026_jan_onward"],
        created_by="test",
        code_commit="abc123",
    )

    print(f"Registered idea: {idea_id}")

    idea = registry.get_idea(idea_id)
    assert idea is not None
    print(f"Retrieved: {idea.name} v{idea.version}, hash={idea.spec_hash}")

    # Record a run
    run_id = registry.record_run(
        idea_id=idea_id,
        spec_version=1,
        data_start=date(2026, 1, 1),
        data_end=date(2026, 1, 31),
        config_hash="config123",
        metrics={
            "net_expectancy": 1500,
            "profit_factor": 1.5,
            "max_drawdown": 0.08,
            "win_rate": 0.55,
            "sharpe": 1.2,
        },
        equity_curve=[(date(2026, 1, 1), 1000000), (date(2026, 1, 31), 1045000)],
        trades=[{"entry": "2026-01-05", "exit": "2026-01-10", "pnl": 2500}],
    )
    print(f"Recorded run: {run_id}")

    # Record decision
    dec_id = registry.record_decision(
        idea_id=idea_id,
        action="promote_r1",
        reason="Passed all R1 criteria",
        gate="R1",
        metrics={"net_expectancy": 1500, "profit_factor": 1.5},
        decided_by="Surya",
    )
    print(f"Recorded decision: {dec_id}")

    print("Trial count:", registry.get_trial_count())
    print("All tests passed!")
