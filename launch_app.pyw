#!/usr/bin/env python3
"""
Malitur Tur Analizi v2.2 - Windows Desktop & Mobile-Preview App Launcher.
Starts the local + LAN mobile server silently and opens Edge / Chrome App Mode.
Pass --mobile to open a compact iPhone-sized mobile window (436x860).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SERVER_SCRIPT = BASE_DIR / "server.py"
BIND_HOST = os.environ.get("MALITUR_ANALIZ_BIND", "0.0.0.0")
PORT = int(os.environ.get("MALITUR_ANALIZ_PORT", "18843"))
APP_URL = f"http://127.0.0.1:{PORT}"
HEALTH_URL = f"{APP_URL}/api/health"
APP_PROFILE_DIR = BASE_DIR / ".app-profile-v2"
EXPECTED_APP = "MaliturTurAnalizi/2.2"


def is_server_healthy(timeout=1.0) -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read(2048).decode("utf-8", "replace"))
            return data.get("app") == EXPECTED_APP
    except Exception:
        return False


def ensure_server_running() -> bool:
    if is_server_healthy():
        return True

    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )

    python_exe = sys.executable
    if sys.platform == "win32" and python_exe.lower().endswith("python.exe"):
        pythonw = Path(python_exe).with_name("pythonw.exe")
        if pythonw.exists():
            python_exe = str(pythonw)

    subprocess.Popen(
        [python_exe, str(SERVER_SCRIPT), "--host", BIND_HOST, "--port", str(PORT), "--no-browser"],
        cwd=str(BASE_DIR),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        close_fds=True,
    )

    for _ in range(45):
        if is_server_healthy(timeout=0.5):
            return True
        time.sleep(0.15)
    return False


def find_app_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def open_app_window(mobile: bool = False):
    target_url = f"{APP_URL}/?mobile=1" if mobile else APP_URL
    browser = find_app_browser()
    if browser:
        profile = (BASE_DIR / ".app-profile-mobile-v2") if mobile else APP_PROFILE_DIR
        profile.mkdir(parents=True, exist_ok=True)
        win_size = "--window-size=436,860" if mobile else "--window-size=1380,880"
        args = [
            browser,
            f"--app={target_url}",
            f"--user-data-dir={profile}",
            win_size,
            "--no-first-run",
            "--no-default-browser-check",
        ]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    import webbrowser
    webbrowser.open(target_url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mobile", action="store_true")
    args = parser.parse_args()
    ensure_server_running()
    open_app_window(mobile=args.mobile)


if __name__ == "__main__":
    main()
