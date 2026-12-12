# ATLAS on n8n — Implementation Plan

Date: 2026-12-11 · Author: plan subagent (spawned by prime) · Status: IMPLEMENTED by prime

Goal: run all five ATLAS programs from n8n on chappie so that **each program is its own
identifiable node in the n8n dashboard executions**, with the four JSON-chained scripts
forming one pipeline and `daily_market_scan.py` running as a separate parallel workflow,
scheduled at 9:00 AM IST (3:30 UTC) Mon–Fri — matching `.github/workflows/daily-market-scan.yml`.

Environment facts (verified during planning):

- Project root: `/home/chappie/dev/apps/ATLAS` (git repo)
- Python: `/usr/bin/python3` (3.13.5), project installed via `pip install -e ".[dev]"`; each script
  self-inserts the repo root on `sys.path`, so plain `python3 scripts/<name>.py` works from anywhere
- n8n: v2.50.9 at `/home/chappie/.npm-global/bin/n8n`, Node v24.22.3, data dir `~/.n8n` (exists,
  empty of workflows), default port 5678, **not currently running**
- Pi: 4 cores, ~7.8 GB RAM — fine for n8n + these scripts
- Approved temp area: `/tmp/opencode` → spool dir `/tmp/opencode/atlas-n8n/`
- No sudo / no destructive deletion / no git push. No secrets in files (per chappie memory protocol).

Script contracts (read from source):

| Script | stdin | stdout | side effect |
|---|---|---|---|
| `scripts/collect_data.py --json` | none | pure JSON (`nifty_daily`, `stocks_hourly`, `timestamp`) — can be large (hourly bars ×5 symbols + Nifty daily) | none |
| `scripts/compute_features.py --json` | JSON (collect output) | pure JSON (`timestamp`, `features`) | none |
| `scripts/rank_signals.py --json` | JSON (features output) | pure JSON (`timestamp`, `signals[]`) | none |
| `scripts/publish_scan.py` | JSON (signals output) | **mixed**: line 1 = `Published scan to <path>`, then pretty-printed JSON | writes `market-scan/YYYY-MM-DD-scan.json` |
| `scripts/daily_market_scan.py` | none | human log lines (`[FETCH]…`, `[SUCCESS] …`) | writes `market-scan/YYYY-MM-DD-gitcop-neo-market-scan.md`; internal per-URL retries (3 attempts, 15 s timeout) |

CLI equivalence to validate *before* wiring n8n (run manually once on the Pi):

```bash
cd /home/chappie/dev/apps/ATLAS
python3 scripts/collect_data.py --json \
  | python3 scripts/compute_features.py --json \
  | python3 scripts/rank_signals.py --json \
  | python3 scripts/publish_scan.py
python3 scripts/daily_market_scan.py
```

---

## 1. Architecture overview

Two workflows, both in the default n8n personal project:

1. **`ATLAS Signal Pipeline`** — Schedule Trigger + Manual Trigger → 6 nodes:
   `Init spool dir` → `1 ▸ collect_data.py` → `2 ▸ compute_features.py` →
   `3 ▸ rank_signals.py` → `4 ▸ publish_scan.py` → `5 ▸ run summary`.
   Each ATLAS program = one **Execute Command** node, connected in series, so the execution
   details view shows each program as its own step with its own status/stdout.
2. **`ATLAS Daily Market Scan`** — Schedule Trigger + Manual Trigger → 1 node:
   `1 ▸ daily_market_scan.py` (Execute Command, `tee` log to spool).
   Kept separate because it has no JSON stdin/stdout contract and is the same job
   GitHub Actions already runs; it is a parallel, independent workflow.

Why one node per program (rather than a single `A | B | C | D` shell command):

- The goal is dashboard visibility: one node per program means the executions list and the
  per-execution canvas show five distinct, named steps with individual success/failure,
  retries, durations, and stdout — instead of one opaque blob.
- Per-node retry policy can differ (collect_data hits yfinance and is the flakiest).
- Failure pinpoints the exact program (node turns red).

Considered and rejected:

- **Single Execute Command with `cmd1 | cmd2 | cmd3 | cmd4`** — simplest, but violates the
  "each program visible as its own node" goal.
- **Passing JSON between nodes via command-line interpolation** (`echo '{{ $json.stdout }}' | python3 …`)
  — the Execute Command node has **no stdin input**; stdout lands in `$json.stdout` as a
  string. Interpolating it into a shell command is fragile: quoting/escaping break on large
  payloads and `collect_data` output can be hundreds of KB (ARG_MAX/quoting risk).
- **HTTP Request nodes against a local bridge server** — extra moving part, nothing gained.

Chosen mechanism: a **per-run spool directory** on disk. Each node writes its stdout to
`spool/<file>.json` with `tee` (so the full stdout *also* appears in the n8n item and on the
dashboard), and the next node reads the previous file as its **stdin via `<` redirection**.
Paths are injected with n8n expressions (`{{ $json.spoolDir }}`), so the wiring is still
expression-driven even though the payload itself travels via file (binary/string-safe — no
shell quoting of JSON ever happens). `$json.stdout` (string) is used for the small summary
expressions only.

## 2. Node-by-node design — `ATLAS Signal Pipeline`

Workflow settings: timezone **UTC**, "Save execution data" = all successes + errors
(set env `EXECUTIONS_DATA_SAVE_ON_SUCCESS=all`, `EXECUTIONS_DATA_SAVE_ON_ERROR=all`),
error behavior = stop workflow (default) so failures show red.

| # | Node name | Type | Command / settings |
|---|---|---|---|
| T1 | `Schedule 9:00 IST (Mon–Fri)` | Schedule Trigger | cron `30 3 * * 1-5`, timezone UTC (= 9:00 AM IST, matches GHA `daily-market-scan.yml`) |
| T2 | `Manual execute` | Manual Trigger ("When clicking 'Execute workflow'") | always active, for dashboard runs |
| 0 | `0 ▸ init run spool` | Execute Command | `mkdir -p /tmp/opencode/atlas-n8n/{{ $execution.id }}` |
| 1 | `1 ▸ collect_data.py` | Execute Command | `cd /home/chappie/dev/apps/ATLAS && set -o pipefail && /usr/bin/python3 scripts/collect_data.py --json 2> /tmp/opencode/atlas-n8n/{{ $execution.id }}/collect_data.stderr \| tee /tmp/opencode/atlas-n8n/{{ $execution.id }}/collect_data.json` |
| 2 | `2 ▸ compute_features.py` | Execute Command | `cd /home/chappie/dev/apps/ATLAS && /usr/bin/python3 scripts/compute_features.py --json < /tmp/opencode/atlas-n8n/{{ $execution.id }}/collect_data.json 2> …/compute_features.stderr \| tee …/features.json` |
| 3 | `3 ▸ rank_signals.py` | Execute Command | same pattern: `< …/features.json` → `tee …/signals.json` |
| 4 | `4 ▸ publish_scan.py` | Execute Command | same pattern: `< …/signals.json` → `tee …/published_stdout.txt` (stdout is mixed log+JSON, so tee to `.txt`); writes `market-scan/YYYY-MM-DD-scan.json` itself |
| 5 | `5 ▸ run summary` | Set (or Code) | e.g. `signals = {{ JSON.parse($('3 ▸ rank_signals.py').item.json.stdout).signals.length }}`, `scanFile = market-scan/<today>-scan.json`, `executionId = {{ $execution.id }}` — gives a clean final item on the dashboard |

All path segments use `/tmp/opencode/atlas-n8n/{{ $execution.id }}/` so concurrent/manual runs
never collide. `set -o pipefail` on node 1 (and harmless elsewhere) so a python failure
propagates through `tee` as a non-zero exit → n8n marks the node failed.

**stdin/stdout mechanics between nodes**

- Execute Command output item exposes `stdout` / `stderr` as **string** fields (`$json.stdout`);
  in the UI's OUTPUT tab large stdout may be preview-truncated, but the full value is available
  to expressions. We deliberately do **not** push payloads through expressions — payload handoff
  is via the spool files (`< prev.json | tee next.json`), which is binary/string-safe.
- `publish_scan.py` prints a non-JSON first line, so its stdout is kept as `.txt` and is never
  `JSON.parse`d; the machine-readable result is `signals.json` from node 3 and the
  `market-scan/YYYY-MM-DD-scan.json` file.
- Node 5 reads node 3's `$json.stdout` (small) with `JSON.parse(...)` purely for the summary count.

**Node naming** uses `N ▸ <script>.py` so the executions list and canvas read as a numbered
pipeline of the five programs.

## 3. Separate workflow — `ATLAS Daily Market Scan`

| Node | Type | Command / settings |
|---|---|---|
| `Schedule 9:00 IST (Mon–Fri)` | Schedule Trigger | cron `30 3 * * 1-5`, timezone UTC |
| `Manual execute` | Manual Trigger | on-demand runs |
| `1 ▸ daily_market_scan.py` | Execute Command | `mkdir -p /tmp/opencode/atlas-n8n/{{ $execution.id }} && cd /home/chappie/dev/apps/ATLAS && /usr/bin/python3 scripts/daily_market_scan.py 2>&1 \| tee /tmp/opencode/atlas-n8n/{{ $execution.id }}/scan.log` |

- No stdin; stdout is log text → `tee` to the spool for the full log in the execution's OUTPUT tab.
- Script writes `market-scan/YYYY-MM-DD-gitcop-neo-market-scan.md` (IST-dated) and has its own
  internal per-URL retries, so node-level retries are kept low (see §6).
- Note: GitHub Actions *also* runs this at the same time. Both write the same date-stamped
  file, so this is idempotent — but see §9 for the duplicate-run decision.

## 4. Trigger / schedule config

- Cron: `30 3 * * 1-5` in **UTC** on the Schedule Trigger (workflow/instance timezone set
  explicitly to UTC). 3:30 UTC = 9:00 IST (IST has no DST), Mon–Fri — identical to
  `.github/workflows/daily-market-scan.yml` (`'30 3 * * 1-5'`). Equivalent alternative:
  timezone `Asia/Kolkata` + cron `0 9 * * 1-5`.
- Every workflow additionally has a **Manual Trigger** node, so the user can press
  "Execute workflow" on the canvas at any time and immediately see a new execution.
- Both workflows start **active** (toggle on) after import.

## 5. n8n instance startup & dashboard access (chappie, no sudo)

Startup (foreground, from a shell):

```bash
export PATH="$HOME/.npm-global/bin:$PATH"
export N8N_USER_FOLDER="$HOME/.n8n"          # default anyway
export N8N_PORT=5678
export EXECUTIONS_DATA_SAVE_ON_SUCCESS=all    # keep every execution visible on dashboard
export EXECUTIONS_DATA_SAVE_ON_ERROR=all
export N8N_DIAGNOSTICS_ENABLED=false
n8n start                                  # serves on 0.0.0.0:5678 by default
```

Background / persistent (user-level, no sudo):

```bash
# one-off background:
nohup n8n start > "$HOME/.n8n/n8n.log" 2>&1 &

# or a systemd *user* service (survives logout, no sudo needed):
#   ~/.config/systemd/system/n8n.service  (User service: systemctl --user enable --now n8n)
#   with Environment= lines for the exports above and ExecStart=/home/chappie/.npm-global/bin/n8n start
```

Access:

- Local: `http://localhost:5678`
- From the Mac over Tailscale: `http://100.105.16.12:5678` (chappie's Tailscale IP) or
  `http://raspberrypi:5678` / `http://raspberrypi.local:5678` — n8n binds `0.0.0.0` by default,
  which is acceptable on the Tailscale tailnet; if you prefer LAN-locked, set `N8N_HOST=127.0.0.1`
  and use an SSH tunnel (`ssh -L 5678:localhost:5678 chappie`).
- Credentials: on first launch n8n shows the owner-setup form (email + password) — create the
  owner account there and store it in a password manager. Do **not** write credentials into
  repo files or memory (chappie protocol). Lighter alternative: basic auth via env only
  (`N8N_BASIC_AUTH_ACTIVE=true`, user/password from env vars, never in files).
- Import the workflows (see §8): UI → project → **Import from file**, or CLI:
  `n8n import:workflow --input=n8n/workflows/atlas-signal-pipeline.json` (same for the scan workflow).

## 6. Error handling / retry policy per node

| Node | Retry On Fail | Max tries | Wait between tries | Notes |
|---|---|---|---|---|
| `0 ▸ init run spool` | on | 2 | 5 s | trivial |
| `1 ▸ collect_data.py` | **on** | **3** | **30 s** | yfinance/network is the flaky part; script exits non-zero on JSON/stdin errors |
| `2 ▸ compute_features.py` | on | 2 | 10 s | fails fast on bad stdin JSON (exit 1) — retry usually pointless but harmless |
| `3 ▸ rank_signals.py` | on | 2 | 10 s | same |
| `4 ▸ publish_scan.py` | on | 2 | 10 s | file write to `market-scan/` |
| `5 ▸ run summary` | off | — | — | pure expression node |
| `1 ▸ daily_market_scan.py` | on | 1 retry (2 tries) | 60 s | script already retries each URL 3× internally; total worst case bounded (~13 sources × 3 × 15 s + backoff < 15 min) |

- All nodes: "On Error" = **Stop Workflow** (default) → the failing node shows red in the
  execution view, the execution is marked `error` in the executions list, and (with
  `EXECUTIONS_DATA_SAVE_ON_ERROR=all`) its full data is retained for inspection.
- Pipeline stops at first failing stage (no point ranking garbage), but because payload handoff
  is via spool files, any earlier stage's stdout is still inspectable in its own node output.
- Optional (nice-to-have, not required): a tiny third workflow `ATLAS Error Notifier` with an
  **Error Trigger** → Execute Command appending `{{ $json.execution.error.message }}` to
  `/tmp/opencode/atlas-n8n/errors.log`. Keeps failure alerts visible on the dashboard too.

## 7. How to verify each program shows on the dashboard

1. Start n8n (§5), open `http://<chappie>:5678`, import both workflows (§8), ensure both are **active**.
2. Press **Execute workflow** on `ATLAS Signal Pipeline` (manual trigger) — or wait for 3:30 UTC Mon–Fri.
3. Go to **Workflows → ATLAS Signal Pipeline → Executions**: each run appears as a row
   (status, started/finished, duration). Manual runs are marked accordingly.
4. Click a row → the canvas shows the nodes with green checkmarks / red errors; click each
   node (`1 ▸ collect_data.py` … `4 ▸ publish_scan.py`) → **OUTPUT** tab shows that program's
   `stdout` (full JSON for 1–3; log+JSON for 4) and the spool file path, so you can see each
   program ran, in order, with its payload.
5. Check artifacts on disk: `market-scan/$(date +%F)-scan.json` (pipeline) and
   `market-scan/$(date +%F)-gitcop-neo-market-scan.md` (scan workflow), plus
   `/tmp/opencode/atlas-n8n/<executionId>/` containing `collect_data.json`, `features.json`,
   `signals.json`, stderr files, and `scan.log`.
6. Failure drill: run the pipeline manually with a temporarily broken input (e.g. stop yfinance
   by running offline) — confirm the failed node is red, retries are visible in the execution
   details, and the execution status is `error`.

## 8. Workflow JSON export locations

Create at implementation time (importable n8n workflow JSON):

- `/home/chappie/dev/apps/ATLAS/n8n/workflows/atlas-signal-pipeline.json`
- `/home/chappie/dev/apps/ATLAS/n8n/workflows/atlas-daily-market-scan.json`
- (optional) `/home/chappie/dev/apps/ATLAS/n8n/workflows/atlas-error-notifier.json`

Generate them by building the workflows in the UI and using **Share → Download**, then saving
into `n8n/workflows/`, or via CLI export. Keep this `PLAN.md` next to them. Nothing else in
the repo is touched.

## 9. Rollback / cleanup notes

- **Disable**: toggle each workflow off in the UI (executions stop, config retained).
- **Remove workflows**: delete them in the UI; optionally delete `n8n/workflows/*.json`.
- **Stop n8n**: kill the background process (`pkill -f "n8n start"`) or
  `systemctl --user stop n8n`; remove the user unit file if created.
- **Data**: `~/.n8n` (SQLite + executions) — leave in place unless the user explicitly asks for
  deletion (destructive); deleting it removes all execution history.
- **Spool**: `/tmp/opencode/atlas-n8n/` is temp; cleared on reboot. Optional cleanup cron:
  `find /tmp/opencode/atlas-n8n -mindepth 1 -maxdepth 1 -type d -mtime +2 -exec rm -rf {} +`
  (run manually or via user cron; `rm -rf` only under that approved temp dir, and only after user confirmation per machine rules).
- **GitHub Actions untouched**: `.github/workflows/daily-market-scan.yml` keeps running the
  scan at 3:30 UTC regardless. To avoid double runs of `daily_market_scan.py`, either
  (a) comment out the `schedule:` block in that workflow (keep `workflow_dispatch`), or
  (b) keep both — they write the same date-stamped markdown file, so the outcome is idempotent.
  Recommendation: keep GHA as the fallback and let n8n be the primary dashboard-visible runner;
  decide with prime before editing the workflow file.
- **No repo code changes**: the five scripts are invoked as-is; nothing in `scripts/`,
  `atlas/`, or CI is modified by this plan.
