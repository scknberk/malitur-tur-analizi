#!/usr/bin/env python3
"""Bulletproof restart of the background Malitur Tur Analizi server by killing the exact PID listening on port 18843."""

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import launch_app  # noqa: E402


def kill_port_18843():
    out = subprocess.check_output(["netstat", "-ano"], text=True, errors="replace")
    pids = set()
    for line in out.splitlines():
        if ":18843" in line and "LISTENING" in line.upper():
            parts = line.split()
            if parts and parts[-1].isdigit():
                pids.add(int(parts[-1]))
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
    return sorted(pids)


def main():
    killed = kill_port_18843()
    time.sleep(0.8)
    ok = launch_app.ensure_server_running()
    with urllib.request.urlopen("http://127.0.0.1:18843/api/health", timeout=5) as r:
        data = json.loads(r.read().decode("utf-8"))
    print("KILLED_PIDS:", killed, "RELOADED:", ok, "APP:", data.get("app"))


if __name__ == "__main__":
    main()
