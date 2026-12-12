#!/usr/bin/env python3
"""Generate n8n workflow JSON files for ATLAS pipelines using HTTP Request nodes."""

import json
import uuid


def uid():
    return str(uuid.uuid4())


def node(name, type_, type_version, params, x, y):
    return {
        "id": uid(),
        "name": name,
        "type": type_,
        "typeVersion": type_version,
        "position": [x, y],
        "parameters": params,
    }


def build_connection_map(pairs):
    """n8n stores connections keyed by SOURCE node name."""
    cmap = {}
    for src, tgt in pairs:
        cmap.setdefault(src, {"main": [[{"node": tgt, "type": "main", "index": 0}]]})
    return cmap


BASE_URL = "http://127.0.0.1:8765"


def http_request_node(name, url, body_expr=None, x=0, y=0):
    """Create an HTTP Request node calling the ATLAS server."""
    params = {
        "authentication": "none",
        "requestMethod": "POST",
        "url": url,
        "responseFormat": "json",
        "jsonParameters": True,
        "options": {
            "bodyContentType": "json",
        },
    }
    if body_expr is not None:
        params["bodyParametersJson"] = body_expr
    else:
        params["bodyParametersJson"] = {}
    return node(name, "n8n-nodes-base.httpRequest", 1, params, x, y)


# ==================================================================
# Workflow 1: ATLAS Signal Pipeline
# ==================================================================
schedule_pipeline = node(
    "Schedule 9:00 IST (Mon–Fri)",
    "n8n-nodes-base.scheduleTrigger",
    1,
    {
        "rules": [
            {
                "mode": "cron",
                "cronExpression": "30 3 * * 1-5",
                "timezone": "UTC",
            }
        ],
        "options": {},
    },
    200,
    200,
)

manual_pipeline = node(
    "Manual execute",
    "n8n-nodes-base.manualTrigger",
    1,
    {},
    200,
    400,
)

collect_data = http_request_node(
    "1 ▸ collect_data.py",
    f"{BASE_URL}/collect_data",
    x=450,
    y=300,
)

compute_features = http_request_node(
    "2 ▸ compute_features.py",
    f"{BASE_URL}/compute_features",
    body_expr="={{ $json.stdout }}",
    x=700,
    y=300,
)

rank_signals = http_request_node(
    "3 ▸ rank_signals.py",
    f"{BASE_URL}/rank_signals",
    body_expr="={{ $json.stdout }}",
    x=950,
    y=300,
)

publish_scan = http_request_node(
    "4 ▸ publish_scan.py",
    f"{BASE_URL}/publish_scan",
    body_expr="={{ $json.stdout }}",
    x=1200,
    y=300,
)

run_summary = node(
    "5 ▸ run summary",
    "n8n-nodes-base.set",
    2,
    {
        "values": [
            {
                "name": "signalsCount",
                "type": "number",
                "value": 0,
                "setup": {
                    "typeMapping": {
                        "value:automation": {
                            "value": (
                                "{{ JSON.parse($('3 ▸ rank_signals.py').item.json.stdout).signals.length }}"
                            ),
                        }
                    }
                },
            },
            {
                "name": "executionId",
                "type": "string",
                "value": "{{ $execution.id }}",
            },
            {
                "name": "status",
                "type": "string",
                "value": "completed",
            },
        ],
        "options": {},
    },
    1450,
    300,
)

pipeline_nodes = [
    schedule_pipeline,
    manual_pipeline,
    collect_data,
    compute_features,
    rank_signals,
    publish_scan,
    run_summary,
]

pairs = [
    ("Schedule 9:00 IST (Mon–Fri)", "1 ▸ collect_data.py"),
    ("Manual execute", "1 ▸ collect_data.py"),
    ("1 ▸ collect_data.py", "2 ▸ compute_features.py"),
    ("2 ▸ compute_features.py", "3 ▸ rank_signals.py"),
    ("3 ▸ rank_signals.py", "4 ▸ publish_scan.py"),
    ("4 ▸ publish_scan.py", "5 ▸ run summary"),
]
pipeline_conn_map = build_connection_map(pairs)

pipeline_wf = {
    "name": "ATLAS Signal Pipeline",
    "nodes": pipeline_nodes,
    "connections": pipeline_conn_map,
    "settings": {
        "executionDataSave": "all",
        "executionDataSaveOnError": "all",
        "timezone": "UTC",
    },
    "id": uid(),
    "active": True,
    "versionId": uid(),
    "triggerCount": 0,
}

with open("/home/chappie/dev/apps/ATLAS/n8n/workflows/atlas-signal-pipeline.json", "w") as f:
    json.dump(pipeline_wf, f, indent=2)

print("Wrote atlas-signal-pipeline.json")
print("Pipeline nodes:", [n["name"] for n in pipeline_nodes])

# ==================================================================
# Workflow 2: ATLAS Daily Market Scan
# ==================================================================
schedule_scan = node(
    "Schedule 9:00 IST (Mon–Fri)",
    "n8n-nodes-base.scheduleTrigger",
    1,
    {
        "rules": [
            {
                "mode": "cron",
                "cronExpression": "30 3 * * 1-5",
                "timezone": "UTC",
            }
        ],
        "options": {},
    },
    200,
    200,
)

manual_scan = node(
    "Manual execute",
    "n8n-nodes-base.manualTrigger",
    1,
    {},
    200,
    400,
)

scan_node = http_request_node(
    "1 ▸ daily_market_scan.py",
    f"{BASE_URL}/daily_market_scan",
    x=450,
    y=300,
)

scan_nodes = [schedule_scan, manual_scan, scan_node]
scan_pairs = [
    ("Schedule 9:00 IST (Mon–Fri)", "1 ▸ daily_market_scan.py"),
    ("Manual execute", "1 ▸ daily_market_scan.py"),
]
scan_conn_map = build_connection_map(scan_pairs)

scan_wf = {
    "name": "ATLAS Daily Market Scan",
    "nodes": scan_nodes,
    "connections": scan_conn_map,
    "settings": {
        "executionDataSave": "all",
        "executionDataSaveOnError": "all",
        "timezone": "UTC",
    },
    "id": uid(),
    "active": True,
    "versionId": uid(),
    "triggerCount": 0,
}

with open("/home/chappie/dev/apps/ATLAS/n8n/workflows/atlas-daily-market-scan.json", "w") as f:
    json.dump(scan_wf, f, indent=2)

print("Wrote atlas-daily-market-scan.json")
print("Scan nodes:", [n["name"] for n in scan_nodes])
