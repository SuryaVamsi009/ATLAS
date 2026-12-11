# ATLAS Agent Smoke Test Results

Produced by **prime** (hub), sequential multi-agent communication test.
Repo: `/home/chappie/dev/apps/ATLAS`
Date: Fri Dec 11 2026
Chain: explore → general → plan → juno → orwell → build → tron (build is this step; tron verifies after).
No commit, no push. Every agent reported only through prime, in order, none skipped.

---

## Section 1: Explore — Repo Structure, Languages, Entry Points, Tests, Workflows, Trading/Backtest Modules

[PASTE THE FULL EXPLORE REPORT BELOW]

ATLAS Repository Map — Complete Exploration Report

**Reporting to:** prime  
**Repo root:** `/home/chappie/dev/apps/ATLAS`  
**Date:** Fri Dec 11 2026  
**Exploration level:** very thorough  
**Git status:** clean (git repo, no modifications made)

---

## 1. Top-Level Directory Structure

### Repo root
- `/home/chappie/dev/apps/ATLAS` — Git repository root

### Files at root
| Absolute Path | Type | Description |
|---|---|---|
| `/home/chappie/dev/apps/ATLAS/.gitignore` | file | Git ignore rules (cache, venv, dist, IDE, env, logs, `.journal/`, `market-scan/*.md`, `bugs/`) |
| `/home/chappie/dev/apps/ATLAS/atlas-scan.lobster` | file | Lobster pipeline definition (collect → features → signals → approve → publish) |
| `/home/chappie/dev/apps/ATLAS/pyproject.toml` | file | Python project config (setuptools, pytest, ruff, mypy) |
| `/home/chappie/dev/apps/ATLAS/README.md` | file | Project README — purpose, layout, setup, roadmap, recovery |
| `/home/chappie/dev/apps/ATLAS/validate_agents.py` | file | Agent YAML frontmatter validation script |

### Directories at root
| Absolute Path | Type | Description |
|---|---|---|
| `/home/chappie/dev/apps/ATLAS/.git/` | dir | Git metadata |
| `/home/chappie/dev/apps/ATLAS/.github/` | dir | GitHub config (agents, workflows, copilot instructions) |
| `/home/chappie/dev/apps/ATLAS/.vscode/` | dir | VS Code settings (gitignored) |
| `/home/chappie/dev/apps/ATLAS/atlas/` | dir | **Main Python package** (all source code) |
| `/home/chappie/dev/apps/ATLAS/data/` | dir | SQLite DB (`experiments.db`) — production experiment registry |
| `/home/chappie/dev/apps/ATLAS/data_test/` | dir | Test SQLite DBs (`experiments.db`, `experiments2.db`, `experiments_integration.db`) |
| `/home/chappie/dev/apps/ATLAS/docs/` | dir | Documentation (only `docs/agents/` subdir present) |
| `/home/chappie/dev/apps/ATLAS/market-scan/` | dir | Generated daily market scan reports (`.md` and `.json`) |
| `/home/chappie/dev/apps/ATLAS/scripts/` | dir | CLI/entry-point scripts (5 Python scripts) |
| `/home/chappie/dev/apps/ATLAS/tests/` | dir | pytest test suite (6 test files) |

---

## 2. Programming Languages

**Language: Python only.** No other language build files found (no `Cargo.toml`, `package.json`, `go.mod`, `setup.py`, `requirements.txt`).

### Evidence from `/home/chappie/dev/apps/ATLAS/pyproject.toml`
- Build system: `setuptools>=61.0`, `wheel`
- Project name: `atlas`, version `0.1.0`
- Python requirement: `>=3.11`
- License: MIT
- Author: Surya Vamsi (`suryavamsi009@gmail.com`)
- Description: *"Autonomous Trading Logic & Analysis System -- AI-driven research and decision system for Indian markets"*

### Dependencies (`pyproject.toml`, lines 23-37)
`requests>=2.31.0`, `beautifulsoup4>=4.12.0`, `lxml>=4.9.0`, `python-dateutil>=2.8.0`, `pytz>=2023.3`, `pyyaml>=6.0`, `pandas>=2.0.0`, `numpy>=1.24.0`, `yfinance>=0.2.0`, `fyers-apiv3>=3.0.0`, `vollib>=1.0.11`, `py_vollib_vectorized>=0.1.1`, `duckdb>=1.0.0`

### Optional/dev dependencies
- `dev`: `pytest>=7.4.0`, `pytest-cov>=4.1.0`, `pytest-mock>=3.12.0`, `ruff>=0.1.0`, `mypy>=1.5.0`
- `test`: `pytest>=7.4.0`, `pytest-cov>=4.1.0`, `pytest-mock>=3.12.0`

### Conditional imports observed in source
- `dotenv` (in `fyers_loader.py`)
- `aiohttp` (in `upstox_recorder.py`)
- `websockets` (in `upstox_recorder.py`)
- `scipy` (in `validation.py`)
- `pyarrow` (for parquet I/O throughout)

---

## 3. Entry Points

### Scheduled production entry point
**`/home/chappie/dev/apps/ATLAS/scripts/daily_market_scan.py`** — Scheduled at 9:00 AM IST Mon–Fri via GitHub Actions. Fetches market data from NSE/Moneycontrol/ET/LiveMint/Yahoo/Reuters, generates a markdown report under `market-scan/YYYY-MM-DD-gitcop-neo-market-scan.md`. Has `if __name__ == "__main__": sys.exit(main())`.

### Lobster pipeline scripts (chained via stdin/stdout)
| Absolute Path | Role in Pipeline |
|---|---|
| `/home/chappie/dev/apps/ATLAS/scripts/collect_data.py` | Step 1: fetches Nifty 50 + stock bars from yfinance, outputs JSON |
| `/home/chappie/dev/apps/ATLAS/scripts/compute_features.py` | Step 2: reads JSON from stdin, computes RSI/EMA/ATR/VWAP, outputs JSON |
| `/home/chappie/dev/apps/ATLAS/scripts/rank_signals.py` | Step 3: reads features from stdin, generates ranked signals, outputs JSON |
| `/home/chappie/dev/apps/ATLAS/scripts/publish_scan.py` | Step 5: reads JSON from stdin, writes `market-scan/YYYY-MM-DD-scan.json` |

### Lobster pipeline definition
**`/home/chappie/dev/apps/ATLAS/atlas-scan.lobster`** — Defines the 5-step pipeline (collect → features → signals → approve [human gate required] → publish) with an approval step between signals and publish.

### Package entry point
**`/home/chappie/dev/apps/ATLAS/atlas/__init__.py`** — Package init re-exports `StateSnapshot`, `compute_from_bars`, `DecisionProposal`, `Outcome`, `grade_outcome`, `EvalEntry`, `RiskVerdict`, `VetoReason`.

### Agent entry point
**`/home/chappie/dev/apps/ATLAS/validate_agents.py`** — `python validate_agents.py` validates YAML frontmatter in `.github/agents/`.

### Modules with `if __name__ == "__main__"` blocks (runnable directly)
- `/home/chappie/dev/apps/ATLAS/atlas/state_snapshot.py` (line 209)
- `/home/chappie/dev/apps/ATLAS/atlas/journal.py` (line 476)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/data.py` (line 635)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/strategies.py` (line 747)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/strategy_spec.py` (line 266)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py` (line 215)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/bhavcopy.py` (line 412)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/option_chain.py` (line 251)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/reference_data.py` (line 545)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/fyers_loader.py` (line 334)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/storage.py` (line 509)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/symbol_mapper.py` (line 390)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/rate_limiter.py` (line 136)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/upstox_recorder.py` (line 560)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/daily_routine.py` (line 265)
- `/home/chappie/dev/apps/ATLAS/atlas/quant/experiment_registry.py` (line 715)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py` (line 786)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine_adapter.py` (line 608)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/data_adapter.py` (line 359)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/optopsy_runner.py` (line 360)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/validation.py` (line 552)
- `/home/chappie/dev/apps/ATLAS/atlas/backtest/integration_test.py` (line 223)

---

## 4. Test Files and Test Configuration

### Test files (pytest)
| Absolute Path | Module Under Test | Lines |
|---|---|---|
| `/home/chappie/dev/apps/ATLAS/tests/test_quant_features.py` | `atlas/quant/features.py` — RSI, EMA, ATR, VWAP, SMA, Bollinger Bands, MACD, Stochastic, Opening Range, Gap, compute_all_features | 343 |
| `/home/chappie/dev/apps/ATLAS/tests/test_quant_strategies.py` | `atlas/quant/strategies.py` — Signal, Direction, Horizon, ORBStrategy, VWAPReversionStrategy, GapFadeStrategy, Strategy registry | 385 |
| `/home/chappie/dev/apps/ATLAS/tests/test_quant_data.py` | `atlas/quant/data.py` — YFinanceLoader, ParquetCollector, load_bars, DataLoader ABC | 66 |
| `/home/chappie/dev/apps/ATLAS/tests/test_state_snapshot.py` | `atlas/state_snapshot.py` — StateSnapshot dataclass, compute_from_bars | 94 |
| `/home/chappie/dev/apps/ATLAS/tests/test_decision_proposal.py` | `atlas/decision_proposal.py` — DecisionProposal dataclass | 118 |
| `/home/chappie/dev/apps/ATLAS/tests/test_journal.py` | `atlas/journal.py` — Journal ledger, RiskVerdict, VetoReason, cycle entries | 334 |

### Test configuration
**`/home/chappie/dev/apps/ATLAS/pyproject.toml`** — `[tool.pytest.ini_options]`:
- `testpaths = ["tests"]`
- `python_files = ["test_*.py"]`
- `python_classes = ["Test*"]`
- `python_functions = ["test_*"]`
- `addopts = "-v --tb=short"`
- `filterwarnings = ["ignore::DeprecationWarning"]`

**`/home/chappie/dev/apps/ATLAS/pyproject.toml`** — `[tool.ruff]`: line-length 100, target py311, select E/W/F/I/N/UP/B/C4/T20, ignore E501/B008/T201/S101/S106
**`/home/chappie/dev/apps/ATLAS/pyproject.toml`** — `[tool.mypy]`: python_version 3.11, warn_return_any, disallow_untyped_defs false, strict false

### CI commands (per README)
- `pip install -e ".[dev]"` then `pytest -q`, `ruff check .`
- No `conftest.py`, `pytest.ini`, `setup.cfg`, `tox.ini`, or `Makefile` found

### Backtest integration test (runnable module, not pytest)
**`/home/chappie/dev/apps/ATLAS/atlas/backtest/integration_test.py`** — Full backtest + validation battery with mock data adapter, experiment registry, Gate R1 evaluation. Run via `python atlas/backtest/integration_test.py`.

---

## 5. GitHub Actions Workflows

Two workflow files found under `/home/chappie/dev/apps/ATLAS/.github/workflows/`:

### 5a. `/home/chappie/dev/apps/ATLAS/.github/workflows/ci.yml`
**Name:** CI (pytest)

| Aspect | Detail |
|---|---|
| Triggers | `push` to `Mark-2` branch; `pull_request` to `Mark-2` branch |
| Permissions | `contents: read` |
| Jobs | `test`, `lint`, `typecheck` |
| `test` job | Ubuntu latest, Python 3.11, 15-min timeout; `pip install -e ".[test]"`; `pytest --cov=atlas --cov-report=term-missing --cov-report=xml`; uploads coverage to Codecov (`codecov/codecov-action@v4`, `if: always()`) |
| `lint` job | Ubuntu latest, Python 3.11, 10-min timeout; `pip install ruff`; `ruff check .`; `ruff format --check .` |
| `typecheck` job | Ubuntu latest, Python 3.11, 10-min timeout; `pip install -e ".[dev]"`; `mypy atlas/` |

### 5b. `/home/chappie/dev/apps/ATLAS/.github/workflows/daily-market-scan.yml`
**Name:** Daily Market Scan (9 AM IST)

| Aspect | Detail |
|---|---|
| Triggers | `schedule`: cron `30 3 * * 1-5` (3:30 AM UTC = 9:00 AM IST, Mon–Fri only); `workflow_dispatch` (manual trigger) |
| Permissions | `contents: write` |
| Job | `market-scan` — Ubuntu latest, 30-min timeout |
| Steps | 1) Checkout repo (GITHUB_TOKEN, fetch-depth 0); 2) Set up Python 3.11; 3) Install `requests beautifulsoup4 lxml python-dateutil pytz`; 4) Run `python scripts/daily_market_scan.py`; 5) Commit and push `market-scan/` if changes exist (`git add -f market-scan/`) |

### Additional GitHub config
| Absolute Path | Description |
|---|---|
| `/home/chappie/dev/apps/ATLAS/.github/copilot-instructions.md` | Copilot instructions — architecture overview, conventions (rule_based fallback, Asia/Kolkata, research-only/paper-trading) |
| `/home/chappie/dev/apps/ATLAS/.github/agents/` | Six custom agent definitions: ben.md, director.md, goldmen_intern.md, mergesmith.md, pacman.md, sensei.md |

---

## 6. Trading / Backtest Modules

### Core architecture modules (`atlas/`)
| Absolute Path | One-Line Summary |
|---|---|
| `/home/chappie/dev/apps/ATLAS/atlas/__init__.py` | Package init — re-exports StateSnapshot, DecisionProposal, EvalEntry, Outcome, grade_outcome, EvalEntry, RiskVerdict, VetoReason, compute_from_bars |
| `/home/chappie/dev/apps/ATLAS/atlas/state_snapshot.py` | L2: Immutable `StateSnapshot` frozen dataclass — the only thing the model sees; computes EMA, RSI, ATR, realised vol, trend slope from OHLCV bars |
| `/home/chappie/dev/apps/ATLAS/atlas/decision_proposal.py` | L4: `DecisionProposal` dataclass — structured hand-off (action, confidence, size_hint, stop_hint, rationale) between analysis and execution |
| `/home/chappie/dev/apps/ATLAS/atlas/eval_set.py` | L6: `Outcome` enum (TARGET_HIT/STOP_HIT/EXPIRED/NOT_TRIGGERED), `grade_outcome()` mechanical grading from bars, `compute_metrics()` (hit rate, avg R, confidence calibration, intraday/swing split) |
| `/home/chappie/dev/apps/ATLAS/atlas/journal.py` | L5: Append-only JSONL ledger at `.journal/ledger.jsonl`; `VetoReason` enum, `RiskVerdict` dataclass, cycle/proposal/verdict/order/PnL write/read API, `get_ledger_stats()` |

### Quant layer (`atlas/quant/`)
| Absolute Path | One-Line Summary |
|---|---|
| `/home/chappie/dev/apps/ATLAS/atlas/quant/__init__.py` | Package init — re-exports all key classes (loaders, features, strategies, specs, cost model, storage, symbol mapper, rate limiters, Upstox recorder, daily routine) |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/data.py` | L1: `DataLoader` ABC, `YFinanceLoader` (yfinance OHLCV with parquet cache), `ParquetCollector` (1-min Nifty 50 collector with gap/dup/tz checks), `load_bars()` convenience |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py` | Pure technical indicators: RSI, EMA, ATR, VWAP, SMA, Bollinger Bands, MACD, Stochastic, Opening Range, Gap/Overnight Gap, `compute_all_features()` |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/strategies.py` | L3: `Strategy` ABC, `Signal` dataclass, `Direction`/`Horizon` enums, `ORBStrategy`, `VWAPReversionStrategy`, `GapFadeStrategy`, `DebitSpreadStrategy`, `STRATEGY_REGISTRY` (orb, vwap_reversion, gap_fade, debit_spread) |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/strategy_spec.py` | `StrategySpec` dataclass per playbook §6.1 — versioned option strategy spec (legs, entry/exit rules, liquidity filters, sizing, regime tags); `LegSpec`, `StrategyFamily`, `OptionType`, `OrderType`, `ProductType` enums; `create_example_bull_call_spread()` |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py` | Indian F&O cost model: brokerage, STT, exchange, SEBI, stamp duty, GST, slippage, `double_cost_check()`, `calculate_round_trip()`; `CostResult` dataclass |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/bhavcopy.py` | NSE F&O bhavcopy downloader/parser (handles 2024 format change), partitioned parquet output, holiday calendar, gap/dup validation |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/option_chain.py` | Background option chain snapshot collector (Fyers API), runs during market hours 09:15–15:30 IST, partitioned parquet by date/expiry/strike |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/reference_data.py` | Versioned reference data: `ContractSpec` (lot sizes, expiries), `ChargeConfig`, `Holiday`, `ReferenceDataManager` (trading days, F&O ban list, events, expiry calculation, persistence to JSON) |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/fyers_loader.py` | `FyersLoader(DataLoader)` — Fyers API client for live quotes, historical candles, option chain, expired F&O data; requires `.env` credentials |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/storage.py` | `StorageManager` — Parquet partitions + SQLite (`data/experiments.db`) with tables: ideas, backtest_runs, validation_results, trades, orders, fills, position_snapshots, reconciliation |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/symbol_mapper.py` | Unified broker symbol mapping (Upstox + Fyers) → `UnifiedSymbol`; downloads instrument files, builds bidirectional maps, caches to parquet |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/rate_limiter.py` | Token-bucket rate limiters per broker (Upstox REST/WebSocket, Fyers REST/WebSocket/History); `RateLimiterRegistry` |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/upstox_recorder.py` | Upstox WebSocket recorder (full mode, Greeks), `UpstoxAuth` (OAuth2), `UpstoxFeed` (reconnect with backoff), `UpstoxRecorder` (daily routine integration), `QuoteData` dataclass |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/daily_routine.py` | `DailyRoutine` scheduler per runbook: 08:30 morning prep, 09:15–15:30 market recording, 15:45 wrapup, 16:30 bhavcopy, night backfill + backup; `run_scheduler()` loop |
| `/home/chappie/dev/apps/ATLAS/atlas/quant/experiment_registry.py` | SQLite experiment registry per playbook §6.6 — ideas, runs, decisions, orders, fills, positions, pnl_curve tables; `register_idea()`, `record_run()`, `record_decision()`, deflated Sharpe trial counting |

### Backtest layer (`atlas/backtest/`)
| Absolute Path | One-Line Summary |
|---|---|
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/__init__.py` | Package init (docstring only) |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py` | `BacktestEngine` — pandas replay engine per playbook §6.4: era rules (4 eras 2018–2026+), cost model, next-session-open entry, stop-limit modeling, time exits, regime tagging, metrics (win rate, profit factor, expectancy, max DD, Sharpe) |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine_adapter.py` | `AdaptiveBacktestEngine` — backtest engine using `BacktestDataAdapter` for option chain data; delta-based strike selection, liquidity checks (OI/volume/spread) |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/data_adapter.py` | `BacktestDataAdapter` — connects engine to ATLAS data layer (FyersLoader, option chain, storage); mock mode for testing; `create_backtest_adapter()` factory |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/optopsy_runner.py` | `OptopsyRunner` — cross-check runner; installs pinned Optopsy commit, prepares input data, runs backtest, parses results, `cross_check()` within 15% tolerance |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/validation.py` | Validation battery per playbook §6.5: deflated Sharpe ratio, PBO, null tests, walk-forward/OOS, engine cross-check (Optopsy), stress tests, parameter sensitivity, `run_full_validation()`, Gate R1 promotion criteria |
| `/home/chappie/dev/apps/ATLAS/atlas/backtest/integration_test.py` | Integration test: full backtest + validation + experiment registry + gate R1; uses mock adapter |

---

## 7. README, Docs, and Configuration Files Describing Project Purpose

| Absolute Path | Description |
|---|---|
| `/home/chappie/dev/apps/ATLAS/README.md` | **Primary project description**: ATLAS = "Autonomous Trading Logic & Analysis System — AI-driven research and decision system for Indian markets." Ranks a fixed stock universe pre-market, writes JSON shortlist for STYX. Research only, no order placement. Scheduled entry: `scripts/daily_market_scan.py`. Documents layout, setup, tests, CI, roadmap, recovery (tag `archive/pre-cleanup-2026-11-14` has the old 6-layer trading core). |
| `/home/chappie/dev/apps/ATLAS/pyproject.toml` | Project config: name `atlas`, v0.1.0, Python >=3.11, MIT license, deps, pytest/ruff/mypy config, setuptools packages find `atlas*` |
| `/home/chappie/dev/apps/ATLAS/.github/copilot-instructions.md` | Copilot instructions: architecture overview (`StateSnapshot` → `DecisionProposal` → journal → quant modules → daily scan → eval), conventions (rule_based fallback, Asia/Kolkata, research-only/paper-trading), references README and `ATLAS_NEXT_STEPS.md` |
| `/home/chappie/dev/apps/ATLAS/.github/agents/sensei.md` | Agent def: ATLAS Architecture Assistant — agent creation, 6-layer management, market analysis, quant report workflow coordinator |
| `/home/chappie/dev/apps/ATLAS/.github/agents/ben.md` | Agent def: Bug Fix Specialist — L1-L6 bug diagnosis/fix, 35 known bugs tracked, layer contracts table |
| `/home/chappie/dev/apps/ATLAS/.github/agents/pacman.md` | Agent def: Bug Finder — systematic scanning, architectural violation detection, test gap analysis, structured bug reports |
| `/home/chappie/dev/apps/ATLAS/.github/agents/mergesmith.md` | Agent def: Platform Engineer — repo integration + feature engineering across L1-L6 |
| `/home/chappie/dev/apps/ATLAS/.github/agents/goldmen_intern.md` | Agent def: Indian equity market scan agent — daily scan generation, source discipline, Quant Report generation → Sensei → Director loop |
| `/home/chappie/dev/apps/ATLAS/.github/agents/director.md` | Agent def: Market Intelligence Reviewer — executive review of intern reports, Quant Report Review Protocol (deflated Sharpe >1.0, 2× cost stress, honest verdict) |
| `/home/chappie/dev/apps/ATLAS/docs/agents/domain.md` | Domain docs conventions: read GLOSSARY.md and docs/adr/, use glossary vocabulary, flag ADR conflicts |
| `/home/chappie/dev/apps/ATLAS/docs/agents/triage-labels.md` | Triage label mapping: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix |
| `/home/chappie/dev/apps/ATLAS/docs/agents/issue-tracker.md` | GitHub issue tracker conventions: gh CLI usage, PRs as triage surface, wayfinding operations |
| `/home/chappie/dev/apps/ATLAS/atlas-scan.lobster` | Lobster pipeline: collect_data → compute_features → rank_signals → approve (human gate) → publish_scan |
| `/home/chappie/dev/apps/ATLAS/validate_agents.py` | Validates YAML frontmatter (name, description, tools) in `.github/agents/*.md` |
| `/home/chappie/dev/apps/ATLAS/.gitignore` | Gitignore: Python cache, venvs, dist, IDE, test artifacts, env files, logs, `.journal/`, `market-scan/*.md` (except .gitkeep), `bugs/` |

---

## Key Architectural Notes for prime

1. **Pure Python project** — no other languages; Python 3.11+ required.

2. **Two coexisting concerns**:
   - **Market scan / research agent** (`scripts/daily_market_scan.py`, `atlas/state_snapshot.py`, `atlas/decision_proposal.py`, `atlas/journal.py`, `atlas/eval_set.py`) — ranks stocks pre-market, writes shortlist JSON for STYX, research-only.
   - **Options backtesting engine** (`atlas/quant/`, `atlas/backtest/`) — full NIFTY options backtest engine with era-correct rules (4 eras: pre-2024-nov, 2024-nov-to-2025-aug, 2025-sep-to-2025-dec, 2026-jan-onward), cost model, validation battery (deflated Sharpe, PBO, null tests, walk-forward, Optopsy cross-check), experiment registry.

3. **Production entry point**: `scripts/daily_market_scan.py` (scheduled 9 AM IST Mon–Fri via GitHub Actions). The backtest modules are a separate research/validation layer, not wired into the daily scan.

4. **Tests**: 6 pytest test files covering features, strategies, data, state snapshot, decision proposal, journal. No dedicated pytest tests for backtest engine/validation/experiment_registry directly — `integration_test.py` exercises them as a runnable script.

5. **Workflows**: Only `ci.yml` (pytest/ruff/mypy on `Mark-2` branch) and `daily-market-scan.yml` (9 AM IST scan, commits reports). No dedicated backtest CI workflow.

6. **The old 6-layer trading core** (orchestrator, research_ai, risk_verdict, rag_corpus, brokers/kite_adapter) was removed; archived at git tag `archive/pre-cleanup-2026-11-14` per README.

7. **Data files**: `data/experiments.db` and `data_test/*.db` are SQLite databases (git-tracked). `market-scan/` contains committed markdown reports and one JSON scan file.

---

[END OF EXPLORE REPORT]

---

## Section 2: General — Technical Risks and Unknowns

[PASTE THE FULL GENERAL REPORT BELOW]

# ATLAS: Technical Risks & Unknowns

## 1. Summary of ATLAS
ATLAS is a pure-Python (3.11+, setuptools) trading/research platform with two coexisting, **not wired-together** concerns: a pre-market stock research/shortlisting agent for STYX (`scripts/daily_market_scan.py`, `atlas/state_snapshot.py`, `atlas/decision_proposal.py`, `atlas/journal.py`) scheduled at 9 AM IST Mon–Fri via GitHub Actions, and a separate NIFTY options backtesting/validation engine (`atlas/quant/`, `atlas/backtest/`) with era-correct rules across four regulatory eras and a statistical validation battery. The daily scan is research-only and produces committed markdown/JSON under `market-scan/`; backtesting is a research/validation layer only.

## 2. Technical risks
- **`/home/chappie/dev/apps/ATLAS/scripts/daily_market_scan.py`** — scrapes/parses six external financial sources (NSE, Moneycontrol, ET, LiveMint, Yahoo, Reuters) via bs4/lxml; brittle to site structure changes, rate limits, and blocking; protected only by the scan workflow itself with a 30-minute timeout.
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/data.py` (line 635)** — market data ingestion depends on external APIs (yfinance, Fyers); `dotenv` import is conditional, so credential loading is implicit.
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/fyers_loader.py` (line 334)** — broker API integration with conditional `dotenv`; auth/credential handling risk (secrets must live outside the repo per AGENTS.md).
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/upstox_recorder.py` (line 560)** — real-time recording via aiohttp/websockets; conditional imports add environment-dependent failure modes.
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py` (line 215)** — transaction-cost accuracy directly determines backtest validity; errors silently distort economics.
- **`/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py` (line 786)** — complex era-correct rule logic across 4 eras (pre-2024-nov, 2024-nov-to-2025-aug, 2025-sep-to-2025-dec, 2026-jan-onward); a bug in era selection silently corrupts results.
- **`/home/chappie/dev/apps/ATLAS/atlas/backtest/validation.py` (line 552)** — validation battery (deflated Sharpe, PBO, null tests, walk-forward, Optopsy cross-check); `scipy` import is conditional, and statistical validity hinges on correct implementation.
- **`/home/chappie/dev/apps/ATLAS/atlas/backtest/optopsy_runner.py` (line 360)** — couples backtest results to an external Optopsy cross-check; external dependency drift risk.
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/experiment_registry.py` (line 715)** — backed by git-tracked SQLite `data/experiments.db`; concurrent-write corruption, schema drift, and binary merge-conflict risk with no migration tooling described.
- **`/home/chappie/dev/apps/ATLAS/atlas/quant/symbol_mapper.py` (line 390)**, **`atlas/quant/reference_data.py` (line 545)** — symbol/reference-data correctness errors propagate into both scans and backtests.
- **`/home/chappie/dev/apps/ATLAS/data/experiments.db` + `data_test/*.db`** — git-tracked SQLite binaries; size growth, noisy diffs, merge conflicts; no migration/versioning story.
- **`/home/chappie/dev/apps/ATLAS/market-scan/`** — committed markdown reports plus one JSON; `git add -f` in the workflow hints `.gitignore` may exclude them, risking unintended commits or exposure of research output.
- **No `conftest.py`, `pytest.ini`, `setup.cfg`, `tox.ini`, or `Makefile`** — test invocation relies solely on `pyproject.toml`; weaker local reproducibility and onboarding.
- **Lobster pipeline** (`collect_data.py → compute_features.py → rank_signals.py → publish_scan.py`) — includes a human "approve" gate between signals and publish; manual step is an automation failure point with undefined SLA.
- **`/home/chappie/dev/apps/ATLAS/validate_agents.py`** — validates YAML frontmatter in `.github/agents/`; malformed agent definitions can break agent tooling, and it is not clearly enforced in CI.

## 3. Unknowns / gaps
- Whether `scripts/daily_market_scan.py` output is actually consumed by STYX downstream, or how the shortlist JSON is used beyond being committed to `market-scan/`.
- Why the backtest engine is explicitly **not wired into the daily scan** — intentional architectural separation or unfinished integration.
- Where broker/exchange credentials (Fyers, Upstox, NSE) are stored (env vars? dotenv? secret manager?) — report only says never to commit them.
- Test coverage gaps: no dedicated pytest tests for backtest engine, validation battery, or experiment registry; `atlas/backtest/integration_test.py` is a runnable script (mock adapter), not part of pytest, so CI (`pytest --cov=atlas`) may not exercise it.
- No dedicated backtest CI workflow — backtest regressions are only caught ad hoc via `integration_test.py`.
- Purpose of the single JSON scan file vs. many markdown reports in `market-scan/`; whether STYX consumes the JSON.
- Error handling / retry policy for external fetches in `daily_market_scan.py` is not described.
- Whether `validate_agents.py` is enforced in CI (not in the listed `ci.yml` steps).
- `data/experiments.db` schema and migration strategy are unknown.

## 4. What general would NOT do (out of scope per the explore report)
- **Do not wire the backtest engine into the daily scan** — `atlas/quant/` and `atlas/backtest/` are explicitly a separate research/validation layer, NOT wired into `scripts/daily_market_scan.py`.
- **Do not run backtests as part of CI** — no dedicated backtest CI workflow exists; `integration_test.py` is a runnable script, not a pytest test.
- **Do not touch the old 6-layer trading core** (orchestrator, research_ai, risk_verdict, rag_corpus, brokers/kite_adapter) — it is removed and archived at git tag `archive/pre-cleanup-2026-11-14`.
- **Do not write secrets** (passwords, tokens, API keys, brokerage credentials) into chat or memory files; store pointers only.
- **Do not make destructive deletions, use `sudo`, or `git push`** unless explicitly asked in the current prompt.
- **Do not treat `market-scan/` output as production trading signals** — it is a research-only shortlist for STYX.
- **Do not extend CI beyond what is defined** — `ci.yml` covers pytest/ruff/mypy on the Mark-2 branch only; `daily-market-scan.yml` covers the scan only.
- **Do not modify agent definitions in `.github/agents/`** without running `validate_agents.py` (and it is not clearly CI-enforced).

---

[END OF GENERAL REPORT]

---

## Section 3: Plan — Smallest Safe Next Improvement and Test Plan

[PASTE THE FULL PLAN REPORT BELOW]

# Plan: ATLAS Smallest Safe Next Improvement

Reporting to **prime** (plan subagent). Planning only — no implementation, no file changes, no commit, no push. Based solely on the two reports provided; no tools run against the repo.

---

## 1. Recommended improvement (one sentence + rationale)

**Add a single dedicated pytest module `tests/test_experiment_registry.py` that exercises the read-path and schema consistency of `atlas/quant/experiment_registry.py` against the existing `data_test/` SQLite databases (never production `data/experiments.db`), so the experiment registry is covered by the already-defined CI `pytest --cov=atlas` run without adding any CI step.**

Rationale: the reports name "no dedicated pytest tests for ... experiment registry" as a concrete test-coverage gap, and flag concrete risks around the git-tracked `data/experiments.db` (concurrent-write corruption, schema drift, no migration tooling). A read-only test suite using `data_test/` fixtures addresses that gap directly and safely.

---

## 2. Why it's the smallest safe choice (ties to reported risks/gaps)

- **Single new test file, no source changes** — only `tests/` is added; `atlas/` source is untouched.
- **Respects CI boundary** — CI already runs `pytest -q` / `pytest --cov=atlas`; the new module is picked up automatically, so no workflow file is added or modified (honors "do not extend CI beyond what is defined").
- **Respects backtest boundary** — this tests the experiment registry, not the backtest engine; no backtests are added to pytest (honors "do not run backtests as part of CI" and "do not wire backtest into daily scan").
- **Respects data boundary** — tests use `data_test/` fixtures only; production `data/experiments.db` is never opened for write (honors the git-tracked SQLite binary risk).
- **Touches nothing else** — no workflows, no agent definitions, no `market-scan/`, no secrets.

---

## 3. Files you would touch (absolute paths only, no changes made)

- `/home/chappie/dev/apps/ATLAS/tests/test_experiment_registry.py` — new pytest module (the only file I would create/modify).
- `/home/chappie/dev/apps/ATLAS/atlas/quant/experiment_registry.py` — system under test, read-only reference.
- `/home/chappie/dev/apps/ATLAS/data_test/` — existing test SQLite DBs, read-only fixtures (never `data/experiments.db`).
- `/home/chappie/dev/apps/ATLAS/pyproject.toml` — pytest config, read-only reference confirming CI already runs `pytest`.

---

## 4. Test plan (commands, what to verify, expected outcome) — no implementation

**Commands to run:**
```
cd /home/chappie/dev/apps/ATLAS
python -m pytest tests/test_experiment_registry.py -v
python -m pytest -q
```

**What to verify:**
- New tests import and call `atlas/quant/experiment_registry.py` read paths.
- All DB operations target `data_test/*.db` fixtures only; production `data/experiments.db` is never opened (and never written).
- Schema/version consistency checks on the test DBs pass.
- Any write-like registry operation is performed on a temporary copy of a test DB and leaves the original fixture byte-identical.
- `ruff check .` still passes on the new file (lint is already in CI).

**Expected outcome:**
- `tests/test_experiment_registry.py` passes (new coverage of the previously untested registry).
- Full `pytest -q` suite result is unchanged except for the added passing tests (no regressions in the other 6 test files).
- `data/experiments.db` mtime/hash unchanged; no workflow, agent, or `market-scan/` file modified.

---

## 5. What you would NOT do (out-of-scope per reports)

- Do **not** wire the backtest engine into `scripts/daily_market_scan.py` (explicitly separate research/validation layer).
- Do **not** add or modify `.github/workflows/ci.yml` or `.github/workflows/daily-market-scan.yml` (do not extend CI beyond what is defined).
- Do **not** run backtests as part of CI / pytest (no backtest tests added to `tests/`).
- Do **not** modify `data/experiments.db` or any git-tracked SQLite binary.
- Do **not** write secrets, tokens, API keys, or brokerage credentials.
- Do **not** touch `.github/agents/` without running `validate_agents.py`.
- Do **not** touch `market-scan/` output (research-only, not production signals).
- No `sudo`, destructive deletion, `git commit`, or `git push`.

---

[END OF PLAN REPORT]

---

## Section 4: Juno — Trading Logic and Backtest/Feature-Engineering Assumptions Review

[PASTE THE FULL JUNO REPORT BELOW]

Juno Quant Review — ATLAS Trading Logic & Backtest Assumptions

This review is based strictly on the explore report. No tools were run and no repo files were read directly. All path references are absolute paths as reported.

---

## 1. Quant Risks

### Trading logic

**a) Technical-indicator-only strategies with no regime filter — `/home/chappie/dev/apps/ATLAS/atlas/quant/strategies.py`**
`ORBStrategy`, `VWAPReversionStrategy`, `GapFadeStrategy`, and `DebitSpreadStrategy` are all purely technical. ORB whipsaws in choppy/sideways sessions; VWAP reversion fails in strong trending days; gap fade loses on "gap-and-go" momentum days. There is no regime filter (e.g., trend vs. range, volatility regime, India VIX regime) reported in `strategies.py` or `strategy_spec.py` to deactivate plays when conditions are unfavorable. This is a structural source of consecutive losses.

**b) No position-concentration or correlation limits — `/home/chappie/dev/apps/ATLAS/atlas/quant/strategy_spec.py` and `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
`StrategySpec` covers legs, entry/exit, liquidity filters, sizing, and regime tags, but nothing in the report mentions portfolio-level correlation caps, sector caps, or maximum concurrent positions. A NIFTY options book plus stock scans could easily stack correlated delta risk. No max drawdown-per-strategy or circuit-breaker logic is described.

**c) Debit spread execution risk — `/home/chappie/dev/apps/ATLAS/atlas/quant/strategies.py`**
`DebitSpreadStrategy` is a multi-leg options play. The report does not describe legging risk (entering one leg then the other at a worse price), nor whether exits are simultaneous or legged. In illiquid F&O strikes, legged execution can turn a defined-risk spread into an unintended naked leg.

**d) Research-to-live wiring gap — `/home/chappie/dev/apps/ATLAS/scripts/daily_market_scan.py`, `/home/chappie/dev/apps/ATLAS/atlas/state_snapshot.py`, `/home/chappie/dev/apps/ATLAS/atlas/decision_proposal.py`, `/home/chappie/dev/apps/ATLAS/atlas/journal.py`, `/home/chappie/dev/apps/ATLAS/atlas/eval_set.py`**
The scan ranks stocks pre-market and writes a JSON shortlist for STYX, described as "research-only" and "NOT wired into daily scan" relative to the options backtest engine. The disconnect means the backtested edge (options engine) is not necessarily the same universe/signal set as the live scan. Strategy drift between research and execution is a major quant risk.

**e) Next-session-open entry — `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
Entries are modeled at the next session open. This is an implementation-shortfall assumption: the open auction in Indian F&O can be volatile, and backtests that assume fills at the open print will overstate performance relative to live marketable-limit entries.

### Backtest assumptions

**f) Intrabar fill illusion on 1-minute data — `/home/chappie/dev/apps/ATLAS/atlas/quant/data.py`**
`ParquetCollector` collects 1-minute Nifty 50 bars; options backtests presumably use these or similar. With 1-minute OHLCV, stop-loss and target fills inside a bar cannot be verified — a stop may be breached intrabar and the backtest may still show a fill at the bar close or next bar open. This biases stop-loss results favorable.

**g) Lookahead risk in feature computation — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py`**
`compute_all_features()` combines RSI, EMA, ATR, VWAP, SMA, Bollinger Bands, MACD, Stochastic, Opening Range, Gap/Overnight Gap. If any feature uses future bars (e.g., a rolling window centered, or a "gap" computed after the close), the backtest leaks future information. No explicit lookahead guard or feature pipeline ordering is reported.

**h) Regime tagging lookahead — `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
"Regime tagging" is listed among engine outputs, but the report does not state whether regime is computed from expanding/forward-only data or full-sample data. Full-sample regime labels in a backtest are classic lookahead bias.

**i) Deflated Sharpe / PBO trial counting — `/home/chappie/dev/apps/ATLAS/atlas/backtest/validation.py`**
Deflated Sharpe and PBO require an accurate count of independent trials (parameter combinations × backtests). The experiment registry (`register_idea`, `record_run`) tracks runs, but if the parameter grid or search space isn't fully enumerated in the trial count, PBO will be understated and overfitting will go undetected.

**j) Optopsy cross-check tolerance too wide — `/home/chappie/dev/apps/ATLAS/atlas/backtest/optopsy_runner.py`**
Cross-check tolerance is "within 15%". For path-dependent options strategies (stops, greeks, pin risk), a 15% variance in PnL between engines is large enough to hide model error (e.g., different fill assumptions, spread models, or settlement conventions). A cross-check that passes at 15% does not validate the backtest.

**k) Mock adapter in integration test — `/home/chappie/dev/apps/ATLAS/atlas/backtest/integration_test.py`**
The full integration test uses a mock adapter. Mock data can encode the same assumptions as the engine, so the test validates plumbing more than it validates realism. Live data gaps (stale option chain, missing ticks) won't be caught.

**l) Era discontinuities — `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
Four eras (pre-2024-nov, 2024-nov-to-2025-aug, 2025-sep-to-2025-dec, 2026-jan-onward) with "era-correct rules". Abrupt rule changes at era boundaries can create artificial PnL jumps and make parameter stability hard to assess. Walk-forward should explicitly test across era boundaries.

**m) Symbol mapping errors — `/home/chappie/dev/apps/ATLAS/atlas/quant/symbol_mapper.py`**
UnifiedSymbol mapping between Upstox and Fyers. A mapping mismatch (wrong expiry/strike/option type) in backtest vs. live silently corrupts the entire PnL curve. No reconciliation between broker symbol and exchange symbol is described.

**n) Ban-list staticness — `/home/chappie/dev/apps/ATLAS/atlas/quant/reference_data.py`**
`ReferenceDataManager` includes an F&O ban list, but if it's refreshed only at bhavcopy time (16:30), intraday ban additions/deletions are missed. Trading a newly banned contract causes order rejection and slippage.

### Feature engineering

**o) No stationarity / normalization reported — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py`**
Features are listed as pure indicators; nothing about differencing, z-scoring, or regime-normalization. Raw price-based features (SMA, EMA levels) are non-stationary, which degrades any ML or signal-combination layer if added later.

**p) Missing volatility regime feature — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py`**
ATR is present, but no India VIX, no term structure of volatility, no IV rank/percentile from option chain. For options strategies (`DebitSpreadStrategy`), IV regime is a primary driver of edge; its absence is a significant gap.

**q) Gap/Overnight Gap feature timing — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py`**
Gap features require previous close and current open. If computed before the current open is known (pre-market scan at 08:30), they either use stale closes or look ahead. Timing of feature availability vs. signal generation isn't specified.

---

## 2. Missing Data or News Needs

**r) Macroeconomic / rates data — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py`**
No RBI repo rate, 10Y government bond yield, CPI, IIP, PMI, or GDP data. For Indian equities and rates-sensitive sectors (banking, auto, realty), macro regime is a first-order driver. Features.py contains only technical indicators.

**n2) Earnings calendar and surprises — `/home/chappie/dev/apps/ATLAS/atlas/decision_proposal.py` and `/home/chappie/dev/apps/ATLAS/atlas/eval_set.py`**
No earnings announcement dates or surprise data. Earnings days produce gaps, IV crush, and wide spreads; ranking stocks pre-market without knowing which names report earnings that day is a material omission.

**s) FII/DII flow data — `/home/chappie/dev/apps/ATLAS/atlas/state_snapshot.py`**
No foreign/institutional flow data, which is a key short-term driver of Indian index and large-cap moves.

**t) News/sentiment — `/home/chappie/dev/apps/ATLAS/atlas/state_snapshot.py`, `/home/chappie/dev/apps/ATLAS/atlas/decision_proposal.py`**
The pre-market scan ranks stocks but the report lists no news ingestion, headline sentiment, or event tagging. Event-driven gaps (policy, geopolitics, corporate action) are invisible to the model.

**u) India VIX / volatility term structure — `/home/chappie/dev/apps/ATLAS/atlas/quant/features.py` and `/home/chappie/dev/apps/ATLAS/atlas/quant/option_chain.py`**
No India VIX index or VIX futures data reported. Option-chain snapshots exist but there's no explicit IV surface/term structure feature needed to size debit spreads or pick strikes.

**v) Corporate actions — `/home/chappie/dev/apps/ATLAS/atlas/quant/data.py` (YFinanceLoader) and `/home/chappie/dev/apps/ATLAS/atlas/quant/bhavcopy.py`**
Dividends, stock splits, bonuses, and rights issues can create artificial gaps and adjust strikes/lot sizes. The report mentions yfinance adjusted close and bhavcopy parsing but not a corporate-actions adjustment layer for backtest continuity.

**w) Sector/industry classification — `/home/chappie/dev/apps/ATLAS/atlas/quant/reference_data.py`**
No sector mapping reported, so portfolio diversification and correlation caps cannot be enforced even if desired.

**x) Bulk/block deal data — not referenced anywhere**
Large client trades often precede moves; no such feed is described.

---

## 3. Cost / Slippage Concerns

**y) Option bid-ask spreads not separately modeled — `/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py`**
`calculate_round_trip()` includes slippage as a line item, but options (especially OTM and weekly NIFTY/BANKNIFTY strikes) have wide, dynamic spreads. A flat or historical-average slippage assumption will understate round-trip cost for debit spreads and multi-leg exits.

**z) Multi-leg legging slippage — `/home/chappie/dev/apps/ATLAS/atlas/quant/strategies.py` and `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine_adapter.py`**
`DebitSpreadStrategy` and delta-based strike selection require simultaneous two-leg fills. If backtest cost is charged per leg at mid or at a fixed spread, it ignores the real cost of crossing the spread on each leg and the risk of one leg filling at a worse price.

**{** Stop-loss slippage on gaps — `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
Stop-limit orders are modeled, but in a gap-open or fast move the stop can be violated and the fill occur far worse than the limit (or not fill at all). The report does not describe gap-through-stop modeling or slippage-on-stop beyond the generic cost model.

**|** Opening-auction slippage — `/home/chappie/dev/apps/ATLAS/atlas/backtest/engine.py`**
Entries at "next-session-open" assume fills at the opening print. In Indian index options, the first minutes have wide spreads and auction imbalance; realized entry will usually be worse than the backtest's open price.

**}** Liquidity staleness — `/home/chappie/dev/apps/ATLAS/atlas/backtest/data_adapter.py` and `/home/chappie/dev/apps/ATLAS/atlas/quant/option_chain.py`**
Liquidity filters use OI/volume/spread, but these come from option-chain snapshots (09:15–15:30) or historical bhavcopy. An option that looked liquid in the snapshot can become illiquid by execution time, especially near expiry or away from ATM. Backtest liquidity checks using stale snapshots overstate executability.

**~** Taxes and statutory charges — `/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py`**
STT on options (especially on exercise/physical settlement), SEBI turnover fees, exchange transaction charges, stamp duty (state-dependent), and GST on brokerage (18%) are listed. The big risk is STT treatment: short-option STT is charged on premium; exercise STT is much higher and is charged on the intrinsic value of the contract. If `calculate_round_trip()` treats all exits as premium trades, it understates cost for ITM options held to expiry or exercised.

**** `double_cost_check()` threshold unknown — `/home/chappie/dev/apps/ATLAS/atlas/quant/cost_model.py`**
The safeguard `double_cost_check()` exists, but no threshold or failure action is reported. If it only warns and doesn't block, costly trades can still be backtested and executed.

---

## Top priorities (my recommendation)

1. **Add a regime filter** (`strategies.py`) — do not trade ORB/VWAP-reversion/gap-fade in the wrong regime; gate on trend/volatility.
2. **Audit lookahead** (`features.py`, `engine.py`) — prove every feature and regime label is computable at signal time, not with full-sample data.
3. **Model intrabar stop slippage** (`data.py`, `engine.py`) — 1-minute bars cannot validate stop fills; consider tick data or conservative intrabar stop assumptions.
4. **Tighten Optopsy tolerance** (`optopsy_runner.py`) and add a live-fill slippage model for options (`cost_model.py`, `engine_adapter.py`) using observed bid-ask, not historical averages.
5. **Add macro/earnings/India VIX feeds** — currently no non-technical data enters features or decisions (`features.py`, `state_snapshot.py`, `decision_proposal.py`).
6. **Separate research/live wiring** (`daily_market_scan.py` → backtest engine) — the scan is research-only and not wired to the backtested options universe; align the two before trusting any signal.

This is research-only commentary; no backtest result should be treated as an expected future return, and no live trading is implied.

— Juno

---

[END OF JUNO REPORT]

---

## Section 5: Orwell — Backtest Methodology, Costs, and Risk Audit

[PASTE THE FULL ORWELL REPORT BELOW]

# ORWELL AUDIT REPORT — FOR PRIME

Source audited: **JUNO QUANT REVIEW (agent 4 report)**, based strictly on the explore report. No tools were run; no repo files were read. All file paths and findings below come from juno's report text only.

---

## 1. AUDIT SUMMARY OF JUNO'S REPORT

**Well-covered by juno:**
- Backtest methodology: intrabar fill illusion on 1-min data, next-session-open entry assumption, regime-tagging lookahead, feature-computation lookahead guard absence, era discontinuities, PBO trial-count undercounting, Optopsy tolerance too wide, mock integration adapter, symbol-mapping corruption risk, static ban-list, stationarity/normalization absence, missing volatility regime feature, gap-feature timing ambiguity.
- Research-to-live wiring: daily_market_scan.py shortlist not wired to backtested options universe; strategy drift risk.
- Risk: no position-concentration/correlation limits, no circuit-breaker, no max drawdown-per-strategy, debit-spread legging risk, technical-indicator-only strategies with no regime filter.
- Cost/slippage: option bid-ask not separately modeled, multi-leg legging slippage, gap stop-loss slippage, opening-auction slippage, liquidity staleness from snapshots/bhavcopy, taxes/statutory charges (STT/SEBI/exchange/stamp/GST), double_cost_check() threshold unknown.
- Missing data: macro/rates, earnings calendar/surprises, FII/DII flows, news/sentiment, India VIX/vol term structure, corporate actions, sector classification, bulk/block deals.

**Missing from juno (not addressed at all):**
- Margin/capital requirement modeling for debit spreads (Indian F&O SPAN/exposure margins).
- Early assignment / auto-exercise / pin risk / expiration-week mechanics for options.
- Trade-level PnL distribution (skew/kurtosis/fat tails); no MAE/MFE analysis.
- Drawdown limits / circuit-breaker enforcement mechanics (only noted as absent).
- Time-of-day / session segmentation analysis (open vs mid-day vs close).
- Slippage/cost sensitivity analysis.
- Survivorship/delisting bias for expired or delisted contracts/beyond symbol-mapping errors.
- Parameter-stability / overfitting analysis beyond PBO trial counting.
- Net-of-cost impact on Sharpe/Sortino (cost drag on metrics).
- Per-contract vs per-trade commission modeling for options.

Overall: juno's report is strong and concrete on methodology, cost, and wiring gaps. It is thinner on options-specific risk mechanics (margin, assignment, pin risk, expiration) and on statistical rigor beyond PBO. No findings are contradicted; all are plausible given the described file layout.

---

## 2. BACKTEST METHODOLOGY FINDINGS (CONCRETE, ACTIONABLE)

| # | File (per juno) | Finding | Impact | Suggested fix | Priority |
|---|-----------------|---------|--------|---------------|----------|
| M1 | `atlas/quant/data.py` | Intrabar fill illusion on 1-minute bars — intrabar stop/target fills cannot be verified; biases stop-loss favorable. | Overstates stop-loss reliability; inflated Sharpe/win rate. | Require tick/sub-minute data or conservative intrabar fill convention (e.g., fill at bar extreme against position); document assumption. | High |
| M2 | `atlas/backtest/engine.py` | Next-session-open entry assumes fill at opening print; opening auction is volatile. | Overstates performance vs live marketable-limit entries; opening-auction slippage unmodeled. | Model opening print as auction-imbalance-affected price; use first-liquid-marketable-limit fill; add opening-auction slippage parameter. | High |
| M3 | `atlas/backtest/engine.py` | Regime tagging: unclear whether expanding/forward-only or full-sample (classic lookahead bias). | Regime signals may leak future info; regime-filter backtests invalid. | Make regime computation explicitly expanding-window/forward-only; add unit test asserting no future leakage. | High |
| M4 | `atlas/quant/features.py` | `compute_all_features()` combines indicators; no explicit lookahead guard or pipeline ordering. | Feature leakage possible; indicator values may reference future bars. | Add lookahead guard/assertion per feature (bar index alignment); document pipeline ordering; shift-sensitive features lagged by one bar. | High |
| M5 | `atlas/backtest/engine.py` | Era discontinuities — 4 eras with abrupt rule changes cause artificial PnL jumps at boundaries. | Walk-forward results distorted; era-boundary jumps look like strategy performance. | Test walk-forward explicitly across era boundaries; normalize/splice era transitions; report per-era metrics separately. | High |
| M6 | `atlas/backtest/validation.py` | PBO trial counting understated — experiment registry tracks runs but parameter grid may not be fully enumerated. | Deflated Sharpe / PBO invalid; overfitting risk hidden. | Fully enumerate parameter grid; use independent trial count for PBO; report raw and deflated Sharpe. | High |
| M7 | `atlas/backtest/optopsy_runner.py` | Optopsy cross-check tolerance 15% too wide for path-dependent options (stops, greeks, pin risk). | Passing at 15% does not validate backtest; model error hidden. | Tighten tolerance; add path-dependent-specific checks (stop triggers, greek breaches, pin proximity). | High |
| M8 | `atlas/backtest/integration_test.py` | Mock adapter validates plumbing, not realism; live data gaps not caught. | False confidence; integration tests don't catch live-feed issues. | Replace/add live-data replay tests; gap-injection and out-of-order-message tests. | Medium |
| M9 | `atlas/quant/symbol_mapper.py` | Upstox↔Fyers UnifiedSymbol mismatch silently corrupts PnL; no reconciliation. | Silent PnL corruption; misattributed fills/PnL to wrong symbol. | Add symbol-mapping reconciliation report; fail-fast on unmapped symbols; log mapping conflicts. | High |
| M10 | `atlas/quant/reference_data.py` | Ban list refreshed only at bhavcopy time (16:30); intraday ban changes missed. | Order rejection/slippage intraday; backtest assumes tradable names that are banned live. | Intraday ban-list refresh; model ban probability; flag banned symbols in backtest. | Medium |
| M11 | `atlas/quant/features.py` | No stationarity/normalization; raw price features (SMA/EMA levels) non-stationary. | Indicator regime unstable across price levels; poor generalizability. | Use returns/log-returns/z-scored features; document normalization pipeline. | Medium |
| M12 | `atlas/quant/features.py`, `atlas/quant/option_chain.py` | No volatility regime feature — no India VIX, IV rank/percentile, term structure. | Debit-spread sizing/strike selection blind to vol regime. | Add India VIX / IV rank / term-structure features; gate strategies on vol regime. | High |
| M13 | `atlas/quant/features.py` | Gap/overnight-gap feature timing unspecified (pre-market 08:30 vs current open). | Signal may use features not yet available at signal time → lookahead. | Define feature-availability timestamp vs signal-generation timestamp; enforce pre-market cutoff. | Medium |
| M14 | `atlas/quant/strategies.py` | Technical-indicator-only strategies; no regime filter to deactivate plays in unfavorable conditions. | Strategies trade through adverse regimes; drawdowns amplified. | Add regime filter (trend/vol) to deactivate or size-down in unfavorable conditions. | High |
| M15 | `atlas/quant/strategy_spec.py`, `atlas/backtest/engine.py` | No position-concentration or correlation limits; no sector caps, max concurrent positions, max drawdown-per-strategy, circuit-breaker. | Concentration risk unmeasured; correlated losses can cascade. | Add portfolio-level risk limits with circuit-breaker; enforce in engine, not just spec. | High |
| M16 | `atlas/quant/strategies.py`, `atlas/backtest/engine_adapter.py` | Debit spread execution/legging risk undescribed — simultaneous vs legged exits unspecified. | Leg risk and one-leg-fill risk unmodeled; PnL overstated. | Model legged vs simultaneous fills; one-leg-fill contingency; per-leg slippage. | High |
| M17 | `scripts/daily_market_scan.py`, `atlas/state_snapshot.py`, `atlas/decision_proposal.py`, `atlas/journal.py`, `atlas/eval_set.py` | Research-to-live wiring gap — scan is research-only shortlist for STYX; not wired to backtested options universe. | Strategy drift between research shortlist and backtested/live universe. | Wire scan output to backtest universe; journal/eval_set must reference same universe; version the universe. | High |

---

## 3. COST/SLIPPAGE FINDINGS

| # | File (per juno) | Finding | Impact | Suggested fix | Priority |
|---|-----------------|---------|--------|---------------|----------|
| C1 | `atlas/quant/cost_model.py` | Option bid-ask spreads not separately modeled; flat/historical slippage understates round-trip cost for OTM/weekly strikes and debit spreads. | Round-trip cost understated; break-even and profitability overstated. | Per-strike/expiry bid-ask model; OTM/weekly penalty; debit spread round-trip = sum of legs. | High |
| C2 | `atlas/quant/strategies.py`, `atlas/backtest/engine_adapter.py` | Multi-leg legging slippage — per-leg mid/fixed spread ignores crossing spread on each leg and one-leg-fill risk. | Two-leg fill cost understated; legged execution risk hidden. | Model crossing spread per leg; one-leg-fill scenario; legged-exit cost model. | High |
| C3 | `atlas/backtest/engine.py` | Stop-loss slippage on gaps — stop-limit modeled but gap-through-stop / worse-than-limit fill not described. | Stop losses filled far worse than limit in gaps; drawdown understated. | Model gap-through-stop fill at gap price (or worse); gap-aware stop model. | High |
| C4 | `atlas/backtest/engine.py` | Opening-auction slippage — entry at next-session-open assumes fill at opening print. | Realized entry worse than opening print; auction imbalance ignored. | Opening-auction slippage parameter; first-liquid-limit fill convention. | High |
| C5 | `atlas/backtest/data_adapter.py`, `atlas/quant/option_chain.py` | Liquidity staleness — OI/volume/spread from snapshots/bhavcopy can become illiquid by execution time near expiry/OTM. | Backtest overstates executability; fills assumed achievable when not executable. | Time-decay liquidity haircut near expiry/OTM; executability flag from live-depth proxy. | Medium |
| C6 | `atlas/quant/cost_model.py` | Taxes/statutory charges — STT on options (premium vs exercise intrinsic value), SEBI, exchange, stamp duty (state-dependent), GST 18% on brokerage; all exits treated as premium trades understates cost for ITM options held to expiry/exercised. | Total cost understated, especially ITM-to-expiry/exercise legs. | Separate STT premium vs exercise; state-dependent stamp; GST on brokerage; exercise-assignment cost path. | High |
| C7 | `atlas/quant/cost_model.py` | `double_cost_check()` threshold unknown — safeguard exists but no threshold/failure action reported; if warn-only, costly trades still backtested/executed. | Safeguard may be toothless; expensive trades flow through. | Publish threshold; define fail vs warn action; block/flag trades exceeding cost budget. | Medium |

---

## 4. RISK GAPS NOT COVERED BY JUNO

These are concrete gaps juno did **not** raise, that Orwell identifies from the described architecture:

- **Margin/capital for debit spreads:** No Indian F&O margin (SPAN + exposure) modeling for multi-leg debit spreads; capital consumption and margin-breach risk unmodeled.
- **Early assignment / auto-exercise / pin risk:** ITM option expiration mechanics, auto-exercise, and pin-risk settlement not described; relevant for exits held to expiry/exercise (ties to C6).
- **Trade-level PnL distribution:** No skew/kurtosis/fat-tail analysis, no MAE/MFE per trade; Sharpe misuse flagged but no Sortino/max-DD enforcement mechanics described.
- **Drawdown limits / circuit-breaker enforcement:** Noted as absent but no enforcement design (hard kill-switch, per-strategy DD halt).
- **Time-of-day / session segmentation:** No open/mid-day/close performance split; opening-auction and close-auction behavior not separated.
- **Slippage/cost sensitivity:** No sensitivity of results to slippage/cost assumptions (what break-even slippage kills the strategy?).
- **Survivorship/delisting beyond symbol mapping:** Expired/delisted contracts removal not addressed (symbol mapping covers mapping errors, not contract removal).
- **Parameter stability / overfitting beyond PBO:** No walk-forward parameter stability or regime-robustness check beyond era boundaries.
- **Net-of-cost metrics:** Sharpe/Sortino reported presumably gross; no net-of-cost Sharpe drag analysis.
- **Per-contract vs per-trade commission:** Options commission convention unspecified.

---

## 5. DUPLICATE CHECK

I cannot run `gh` or search live issues (per instructions, no tools beyond juno's report). Therefore:

- For **every** concrete finding M1–M17 and C1–C7 above: **"no existing issue found" (cannot verify)** — I have no access to the repo's issue history, so I cannot confirm whether a duplicate open issue already exists.
- Consolidation rationale: juno's findings cluster into a small number of root causes (lookahead/engine integrity, cost-model realism, options-specific execution/margin, research-to-live wiring, portfolio risk limits). These are consolidatable into one actionable issue rather than 24 separate tickets.

Prime should run `gh issue list --state open --search "<key terms>"` (e.g., "lookahead", "bid-ask", "Optopsy", "double_cost_check", "symbol_mapper", "ban list") before filing, and comment on any matching open issue instead of creating a new one.

---

## 6. ISSUE DECISION

**Create ONE consolidated issue** (draft below; prime to file via `gh`, since Orwell has no tool access in this session). Concrete findings exist and are actionable.

**Title:** `[orwell][backtest] Consolidated backtest methodology, cost/slippage, and option-execution risk gaps in ATLAS quant pipeline`

**Draft body (plain text, no shell metacharacters):**

```
Source: juno quant review (agent 4), based on explore report. Orwell audit.

This issue consolidates concrete, actionable findings across backtest
methodology, cost/slippage modeling, and option-execution risk. Each
finding lists the file path from juno's report, impact, and suggested fix.
These are root-cause findings suitable for planning by build/plan.

=== BACKTEST METHODOLOGY ===
M1 atlas/quant/data.py — Intrabar fill illusion on 1-minute bars; stop/target fills unverifiable within a bar, biasing stop-loss favorable.
  Fix: require tick/sub-minute data or conservative intrabar fill convention; document assumption.
M2 atlas/backtest/engine.py — Next-session-open entry assumes fill at opening print; opening-auction slippage unmodeled, overstating performance vs live marketable-limit entries.
  Fix: model auction-imbalance-affected opening price; first-liquid-marketable-limit fill; opening-auction slippage parameter.
M3 atlas/backtest/engine.py — Regime tagging lookahead; unclear whether expanding/forward-only or full-sample (classic lookahead bias).
  Fix: forward-only expanding-window regime computation; unit test for no future leakage.
M4 atlas/quant/features.py — compute_all_features() combines indicators; no explicit lookahead guard or pipeline ordering.
  Fix: per-feature lookahead guard/assertion on bar-index alignment; document pipeline ordering; lag shift-sensitive features.
M5 atlas/backtest/engine.py — Era discontinuities; 4 eras with abrupt rule changes cause artificial PnL jumps at boundaries.
  Fix: walk-forward across era boundaries; report per-era metrics separately; normalize era transitions.
M6 atlas/backtest/validation.py — PBO trial counting understated; experiment registry tracks runs but parameter grid may not be fully enumerated.
  Fix: fully enumerate parameter grid; use independent trial count for PBO; report raw and deflated Sharpe.
M7 atlas/backtest/optopsy_runner.py — Optopsy tolerance 15% too wide for path-dependent options (stops, greeks, pin risk).
  Fix: tighten tolerance; add path-dependent checks (stop triggers, greek breaches, pin proximity).
M8 atlas/backtest/integration_test.py — Mock adapter validates plumbing, not realism; live data gaps not caught.
  Fix: add live-data replay, gap-injection, and out-of-order-message tests.
M9 atlas/quant/symbol_mapper.py — Upstox<->Fyers UnifiedSymbol mismatch silently corrupts PnL; no reconciliation.
  Fix: symbol-mapping reconciliation report; fail-fast on unmapped symbols; log mapping conflicts.
M10 atlas/quant/reference_data.py — Ban list refreshed only at bhavcopy (16:30); intraday ban changes missed.
  Fix: intraday ban-list refresh; model ban probability; flag banned symbols in backtest.
M11 atlas/quant/features.py — No stationarity/normalization; raw price features non-stationary.
  Fix: returns/log-returns/z-scored features; document normalization pipeline.
M12 atlas/quant/features.py, atlas/quant/option_chain.py — No volatility regime feature (India VIX, IV rank/percentile, term structure).
  Fix: add India VIX / IV rank / term-structure features; gate strategies on vol regime.
M13 atlas/quant/features.py — Gap/overnight-gap feature timing unspecified (pre-market 08:30 vs current open); possible lookahead.
  Fix: define feature-availability timestamp vs signal timestamp; enforce pre-market cutoff.
M14 atlas/quant/strategies.py — Technical-indicator-only strategies; no regime filter to deactivate plays in unfavorable conditions.
  Fix: add regime filter (trend/vol) to deactivate or size down in adverse regimes.
M15 atlas/quant/strategy_spec.py, atlas/backtest/engine.py — No position-concentration or correlation limits; no sector caps, max concurrent positions, max drawdown-per-strategy, circuit-breaker.
  Fix: portfolio-level risk limits with circuit-breaker, enforced in engine.
M16 atlas/quant/strategies.py, atlas/backtest/engine_adapter.py — Debit spread execution/legging risk undescribed; simultaneous vs legged exits unspecified.
  Fix: model legged vs simultaneous fills; one-leg-fill contingency; per-leg slippage.
M17 scripts/daily_market_scan.py, atlas/state_snapshot.py, atlas/decision_proposal.py, atlas/journal.py, atlas/eval_set.py — Research-to-live wiring gap; scan shortlist not wired to backtested options universe.
  Fix: wire scan output to backtest universe; journal/eval_set reference same universe; version the universe.

=== COST / SLIPPAGE ===
C1 atlas/quant/cost_model.py — Option bid-ask spreads not separately modeled; flat/historical slippage understates round-trip cost for OTM/weekly strikes and debit spreads.
  Fix: per-strike/expiry bid-ask model; OTM/weekly penalty; debit spread round-trip = sum of legs.
C2 atlas/quant/strategies.py, atlas/backtest/engine_adapter.py — Multi-leg legging slippage; per-leg mid/fixed spread ignores crossing spread on each leg and one-leg-fill risk.
  Fix: crossing spread per leg; one-leg-fill scenario; legged-exit cost model.
C3 atlas/backtest/engine.py — Stop-loss slippage on gaps; stop-limit modeled but gap-through-stop / worse-than-limit fill not described.
  Fix: gap-through-stop fill at gap price or worse; gap-aware stop model.
C4 atlas/backtest/engine.py — Opening-auction slippage; entry assumes fill at opening print.
  Fix: opening-auction slippage parameter; first-liquid-limit fill convention.
C5 atlas/backtest/data_adapter.py, atlas/quant/option_chain.py — Liquidity staleness; OI/volume/spread from snapshots/bhavcopy can be illiquid by execution time near expiry/OTM.
  Fix: time-decay liquidity haircut near expiry/OTM; executability flag.
C6 atlas/quant/cost_model.py — Taxes/statutory charges; STT premium vs exercise intrinsic value, SEBI, exchange, state-dependent stamp, GST 18% on brokerage; all exits treated as premium trades understates cost for ITM options held to expiry/exercised.
  Fix: separate STT premium vs exercise; state-dependent stamp; GST on brokerage; exercise-assignment cost path.
C7 atlas/quant/cost_model.py — double_cost_check() threshold unknown; if warn-only, costly trades still backtested/executed.
  Fix: publish threshold; define fail vs warn action; block or flag trades over cost budget.

=== RISK GAPS NOT COVERED BY JUNO ===
R1 Margin/capital modeling for debit spreads (Indian F&O SPAN + exposure).
R2 Early assignment / auto-exercise / pin risk / expiration-week mechanics.
R3 Trade-level PnL distribution (skew/kurtosis/fat tails); MAE/MFE per trade; no Sortino/max-DD enforcement mechanics.
R4 Drawdown limits / circuit-breaker enforcement design.
R5 Time-of-day / session segmentation (open vs mid-day vs close).
R6 Slippage/cost sensitivity (break-even slippage analysis).
R7 Survivorship/delisting for expired/delisted contracts beyond symbol-mapping errors.
R8 Parameter stability / overfitting analysis beyond PBO trial counting.
R9 Net-of-cost Sharpe/Sortino drag analysis.
R10 Per-contract vs per-trade commission convention for options.

=== DUPLICATE CHECK ===
Orwell cannot run gh (no tool access in this session). For all findings above:
"no existing issue found (cannot verify)". Prime should run
gh issue list --state open --search "<key terms>" before filing, e.g.
lookahead, bid-ask, Optopsy, double_cost_check, symbol_mapper, ban list,
and comment on any matching open issue instead of creating a new one.

=== ACCEPTANCE CRITERIA (suggested) ===
- No future leakage in regime tagging or features (unit tests pass).
- Opening-auction and gap-stop slippage modeled with explicit parameters.
- Cost model separates bid-ask, legging, taxes/statutory, exercise-assignment.
- Portfolio risk limits with circuit-breaker enforced in engine.
- Debit-spread legged-fill and one-leg-fill contingency modeled.
- Research scan universe wired to backtest universe with versioning.

Requested owner: prime -> build/plan
```

**Files to reference:** all paths listed above (from juno's report). Primary files: `atlas/backtest/engine.py`, `atlas/quant/features.py`, `atlas/quant/cost_model.py`, `atlas/quant/strategies.py`, `atlas/backtest/optopsy_runner.py`, `atlas/backtest/validation.py`, `atlas/quant/symbol_mapper.py`, `atlas/quant/reference_data.py`, `atlas/quant/data.py`, `atlas/backtest/data_adapter.py`, `atlas/quant/option_chain.py`, `atlas/backtest/engine_adapter.py`, `atlas/backtest/integration_test.py`, `atlas/quant/strategy_spec.py`, `scripts/daily_market_scan.py`, `atlas/state_snapshot.py`, `atlas/decision_proposal.py`, `atlas/journal.py`, `atlas/eval_set.py`.

---

## 7. NEWS REQUEST FOR JUNO

Specific, genuinely needed data items (tied to concrete findings, not speculative):

- **NSE/F&O corporate action calendar** (dividends, splits, bonuses, rights) — needed to build the adjustment layer in `atlas/quant/data.py` and `atlas/quant/bhavcopy.py` (juno finding v; cost finding C6 ties to exercise/assignment cost). Date window: covering the full backtest lookback, with forward announcement dates.
- **SEBI F&O margin framework & contract specifications** (lot sizes, strike intervals, expiry calendar changes) — needed for debit-spread margin/capital modeling (risk gap R1) and for interpreting STT/exercise treatment (C6). Date window: current framework plus any announced upcoming changes.
- **RBI policy / 10Y yield macro feed** — needed for the regime filter (M14) and macro features juno flagged as missing (r). Date window: at least the backtest window, with announcement dates.

If prime launches Juno to act on this, Juno receives this block directly; if prime relays, prime forwards it. No news invented; all three items are concrete data needs already flagged in juno's report.

---

**To:** prime (hub). Orwell does not place trades, edit files, or run commands beyond allowed `gh` usage; no tools were used in this audit. Everything above derives solely from juno's report text.

---

[END OF ORWELL REPORT]

---

*End of document. All five agent results recorded verbatim. Build step complete — no commit, no push.*