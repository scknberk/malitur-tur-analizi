#!/usr/bin/env python3
"""
Malitur Tur Analizi v2.2 - Desktop, LAN Wi-Fi, 4G/5G HTTPS Tunnel & Cloud HTTP Server.
"""

from __future__ import annotations

import argparse
import gzip
import ipaddress
import json
import mimetypes
import os
import socket
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

import excel_export
import history_store
import qr_svg
import scraper
import tunnel

ROOT = Path(__file__).resolve().parent
WWW = ROOT / "www"
APP_SIGNATURE = "MaliturTurAnalizi/2.2"
TUNNEL = tunnel.TunnelManager(port=int(os.environ.get("PORT", "18843")))

MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}


def _get_lan_ips() -> list[str]:
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            primary = s.getsockname()[0]
            if primary and not primary.startswith("127."):
                ips.append(primary)
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def _is_allowed_origin(origin: str, server_port: int, request_host: str = "") -> bool:
    if not origin:
        return True
    try:
        u = urlsplit(origin)
    except ValueError:
        return False

    # Allow active 4G/5G HTTPS tunnel origin or Render cloud host matching Host header
    active_tun = TUNNEL.active_url
    if active_tun and origin.rstrip("/") == active_tun.rstrip("/"):
        return True
    if request_host and u.netloc.lower() == request_host.lower():
        return True
    if os.environ.get("MALITUR_CLOUD") == "1" and u.scheme == "https" and u.hostname and u.hostname.endswith(".onrender.com"):
        return True

    if u.scheme != "http":
        return False
    port = u.port or 80
    if port != server_port:
        return False
    host = (u.hostname or "").lower()
    if host in ("127.0.0.1", "localhost"):
        return True
    try:
        addr = ipaddress.ip_address(host)
        return addr.is_private or addr.is_loopback
    except ValueError:
        return False


class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_bytes(self, status: int, content_type: str, data: bytes, extra_headers: dict | None = None):
        accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
        compressible = any(t in content_type for t in ("text/", "javascript", "json", "svg"))
        use_gzip = compressible and "gzip" in accept_enc and len(data) > 600
        payload = gzip.compress(data, compresslevel=6) if use_gzip else data
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, obj):
        self._send_bytes(status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _verify_origin(self):
        port = self.server.server_port
        origin = self.headers.get("Origin") or ""
        req_host = self.headers.get("Host") or ""
        if not _is_allowed_origin(origin, port, req_host):
            raise ValueError("İstek kaynağı geçersiz.")
        if self.headers.get("X-Tur-Analiz") != "2":
            raise ValueError("Geçersiz istemci başlığı.")

    def _read_json_body(self) -> dict:
        size = int(self.headers.get("Content-Length", 0))
        if size == 0:
            return {}
        if not 0 < size <= 5_000_000:
            raise ValueError("İstek boyutu geçersiz.")
        raw = self.rfile.read(size)
        obj = json.loads(raw.decode("utf-8"))
        if not isinstance(obj, dict):
            raise ValueError("Geçersiz JSON nesnesi.")
        return obj

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path

        if path in ("/api/health", "/health"):
            self._send_json(200, {"ok": True, "app": APP_SIGNATURE, "firms": scraper.FIRMS})
            return

        if path == "/api/mobile-info":
            port = self.server.server_port
            req_host = (self.headers.get("Host") or "").strip()
            is_cloud = os.environ.get("MALITUR_CLOUD") == "1" or req_host.endswith(".onrender.com")
            if is_cloud and req_host:
                url = f"https://{req_host}"
                svg = qr_svg.make_qr_svg(url, module_px=5, quiet=3, dark="#6b0f1b", light="#ffffff")
                self._send_json(200, {
                    "port": port,
                    "isCloud": True,
                    "lanIp": req_host,
                    "url": url,
                    "allUrls": [url],
                    "hasLan": True,
                    "qrSvg": svg,
                    "tunnel": {"active": True, "url": url, "provider": "7/24 Bulut Yayını (Render)", "error": "", "qrSvg": svg},
                })
                return
            ips = _get_lan_ips()
            primary_ip = ips[0] if ips else "127.0.0.1"
            url = f"http://{primary_ip}:{port}"
            all_urls = [f"http://{ip}:{port}" for ip in ips] or [f"http://127.0.0.1:{port}"]
            svg = qr_svg.make_qr_svg(url, module_px=6, quiet=3, dark="#6b0f1b", light="#ffffff")
            cloud_url = "https://malitur-tur-analizi.onrender.com"
            cloud_svg = qr_svg.make_qr_svg(cloud_url, module_px=5, quiet=3, dark="#6b0f1b", light="#ffffff")
            self._send_json(200, {
                "port": port,
                "isCloud": False,
                "lanIp": primary_ip,
                "url": url,
                "allUrls": all_urls,
                "hasLan": bool(ips),
                "qrSvg": svg,
                "cloudUrl": cloud_url,
                "cloudQrSvg": cloud_svg,
                "tunnel": TUNNEL.status(),
            })
            return

        if path == "/api/tunnel/status":
            self._send_json(200, TUNNEL.status())
            return

        if path == "/api/draft":
            self._send_json(200, {"draft": history_store.load_draft()})
            return
        if path == "/api/history":
            self._send_json(200, {"items": history_store.list_history()})
            return
        if path.startswith("/api/history/"):
            item_id = unquote(path[len("/api/history/"):]).strip("/")
            item = history_store.get_history_item(item_id)
            if item is None:
                self._send_json(404, {"error": "Kayıt bulunamadı."})
            else:
                self._send_json(200, {"item": item})
            return

        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        candidate = (WWW / rel).resolve()
        try:
            candidate.relative_to(WWW.resolve())
        except ValueError:
            self.send_error(403)
            return
        if not candidate.is_file():
            self.send_error(404)
            return
        ctype = MIME_OVERRIDES.get(candidate.suffix.lower()) or mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        self._send_bytes(200, ctype, candidate.read_bytes())

    def do_POST(self):
        try:
            self._verify_origin()
            path = urlsplit(self.path).path
            body = self._read_json_body()

            if path == "/api/tunnel/start":
                res = TUNNEL.start(port=self.server.server_port)
                self._send_json(200, res)
                return

            if path == "/api/tunnel/stop":
                res = TUNNEL.stop()
                self._send_json(200, {"ok": True, **res})
                return

            if path == "/api/draft":
                res = history_store.save_draft(body)
                self._send_json(200, res)
                return

            if path == "/api/history":
                res = history_store.save_history_item(body)
                self._send_json(200, res)
                return

            if path == "/api/excel":
                xlsx_bytes = excel_export.build_workbook(body)
                self._send_bytes(
                    200,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    xlsx_bytes,
                )
                return

            if path == "/api/read":
                site = int(body.get("site", -1))
                url = str(body.get("url") or "").strip()
                raw_text = str(body.get("text") or "")
                target_date = str(body.get("targetDate") or "").strip()
                target_cur = str(body.get("targetCurrency") or "").strip()
                if not 0 <= site < len(scraper.DOMAINS):
                    raise ValueError("Firma seçimi geçersiz.")
                if not raw_text.strip() and not scraper.is_official_url(url, site):
                    raise ValueError(f"{scraper.FIRMS[site]['name']} için geçerli bir resmi HTTPS tur bağlantısı girin.")
                result = scraper.read_tour(
                    site=site,
                    url=url,
                    pasted_text=raw_text,
                    target_date=target_date,
                    target_currency=target_cur,
                )
                self._send_json(200, result)
                return

            if path == "/api/search":
                site = int(body.get("site", -1))
                words = str(body.get("words") or "").strip()
                transport = str(body.get("transport") or "").strip()
                target_date = str(body.get("targetDate") or "").strip()
                extra = str(body.get("extraContext") or "").strip()
                scope = str(body.get("scope") or "").strip()
                dep_city = str(body.get("departureCity") or "").strip()
                nights_hint = str(body.get("duration") or "").strip()
                if not 0 <= site < len(scraper.DOMAINS):
                    raise ValueError("Firma seçimi geçersiz.")
                result = scraper.discover_competitors(
                    site=site,
                    query=words,
                    transport_hint=transport,
                    target_date=target_date,
                    extra_context=extra,
                    scope=scope,
                    departure_city=dep_city,
                    nights_hint=nights_hint,
                )
                self._send_json(200, result)
                return

            self._send_json(404, {"error": "Bilinmeyen uç nokta."})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, OSError) as err:
            self._send_json(400, {"error": str(err)})

    def do_DELETE(self):
        try:
            self._verify_origin()
            path = urlsplit(self.path).path
            if path.startswith("/api/history/"):
                item_id = unquote(path[len("/api/history/"):]).strip("/")
                ok = history_store.delete_history_item(item_id)
                if not ok:
                    self._send_json(404, {"error": "Kayıt bulunamadı."})
                else:
                    self._send_json(200, {"ok": True})
                return
            self._send_json(404, {"error": "Bilinmeyen uç nokta."})
        except (ValueError, OSError) as err:
            self._send_json(400, {"error": str(err)})


def main():
    parser = argparse.ArgumentParser(description="Malitur Tur Analizi yerel + mobil + bulut sunucusu")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "18843")))
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    local_addr = f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    except OSError:
        try:
            with urlopen(local_addr + "/api/health", timeout=2) as res:
                payload = json.loads(res.read(4096).decode("utf-8", "replace"))
                if payload.get("app") == APP_SIGNATURE:
                    if not args.no_browser:
                        webbrowser.open(local_addr)
                    return
        except Exception:
            pass
        server = ThreadingHTTPServer((args.host, 0), AppHandler)

    TUNNEL.port = server.server_port
    local_addr = f"http://127.0.0.1:{server.server_port}"
    lan_ips = _get_lan_ips()
    lan_msg = f" | Mobil (Wi-Fi): http://{lan_ips[0]}:{server.server_port}" if lan_ips else ""
    print(f"Malitur Tur Analizi v2.2 | {local_addr}{lan_msg}", flush=True)
    if not args.no_browser:
        webbrowser.open(local_addr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        TUNNEL.stop()
        server.server_close()


if __name__ == "__main__":
    main()
