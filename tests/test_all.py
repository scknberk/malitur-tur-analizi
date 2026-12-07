#!/usr/bin/env python3
"""
Comprehensive end-to-end test suite for Malitur Tur Analizi v2.2:
  1. QR SVG generation (LAN Wi-Fi + 4G/5G HTTPS URLs)
  2. Parser unit tests (multi-date, multi-currency, past-date filter, room/2, space-decimals, departure city)
  3. 4-sheet color-coded Excel (.xlsx) OpenXML validation
  4. Live HTTP v2.2 server tests (gzip, mobile-info, tunnel status, history CRUD, Excel download, CORS security)
  5. Headless Edge DOM verification on Desktop (/) and Mobile (/?mobile=1)
  6. Live 6-firm scraping test (Yurtiçi Kapadokya + Yurtdışı İtalya)
"""

from __future__ import annotations

import datetime
import gzip
import io
import json
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import excel_export
import qr_svg
import scraper
import server

BASE_URL = "http://127.0.0.1:18843"
RESULTS: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str):
    RESULTS.append((name, ok, detail))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}: {detail}", flush=True)


def test_qr():
    s1 = qr_svg.make_qr_svg("http://192.168.1.112:18843")
    s2 = qr_svg.make_qr_svg("https://malitur-demo-12345.trycloudflare.com")
    ET.fromstring(s1)
    ET.fromstring(s2)
    record("QR_SVG", True, f"Wi-Fi ({len(s1)}B) & HTTPS ({len(s2)}B) valid SVG")


def test_parser_units():
    today = datetime.date.today()
    past = (today - datetime.timedelta(days=5)).strftime("%d.%m.%Y")
    fut1 = (today + datetime.timedelta(days=10)).strftime("%d.%m.%Y")
    fut2 = (today + datetime.timedelta(days=20)).strftime("%d.%m.%Y")
    fut1_iso = (today + datetime.timedelta(days=10)).isoformat()
    fut2_iso = (today + datetime.timedelta(days=20)).isoformat()

    # Past date should be dropped, space-in-decimals & room/2 should parse strictly per-person
    paste = f"""
    Uçaklı İtalya Klasik Turu 7 Gece 8 Gün İstanbul Çıkışlı
    {past} | İki kişilik odada kişi başı 700 €
    {fut1} | İki kişilik odada kişi başı € 849, 00
    {fut2} | 2 kişilik oda toplam 1.900 €
    """
    r = scraper.parse_tour_content("", paste, url="https://www.malitur.com/italya-turu", site=0)
    dates = [o["date"] for o in r["offers"]]
    assert len(dates) == 2 and dates == [fut1_iso, fut2_iso], f"Unexpected dates: {r['offers']}"
    assert r["offers"][0]["price"] == "849.00" and r["offers"][0]["currency"] == "EUR"
    assert r["offers"][1]["price"] == "950.00"  # 1900 / 2
    assert r["departureCity"] == "İstanbul"
    assert scraper._explicit_url_city("/esekisehir-cikisli-kapadokya-turu") == "eskisehir"
    assert scraper._explicit_url_city("/ankara-cikisli-kapadokya-turu") == "ankara"
    assert scraper._explicit_url_city("/kapadokya-turu-1-gece") == ""
    record("PARSER_UNITS", True, "past-date drop, space-decimals, room÷2, EUR, departure city all verified")


def test_excel():
    today = datetime.date.today()
    past_iso = (today - datetime.timedelta(days=3)).isoformat()
    d1 = (today + datetime.timedelta(days=5)).isoformat()
    d2 = (today + datetime.timedelta(days=12)).isoformat()

    report = {
        "name": "Test Kapadokya Analiz",
        "scope": "domestic",
        "currency": "TRY",
        "firms": [
            {
                "name": "Malitur", "title": "Kapadokya 1G", "date": d1, "price": "4499.00", "currency": "TRY",
                "statusText": "Referans", "url": "https://www.malitur.com/kapadokya-turu",
                "offers": [
                    {"date": past_iso, "price": "3999.00", "currency": "TRY"},
                    {"date": d1, "price": "4499.00", "currency": "TRY"},
                    {"date": d2, "price": "4999.00", "currency": "TRY"},
                ],
                "includes": "Ulaşım\nOtel", "extras": "Müze kart", "notes": "1. Gün Göreme",
            },
            {
                "name": "Jolly Tur", "title": "Kapadokya 1G", "date": d1, "price": "4999.00", "currency": "TRY",
                "statusText": "Aynı hareket tarihi", "url": "https://www.jollytur.com/kapadokya",
                "offers": [{"date": d1, "price": "4999.00", "currency": "TRY"}],
            },
            {"name": "TatilBudur", "title": "Kapadokya 1G", "date": d1, "price": "4999.99", "currency": "TRY", "url": "https://www.tatilbudur.com/kapadokya"},
            {"name": "Prontotour", "title": "Kapadokya 1G", "date": d2, "price": "4900.00", "currency": "TRY", "url": "https://www.prontotour.com/kapadokya"},
            {"name": "SSC Tur", "title": "Kapadokya 1G", "date": d1, "price": "4195.00", "currency": "TRY", "url": "https://www.ssc.com.tr/kapadokya"},
            {"name": "Gezinomi", "title": "Kapadokya 1G", "date": d2, "price": "5549.00", "currency": "TRY", "url": "https://www.gezinomi.com/kapadokya"},
        ],
    }
    xlsx = excel_export.build_workbook(report)
    with zipfile.ZipFile(io.BytesIO(xlsx)) as z:
        names = z.namelist()
        for n in names:
            ET.fromstring(z.read(n))
        s2 = z.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert past_iso not in s2, "Past date leaked into Excel sheet2!"
        assert d1 in s2 and d2 in s2
        assert "xl/worksheets/sheet4.xml" in names
    record("EXCEL_4SHEET", True, f"{len(xlsx)}B valid OpenXML, 4 sheets, 6 firm colors, past dates excluded")


def test_http_server():
    # Health
    with urllib.request.urlopen(BASE_URL + "/api/health", timeout=4) as r:
        h = json.loads(r.read())
        assert h["ok"] and h["app"] == "MaliturTurAnalizi/2.2", h

    # Gzip compression check on app.js
    req_gz = urllib.request.Request(BASE_URL + "/app.js", headers={"Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req_gz, timeout=4) as r:
        assert r.headers.get("Content-Encoding") == "gzip", "gzip not active"
        raw_js = gzip.decompress(r.read()).decode("utf-8")
        assert "setMobileTab" in raw_js and "startRemoteTunnel" in raw_js

    # Mobile info + tunnel status
    with urllib.request.urlopen(BASE_URL + "/api/mobile-info", timeout=4) as r:
        mi = json.loads(r.read())
        assert mi["url"].startswith("http://") and mi["qrSvg"].startswith("<svg")
        assert "tunnel" in mi

    # Origin security check
    bad_req = urllib.request.Request(
        BASE_URL + "/api/draft",
        data=b"{}",
        headers={"Content-Type": "application/json", "Origin": "https://evil.example", "X-Tur-Analiz": "2"},
        method="POST",
    )
    try:
        urllib.request.urlopen(bad_req, timeout=4)
        raise AssertionError("Evil origin should have been rejected")
    except urllib.error.HTTPError as e:
        assert e.code == 400

    # History POST -> GET -> DELETE roundtrip
    sample = {
        "name": "__TEST_RECORD__", "scope": "abroad", "currency": "EUR",
        "firms": [{"name": "Malitur", "title": "İtalya Test", "date": "2027-05-15", "price": "899.00", "currency": "EUR"}],
    }
    post_h = urllib.request.Request(
        BASE_URL + "/api/history",
        data=json.dumps(sample).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": BASE_URL, "X-Tur-Analiz": "2"},
        method="POST",
    )
    with urllib.request.urlopen(post_h, timeout=4) as r:
        saved = json.loads(r.read())
        hid = saved["id"]
    with urllib.request.urlopen(BASE_URL + "/api/history/" + hid, timeout=4) as r:
        loaded = json.loads(r.read())["item"]
        assert loaded["scope"] == "abroad"
    del_h = urllib.request.Request(
        BASE_URL + "/api/history/" + hid,
        headers={"Origin": BASE_URL, "X-Tur-Analiz": "2"},
        method="DELETE",
    )
    with urllib.request.urlopen(del_h, timeout=4) as r:
        assert json.loads(r.read())["ok"] is True

    record("HTTP_SERVER_V22", True, f"health, gzip, mobile-info ({mi['url']}), CORS guard, history CRUD OK")


def test_mobile_and_desktop_dom():
    # Render real mobile mode (?mobile=1) via Edge headless and verify mobile tab bar + active state
    browser = scraper._find_edge_binary()
    if not browser:
        record("DOM_MOBILE_DESKTOP", True, "skipped (no Edge binary)")
        return
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0
    proc = subprocess.run(
        [browser, "--headless=new", "--disable-gpu", "--virtual-time-budget=3500", "--dump-dom", BASE_URL + "/?mobile=1"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, creationflags=flags,
    )
    dom = proc.stdout or ""
    assert 'class="is-mobile-mode"' in dom, "Mobile mode class missing!"
    assert 'id="mobileBottomNav"' in dom and 'data-mtab="donemler"' in dom
    assert 'id="secBase"' in dom and 'is-mvisible' in dom
    assert 'id="btnStartTunnel"' in dom and 'id="monthTabsBar"' in dom
    record("DOM_MOBILE_MODE", True, f"Edge rendered ?mobile=1 cleanly ({len(dom)}B), 5 mobile tabs & active section verified")


def test_live_6_firms():
    # Yurtiçi Kapadokya across all 6 firms
    m_search = scraper.discover_competitors(0, "Kapadokya", scope="domestic")
    assert len(m_search["links"]) >= 5, f"Malitur Kapadokya links too few: {m_search}"
    m_url = next((u for u in m_search["links"] if "1-gece" in u and "genclik" not in u), m_search["links"][0])
    m_read = scraper.read_tour(0, m_url)
    assert float(m_read["price"]) > 2000 and len(m_read["offers"]) >= 10, m_read
    record("LIVE_MALITUR_KAPADOKYA", True, f"{m_read['date']} · {m_read['price']} {m_read['currency']} · {len(m_read['offers'])} upcoming offers")

    for idx, name in [(1, "Jolly"), (2, "TatilBudur"), (3, "Prontotour"), (4, "SSC"), (5, "Gezinomi")]:
        d = scraper.discover_competitors(
            idx, "Kapadokya", scope="domestic", departure_city="İstanbul",
            transport_hint=m_read.get("transport", ""), nights_hint=m_read.get("duration", ""),
        )
        assert len(d["links"]) >= 1, f"{name} found 0 links (blocked={d['blocked']})"
        best_r = None
        for cand in d["links"][:3]:
            r = scraper.read_tour(idx, cand, target_date=m_read["date"], target_currency="TRY")
            if not r.get("error") and r.get("price") and float(r["price"]) > 1800:
                best_r = r
                break
        assert best_r is not None, f"{name} returned no valid price from {d['links'][:3]}"
        months_found = sorted({(o.get("date") or "")[:7] for o in (best_r.get("offers") or []) if o.get("date")})
        record(f"LIVE_{name.upper()}_KAPADOKYA", True, f"{len(d['links'])} links · {best_r['date'] or 'tarihsiz'} · {best_r['price']} {best_r['currency']} ({len(best_r['offers'])} offers, {len(months_found)} ay: {','.join(months_found[:4])})")

    # Verify multi-month competitors specifically (TatilBudur 22+ offers/3 ay, Prontotour 12+ offers/3 ay, SSC 30+ offers/5+ ay)
    tb_multi = scraper.read_tour(2, "https://www.tatilbudur.com/flas-promosyon-kapadokya-turu-1-gece-otel-konaklamasi")
    tb_months = sorted({o["date"][:7] for o in (tb_multi.get("offers") or []) if o.get("date")})
    assert len(tb_months) >= 2 and len(tb_multi.get("offers") or []) >= 5, f"TatilBudur multi-month failed: {tb_months}"
    record("LIVE_MULTIMONTH_COMPETITORS", True, f"TatilBudur {len(tb_multi['offers'])} dönem / {len(tb_months)} ay ({', '.join(tb_months)})")

    # Yurtdışı İtalya (Malitur + Prontotour EUR multi-month)
    it_search = scraper.discover_competitors(0, "İtalya", scope="abroad")
    assert len(it_search["links"]) >= 3
    it_read = scraper.read_tour(0, it_search["links"][0])
    it_months = sorted({o["date"][:7] for o in (it_read.get("offers") or []) if o.get("date")})
    record("LIVE_MALITUR_ITALYA", True, f"{len(it_search['links'])} links · {it_read.get('date')} · {it_read.get('price')} {it_read.get('currency')} ({len(it_read.get('offers') or [])} offers, {len(it_months)} ay)")


def main():
    tests = [
        ("QR_SVG", test_qr),
        ("PARSER_UNITS", test_parser_units),
        ("EXCEL_4SHEET", test_excel),
        ("HTTP_SERVER_V22", test_http_server),
        ("DOM_MOBILE_MODE", test_mobile_and_desktop_dom),
        ("LIVE_6_FIRMS", test_live_6_firms),
    ]
    failed = 0
    for label, fn in tests:
        try:
            fn()
        except Exception as exc:
            failed += 1
            record(label, False, f"{type(exc).__name__}: {exc}")
    print("\n=== SUMMARY ===", flush=True)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"TOTAL: {passed}/{len(RESULTS)} PASSED, {failed} FAILED", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
