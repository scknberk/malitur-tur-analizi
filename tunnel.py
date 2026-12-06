"""
Remote 4G/5G HTTPS Tunnel manager for Malitur Tur Analizi.
Tries Cloudflare Quick Tunnel (cloudflared) first, then built-in OpenSSH (localhost.run).
Zero extra dependencies on Windows 10/11.
"""

from __future__ import annotations

import atexit
import os
import platform
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import qr_svg


def _find_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    for p in (
        Path(os.environ.get("ProgramFiles(x86)", "")) / "cloudflared" / "cloudflared.exe",
        Path(os.environ.get("ProgramFiles", "")) / "cloudflared" / "cloudflared.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe",
    ):
        if p.is_file():
            return str(p)
    return None


class TunnelManager:
    def __init__(self, port: int = 18843):
        self.port = port
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._url: str | None = None
        self._provider: str | None = None
        self._error: str | None = None
        atexit.register(self.stop)

    @property
    def active_url(self) -> str | None:
        if self._proc is not None and self._proc.poll() is not None:
            self._proc = None
            self._url = None
            self._provider = None
        return self._url

    def status(self) -> dict:
        url = self.active_url
        svg = ""
        if url:
            try:
                svg = qr_svg.make_qr_svg(url, module_px=5, quiet=3, dark="#6b0f1b", light="#ffffff")
            except Exception:
                svg = ""
        return {
            "active": bool(url),
            "url": url or "",
            "provider": self._provider or "",
            "error": self._error or "",
            "qrSvg": svg,
        }

    def stop(self) -> dict:
        with self._lock:
            if self._proc is not None:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
            self._proc = None
            self._url = None
            self._provider = None
            self._error = None
            return self.status()

    @staticmethod
    def _is_resolvable(url: str, retries: int = 3) -> bool:
        host = urlparse(url).hostname
        if not host:
            return False
        for _ in range(retries):
            try:
                socket.getaddrinfo(host, 443)
                return True
            except OSError:
                time.sleep(1.0)
        return False

    def _launch(self, cmd: list[str], pattern_str: str, provider: str, timeout: int = 16) -> str | None:
        kwargs: dict = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if platform.system() == "Windows":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            proc = subprocess.Popen(cmd, **kwargs)
        except Exception as exc:
            self._error = str(exc)
            return None

        found: list[str] = []
        done = threading.Event()
        rx = re.compile(pattern_str)

        def reader():
            assert proc.stdout is not None
            try:
                for line in proc.stdout:
                    if not found:
                        m = rx.search(line)
                        if m:
                            found.append(m.group(0))
                            done.set()
            except Exception:
                pass
            finally:
                done.set()

        threading.Thread(target=reader, daemon=True).start()
        done.wait(timeout=timeout)

        if found and self._is_resolvable(found[0]):
            self._proc = proc
            self._url = found[0]
            self._provider = provider
            self._error = None
            return found[0]

        try:
            proc.terminate()
        except Exception:
            pass
        return None

    def start(self, port: int | None = None) -> dict:
        with self._lock:
            if port:
                self.port = port
            if self.active_url:
                return {"ok": True, **self.status()}

            self._error = None
            cf = _find_cloudflared()
            if cf:
                u = self._launch(
                    [cf, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{self.port}"],
                    r"https://[a-zA-Z0-9-]+\.trycloudflare\.com",
                    "Cloudflare Tunnel (Hızlı)",
                    timeout=14,
                )
                if u:
                    return {"ok": True, **self.status()}

            ssh_bin = shutil.which("ssh")
            if ssh_bin:
                null_file = "NUL" if platform.system() == "Windows" else "/dev/null"
                u = self._launch(
                    [
                        ssh_bin, "-T",
                        "-o", "BatchMode=yes",
                        "-o", "StrictHostKeyChecking=no",
                        "-o", f"UserKnownHostsFile={null_file}",
                        "-o", "ServerAliveInterval=30",
                        "-o", "ServerAliveCountMax=3",
                        "-o", "ConnectTimeout=10",
                        "-R", f"80:127.0.0.1:{self.port}",
                        "nokey@localhost.run",
                    ],
                    r"https://[a-zA-Z0-9.-]+\.lhr\.life",
                    "HTTPS Tünel (localhost.run)",
                    timeout=16,
                )
                if u:
                    return {"ok": True, **self.status()}

            self._error = "HTTPS tünel başlatılamadı (internet bağlantısını kontrol edin)."
            return {"ok": False, **self.status()}
