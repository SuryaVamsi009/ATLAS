"""Tests for atlas.quant.experiment_registry against data_test/ fixtures.

Read-only on the original data_test/*.db fixtures: every test opens a
tempfile copy so the originals stay byte-identical. data/experiments.db is
never touched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

import pytest

from atlas.quant.experiment_registry import ExperimentRegistry
from atlas.quant.strategy_spec import (
    LegSpec,
    OptionType,
    OrderType,
    StrategyFamily,
    StrategySpec,
)

DATA_TEST_DIR = Path(__file__).resolve().parent.parent / "data_test"
# experiments2.db matches the current registry schema and is pre-seeded with
# 1 idea, 1 run and 1 decision (ideal for read-only fixture tests).
FIXTURE_DB = DATA_TEST_DIR / "experiments2.db"

SEDED_IDEA_ID = "04b1b1246a5c"
SEDED_RUN_ID = "d99c0f21f7b4"
SEDED_DECISION_ID = "fc6a0d870690"


def _spec_hash(spec: StrategySpec) -> str:
    return hashlib.sha256(json.dumps(spec.to_dict()).encode()).hexdigest()[:16]


def _make_spec(
    name: str = "test_bull_spread",
    version: int = 1,
    expiry: date = date(2026, 1, 13),
) -> StrategySpec:
    return StrategySpec(
        name=name,
        version=version,
        family=StrategyFamily.DEBIT_SPREAD,
        setup="test setup",
        legs=[
            LegSpec(
                option_type=OptionType.CALL,
                strike=24100.0,
                expiry=expiry,
                action="BUY",
                quantity=1,
                target_delta=0.40,
                selection_rule="delta",
            ),
            LegSpec(
                option_type=OptionType.CALL,
                strike=24200.0,
                expiry=expiry,
                action="SELL",
                quantity=1,
                target_delta=0.20,
                selection_rule="delta",
            ),
        ],
        exit_target_pct=0.60,
        stop_loss_pct=0.50,
        stop_type=OrderType.SL,
        time_exit_dte=2,
        time_exit_max_days=5,
        risk_per_trade_pct=0.01,
        max_concurrent_trades=3,
        regime_tags=["trend_up", "era_2026_jan_onward"],
        created_by="test",
    )


@pytest.fixture
def registry(tmp_path: Path) -> ExperimentRegistry:
    """ExperimentRegistry over a tempfile copy of the data_test fixture.

    The original data_test/experiments2.db is never opened for writing.
    """
    copy = tmp_path / "experiments_copy.db"
    shutil.copy2(FIXTURE_DB, copy)
    return ExperimentRegistry(str(copy))


class TestExperimentRegistrySchema:
    def test_all_expected_tables_exist(self, registry):
        expected = {
            "ideas",
            "runs",
            "decisions",
            "orders",
            "fills",
            "positions",
            "pnl_curve",
        }
        with registry._conn() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        tables = {row[0] for row in rows}
        assert expected.issubset(tables)

    def test_ideas_table_has_required_columns(self, registry):
        required = {
            "idea_id",
            "name",
            "spec_hash",
            "spec_json",
            "family",
            "version",
            "era_rules",
            "status",
            "trials",
            "sharpe",
        }
        with registry._conn() as conn:
            rows = conn.execute("PRAGMA table_info(ideas)").fetchall()
        columns = {row[1] for row in rows}
        assert required.issubset(columns)

    def test_runs_and_decisions_have_required_columns(self, registry):
        with registry._conn() as conn:
            run_cols = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
            dec_cols = {row[1] for row in conn.execute("PRAGMA table_info(decisions)").fetchall()}
        assert {"run_id", "idea_id", "config_hash", "metrics_json"}.issubset(run_cols)
        assert {"decision_id", "idea_id", "action", "gate"}.issubset(dec_cols)


class TestExperimentRegistryReads:
    def test_get_seeded_idea(self, registry):
        idea = registry.get_idea(SEDED_IDEA_ID)
        assert idea is not None
        assert idea.idea_id == SEDED_IDEA_ID
        assert idea.name == "trend_pullback_bull_spread"
        assert idea.family == StrategyFamily.DEBIT_SPREAD.value
        assert idea.version == 1
        assert idea.data_start == "2026-01-01"
        assert idea.data_end == "2026-12-31"
        assert idea.status == "pending"
        assert idea.created_by == "test"
        assert idea.code_commit == "abc123"

    def test_get_seeded_idea_missing_returns_none(self, registry):
        assert registry.get_idea("does_not_exist") is None

    def test_era_rules_stored_and_retrieved(self, registry):
        """Era assignment: era_rules are persisted as JSON and readable."""
        idea = registry.get_idea(SEDED_IDEA_ID)
        assert idea is not None
        rules = json.loads(idea.era_rules)
        assert isinstance(rules, list)
        assert "2026_jan_onward" in rules

    def test_seeded_run_metric_retrieval(self, registry):
        """Metric retrieval: metrics stored in a run are readable back."""
        runs = registry.get_runs(SEDED_IDEA_ID)
        assert len(runs) >= 1
        seeded = next((r for r in runs if r.run_id == SEDED_RUN_ID), None)
        assert seeded is not None
        metrics = json.loads(seeded.metrics_json)
        assert metrics["net_expectancy"] == 1500
        assert metrics["profit_factor"] == 1.5
        assert metrics["max_drawdown"] == 0.08
        assert metrics["win_rate"] == 0.55
        assert metrics["sharpe"] == 1.2
        assert seeded.equity_curve_json is not None
        assert seeded.trades_json is not None

    def test_seeded_decision_retrieval(self, registry):
        decisions = registry.get_decisions(SEDED_IDEA_ID)
        assert len(decisions) >= 1
        seeded = next((d for d in decisions if d.decision_id == SEDED_DECISION_ID), None)
        assert seeded is not None
        assert seeded.action == "promote_r1"
        assert seeded.reason == "Passed all R1 criteria"
        assert seeded.gate == "R1"
        assert seeded.decided_by == "Surya"

    def test_list_ideas(self, registry):
        ideas = registry.list_ideas()
        assert len(ideas) >= 1
        assert any(i.idea_id == SEDED_IDEA_ID for i in ideas)

    def test_list_ideas_status_filter(self, registry):
        pending = registry.list_ideas(status="pending")
        assert len(pending) >= 1
        assert all(i.status == "pending" for i in pending)


class TestExperimentRegistryWritesOnCopy:
    def test_register_and_get_idea(self, registry):
        spec = _make_spec()
        idea_id = registry.register_idea(
            spec=spec,
            data_start=date(2026, 1, 1),
            data_end=date(2026, 3, 31),
            era_rules=["2026_jan_onward"],
            created_by="tester",
            code_commit="commit123",
        )
        assert isinstance(idea_id, str) and len(idea_id) == 12

        idea = registry.get_idea(idea_id)
        assert idea is not None
        assert idea.idea_id == idea_id
        assert idea.name == spec.name
        assert idea.spec_hash == _spec_hash(spec)
        assert "2026_jan_onward" in json.loads(idea.era_rules)
        assert idea.status == "pending"

    def test_register_idea_spec_hash_dedup_lookup(self, registry):
        spec = _make_spec()
        id_a = registry.register_idea(
            spec, date(2026, 1, 1), date(2026, 3, 31), ["2026_jan_onward"]
        )
        id_b = registry.register_idea(
            spec, date(2026, 1, 1), date(2026, 3, 31), ["2026_jan_onward"]
        )
        # uuid4 -> different ids each registration
        assert id_a != id_b
        spec_hash = _spec_hash(spec)
        found = registry.get_idea_by_spec_hash(spec_hash)
        assert found is not None
        assert found.idea_id in (id_a, id_b)

    def test_record_and_get_run(self, registry):
        spec = _make_spec()
        idea_id = registry.register_idea(
            spec, date(2026, 1, 1), date(2026, 3, 31), ["2026_jan_onward"]
        )
        metrics = {
            "net_expectancy": 1500.0,
            "profit_factor": 1.5,
            "max_drawdown": 0.08,
            "win_rate": 0.55,
            "sharpe": 1.2,
        }
        run_id = registry.record_run(
            idea_id=idea_id,
            spec_version=1,
            data_start=date(2026, 1, 1),
            data_end=date(2026, 1, 31),
            config_hash="cfg_test",
            metrics=metrics,
            equity_curve=[
                (date(2026, 1, 1), 1_000_000.0),
                (date(2026, 1, 31), 1_045_000.0),
            ],
            trades=[{"entry": "2026-01-05", "exit": "2026-01-10", "pnl": 2500}],
            code_commit="commit123",
        )
        assert isinstance(run_id, str) and len(run_id) == 12

        runs = registry.get_runs(idea_id)
        assert len(runs) >= 1
        run = next((r for r in runs if r.run_id == run_id), None)
        assert run is not None
        assert run.config_hash == "cfg_test"
        assert json.loads(run.metrics_json)["net_expectancy"] == 1500.0

    def test_record_and_get_decision(self, registry):
        spec = _make_spec()
        idea_id = registry.register_idea(
            spec, date(2026, 1, 1), date(2026, 3, 31), ["2026_jan_onward"]
        )
        dec_id = registry.record_decision(
            idea_id=idea_id,
            action="promote_r1",
            reason="Passed all R1 criteria",
            gate="R1",
            metrics={"sharpe": 1.2},
            decided_by="tester",
        )
        assert isinstance(dec_id, str) and len(dec_id) == 12

        decisions = registry.get_decisions(idea_id)
        assert len(decisions) >= 1
        dec = next((d for d in decisions if d.decision_id == dec_id), None)
        assert dec is not None
        assert dec.action == "promote_r1"
        assert dec.gate == "R1"
        assert dec.decided_by == "tester"

    def test_update_idea_metrics_and_trial_count(self, registry):
        spec = _make_spec()
        idea_id = registry.register_idea(
            spec, date(2026, 1, 1), date(2026, 3, 31), ["2026_jan_onward"]
        )
        assert registry.get_trial_count() == 0

        registry.update_idea_metrics(
            idea_id=idea_id,
            trials=3,
            metrics={
                "net_expectancy": 1000.0,
                "profit_factor": 1.3,
                "max_drawdown": 0.05,
                "win_rate": 0.60,
                "sharpe": 1.1,
            },
            deflated_sharpe=1.0,
            pbo=0.05,
            status="holdout_pending",
        )

        idea = registry.get_idea(idea_id)
        assert idea.trials == 3
        assert idea.deflated_sharpe == 1.0
        assert idea.pbo == 0.05
        assert idea.status == "holdout_pending"
        assert registry.get_trial_count() == 3


class TestExperimentRegistryReadOnlyFixture:
    def test_data_test_fixture_remains_byte_identical(self):
        """Original data_test fixture must not be modified by these tests."""
        before = hashlib.sha256(FIXTURE_DB.read_bytes()).hexdigest()

        # All registry activity happens on a tempfile copy.
        with tempfile.TemporaryDirectory() as td:
            copy = Path(td) / "fixture_copy.db"
            shutil.copy2(FIXTURE_DB, copy)
            reg = ExperimentRegistry(str(copy))
            reg.register_idea(
                _make_spec(), date(2026, 1, 1), date(2026, 1, 31), ["2026_jan_onward"]
            )

        after = hashlib.sha256(FIXTURE_DB.read_bytes()).hexdigest()
        assert before == after
