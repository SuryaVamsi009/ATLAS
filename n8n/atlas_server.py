#!/usr/bin/env python3
"""
HTTP server wrapper for ATLAS pipeline scripts.
Exposes each script as a POST endpoint so n8n HTTP Request nodes can call them,
giving per-program visibility on the n8n dashboard.
"""
import json
import subprocess
import sys
import os
from http.server import HTTPServer, BaseHTTPRequestHandler

REPO_ROOT = "/home/chappie/dev/apps/ATLAS"
PYTHON = "/usr/bin/python3"


def run_script(args, stdin_data=None):
    """Run a Python script and return (stdout, stderr, returncode)."""
    cmd = [PYTHON] + args
    proc = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        input=stdin_data,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return proc.stdout, proc.stderr, proc.returncode


class AtlasHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        # Read request body
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length else b""

        # Route
        path = self.path.rstrip("/")

        if path == "/collect_data":
            stdout, stderr, rc = run_script(["scripts/collect_data.py", "--json"])
            self._send_json(rc, stdout, stderr)
        elif path == "/compute_features":
            stdout, stderr, rc = run_script(
                ["scripts/compute_features.py", "--json"],
                stdin_data=body.decode("utf-8") if body else None,
            )
            self._send_json(rc, stdout, stderr)
        elif path == "/rank_signals":
            stdout, stderr, rc = run_script(
                ["scripts/rank_signals.py", "--json"],
                stdin_data=body.decode("utf-8") if body else None,
            )
            self._send_json(rc, stdout, stderr)
        elif path == "/publish_scan":
            stdout, stderr, rc = run_script(
                ["scripts/publish_scan.py"],
                stdin_data=body.decode("utf-8") if body else None,
            )
            self._send_json(rc, stdout, stderr)
        elif path == "/daily_market_scan":
            stdout, stderr, rc = run_script(["scripts/daily_market_scan.py"])
            self._send_text(rc, stdout, stderr)
        else:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "not found"}).encode())

    def _send_json(self, rc, stdout, stderr):
        try:
            data = json.loads(stdout) if stdout.strip() else {}
        except json.JSONDecodeError:
            data = {"raw": stdout}
        response = {
            "returnCode": rc,
            "stdout": data,
            "stderr": stderr,
        }
        self._send(200 if rc == 0 else 500, response)

    def _send_text(self, rc, stdout, stderr):
        response = {
            "returnCode": rc,
            "stdout": stdout,
            "stderr": stderr,
        }
        self._send(200 if rc == 0 else 500, response)

    def _send(self, status, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        sys.stderr.write("%s - - [%s] %s\n" % (
            self.address_string(),
            self.log_date_time_string(),
            format % args,
        ))


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8765), AtlasHandler)
    print("ATLAS HTTP server running on http://127.0.0.1:8765", flush=True)
    server.serve_forever()
