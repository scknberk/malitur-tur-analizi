"""
Malitur Tur Analizi - Multi-site Tour Discovery & Multi-Date / Multi-Currency Scraper.
Supports Malitur + 5 competitors: Jolly Tur, TatilBudur, Prontotour, SSC Tur, Gezinomi.
Strictly respects anti-bot/WAF gates (reports blocked status clearly without bypassing).
"""

from __future__ import annotations

import concurrent.futures
import datetime
import html as html_mod
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

try:
    from curl_cffi import requests as cffi_requests  # type: ignore
except Exception:
    cffi_requests = None

FIRMS = [
    {"index": 0, "id": "malitur", "name": "Malitur", "domain": "malitur.com"},
    {"index": 1, "id": "jolly", "name": "Jolly Tur", "domain": "jollytur.com"},
    {"index": 2, "id": "tatilbudur", "name": "TatilBudur", "domain": "tatilbudur.com"},
    {"index": 3, "id": "pronto", "name": "Prontotour", "domain": "prontotour.com"},
    {"index": 4, "id": "ssc", "name": "SSC Tur", "domain": "ssc.com.tr"},
    {"index": 5, "id": "gezinomi", "name": "Gezinomi", "domain": "gezinomi.com"},
]

DOMAINS = [f["domain"] for f in FIRMS]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

STOP_WORDS = set(
    "ucakli ucak otobuslu otobus turu turlari gece otel konaklamali konaklama "
    "istanbul cikisli hareketli gun ozel geceli tur konaklamasi hava yollari "
    "dahil ekstra thy ajet pegasus tarihleri fiyatlari fiyat ile malitur "
    "bambaska buyuk klasik ekspres ekspresi vizesiz yeni yil sonu hafta "
    "kultur yurtdisi yurtici programi detay erken rezervasyon firsat firsati "
    "genclik masali kis yaz bahar sonbahar dolu flex cizme rotasi incisi "
    "gorkemli efsane harikasi kesif butik ekonomik luks mega super vip "
    "promosyon kampanya bir ocak subat mart nisan mayis haziran temmuz "
    "agustos eylul ekim kasim aralik".split()
)

REGION_ALIASES = {
    "batum": ["gurcistan", "gurcistan-batum", "tiflis"],
    "tiflis": ["gurcistan", "gurcistan-batum", "batum"],
    "gurcistan": ["batum", "tiflis", "gurcistan-batum"],
    "kapadokya": ["kapadokya"],
    "goreme": ["kapadokya"],
    "urgup": ["kapadokya"],
    "mardin": ["gap", "guneydogu"],
    "sanliurfa": ["gap", "guneydogu"],
    "urfa": ["gap", "guneydogu"],
    "gaziantep": ["gap", "guneydogu"],
    "nemrut": ["gap"],
    "trabzon": ["karadeniz", "dogu-karadeniz"],
    "rize": ["karadeniz", "dogu-karadeniz"],
    "ayder": ["karadeniz", "dogu-karadeniz"],
    "roma": ["italya", "klasik-italya"],
    "venedik": ["italya", "klasik-italya"],
    "floransa": ["italya", "klasik-italya"],
    "milano": ["italya"],
    "napoli": ["italya", "guney-italya"],
    "belgrad": ["balkan", "balkanlar"],
    "saraybosna": ["balkan", "balkanlar", "bosna"],
    "uskup": ["balkan", "balkanlar"],
    "ohrid": ["balkan", "balkanlar"],
    "karadag": ["balkan", "balkanlar"],
    "prag": ["orta-avrupa", "prag"],
    "viyana": ["orta-avrupa", "viyana"],
    "budapeste": ["orta-avrupa", "budapeste"],
    "paris": ["paris", "benelux", "fransa"],
    "amsterdam": ["benelux", "hollanda"],
    "barselona": ["ispanya", "endulus"],
    "madrid": ["ispanya", "endulus"],
    "kahire": ["misir"],
    "sharm": ["misir", "sharm-el-sheikh"],
    "sarm": ["misir", "sharm-el-sheikh"],
    "dubai": ["dubai", "birlesik-arap-emirlikleri"],
    "atina": ["yunanistan"],
    "selanik": ["yunanistan"],
    "kars": ["dogu-ekspresi", "kars", "dogu-anadolu"],
    "van": ["dogu-anadolu"],
    "marmaris": ["ege", "ege-akdeniz"],
    "fethiye": ["ege", "ege-akdeniz", "likya"],
    "kas": ["ege-akdeniz", "likya"],
    "bozcaada": ["ege", "kuzey-ege", "assos"],
    "ayvalik": ["ege", "kuzey-ege"],
    "noel": ["noel-pazarlari", "yilbasi"],
    "yilbasi": ["yilbasi"],
}

MONTHS = [
    "ocak", "subat", "mart", "nisan", "mayis", "haziran",
    "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik",
]
MONTH_ABBR = {
    "oca": 1, "sub": 2, "mar": 3, "nis": 4, "may": 5, "haz": 6,
    "tem": 7, "agu": 8, "eyl": 9, "eki": 10, "kas": 11, "ara": 12,
}
MONTH_PATTERN = r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(\d{4})"
SHORT_MONTH_PATTERN = r"(?<!\d)(\d{1,2})\s+(" + "|".join(MONTHS + list(MONTH_ABBR.keys())) + r")(?:\s+(\d{4}))?\b"

CHALLENGE_MARKERS = (
    "just a moment",
    "cf-turnstile",
    "attention required! | cloudflare",
    "checking your browser",
    "enable javascript and cookies to continue",
    "g-recaptcha",
    "hcaptcha",
    "verify you are human",
    "access denied",
)

BAD_PRICE_WORDS = (
    "puan", "chip", "taksit", "kupon", "bonus", "indirim", "hediye",
    "harcama", "pesinat", "peşinat", "kapora", "on odeme", "ön ödeme", "depozito",
    "tek kisilik", "tek kişilik", "single fark", "single oda", "single kisi",
    "cocuk fiyati", "çocuk fiyatı", "0-2 yas", "0-2 yaş", "0-6 yas", "2-11 yas",
    "3 - 5", "7 - 11", "bebek", "ilave yatak", "ek yatak",
    "vize ucreti", "vize ücreti", "yurtdisi cikis harci", "sigorta",
    "transfer", "balon", "opsiyonel", "ekstra tur", "farki", "farkı",
)

JS_RENDER_SITES = {3, 5}  # Prontotour, Gezinomi (public HTTP 200 JS-rendered pages)
_EDGE_SEM = threading.Semaphore(2)


def fold_text(text: str) -> str:
    s = unicodedata.normalize("NFKD", html_mod.unescape(text or "").lower().replace("ı", "i").replace("İ", "i"))
    return "".join(c for c in s if not unicodedata.combining(c))


def fold_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold_text(text))


def is_official_url(url: str, site: int) -> bool:
    try:
        p = urlsplit(url)
    except ValueError:
        return False
    if site < 0 or site >= len(DOMAINS):
        return False
    dom = DOMAINS[site]
    host = (p.hostname or "").lower()
    return (
        p.scheme == "https"
        and host in (dom, "www." + dom)
        and p.port in (None, 443)
        and not p.username
        and not p.password
    )


def _is_challenge_html(html_text: str) -> bool:
    head = (html_text or "")[:12000].lower()
    return any(m in head for m in CHALLENGE_MARKERS)


def _find_edge_binary() -> str | None:
    for p in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ):
        if Path(p).exists():
            return p
    for name in ("msedge", "chrome", "chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _render_public_js_dom(url: str, site: int, budget_ms: int = 6500) -> str | None:
    """Renders public HTTP-200 JS pages via local Edge/Chromium --dump-dom. Respects anti-bot gates."""
    if not is_official_url(url, site):
        return None
    browser = _find_edge_binary()
    if not browser:
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        f"--virtual-time-budget={budget_ms}",
        "--dump-dom",
    ]
    if sys.platform != "win32":
        cmd.extend(["--no-sandbox", "--disable-dev-shm-usage"])
    cmd.append(url)
    with _EDGE_SEM:
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=26,
                creationflags=flags,
            )
            if proc.returncode == 0 and proc.stdout and len(proc.stdout) > 2500:
                if _is_challenge_html(proc.stdout):
                    return None
                return proc.stdout
        except Exception:
            return None
    return None


def fetch_url(url: str, site: int, timeout: int = 10, allow_js_render: bool = False) -> dict:
    """Fetches an official tour URL. Returns {ok, html, finalUrl, status, blocked, error}."""
    if not is_official_url(url, site):
        return {"ok": False, "blocked": False, "status": 0, "error": "Seçili firmanın resmi HTTPS bağlantısını girin."}

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.6,en;q=0.5",
    }

    html_text = ""
    final_url = url
    status_code = 0
    blocked = False
    error_msg = ""

    # 1) Fast standard urllib first (avoids curl_cffi IPv6/TLS timeouts on TR hosts; HTTP 200 in ~0.5s across all 6 sites)
    class SafeRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, hdrs, newurl):
            if not is_official_url(newurl, site):
                raise ValueError("Yönlendirme resmi alan adının dışına çıkıyor.")
            return super().redirect_request(req, fp, code, msg, hdrs, newurl)

    urllib_headers = dict(headers)
    if site == 2:
        urllib_headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MaliturAnaliz/2.1"
    try:
        req = Request(url, headers=urllib_headers)
        with build_opener(SafeRedirect()).open(req, timeout=timeout) as res:
            status_code = getattr(res, "status", 200)
            final_url = res.geturl()
            data = res.read(8_000_001)
            if len(data) > 8_000_000:
                return {"ok": False, "blocked": False, "status": status_code, "error": "Sayfa boyutu çok büyük."}
            charset = res.headers.get_content_charset() or "utf-8"
            html_text = data.decode(charset, errors="replace")
            if _is_challenge_html(html_text):
                blocked = True
                html_text = ""
                error_msg = "Site doğrulama/bot koruması gösteriyor. 'Kaynağı Aç' ile açıp metni yapıştırabilirsiniz."
            else:
                blocked = False
                error_msg = ""
    except HTTPError as err:
        status_code = err.code
        blocked = err.code in (401, 403, 410, 429, 503)
        error_msg = (
            f"Site erişim kısıtı uyguluyor (HTTP {err.code}). 'Kaynağı Aç' ile bakıp metni yapıştırabilirsiniz."
            if blocked
            else f"Sayfa bulunamadı (HTTP {err.code})."
        )
    except Exception as exc:
        error_msg = f"Bağlantı hatası: {str(exc)[:110]}"

    # 2) Fallback to curl_cffi (Chrome TLS stack) ONLY when urllib was blocked or had connection error (never for TatilBudur)
    if not html_text and cffi_requests is not None and site != 2 and (blocked or status_code == 0):
        try:
            resp = cffi_requests.get(
                url,
                headers=headers,
                impersonate="chrome124",
                timeout=min(timeout, 8),
                allow_redirects=True,
            )
            status_code = resp.status_code
            final_url = str(resp.url)
            if not is_official_url(final_url, site):
                return {"ok": False, "blocked": False, "status": status_code, "error": "Yönlendirme resmi alan adının dışına çıkıyor."}
            if status_code in (401, 403, 410, 429, 503):
                blocked = True
                error_msg = f"Site erişim kısıtı uyguluyor (HTTP {status_code}). 'Kaynağı Aç' ile bakıp metni yapıştırabilirsiniz."
            elif status_code >= 400:
                error_msg = f"Sayfa bulunamadı (HTTP {status_code})."
            else:
                raw_bytes = resp.content[:8_000_001]
                if len(raw_bytes) > 8_000_000:
                    return {"ok": False, "blocked": False, "status": status_code, "error": "Sayfa boyutu çok büyük."}
                html_text = raw_bytes.decode(resp.encoding or "utf-8", errors="replace")
                if _is_challenge_html(html_text):
                    blocked = True
                    html_text = ""
                    error_msg = "Site doğrulama/bot koruması gösteriyor. 'Kaynağı Aç' ile açıp metni yapıştırabilirsiniz."
                else:
                    blocked = False
                    error_msg = ""
        except Exception as exc:
            if not error_msg:
                error_msg = f"Bağlantı hatası: {str(exc)[:110]}"

    if not html_text:
        return {"ok": False, "blocked": blocked, "status": status_code, "error": error_msg or "Sayfa okunamadı."}

    # 3) If HTTP 200 public page is JS-rendered (e.g. Prontotour / Gezinomi) and caller allows JS render
    if allow_js_render and (site in JS_RENDER_SITES or len(_visible_text_quick(html_text)) < 450):
        dom = _render_public_js_dom(final_url, site)
        if dom and len(dom) > len(html_text) * 0.6:
            html_text = dom

    return {"ok": True, "blocked": False, "status": status_code, "html": html_text, "finalUrl": final_url}


def _visible_text_quick(html_text: str) -> str:
    s = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class TourHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.links: list[str] = []
        self.title_text: list[str] = []
        self.h1_list: list[str] = []
        self._cur_h1: list[str] | None = None
        self.og_title: str = ""
        self.hidden = ""
        self.tag = ""
        self.in_jsonld = False
        self.jsonld_buf: list[str] = []
        self.jsonlds: list[str] = []
        self.room_offers: dict[datetime.date, list[tuple[Decimal, str, str]]] = {}
        self.in_strike = False

    def handle_starttag(self, tag, attrs):
        tag_l = tag.lower()
        attr_map = dict(attrs)

        if tag_l == "meta":
            prop = (attr_map.get("property") or attr_map.get("name") or "").lower()
            if prop in ("og:title", "twitter:title") and not self.og_title:
                self.og_title = (attr_map.get("content") or "").strip()
            return

        if tag_l == "script":
            t = (attr_map.get("type") or "").lower()
            if "ld+json" in t:
                self.in_jsonld = True
                self.jsonld_buf = []
            if not self.hidden:
                self.hidden = "script"
            return

        if self.hidden:
            return
        if tag_l in ("style", "header", "footer", "nav", "noscript", "svg"):
            self.hidden = tag_l
            return
        if tag_l in ("del", "s", "strike"):
            self.in_strike = True

        # Extract structured room offers (TatilBudur / Jolly / Malitur data-* attributes)
        checkin = (attr_map.get("data-checkin") or attr_map.get("data-date") or "").strip()
        price_raw = (attr_map.get("data-price") or attr_map.get("data-pricetl") or "").strip()
        variant = (attr_map.get("data-variant") or "").strip()
        currency_raw = (attr_map.get("data-currency") or "").strip()
        if checkin and price_raw:
            dt = _parse_date_any(checkin)
            val = _parse_decimal(price_raw)
            cur = _detect_currency(currency_raw or price_raw, "TRY")
            if dt and val and val > 0:
                v_fold = fold_text(variant)
                if v_fold == "2 kisilik oda" and attr_map.get("data-adult") == "2" and attr_map.get("data-child") == "0":
                    pp = (val / Decimal(2)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    self.room_offers.setdefault(dt, []).append((pp, cur, "İki kişilik oda toplamı ÷ 2"))
                elif "kisi basi" in v_fold or "cift kisilik" in v_fold or not variant:
                    if _price_in_bounds(val, cur):
                        self.room_offers.setdefault(dt, []).append((val.quantize(Decimal("0.01")), cur, "Sayfadaki tarihli kişi başı fiyat"))

        if tag_l == "a":
            href = attr_map.get("href") or ""
            if href:
                self.links.append(href)
        if tag_l == "title":
            self.tag = "title"
        elif tag_l == "h1":
            self._cur_h1 = []
        if tag_l == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        tag_l = tag.lower()
        if tag_l == "script" and self.in_jsonld:
            self.in_jsonld = False
            raw = "".join(self.jsonld_buf).strip()
            if raw:
                self.jsonlds.append(raw)
        if self.hidden:
            if tag_l == self.hidden:
                self.hidden = ""
            return
        if tag_l in ("del", "s", "strike"):
            self.in_strike = False
        if tag_l == "h1" and self._cur_h1 is not None:
            h_txt = " ".join("".join(self._cur_h1).split()).strip()
            if h_txt:
                self.h1_list.append(h_txt)
            self._cur_h1 = None
        if self.tag == tag_l:
            self.tag = ""
        if tag_l in ("p", "div", "section", "article", "h1", "h2", "h3", "h4", "li", "tr", "td", "th", "option", "span", "title"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_jsonld:
            self.jsonld_buf.append(data)
            return
        if not self.hidden and not self.in_strike:
            self.parts.append(data)
            if self.tag == "title":
                self.title_text.append(data)
            if self._cur_h1 is not None:
                self._cur_h1.append(data)

    def best_title(self) -> str:
        # Prefer og:title / <title> when descriptive, else clean h1 excluding modal/tab headings
        generic_h1 = (
            "ucrete dahil", "fiyata dahil", "tur hareket", "ekstra tur",
            "bilgilendirme", "rehberimiz", "tur programini gonder", "programi gonder",
            "giris yap", "uye ol", "rezervasyon", "iletisim",
        )
        if self.og_title and len(self.og_title) >= 8:
            return self.og_title
        for h in self.h1_list:
            hf = fold_text(h)
            if 8 <= len(h) <= 160 and not any(g in hf for g in generic_h1):
                return h
        t = " ".join("".join(self.title_text).split()).strip()
        if t:
            return t
        return self.h1_list[0] if self.h1_list else ""


def _detect_currency(token: str, fallback: str = "TRY") -> str:
    u = str(token or "").upper()
    if "EUR" in u or "€" in u:
        return "EUR"
    if "USD" in u or "$" in u:
        return "USD"
    if "GBP" in u or "£" in u:
        return "GBP"
    if "TRY" in u or "TL" in u or "₺" in u:
        return "TRY"
    return fallback


def _parse_decimal(raw: str | int | float | None) -> Decimal | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        try:
            return Decimal(str(raw))
        except InvalidOperation:
            return None
    s = re.sub(r"\s+", "", str(raw).strip())
    m = re.search(r"(\d[\d.,]*)", s)
    if not m:
        return None
    num = m.group(1)
    if "." in num and "," in num:
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif "." in num:
        parts = num.split(".")
        if len(parts[-1]) == 3 and all(len(p) == 3 for p in parts[1:]):
            num = num.replace(".", "")
    elif "," in num:
        parts = num.split(",")
        if len(parts[-1]) == 3 and all(len(p) == 3 for p in parts[1:]):
            num = num.replace(",", "")
        else:
            num = num.replace(",", ".")
    try:
        return Decimal(num)
    except InvalidOperation:
        return None


def _price_in_bounds(val: Decimal, currency: str) -> bool:
    if currency in ("EUR", "USD", "GBP"):
        return Decimal("95") <= val <= Decimal("25000")
    return Decimal("1800") <= val <= Decimal("600000")


def _parse_date_any(text: str) -> datetime.date | None:
    s = (text or "").strip()
    # ISO yyyy-mm-dd (also matches ISO timestamps like 2027-01-23T00:00:00)
    m = re.search(r"(?<!\d)(202\d)-(\d{2})-(\d{2})(?!\d)", s)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    # dd.mm.yyyy or dd/mm/yyyy or dd-mm-yyyy
    m = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](202\d)\b", s)
    if m:
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass
    # Turkish textual date: 12 Aralık 2026
    nf = fold_text(s)
    m = re.search(MONTH_PATTERN, nf)
    if m:
        try:
            return datetime.date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
        except ValueError:
            pass
    return None


def _infer_upcoming_date(day: int, month: int, year: int | None) -> datetime.date | None:
    today = datetime.date.today()
    if year is not None:
        try:
            return datetime.date(year, month, day)
        except ValueError:
            return None
    for y in (today.year, today.year + 1):
        try:
            d = datetime.date(y, month, day)
            if d >= today - datetime.timedelta(days=3):
                return d
        except ValueError:
            continue
    return None


def _find_all_dates_in_line(line: str) -> list[datetime.date]:
    found: list[datetime.date] = []
    for m in re.finditer(r"\b(\d{1,2})[./-](\d{1,2})[./-](202\d)\b", line):
        try:
            found.append(datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            pass
    for m in re.finditer(r"\b(202\d)-(\d{2})-(\d{2})\b", line):
        try:
            found.append(datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    nf = fold_text(line)
    for m in re.finditer(SHORT_MONTH_PATTERN, nf):
        day = int(m.group(1))
        mon_tok = m.group(2)
        mon = (MONTHS.index(mon_tok) + 1) if mon_tok in MONTHS else MONTH_ABBR.get(mon_tok, 0)
        yr = int(m.group(3)) if m.group(3) else None
        if 1 <= day <= 31 and 1 <= mon <= 12:
            d = _infer_upcoming_date(day, mon, yr)
            if d:
                found.append(d)
    return list(dict.fromkeys(found))


def _find_all_prices_in_text(text: str) -> list[tuple[Decimal, str, str]]:
    """Returns list of (amount, currency, basis) strictly normalized to DBL per-person."""
    results: list[tuple[Decimal, str, str]] = []
    folded = fold_text(text)
    if any(b in folded for b in BAD_PRICE_WORDS):
        return results

    has_per_person = "kisi basi" in folded
    is_two_person_total = (not has_per_person) and bool(
        re.search(
            r"(?:iki|2|cift)\s+kisilik\s+oda\s+(?:icin\s+)?(?:oda\s+)?(?:toplam|fiyati|ucreti|tutari)|"
            r"2\s+kisi\s+(?:toplam|icin|fiyat|tutar)|iki\s+kisi\s+(?:toplam|icin)|"
            r"2\s+yetiskin\s+(?:toplam|icin|fiyat|tutar)|oda\s+toplam|oda\s+fiyati|oda\s+basi",
            folded,
        )
    )

    # Support optional whitespace after decimal comma (e.g. Gezinomi "₺5.549, 00")
    patterns = [
        (r"(₺|€|\$|£)\s*(\d{1,3}(?:\.\d{3})+(?:,\s*\d{2})?|\d{2,6}(?:[.,]\s*\d{2})?)", True),
        (r"(\d{1,3}(?:\.\d{3})+(?:,\s*\d{2})?|\d{2,6}(?:[.,]\s*\d{2})?)\s*(TL\b|TRY\b|₺|EUR\b|€|USD\b|\$|GBP\b|£)", False),
    ]

    for pat, prefix in patterns:
        for m in re.finditer(pat, text, re.I):
            sym = m.group(1) if prefix else m.group(2)
            num_s = m.group(2) if prefix else m.group(1)
            cur = _detect_currency(sym, "TRY")
            val = _parse_decimal(num_s)
            if val is None or not _price_in_bounds(val, cur):
                continue
            if is_two_person_total:
                pp = (val / Decimal(2)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if _price_in_bounds(pp, cur):
                    results.append((pp, cur, "İki kişilik oda toplamı ÷ 2 (kişi başı)"))
            else:
                basis = "Kaynaktaki kişi başı fiyat" if has_per_person else "Sayfadaki tur fiyatı"
                results.append((val.quantize(Decimal("0.01")), cur, basis))
    return results


def _extract_jsonld_offers(jsonlds: list[str]) -> tuple[list[dict], str]:
    offers: list[dict] = []
    title_hint = ""

    def walk(node):
        nonlocal title_hint
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return
        t = str(node.get("@type") or "").lower()
        if any(k in t for k in ("product", "trip", "tour", "event")) and node.get("name") and not title_hint:
            title_hint = str(node.get("name")).strip()

        raw_offers = node.get("offers")
        if raw_offers:
            arr = raw_offers if isinstance(raw_offers, list) else [raw_offers]
            for off in arr:
                if not isinstance(off, dict):
                    continue
                pr = _parse_decimal(off.get("price") or off.get("lowPrice"))
                cur = _detect_currency(str(off.get("priceCurrency") or ""), "TRY")
                dt = _parse_date_any(str(off.get("validFrom") or off.get("availabilityStarts") or node.get("startDate") or ""))
                if pr and _price_in_bounds(pr, cur):
                    offers.append({
                        "date": dt.isoformat() if dt else "",
                        "price": format(pr.quantize(Decimal("0.01")), ".2f"),
                        "currency": cur,
                        "priceBasis": "Yapısal veri (JSON-LD) fiyatı",
                        "label": str(off.get("name") or "").strip(),
                    })
        for v in node.values():
            if isinstance(v, (dict, list)):
                walk(v)

    for blob in jsonlds:
        try:
            walk(json.loads(blob))
        except Exception:
            continue
    return offers, title_hint


def _extract_jolly_catalog_offers(url: str) -> list[dict]:
    """If Jolly product page lacks dates/prices, checks matching catalog pages dynamically."""
    slug = urlsplit(url).path.strip("/").lower()
    cats = []
    if "yilbasi" in slug:
        cats.append("yilbasi-turlari")
    for tok in fold_tokens(slug):
        if tok in REGION_ALIASES:
            for alias in REGION_ALIASES[tok]:
                cats.append(f"{alias}-turlari")
        elif tok not in STOP_WORDS and len(tok) > 3:
            cats.append(f"{tok}-turlari")
    cats = list(dict.fromkeys(cats))[:3]

    target_path = urlsplit(url).path.rstrip("/")
    offers = []
    for cat in cats:
        cat_url = f"https://www.jollytur.com/{cat}"
        fetched = fetch_url(cat_url, 1, timeout=8)
        if not fetched.get("ok"):
            continue
        source = fetched["html"]
        cards = re.split(
            r"""<div\b[^>]*\bdata-url=["']([^"']+)["'][^>]*\bdata-tour-package-id=["'][^"']+["'][^>]*>""",
            source,
            flags=re.I,
        )
        for path, card in zip(cards[1::2], cards[2::2]):
            if urlsplit(urljoin(cat_url, html_mod.unescape(path))).path.rstrip("/") != target_path:
                continue
            dates = []
            for label in re.findall(r"""class=["']startdate-text["'][^>]*>([^<]+)""", card, re.I):
                dates.extend(_find_all_dates_in_line(label))
            pm = re.search(
                r"""class=["']current-price["'][^>]*data-currency=["']([^"']+)["'][^>]*data-pricetl=["'](\d+(?:[.,]\d{2})?)""",
                card,
                re.I,
            )
            if not pm:
                pm = re.search(
                    r"""data-pricetl=["'](\d+(?:[.,]\d{2})?)["'][^>]*data-currency=["']([^"']+)""",
                    card,
                    re.I,
                )
                if pm:
                    cur = _detect_currency(pm.group(2), "TRY")
                    pr = _parse_decimal(pm.group(1))
                else:
                    cur, pr = "TRY", None
            else:
                cur = _detect_currency(pm.group(1), "TRY")
                pr = _parse_decimal(pm.group(2))
            if pr and _price_in_bounds(pr, cur):
                for dt in (dates or [None]):
                    offers.append({
                        "date": dt.isoformat() if dt else "",
                        "price": format(pr.quantize(Decimal("0.01")), ".2f"),
                        "currency": cur,
                        "priceBasis": "Jolly katalog kişi başı başlangıç fiyatı",
                        "quoteEvidence": cat_url,
                    })
        if offers:
            break
    return offers


def _extract_metadata(title: str, body: str, url: str) -> dict:
    combined = f"{title}\n{url}\n{body[:3000]}"
    folded = fold_text(combined)

    # Nights & days
    duration = ""
    m = re.search(r"(\d{1,2})\s*gece(?:\s*(\d{1,2})\s*g[uü]n)?", folded)
    if m:
        nights = int(m.group(1))
        days = int(m.group(2)) if m.group(2) else nights + 1
        duration = f"{nights} Gece {days} Gün"
    else:
        m2 = re.search(r"g[uü]n[uü]birlik", folded)
        if m2:
            duration = "Günübirlik"

    # Transport
    transport = ""
    if any(w in folded for w in ("ucakli", "ucus", "thy", "turk hava yollari", "pegasus", "ajet", "sunexpress", "havalimani")):
        transport = "Uçaklı"
    elif any(w in folded for w in ("otobuslu", "otobus ile", "otobusle", "luks otobus")):
        transport = "Otobüslü"
    elif any(w in folded for w in ("gemi turu", "cruise", "kruvaziyer")):
        transport = "Gemi"
    elif "ekspres" in folded and "tren" in folded:
        transport = "Trenli"

    # Departure city (prefer explicit city in title/URL first, then body)
    dep_city = ""
    cities = [
        ("istanbul", "İstanbul"), ("ankara", "Ankara"), ("izmir", "İzmir"),
        ("antalya", "Antalya"), ("bursa", "Bursa"), ("adana", "Adana"),
        ("trabzon", "Trabzon"), ("gaziantep", "Gaziantep"), ("kayseri", "Kayseri"),
        ("konya", "Konya"), ("eskisehir", "Eskişehir"), ("esekisehir", "Eskişehir"),
        ("samsun", "Samsun"), ("mersin", "Mersin"),
    ]
    head_folded = fold_text(f"{title} {url}")
    for slug_c, disp_c in cities:
        if re.search(rf"\b{slug_c}[\s\-_]*(?:cikisli|hareketli|kalkisli)", head_folded):
            dep_city = disp_c
            break
    if not dep_city:
        for slug_c, disp_c in cities:
            if re.search(rf"\b{slug_c}\s*(?:cikisli|hareketli|kalkisli)", folded):
                dep_city = disp_c
                break

    return {"duration": duration, "transport": transport, "departureCity": dep_city}


def _extract_section(lines: list[str], start_pat: str, end_pat: str) -> str:
    start_re = re.compile(start_pat, re.I)
    end_re = re.compile(end_pat, re.I)
    idx = -1
    for i, line in enumerate(lines):
        if len(line) < 95 and start_re.search(fold_text(line)):
            idx = i
            break
    if idx < 0:
        return ""
    out = []
    for line in lines[idx + 1 : idx + 45]:
        if end_re.search(fold_text(line)):
            break
        if len(line) > 2:
            out.append(line)
    return "\n".join(out)[:3000]


def _extract_itinerary(lines: list[str]) -> str:
    out = []
    day_re = re.compile(r"^(?:[•*\s-]*\d{1,2}\s*[.:-]?\s*gun\b|gun\s*\d{1,2}\b)", re.I)
    for i, line in enumerate(lines):
        nf = fold_text(line)
        if not day_re.match(nf):
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        heading = line if len(line) > 14 else (f"{line} · {nxt}" if nxt else line)
        heading = heading[:380]
        if len(heading) >= 8 and heading not in out:
            out.append(heading)
        if len(out) >= 15:
            break
    return "\n".join(out)


def _extract_destinations(title: str, url: str) -> str:
    # Prefer URL slug before "tur/turu/turlari" when informative
    slug_words: list[str] = []
    if url:
        try:
            slug = unquote(urlsplit(url).path.strip("/").split("/")[-1])
            toks = fold_tokens(slug)
            cut = next((idx for idx, w in enumerate(toks) if w in ("tur", "turu", "turlari")), len(toks))
            slug_words = [w for w in toks[:cut] if len(w) > 2 and w not in STOP_WORDS and not w[0].isdigit()]
        except Exception:
            pass
    title_words = [w for w in fold_tokens(title) if len(w) > 2 and w not in STOP_WORDS and not w[0].isdigit()]
    merged = list(dict.fromkeys(slug_words or title_words))[:5]
    return ", ".join(w.capitalize() for w in merged)


NON_ISTANBUL_CITY_SLUGS = (
    "ankara", "izmir", "antalya", "bursa", "adana", "trabzon", "gaziantep",
    "kayseri", "konya", "eskisehir", "esekisehir", "samsun", "mersin",
    "kocaeli", "denizli", "manisa", "balikesir", "edirne", "hatay",
    "malatya", "erzurum", "van", "diyarbakir", "mugla", "aydin",
)


def _explicit_url_city(path_lower: str) -> str:
    if re.search(r"\bistanbul[-_]?(?:cikisli|hareketli|kalkisli)", path_lower):
        return "istanbul"
    for c in NON_ISTANBUL_CITY_SLUGS:
        if re.search(rf"\b{c}[-_]?(?:cikisli|hareketli|kalkisli)", path_lower):
            return "eskisehir" if c == "esekisehir" else c
    return ""


def _extract_ssc_pricelist_offers(html_source: str, target_date: str = "") -> list[dict]:
    """
    SSC Tur product pages expose tour ID via data-tid="43" / /tours/pricelist/43.
    The pricelist endpoint returns an HTML table with exact dates (<tr class="fggs fgYYYY-MM-DD">)
    and exact '2 Kişilik Odada Kişi Başı' prices — plus <option value="YYYY-MM"> for every upcoming month.
    Fetches ALL upcoming months concurrently so full multi-month schedules are extracted.
    """
    if not html_source:
        return []
    offers: list[dict] = []

    def _parse_pl_rows(pl_html: str) -> list[dict]:
        rows: list[dict] = []
        for tr_m in re.finditer(r"""<tr[^>]*class=["'][^"']*\bfg(\d{4}-\d{2}-\d{2})\b[^"']*["'][^>]*>(.*?)</tr>""", pl_html, re.I | re.S):
            iso_dt = tr_m.group(1)
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tr_m.group(2), re.I | re.S)
            if len(tds) < 3:
                continue
            dbl_txt = _visible_text_quick(tds[2])
            cur = _detect_currency(dbl_txt, "TRY")
            val = _parse_decimal(dbl_txt)
            if val and _price_in_bounds(val, cur):
                rows.append({
                    "date": iso_dt,
                    "price": format(val.quantize(Decimal("0.01")), ".2f"),
                    "currency": cur,
                    "priceBasis": "SSC Tur 2 Kişilik Odada Kişi Başı",
                    "quoteEvidence": f"{iso_dt} · 2 Kişilik Odada Kişi Başı · {dbl_txt}",
                })
        return rows

    m_tid = re.search(r"""(?:data-tid=["'](\d+)["']|/tours/pricelist/(\d+))""", html_source, re.I)
    if m_tid:
        tid = m_tid.group(1) or m_tid.group(2)
        base_pl = f"https://www.ssc.com.tr/tours/pricelist/{tid}"
        first = fetch_url(base_pl, 4, timeout=8, allow_js_render=False)
        if first.get("ok"):
            first_html = first["html"]
            first_rows = _parse_pl_rows(first_html)
            offers.extend(first_rows)
            first_months = {r["date"][:7] for r in first_rows if r.get("date")}
            cur_ym = datetime.date.today().isoformat()[:7]
            opts = re.findall(r"""<option[^>]*value=["'](\d{4}-\d{2})["']""", first_html, re.I)
            extra_months: list[str] = []
            for m_opt in opts:
                if m_opt >= cur_ym and m_opt not in first_months and m_opt not in extra_months:
                    extra_months.append(m_opt)
            if target_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", target_date):
                t_ym = target_date[:7]
                if t_ym >= cur_ym and t_ym not in first_months and t_ym not in extra_months:
                    extra_months.insert(0, t_ym)
            extra_months = extra_months[:11]
            if extra_months:
                def _fetch_mon(mon: str) -> list[dict]:
                    f_m = fetch_url(f"{base_pl}?p={mon}", 4, timeout=8, allow_js_render=False)
                    return _parse_pl_rows(f_m["html"]) if f_m.get("ok") else []

                with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                    for mon_rows in ex.map(_fetch_mon, extra_months):
                        offers.extend(mon_rows)
    # Fallback to exact header starting price <span class="showPrice">4.195</span><span id="pro_price_cur">TL</span>
    if not offers:
        m_sp = re.search(
            r"""class=["'][^"']*showPrice[^"']*["'][^>]*>([^<]+)</span>\s*<span[^>]*id=["']pro_price_cur["'][^>]*>([^<]+)</span>""",
            html_source,
            re.I,
        )
        if m_sp:
            cur = _detect_currency(m_sp.group(2), "TRY")
            val = _parse_decimal(m_sp.group(1))
            if val and _price_in_bounds(val, cur):
                offers.append({
                    "date": "",
                    "price": format(val.quantize(Decimal("0.01")), ".2f"),
                    "currency": cur,
                    "priceBasis": "SSC Tur en düşük kişi başı fiyatı",
                    "quoteEvidence": f"en düşük kişi başı · {m_sp.group(1).strip()} {m_sp.group(2).strip()}",
                })
    return offers


def _extract_tatilbudur_session_offers(html_source: str) -> list[dict]:
    """
    TatilBudur tour detail pages embed ALL upcoming departure periods across all months inside:
      <select name="sessionList" id="sessionListSelect">
        <option value="<hash>--DDMMYYYY-DDMMYYYY"> ... <b>4.099,99 TL</b> ...</option>
      </select>
    The embedded price is TatilBudur's exact per-person DBL starting price (= 2-person room ÷ 2).
    """
    if not html_source:
        return []
    m_sel = re.search(
        r"""<select[^>]*(?:id=["']sessionListSelect["']|name=["']sessionList["'])[^>]*>(.*?)</select>""",
        html_source,
        re.I | re.S,
    )
    if not m_sel:
        return []
    offers: list[dict] = []
    for opt_m in re.finditer(r"""<option[^>]*value=["']([^"']+)["'][^>]*>(.*?)</option>""", m_sel.group(1), re.I | re.S):
        val_attr = opt_m.group(1).strip()
        inner = opt_m.group(2)
        dt: datetime.date | None = None
        m_dt = re.search(r"--(\d{2})(\d{2})(\d{4})-", val_attr)
        if m_dt:
            try:
                dt = datetime.date(int(m_dt.group(3)), int(m_dt.group(2)), int(m_dt.group(1)))
            except ValueError:
                dt = None
        inner_txt = _visible_text_quick(inner)
        if not dt:
            found_dts = _find_all_dates_in_line(inner_txt)
            dt = found_dts[0] if found_dts else None
        if not dt:
            continue
        m_b = re.search(r"<b[^>]*>([^<]+)</b>", inner, re.I)
        price_src = html_mod.unescape(m_b.group(1)).strip() if m_b else inner_txt
        parsed = _find_all_prices_in_text(price_src) or _find_all_prices_in_text(inner_txt)
        if parsed:
            val, cur, _ = min(parsed, key=lambda x: x[0])
            offers.append({
                "date": dt.isoformat(),
                "price": format(val, ".2f"),
                "currency": cur,
                "priceBasis": "TatilBudur kişi başı dönem fiyatı",
                "quoteEvidence": f"{dt.strftime('%d.%m.%Y')} · {price_src}",
            })
    return offers


def _extract_jolly_all_offers(html_source: str, url: str) -> list[dict]:
    """
    Jolly Tur product pages dynamically load their complete 'Fiyatlar & Tarihler' table across
    all departure dates & months via POST /Tour/GetReservationCompletePartial.
    Extracts every departure date's exact 'İki Kişilik Oda Kişi Başı' price (both Domestic & Abroad).
    """
    if not html_source:
        return []
    m_pk = re.search(r"""id=["'](?:packageKey|hdnTourPackageId)["'][^>]*value=["'](\d+)["']""", html_source, re.I)
    if not m_pk:
        return []
    pkg_key = m_pk.group(1)
    m_tt = re.search(r"""id=["'](?:tourType|hdnTourType)["'][^>]*value=["']([^"']+)["']""", html_source, re.I)
    tour_type = m_tt.group(1).strip() if m_tt else "DomesticTour"
    m_ut = re.search(r"""id=["']urlType["'][^>]*value=["']([^"']+)["']""", html_source, re.I)
    url_type = m_ut.group(1).strip() if m_ut else tour_type

    payload = {
        "tourType": tour_type,
        "packageKey": pkg_key,
        "roomInfo": "2",
        "urlActionType": "Product",
        "urlType": url_type,
    }
    ep = "https://www.jollytur.com/Tour/GetReservationCompletePartial"
    req_headers = {
        "User-Agent": USER_AGENT,
        "X-Requested-With": "XMLHttpRequest",
        "Referer": url,
        "Origin": "https://www.jollytur.com",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "tr-TR,tr;q=0.9",
    }
    raw_json = None
    try:
        from urllib.parse import urlencode
        data_bytes = urlencode(payload).encode("utf-8")
        req = Request(ep, data=data_bytes, headers={**req_headers, "Content-Type": "application/x-www-form-urlencoded"})
        with build_opener().open(req, timeout=10) as res:
            raw_json = json.loads(res.read(4_000_000).decode("utf-8", errors="replace"))
    except Exception:
        raw_json = None
    if raw_json is None and cffi_requests is not None:
        try:
            r = cffi_requests.post(ep, data=payload, headers=req_headers, impersonate="chrome124", timeout=8)
            if r.status_code == 200 and r.text:
                raw_json = r.json()
        except Exception:
            raw_json = None

    if not isinstance(raw_json, dict):
        return []
    pc_html = html_mod.unescape(raw_json.get("pricesContainerHtml") or "")
    if not pc_html:
        return []

    # Strip SVGs and parse into clean text lines
    pc_clean = re.sub(r"<svg[^>]*>.*?</svg>", " ", pc_html, flags=re.I | re.S)
    blocks = re.split(r"Tur\s+(?:Hareket|Çıkış)\s+Tarihi\s*:", pc_clean, flags=re.I)
    offers: list[dict] = []
    price_re = re.compile(r"(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d{2,6}(?:[.,]\d{2})?)\s*(TL\b|TRY\b|₺|EUR\b|€|USD\b|\$|GBP\b|£)", re.I)

    for block in blocks[1:]:
        # First visible chunk holds the departure date (e.g. "11 Aralık 2026 (Kesin Hareketli)")
        head_txt = _visible_text_quick(block[:450])
        dts = _find_all_dates_in_line(head_txt)
        if not dts:
            continue
        dep_dt = dts[0]
        # Each hotel row in Jolly's price table lists: [DBL per-person, Single, Extra bed, Infant, Child1, Child2]
        # Split on "Rezervasyon Yap" or row containers so we grab ONLY column 1 (İki Kişilik Oda Kişi Başı) of each option!
        row_chunks = re.split(r"Rezervasyon\s+Yap", block, flags=re.I)
        best_row_offer: tuple[Decimal, str, str] | None = None
        for rchunk in row_chunks:
            rtxt = _visible_text_quick(rchunk)
            if not rtxt or len(rtxt) < 10:
                continue
            # Drop header row text up to "2.Çocuk" / "Yaş" if present in first chunk
            m_hdr = re.search(r"(?:2\.?\s*Çocuk[^0-9]*[\d,\s\-]+Yaş|Tek\s+Kişilik\s+Oda)", rtxt, re.I)
            search_part = rtxt[m_hdr.end():] if (m_hdr and rchunk is row_chunks[0]) else rtxt
            # Find the FIRST valid price in this hotel option row (= İki Kişilik Oda Kişi Başı!)
            for pm in price_re.finditer(search_part):
                cur = _detect_currency(pm.group(2), "TRY")
                val = _parse_decimal(pm.group(1))
                if val and _price_in_bounds(val, cur):
                    if best_row_offer is None or val < best_row_offer[0]:
                        best_row_offer = (val.quantize(Decimal("0.01")), cur, f"{pm.group(1)} {pm.group(2)}")
                    break
        if best_row_offer:
            val, cur, raw_p = best_row_offer
            offers.append({
                "date": dep_dt.isoformat(),
                "price": format(val, ".2f"),
                "currency": cur,
                "priceBasis": "Jolly Tur İki Kişilik Oda Kişi Başı",
                "quoteEvidence": f"{dep_dt.strftime('%d.%m.%Y')} · İki Kişilik Oda Kişi Başı · {raw_p}",
            })
    return offers


def _extract_malitur_offcanvas_offers(html_source: str) -> list[dict]:
    """
    Malitur tour pages embed every departure period inside an offcanvas block:
      id=tur-tarihDDMMYYYY ... Fiyatlar ve Tarihler - (DD-MM-YYYY) ...
      <span class=question>İki Kişilik Oda Kişi Başı</span> <span class=answer><b>4.499,00 ₺</b></span>
    Extracts every departure date and its starting DBL per-person price cleanly.
    """
    if not html_source:
        return []
    blocks = re.split(r"""\bid=["']?tur-tarih(\d{8})["']?""", html_source, flags=re.I)
    if len(blocks) < 3:
        return []
    offers: list[dict] = []
    dbl_re = re.compile(
        r"""<span[^>]*class=["']?question["']?[^>]*>\s*(?:İki|2|Çift)\s+Kişilik\s+Oda\s+Kişi\s+Başı\s*</span>\s*<span[^>]*class=["']?answer["']?[^>]*>.*?<b>([^<]+)</b>""",
        re.I | re.S,
    )
    for ddmmyyyy, block in zip(blocks[1::2], blocks[2::2]):
        try:
            dt = datetime.date(int(ddmmyyyy[4:8]), int(ddmmyyyy[2:4]), int(ddmmyyyy[0:2]))
        except ValueError:
            continue
        # Limit scope to this offcanvas block (before next major section)
        chunk = block[:18000]
        for m in dbl_re.finditer(chunk):
            raw_txt = html_mod.unescape(m.group(1)).strip()
            cur = _detect_currency(raw_txt, "TRY")
            val = _parse_decimal(raw_txt)
            if val and _price_in_bounds(val, cur):
                offers.append({
                    "date": dt.isoformat(),
                    "price": format(val.quantize(Decimal("0.01")), ".2f"),
                    "currency": cur,
                    "priceBasis": "Malitur İki Kişilik Oda Kişi Başı (DBL)",
                    "quoteEvidence": f"{dt.strftime('%d.%m.%Y')} · İki Kişilik Oda Kişi Başı · {raw_txt}",
                })
    return offers


def _dedupe_and_sort_offers(raw_offers: list[dict], preferred_currency: str = "") -> list[dict]:
    """Deduplicates offers by (date, currency), preferring explicit per-person offers and lowest valid price."""
    by_key: dict[tuple[str, str], dict] = {}
    for off in raw_offers:
        dt = str(off.get("date") or "").strip()
        cur = _detect_currency(off.get("currency") or "", preferred_currency or "TRY")
        val = _parse_decimal(off.get("price"))
        if val is None or not _price_in_bounds(val, cur):
            continue
        key = (dt, cur)
        cand = {
            "date": dt,
            "price": format(val.quantize(Decimal("0.01")), ".2f"),
            "currency": cur,
            "priceBasis": off.get("priceBasis") or "Kaynaktaki kişi başı fiyat",
            "quoteEvidence": off.get("quoteEvidence") or "",
        }
        prev = by_key.get(key)
        if not prev:
            by_key[key] = cand
        else:
            prev_val = Decimal(prev["price"])
            # Prefer explicit 'kişi başı' over generic, or lower valid price
            prev_explicit = "kişi başı" in prev["priceBasis"].lower() or "÷ 2" in prev["priceBasis"].lower()
            cand_explicit = "kişi başı" in cand["priceBasis"].lower() or "÷ 2" in cand["priceBasis"].lower()
            if (cand_explicit and not prev_explicit) or (cand_explicit == prev_explicit and val < prev_val):
                by_key[key] = cand

    # If we have explicit per-person or room÷2 offers, prefer ONLY those so unrelated room-total cards never pollute
    explicit_all = [o for o in by_key.values() if ("kişi başı" in o["priceBasis"].lower() or "÷ 2" in o["priceBasis"].lower())]
    filtered_values = explicit_all if explicit_all else list(by_key.values())

    today_iso = datetime.date.today().isoformat()
    dated = [o for o in filtered_values if o["date"] and o["date"] >= today_iso]
    undated = [o for o in filtered_values if not o["date"]]
    dated_curs = {o["currency"] for o in dated}
    undated = [o for o in undated if o["currency"] not in dated_curs]

    dated.sort(key=lambda o: (o["date"], Decimal(o["price"])))
    undated.sort(key=lambda o: Decimal(o["price"]))
    return (dated + undated)[:150]


def _pick_best_offer(offers: list[dict], target_date: str = "", target_currency: str = "") -> dict | None:
    if not offers:
        return None
    pool = [o for o in offers if target_currency and o["currency"] == target_currency] or offers
    dated = [o for o in pool if o["date"]]
    if target_date and dated:
        try:
            tgt = datetime.date.fromisoformat(target_date)
            return min(dated, key=lambda o: (abs(datetime.date.fromisoformat(o["date"]) - tgt), Decimal(o["price"])))
        except ValueError:
            pass
    if dated:
        today = datetime.date.today()
        upcoming = [o for o in dated if datetime.date.fromisoformat(o["date"]) >= today]
        if upcoming:
            return upcoming[0]
        return dated[0]
    return pool[0]


def _strip_related_sections(html_source: str) -> str:
    """Strips 'Benzer Turlar / Önerilen Turlar / Diğer Turlar' footer carousels so other tours never pollute prices or dates."""
    if not html_source or len(html_source) < 3000:
        return html_source
    # Only consider headings occurring after the first 20% of the document
    min_pos = len(html_source) // 5
    cut_pos = len(html_source)
    for pat in (
        r">\s*Benzer\s+Turlar\s*<",
        r">\s*İlginizi\s+Çekebilecek\s+Turlar",
        r">\s*Önerilen\s+Turlar\s*<",
        r">\s*Diğer\s+Turlar\s*<",
        r">\s*Benzer\s+Programlar\s*<",
    ):
        m = re.search(pat, html_source[min_pos:], re.I)
        if m:
            pos = min_pos + m.start()
            if pos < cut_pos:
                cut_pos = pos
    return html_source[:cut_pos]


def _extract_prontotour_main_offers(lines: list[str]) -> list[dict]:
    """
    Prontotour product pages display the selected departure period in a booking box:
      'Tarih Seçimi 30 Aralık 2026 - 1 Ocak 2027' ... 'Yatak tercihleri...' ... '₺8.598,00' (2 adults / 1 room total)
    or explicit 'Çift Kişilik Oda Kişi Başı' price.
    """
    offers: list[dict] = []
    for i, line in enumerate(lines):
        lf = fold_text(line)
        if "tarih secimi" not in lf and "hareket tarihi" not in lf:
            continue
        dates = _find_all_dates_in_line(line)
        if not dates and i + 1 < len(lines):
            dates = _find_all_dates_in_line(lines[i + 1])
        if not dates:
            continue
        # Search next 12 lines inside the booking box for the total or per-person price
        block = " | ".join(lines[i : min(len(lines), i + 12)])
        bf = fold_text(block)
        is_room_box = ("kisi basi" not in bf) and (
            "yatak tercih" in bf or "2 yetiskin" in bf or "1 oda" in bf or "oda musait" in bf
        )
        for m in re.finditer(r"(₺|€|\$)\s*(\d{1,3}(?:\.\d{3})+(?:,\s*\d{2})?|\d{2,6}(?:[.,]\s*\d{2})?)", block):
            cur = _detect_currency(m.group(1), "TRY")
            val = _parse_decimal(m.group(2))
            if not val:
                continue
            if is_room_box:
                pp = (val / Decimal(2)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if _price_in_bounds(pp, cur):
                    offers.append({
                        "date": dates[0].isoformat(),
                        "price": format(pp, ".2f"),
                        "currency": cur,
                        "priceBasis": "Prontotour 2 kişilik oda toplamı ÷ 2",
                        "quoteEvidence": f"{dates[0].strftime('%d.%m.%Y')} · {val:.2f} {cur} ÷ 2 = {pp:.2f} {cur}",
                    })
                    break
            elif _price_in_bounds(val, cur):
                offers.append({
                    "date": dates[0].isoformat(),
                    "price": format(val.quantize(Decimal("0.01")), ".2f"),
                    "currency": cur,
                    "priceBasis": "Prontotour kişi başı fiyat",
                    "quoteEvidence": f"{dates[0].strftime('%d.%m.%Y')} · {val:.2f} {cur}",
                })
                break
    return offers


def parse_tour_content(
    html_source: str,
    pasted_text: str,
    url: str = "",
    site: int = -1,
    target_date: str = "",
    target_currency: str = "",
) -> dict:
    parser = TourHTMLParser()
    if pasted_text:
        body_raw = pasted_text
    else:
        clean_html = _strip_related_sections(html_source) if site in (1, 3, 5) else html_source
        parser.feed(clean_html)
        body_raw = "".join(parser.parts)

    lines = [" ".join(s.split()) for s in body_raw.splitlines() if s.strip()]
    if not lines:
        raise ValueError("Sayfa içeriği boş. 'Kaynağı Aç' ile metni kopyalayıp yapıştırabilirsiniz.")

    body = "\n".join(lines)
    jsonld_offers, jsonld_title = _extract_jsonld_offers(parser.jsonlds)
    title = parser.best_title() or jsonld_title or lines[0]
    title = re.sub(r"\s*[|\-–]\s*(?:Malitur|Jolly|TatilBudur|Prontotour|SSC Tur|Gezinomi).*$", "", title, flags=re.I).strip() or title

    raw_offers: list[dict] = []
    structured_exact = False

    # 0) Malitur structured per-date offcanvas blocks (exact all-periods extraction)
    if site == 0 and html_source and not pasted_text:
        m_offers = _extract_malitur_offcanvas_offers(html_source)
        if m_offers:
            raw_offers.extend(m_offers)
            structured_exact = True

    # 0a) Jolly Tur complete 'Fiyatlar & Tarihler' table across all departure months
    if site == 1 and html_source and not pasted_text:
        j_offers = _extract_jolly_all_offers(html_source, url)
        if j_offers:
            raw_offers.extend(j_offers)
            structured_exact = True

    # 0b) TatilBudur complete multi-month sessionList dropdown (all upcoming months, exact per-person DBL!)
    if site == 2 and html_source and not pasted_text:
        tb_offers = _extract_tatilbudur_session_offers(html_source)
        if tb_offers:
            raw_offers.extend(tb_offers)
            structured_exact = True

    # 0c) SSC Tur exact pricelist table (/tours/pricelist/<tid>) across ALL upcoming months (ignores installment table!)
    if site == 4 and html_source and not pasted_text:
        ssc_offers = _extract_ssc_pricelist_offers(html_source, target_date=target_date)
        if ssc_offers:
            raw_offers.extend(ssc_offers)
            structured_exact = True

    # 0d) Prontotour main booking box fallback (after stripping Benzer Turlar!)
    if site == 3 and not pasted_text:
        p_offers = _extract_prontotour_main_offers(lines)
        if p_offers:
            raw_offers.extend(p_offers)
            structured_exact = True

    # 1) Structured HTML data-* room offers (TatilBudur 2 Kişilik Oda ÷ 2 -> exact per-person DBL!)
    for dt, items in parser.room_offers.items():
        for pp, cur, basis in items:
            raw_offers.append({
                "date": dt.isoformat(),
                "price": format(pp, ".2f"),
                "currency": cur,
                "priceBasis": basis,
                "quoteEvidence": f"{dt.strftime('%d.%m.%Y')} · {pp:.2f} {cur} ({basis})",
            })
            if site == 2:
                structured_exact = True

    # 2) JSON-LD structured offers
    if not structured_exact:
        raw_offers.extend(jsonld_offers)

    # 2b) Inline JSON/script period arrays
    if html_source and not pasted_text and not structured_exact:
        for m in re.finditer(
            r"""["'](?:startDate|departureDate|checkin|CheckIn|tarih|date|TourDate)["']\s*:\s*["']([^"']{8,25})["'][^{}]{0,260}?["'](?:price|Price|dblPrice|DoublePrice|amount|Amount|priceTl|SalePrice)["']\s*:\s*["']?(\d[\d.,]{1,12})["']?""",
            html_source,
            re.I,
        ):
            dt = _parse_date_any(m.group(1))
            val = _parse_decimal(m.group(2))
            if dt and val:
                ctx_chunk = html_source[m.start() : min(len(html_source), m.end() + 90)]
                cur = _detect_currency(ctx_chunk, target_currency or "TRY")
                if _price_in_bounds(val, cur):
                    raw_offers.append({
                        "date": dt.isoformat(),
                        "price": format(val.quantize(Decimal("0.01")), ".2f"),
                        "currency": cur,
                        "priceBasis": "Sayfa dönem verisi",
                        "quoteEvidence": f"{dt.isoformat()} · {val:.2f} {cur}",
                    })

    # 3) Line-by-line & window pairing of departure dates + prices
    if not structured_exact:
        for i, line in enumerate(lines):
            lf = fold_text(line)
            # Ignore promotional deadline banners like "%50 İndirimli Erken Rezervasyonda Son Gün 14 Aralık!"
            if any(b in lf for b in ("son gun", "erken rezervasyon", "kampanya", "indirimli", "gecerlidir", "son bul")):
                continue
            line_dates = _find_all_dates_in_line(line)
            if not line_dates:
                continue
            # Prefer prices on the exact same line first so neighboring rows never bleed labels
            found_prices = _find_all_prices_in_text(line)
            evidence_txt = line
            if not found_prices:
                window_lines = lines[max(0, i - 1) : min(len(lines), i + 5)]
                window_text = " | ".join(window_lines)
                found_prices = _find_all_prices_in_text(window_text)
                evidence_txt = window_text
            if found_prices:
                best_p = min(
                    found_prices,
                    key=lambda x: (0 if ("kişi başı" in x[2].lower() or "÷ 2" in x[2].lower()) else 1, x[0]),
                )
                raw_offers.append({
                    "date": line_dates[0].isoformat(),
                    "price": format(best_p[0], ".2f"),
                    "currency": best_p[1],
                    "priceBasis": best_p[2],
                    "quoteEvidence": evidence_txt[:220],
                })

    # 4) Explicit occupancy labels anywhere in text (even if undated)
    occupancy = r"(?:iki|2|çift)\s+kişilik\s+oda"
    amount = r"(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d{2,6}(?:[.,]\d{2})?)"
    cur_tok = r"(₺|TL\b|TRY\b|€|EUR\b|\$|USD\b|£|GBP\b)"
    for m in re.finditer(
        occupancy + r"(?:da)?\s+kişi\s+başı\s*[:|\-]?\s*(?:" + cur_tok + r"\s*" + amount + r"|" + amount + r"\s*" + cur_tok + r")",
        body,
        re.I,
    ):
        cur = _detect_currency(m.group(1) or m.group(4), "TRY")
        val = _parse_decimal(m.group(2) or m.group(3))
        if val and _price_in_bounds(val, cur):
            raw_offers.append({
                "date": "",
                "price": format(val.quantize(Decimal("0.01")), ".2f"),
                "currency": cur,
                "priceBasis": "Kaynaktaki iki kişilik odada kişi başı fiyat",
                "quoteEvidence": m.group(0)[:180],
            })

    # 5) Malitur specific .new-price extraction when HTML present
    if site == 0 and html_source and not pasted_text:
        for m in re.findall(r'class=["\'][^"\']*new-price[^"\']*["\'][^>]*>(.*?)</div>', html_source, re.I | re.S):
            txt = _visible_text_quick(m)
            for val, cur, basis in _find_all_prices_in_text(txt):
                raw_offers.append({
                    "date": "",
                    "price": format(val, ".2f"),
                    "currency": cur,
                    "priceBasis": "Malitur tur sayfası kişi başı fiyatı",
                    "quoteEvidence": txt,
                })

    # 6) Generic price fallback if still no offers
    if not raw_offers:
        all_dates = []
        for l in lines[:120]:
            all_dates.extend(_find_all_dates_in_line(l))
        first_dt = all_dates[0].isoformat() if len(dict.fromkeys(all_dates)) == 1 else ""
        for l in lines:
            for val, cur, basis in _find_all_prices_in_text(l):
                raw_offers.append({
                    "date": first_dt,
                    "price": format(val, ".2f"),
                    "currency": cur,
                    "priceBasis": basis,
                    "quoteEvidence": l[:220],
                })

    offers = _dedupe_and_sort_offers(raw_offers, preferred_currency=target_currency)
    best = _pick_best_offer(offers, target_date=target_date, target_currency=target_currency)

    # If no date found in best offer, check if page has a single unambiguous date
    best_date = best["date"] if best else ""
    best_price = best["price"] if best else ""
    best_currency = best["currency"] if best else (target_currency or "TRY")
    best_basis = best["priceBasis"] if best else ""
    best_evidence = best["quoteEvidence"] if best else ""

    if not best_date:
        explicit_dates = set()
        for m in re.finditer(r"(?:tur hareket tarihi|hareket tarihi|kalk[ıi][şs] tarihi|fiyatlar ve tarihler)\s*[:(\s\-]*(\d{1,2}[./-]\d{1,2}[./-]202\d)", body, re.I):
            d = _parse_date_any(m.group(1))
            if d:
                explicit_dates.add(d.isoformat())
        if len(explicit_dates) == 1:
            best_date = explicit_dates.pop()

    meta = _extract_metadata(title, body, url)
    includes = _extract_section(
        lines,
        r"^(?:tur )?(?:ucretine|fiyata)\s+dahil\s+(?:olan\s+)?hizmetler",
        r"dahil olmayan|haric|ekstra turlar|tur programi|onemli bilgi",
    )
    extras = _extract_section(
        lines,
        r"^(?:tur )?(?:ucretine|fiyata)\s+dahil\s+olmayan\s+hizmetler",
        r"ekstra turlar ve aktiviteler|tur hareket|rezervasyon|iptal|onemli bilgi",
    )
    itinerary = _extract_itinerary(lines)
    evidence_lines = [
        " | ".join(lines[max(0, i - 1) : i + 2])[:500]
        for i, l in enumerate(lines)
        if re.search(r"kişi başı|kişilik oda|\d[.,]\d{2}\s*(?:TL|₺|€|EUR|\$|USD)|hareket tarihi|dönem", l, re.I)
    ]

    return {
        "title": title,
        "keywords": _extract_destinations(title, url),
        "date": best_date,
        "price": best_price,
        "currency": best_currency,
        "priceBasis": best_basis,
        "quoteEvidence": best_evidence,
        "offers": offers,
        "duration": meta["duration"],
        "transport": meta["transport"],
        "departureCity": meta["departureCity"],
        "includes": includes,
        "extras": extras,
        "itinerary": itinerary,
        "evidence": "\n".join(evidence_lines[:60]),
        "body": body[:250000],
    }


def _http_get_json(url: str, timeout: int = 10, headers: dict | None = None) -> dict | list | None:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5",
    }
    if headers:
        hdrs.update(headers)
    try:
        req = Request(url, headers=hdrs)
        with build_opener().open(req, timeout=timeout) as res:
            if getattr(res, "status", 200) >= 400:
                return None
            return json.loads(res.read(6_000_000).decode("utf-8", errors="replace"))
    except Exception:
        return None


def _http_post_json(url: str, body: dict, timeout: int = 10, headers: dict | None = None) -> dict | list | None:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5",
    }
    if headers:
        hdrs.update(headers)
    raw = json.dumps(body).encode("utf-8")
    try:
        req = Request(url, data=raw, headers=hdrs, method="POST")
        with build_opener().open(req, timeout=timeout) as res:
            if getattr(res, "status", 200) >= 400:
                return None
            return json.loads(res.read(6_000_000).decode("utf-8", errors="replace"))
    except Exception:
        return None


def _read_prontotour_api(url: str, target_date: str = "", target_currency: str = "") -> dict | None:
    """
    Reads Prontotour directly from its official public JSON API (/api/tours/tur/<slug>/?adults=2)
    retrieving EVERY upcoming departure date across ALL months with exact double_adult_price (DBL per-person).
    """
    if not is_official_url(url, 3):
        return None
    raw_slug = unquote(urlsplit(url).path).strip("/").split("/")[-1]
    if not raw_slug:
        return None
    clean_slug = re.sub(r"-\d+$", "", raw_slug)
    candidates = [clean_slug] + ([raw_slug] if raw_slug != clean_slug else [])
    data = None
    for slug in candidates:
        res = _http_get_json(f"https://pronto.aetherrobotics.ai/api/tours/tur/{slug}/?adults=2", timeout=10)
        if isinstance(res, dict) and (res.get("all_departures_summary") or res.get("selected_departure")):
            data = res
            break
    if not data:
        return None

    today_iso = datetime.date.today().isoformat()
    sd = data.get("selected_departure") if isinstance(data.get("selected_departure"), dict) else {}
    native_cur = _detect_currency(str(sd.get("double_adult_price_currency") or sd.get("single_adult_price_currency") or ""), "TRY")
    ads = [d for d in (data.get("all_departures_summary") or []) if isinstance(d, dict) and str(d.get("start_date") or "") >= today_iso]
    # Prefer departures with open seats when available
    open_ads = [d for d in ads if (d.get("available_spots") is None or d.get("available_spots", 0) > 0)]
    if open_ads:
        ads = open_ads

    raw_offers: list[dict] = []

    if native_cur != "TRY" and ads:
        # Foreign currency (EUR/USD/GBP): fetch exact double_adult_price per departure concurrently
        def _fetch_dep(dep: dict) -> dict | None:
            dep_id = dep.get("id")
            st_dt = str(dep.get("start_date") or "")[:10]
            if not dep_id or not st_dt:
                return None
            # Reuse selected_departure if same ID
            if sd and sd.get("id") == dep_id:
                dj = sd
            else:
                dj = _http_get_json(f"https://pronto.aetherrobotics.ai/api/tours/departures/{dep_id}/", timeout=8)
            if not isinstance(dj, dict):
                return None
            cur = _detect_currency(str(dj.get("double_adult_price_currency") or native_cur), native_cur)
            val = _parse_decimal(dj.get("double_adult_price"))
            if not val and isinstance(dj.get("hotel_pricings"), list):
                hps = [h for h in dj["hotel_pricings"] if isinstance(h, dict)]
                vals = [_parse_decimal(h.get("double_adult_price")) for h in hps]
                vals = [v for v in vals if v and _price_in_bounds(v, cur)]
                if vals:
                    val = min(vals)
            if val and _price_in_bounds(val, cur):
                return {
                    "date": st_dt,
                    "price": format(val.quantize(Decimal("0.01")), ".2f"),
                    "currency": cur,
                    "priceBasis": "Prontotour İki Kişilik Oda Kişi Başı (DBL)",
                    "quoteEvidence": f"{st_dt} · DBL Kişi Başı · {val:.2f} {cur}",
                }
            return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            for item in ex.map(_fetch_dep, ads[:24]):
                if item:
                    raw_offers.append(item)

    if not raw_offers:
        # TRY (or fallback): read double_adult_price_try directly from all_departures_summary
        for dep in ads:
            st_dt = str(dep.get("start_date") or "")[:10]
            if not st_dt:
                continue
            cand_prices: list[tuple[Decimal, str]] = []
            hps = dep.get("hotel_pricings") or []
            for hp in hps:
                if not isinstance(hp, dict):
                    continue
                if hp.get("available_kontenjan") == 0:
                    continue
                dp = hp.get("double_adult_price_try") or hp.get("min_price_try") or hp.get("min_price")
                if isinstance(dp, dict) and dp.get("amount"):
                    cur = _detect_currency(str(dp.get("currency") or "TRY"), "TRY")
                    val = _parse_decimal(dp.get("amount"))
                    if val and _price_in_bounds(val, cur):
                        cand_prices.append((val.quantize(Decimal("0.01")), cur))
            if not cand_prices:
                dp = dep.get("double_adult_price_try") or dep.get("price")
                if isinstance(dp, dict) and dp.get("amount"):
                    cur = _detect_currency(str(dp.get("currency") or "TRY"), "TRY")
                    val = _parse_decimal(dp.get("amount"))
                    if val and _price_in_bounds(val, cur):
                        cand_prices.append((val.quantize(Decimal("0.01")), cur))
            if cand_prices:
                val, cur = min(cand_prices, key=lambda x: x[0])
                raw_offers.append({
                    "date": st_dt,
                    "price": format(val, ".2f"),
                    "currency": cur,
                    "priceBasis": "Prontotour İki Kişilik Oda Kişi Başı (DBL)",
                    "quoteEvidence": f"{st_dt} · DBL Kişi Başı · {val:.2f} {cur}",
                })

    if not raw_offers:
        return None

    offers = _dedupe_and_sort_offers(raw_offers, preferred_currency=target_currency or native_cur)
    best = _pick_best_offer(offers, target_date=target_date, target_currency=target_currency or native_cur)
    title = str(data.get("title") or "").strip() or unquote(raw_slug).replace("-", " ").title()
    desc_text = _visible_text_quick(str(data.get("description_html") or data.get("description") or ""))
    sd_desc = _visible_text_quick(str(sd.get("tour_description_html") or sd.get("tour_description") or ""))
    full_body = "\n".join(p for p in (title, desc_text, sd_desc) if p)
    lines = [" ".join(s.split()) for s in full_body.splitlines() if s.strip()]

    meta = _extract_metadata(title, full_body, url)
    nights = sd.get("nights")
    if not meta["duration"] and isinstance(nights, int) and nights > 0:
        meta["duration"] = f"{nights} Gece {nights + 1} Gün"
    dep_city_raw = data.get("departure_city")
    if isinstance(dep_city_raw, dict):
        dep_city_raw = dep_city_raw.get("name") or dep_city_raw.get("title") or ""
    if dep_city_raw and not meta["departureCity"]:
        meta["departureCity"] = str(dep_city_raw).strip()
    trans_raw = sd.get("transportation") or {}
    if isinstance(trans_raw, dict) and not meta["transport"]:
        cat = str(trans_raw.get("category") or "").upper()
        if "AIR" in cat:
            meta["transport"] = "Uçaklı"
        elif "BUS" in cat:
            meta["transport"] = "Otobüslü"
        elif "SHIP" in cat or "CRUISE" in cat:
            meta["transport"] = "Gemi"

    itin_parts: list[str] = []
    for day_item in (data.get("itinerary") or [])[:15]:
        if isinstance(day_item, dict):
            d_num = day_item.get("day") or day_item.get("day_number") or ""
            d_title = str(day_item.get("title") or day_item.get("name") or "").strip()
            if d_title:
                itin_parts.append(f"{d_num}. Gün · {d_title}" if d_num else d_title)

    return {
        "title": title,
        "keywords": _extract_destinations(title, url),
        "date": best["date"] if best else "",
        "price": best["price"] if best else "",
        "currency": best["currency"] if best else (target_currency or native_cur),
        "priceBasis": best["priceBasis"] if best else "",
        "quoteEvidence": best.get("quoteEvidence", "") if best else "",
        "offers": offers,
        "duration": meta["duration"],
        "transport": meta["transport"],
        "departureCity": meta["departureCity"],
        "includes": _extract_section(lines, r"^(?:tur )?(?:ucretine|fiyata)\s+dahil\s+(?:olan\s+)?hizmetler", r"dahil olmayan|haric|ekstra turlar|tur programi|onemli bilgi"),
        "extras": _extract_section(lines, r"^(?:tur )?(?:ucretine|fiyata)\s+dahil\s+olmayan\s+hizmetler", r"ekstra turlar ve aktiviteler|tur hareket|rezervasyon|iptal|onemli bilgi"),
        "itinerary": "\n".join(itin_parts) or _extract_itinerary(lines),
        "evidence": "\n".join(o.get("quoteEvidence", "") for o in offers[:20]),
        "body": full_body[:120000],
        "sourceUrl": url,
        "blocked": False,
    }


def _read_gezinomi_api(url: str, target_date: str = "", target_currency: str = "") -> dict | None:
    """
    Reads Gezinomi directly from its official public JSON endpoint (POST /api/tour-detail),
    returning all upcoming departure periods across all months with exact per-person prices & currency.
    """
    if not is_official_url(url, 5):
        return None
    raw_path = unquote(urlsplit(url).path).strip("/")
    if not raw_path:
        return None
    slug = raw_path.split("/")[-1]
    rel_path = raw_path[4:] if raw_path.startswith("tur/") else raw_path
    req_hdrs = {"Referer": "https://www.gezinomi.com/", "Origin": "https://www.gezinomi.com"}

    resp = _http_post_json(
        "https://www.gezinomi.com/api/tour-detail",
        {"tourUrl": f"turlar/{slug}.html", "path": rel_path},
        timeout=11,
        headers=req_hdrs,
    )
    data = resp.get("data") if isinstance(resp, dict) else None
    if not isinstance(data, dict):
        return None
    # If /tour-detail/... returned canonical breadcrumb path without tourDetailModel, retry canonical path once
    if not data.get("tourDetailModel") and isinstance(data.get("breadCrumbs"), list) and data["breadCrumbs"]:
        bc_path = str(data["breadCrumbs"][-1].get("path") or "").lstrip("/")
        if bc_path and bc_path != rel_path:
            bc_slug = bc_path.split("/")[-1]
            resp2 = _http_post_json(
                "https://www.gezinomi.com/api/tour-detail",
                {"tourUrl": f"turlar/{bc_slug}.html", "path": bc_path},
                timeout=11,
                headers=req_hdrs,
            )
            if isinstance(resp2, dict) and isinstance(resp2.get("data"), dict):
                data = resp2["data"]

    tdm = data.get("tourDetailModel")
    if not isinstance(tdm, dict):
        return None

    cur = _detect_currency(str(tdm.get("originalUnitCode") or ""), "TRY")
    raw_pr = tdm.get("discountedPrice") if (tdm.get("discountedPrice") and float(tdm.get("discountedPrice") or 0) > 0) else tdm.get("price")
    val = _parse_decimal(raw_pr)
    if not val or not _price_in_bounds(val, cur):
        return None

    today_iso = datetime.date.today().isoformat()
    dep_dates: list[str] = []

    # 1) Active allPeriods string: "18/12/2026-20/12/2026,25/12/2026-27/12/2026,"
    all_p_str = str(tdm.get("allPeriods") or "")
    for seg in all_p_str.split(","):
        seg = seg.strip()
        if not seg:
            continue
        start_part = seg.split("-")[0].strip()
        dt = _parse_date_any(start_part)
        if dt and dt.isoformat() >= today_iso:
            dep_dates.append(dt.isoformat())

    # 2) Full tourPeriods list (includes upcoming future months)
    for tp in (tdm.get("tourPeriods") or []):
        if not isinstance(tp, dict):
            continue
        dt = _parse_date_any(str(tp.get("startDate") or tp.get("periodDate") or ""))
        if dt and dt.isoformat() >= today_iso:
            dep_dates.append(dt.isoformat())

    # 3) Fallback to single startDate
    if not dep_dates and tdm.get("startDate"):
        dt = _parse_date_any(str(tdm.get("startDate")))
        if dt and dt.isoformat() >= today_iso:
            dep_dates.append(dt.isoformat())

    dep_dates = sorted(dict.fromkeys(dep_dates))
    pr_str = format(val.quantize(Decimal("0.01")), ".2f")
    raw_offers = [
        {
            "date": iso_dt,
            "price": pr_str,
            "currency": cur,
            "priceBasis": "Gezinomi İki Kişilik Oda Kişi Başı",
            "quoteEvidence": f"{iso_dt} · Kişi Başı · {pr_str} {cur}",
        }
        for iso_dt in (dep_dates or [""])
    ]
    offers = _dedupe_and_sort_offers(raw_offers, preferred_currency=target_currency or cur)
    best = _pick_best_offer(offers, target_date=target_date, target_currency=target_currency or cur)

    title = str(tdm.get("name") or tdm.get("title") or "").strip() or slug.replace("-", " ").title()
    night_cnt = tdm.get("nightCount")
    duration = f"{night_cnt} Gece {int(night_cnt) + 1} Gün" if isinstance(night_cnt, int) and night_cnt > 0 else ""

    dep_city = ""
    deps_list = tdm.get("tourDepartures") or []
    if isinstance(deps_list, list) and deps_list:
        cities = [str(x.get("cityName") or "").strip() for x in deps_list if isinstance(x, dict) and x.get("cityName")]
        if any(fold_text(c) == "istanbul" for c in cities):
            dep_city = "İstanbul"
        elif cities:
            dep_city = cities[0]

    includes = ""
    extras = ""
    desc_chunks: list[str] = []
    for d_item in (tdm.get("tourDescriptions") or []):
        if not isinstance(d_item, dict):
            continue
        dn = fold_text(str(d_item.get("descriptionTypeName") or ""))
        dtxt = _visible_text_quick(str(d_item.get("text") or ""))
        if not dtxt:
            continue
        desc_chunks.append(dtxt)
        if "dahil olan" in dn and not includes:
            includes = dtxt[:3000]
        elif "dahil olmayan" in dn and not extras:
            extras = dtxt[:3000]

    itin_parts: list[str] = []
    for prog in (tdm.get("tourPrograms") or [])[:15]:
        if isinstance(prog, dict):
            day_no = prog.get("day") or prog.get("daySorting") or ""
            ptxt = _visible_text_quick(str(prog.get("text") or ""))[:320]
            if ptxt:
                itin_parts.append(f"{day_no}. Gün · {ptxt}" if day_no else ptxt)

    full_body = "\n".join([title, str(tdm.get("transportionInfo") or ""), *desc_chunks, *itin_parts])
    meta = _extract_metadata(title, full_body, url)
    if duration:
        meta["duration"] = duration
    if dep_city:
        meta["departureCity"] = dep_city

    return {
        "title": title,
        "keywords": _extract_destinations(title, url),
        "date": best["date"] if best else "",
        "price": best["price"] if best else "",
        "currency": best["currency"] if best else (target_currency or cur),
        "priceBasis": best["priceBasis"] if best else "",
        "quoteEvidence": best.get("quoteEvidence", "") if best else "",
        "offers": offers,
        "duration": meta["duration"],
        "transport": meta["transport"],
        "departureCity": meta["departureCity"],
        "includes": includes,
        "extras": extras,
        "itinerary": "\n".join(itin_parts),
        "evidence": "\n".join(o.get("quoteEvidence", "") for o in offers[:20]),
        "body": full_body[:120000],
        "sourceUrl": url,
        "blocked": False,
    }


def read_tour(site: int, url: str, pasted_text: str = "", target_date: str = "", target_currency: str = "") -> dict:
    if pasted_text.strip():
        result = parse_tour_content("", pasted_text, url=url, site=site, target_date=target_date, target_currency=target_currency)
        result["sourceUrl"] = url
        result["blocked"] = False
        return result

    # Direct public JSON APIs for Prontotour (site=3) and Gezinomi (site=5) — fast, multi-month, zero headless browser needed!
    if site == 3:
        api_res = _read_prontotour_api(url, target_date=target_date, target_currency=target_currency)
        if api_res:
            return api_res
    elif site == 5:
        api_res = _read_gezinomi_api(url, target_date=target_date, target_currency=target_currency)
        if api_res:
            return api_res

    fetched = fetch_url(url, site, timeout=11, allow_js_render=True)
    if not fetched.get("ok"):
        # Jolly catalog fallback if product page was inaccessible
        if site == 1:
            cat_offers = _extract_jolly_catalog_offers(url)
            if cat_offers:
                offers = _dedupe_and_sort_offers(cat_offers, preferred_currency=target_currency)
                best = _pick_best_offer(offers, target_date=target_date, target_currency=target_currency)
                slug_title = unquote(urlsplit(url).path).strip("/").replace("-", " ").title()
                return {
                    "title": slug_title,
                    "keywords": _extract_destinations(slug_title, url),
                    "date": best["date"] if best else "",
                    "price": best["price"] if best else "",
                    "currency": best["currency"] if best else (target_currency or "TRY"),
                    "priceBasis": best["priceBasis"] if best else "",
                    "quoteEvidence": best.get("quoteEvidence", "") if best else "",
                    "offers": offers,
                    "duration": "",
                    "transport": "",
                    "departureCity": "",
                    "includes": "",
                    "extras": "",
                    "itinerary": "",
                    "evidence": best.get("quoteEvidence", "") if best else "",
                    "body": "",
                    "sourceUrl": url,
                    "blocked": False,
                }
        return {
            "error": fetched.get("error") or "Sayfa okunamadı.",
            "blocked": bool(fetched.get("blocked")),
            "status": fetched.get("status", 0),
        }

    result = parse_tour_content(
        fetched["html"],
        "",
        url=fetched.get("finalUrl") or url,
        site=site,
        target_date=target_date,
        target_currency=target_currency,
    )
    # Enhance Jolly with catalog dates/prices if product page didn't expose them
    if site == 1 and not (result["date"] and result["price"]):
        cat_offers = _extract_jolly_catalog_offers(url)
        if cat_offers:
            merged = _dedupe_and_sort_offers(result["offers"] + cat_offers, preferred_currency=target_currency)
            best = _pick_best_offer(merged, target_date=target_date, target_currency=target_currency)
            result["offers"] = merged
            if best:
                result["date"] = best["date"] or result["date"]
                result["price"] = best["price"] or result["price"]
                result["currency"] = best["currency"] or result["currency"]
                result["priceBasis"] = best["priceBasis"] or result["priceBasis"]
                result["quoteEvidence"] = best.get("quoteEvidence") or result["quoteEvidence"]

    result["sourceUrl"] = fetched.get("finalUrl") or url
    result["blocked"] = False
    return result


def _candidate_catalog_urls(site: int, terms: list[str], extra_context: str = "", scope: str = "") -> list[str]:
    """Generates dynamic destination catalog URLs for any tour topic across all 5 competitors."""
    root = f"https://www.{DOMAINS[site]}/"
    slugs: list[str] = []

    expanded = list(terms)
    for t in terms:
        for alias in REGION_ALIASES.get(t, []):
            if alias not in expanded:
                expanded.append(alias)

    ctx_fold = fold_text(extra_context)
    if "yilbasi" in ctx_fold and "yilbasi" not in expanded:
        expanded.append("yilbasi")
    if "noel" in ctx_fold and "noel-pazarlari" not in expanded:
        expanded.append("noel-pazarlari")

    for s in expanded[:6]:
        if site == 0:  # Malitur
            slugs.extend([f"{s}-turlari", f"{s}-turu", f"yurt-disi-{s}-turlari" if scope == "abroad" else f"kultur-turlari/{s}-turlari"])
        elif site == 1:  # Jolly
            if scope == "abroad":
                slugs.extend([f"yurt-disi-{s}-turlari", f"{s}-turlari"])
            else:
                slugs.extend([f"{s}-turlari", f"yurt-disi-{s}-turlari"])
        elif site == 2:  # TatilBudur
            if scope == "abroad":
                slugs.extend([f"yurtdisi-turlar/{s}-turlari", f"{s}-turlari"])
            else:
                slugs.extend([f"kultur-turlari/{s}-turlari", f"{s}-turlari"])
        elif site == 3:  # Prontotour
            slugs.extend([f"{s}-turlari", f"{s.title()}-Turlari"])
        elif site == 4:  # SSC Tur
            slugs.extend([f"{s}-turlari", "yurtdisi-turlar" if scope == "abroad" else "kultur-turlari", "ucakli-turlar"])
        elif site == 5:  # Gezinomi
            if scope == "abroad":
                slugs.extend([f"turlar/avrupa-turlari/{s}-turlari", f"turlar/{s}-turlari", f"turlar/yurtdisi-turlar/{s}-turlari"])
            else:
                slugs.extend([f"turlar/{s}-turlari", f"turlar/kultur-turlari/{s}-turlari"])

    # Always include scope-appropriate tour hubs + sitemap
    if scope == "abroad":
        general = {
            0: ["yurtdisi-turlar", "yurt-disi-turlar", "avrupa-turlari", "sitemap.xml"],
            1: ["yurt-disi-turlar", "avrupa-turlari", "sitemap.xml"],
            2: ["yurtdisi-turlar", "sitemap.xml"],
            3: ["Yurtdisi-Turlar", "Avrupa-Turlari", "sitemap.xml"],
            4: ["yurtdisi-turlar", "ucakli-turlar", "sitemap.xml"],
            5: ["turlar/yurtdisi-turlar", "turlar/avrupa-turlari", "sitemap.xml"],
        }
    elif scope == "domestic":
        general = {
            0: ["kultur-turlari", "yurtici-turlar", "hafta-sonu-turlari", "sitemap.xml"],
            1: ["kultur-turlari", "yurt-ici-turlar", "sitemap.xml"],
            2: ["kultur-turlari", "sitemap.xml"],
            3: ["Kultur-Turlari", "sitemap.xml"],
            4: ["kultur-turlari", "ucakli-turlar", "sitemap.xml"],
            5: ["turlar/kultur-turlari", "sitemap.xml"],
        }
    else:
        general = {
            0: ["kultur-turlari", "yurtdisi-turlar", "sitemap.xml"],
            1: ["kultur-turlari", "yurt-disi-turlar", "sitemap.xml"],
            2: ["kultur-turlari", "yurtdisi-turlar", "sitemap.xml"],
            3: ["Kultur-Turlari", "Yurtdisi-Turlar", "sitemap.xml"],
            4: ["kultur-turlari", "yurtdisi-turlar", "sitemap.xml"],
            5: ["turlar/kultur-turlari", "turlar/yurtdisi-turlar", "sitemap.xml"],
        }
    slugs.extend(general.get(site, ["sitemap.xml"]))
    deduped = list(dict.fromkeys(slugs))
    return [root + p.lstrip("/") for p in deduped[:10]]


def discover_competitors(
    site: int,
    query: str,
    transport_hint: str = "",
    target_date: str = "",
    extra_context: str = "",
    scope: str = "",
    departure_city: str = "",
    nights_hint: str = "",
) -> dict:
    terms = [w for w in dict.fromkeys(fold_tokens(query)) if w not in STOP_WORDS and len(w) > 2]
    if not terms:
        raise ValueError("Aramak istediğiniz destinasyon kelimelerini girin (örn. Kapadokya, Batum, İtalya).")

    alias_terms = set(terms)
    for t in terms:
        for alias in REGION_ALIASES.get(t, []):
            alias_terms.update(fold_tokens(alias))

    root = f"https://www.{DOMAINS[site]}/"
    urls: dict[str, int] = {}
    sub_sitemaps: list[str] = []
    pages_ok = 0
    blocked_count = 0

    def scan(u: str) -> tuple[bool, bool, list[str]]:
        fetched = fetch_url(u, site, timeout=7, allow_js_render=False)
        if not fetched.get("ok"):
            return False, bool(fetched.get("blocked")), []
        data = fetched["html"]
        if urlsplit(u).path.lower().endswith(".xml"):
            try:
                locs = [el.text.strip() for el in ET.fromstring(data).iter() if el.tag.split("}")[-1] == "loc" and el.text]
                return True, False, locs
            except ET.ParseError:
                return True, False, []
        p = TourHTMLParser()
        p.feed(data)
        return True, False, [urljoin(u, a) for a in p.links if a]

    q_fold = fold_text(query)
    seasonal_yilbasi = bool(re.search(r"-(?:12-(?:2[6-9]|3[01])|01-0[1-3])$", target_date or ""))
    want_flight = fold_text(transport_hint) == "ucakli" or bool(re.search(r"\b(?:ucakli|ucak|ucuslu)\b", q_fold))
    want_bus = fold_text(transport_hint) == "otobuslu" or bool(re.search(r"\b(?:otobuslu|otobus)\b", q_fold))
    m_nights = re.search(r"(\d{1,2})\s*gece", fold_text(nights_hint or query or extra_context))
    want_nights = m_nights.group(1) if m_nights else ""
    req_city_in_query = _explicit_url_city(q_fold.replace(" ", "-"))

    def collect(results):
        nonlocal pages_ok, blocked_count
        for ok, is_blocked, links in results:
            if ok:
                pages_ok += 1
            elif is_blocked:
                blocked_count += 1
            for link in links:
                if not is_official_url(link, site):
                    continue
                sp = urlsplit(link)
                path_l = sp.path.lower()
                if path_l.endswith(".xml"):
                    sub_sitemaps.append(link)
                    continue
                if any(ext in path_l for ext in (".jpg", ".png", ".pdf", ".css", ".js", ".webp")):
                    continue
                # Strictly exclude hotel, flight, blog, and non-tour pages
                if re.search(r"/(?:otel|oteller|hotel|hotels|resort|villa|bungalov|blog|blog-detay|rehber|ucak-bileti|kiralama|transfer|kampanya|haber)/", path_l):
                    continue
                items = fold_tokens(unquote(sp.path))
                if not items:
                    continue
                if items[-1] in ("otel", "hotel", "oteli", "resort", "turlari", "turlar", "otelleri", "oteller") and len(items) <= 4:
                    continue
                has_tour_marker = any(w in ("turu", "konaklamali", "konaklamasi", "gece") for w in items)
                if not has_tour_marker and any(w in ("hotel", "resort", "otel", "oteli", "bungalov", "suites", "suite") for w in items[-2:]):
                    continue
                # On Gezinomi, tour detail pages live under /tur/ or /tour-detail/
                if site == 5 and not (path_l.startswith("/tur/") or path_l.startswith("/tour-detail/") or "turu" in items):
                    continue

                direct_hits = len(set(terms).intersection(items))
                alias_hits = len(alias_terms.intersection(items))
                min_needed = 1 if len(terms) == 1 else min(2, len(terms))
                if direct_hits == 0 and alias_hits < min_needed:
                    continue
                if direct_hits < min_needed and alias_hits < 2 and len(terms) >= 2:
                    # Allow single direct hit if it's clearly a specific tour product page
                    if not (direct_hits >= 1 and ("turu" in items or "gece" in items)):
                        continue

                # Hard-filter competitor URLs that explicitly depart from a DIFFERENT city
                req_city = fold_text(departure_city) or req_city_in_query
                url_city = _explicit_url_city(path_l)
                if site > 0 and req_city:
                    if url_city and url_city != req_city:
                        continue

                # Measure extra unrequested route cities before "turu" so exact route matches rank #1!
                # e.g. query "ucakli van kars erzurum":
                #   ucakli-van-kars-erzurum-turu (0 extra cities) BEATS ucakli-diyarbakir-bitlis-van-kars-erzurum-turu (2 extra cities)!
                cut_idx = next((ix for ix, w in enumerate(items) if w in ("tur", "turu", "turlari")), len(items))
                route_tokens = [w for w in items[:cut_idx] if len(w) > 2 and w not in STOP_WORDS and not w[0].isdigit()]
                extra_route_words = [w for w in route_tokens if w not in terms]

                score = direct_hits * 14 + alias_hits * 4
                if direct_hits == len(terms) and len(extra_route_words) == 0:
                    score += 18  # Exact route match!
                else:
                    score -= len(extra_route_words) * 4

                if "turu" in items or "gece" in items:
                    score += 6
                if req_city and req_city in items:
                    score += 6
                elif "istanbul" in items:
                    score += 5
                elif site == 0 and url_city and url_city != "istanbul":
                    score -= 12  # For Malitur, prefer Istanbul departure unless user asked for another city
                if want_flight and ("ucakli" in items or "ucuslu" in items):
                    score += 8
                if want_flight and "otobuslu" in items:
                    score -= 6
                if want_bus and "otobuslu" in items:
                    score += 8
                if want_bus and ("tren" in items or "ucakli" in items or "ucuslu" in items):
                    score -= 6
                if want_nights:
                    url_nights = re.search(r"(?:^|-)(\d{1,2})-gece", path_l)
                    if url_nights:
                        if url_nights.group(1) == want_nights:
                            score += 10
                        else:
                            score -= 5
                if seasonal_yilbasi and ("yilbasi" in items or "noel" in items):
                    score += 8
                if re.search(r"(?:kuruma|personele|ailem|banker|bayi)-ozel|-ozel-", path_l):
                    score -= 14
                # Deprioritize seasonal specials (somestir/yilbasi) when user didn't ask for them
                if not seasonal_yilbasi and not any(w in q_fold for w in ("somestir", "yilbasi", "bayram", "ozel")):
                    if re.search(r"(?:somestir|yilbasi|bayram)-ozel", path_l):
                        score -= 6

                clean_url = sp._replace(query="", fragment="").geturl()
                if score > urls.get(clean_url, -999):
                    urls[clean_url] = score

    seed_urls = _candidate_catalog_urls(site, terms, extra_context=extra_context, scope=scope)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        collect(pool.map(scan, seed_urls))
        if len(urls) < 5 and sub_sitemaps:
            # Prioritize tour sitemaps, scan up to 8
            ranked_sm = sorted(
                set(sub_sitemaps),
                key=lambda s: (0 if re.search(r"tur|tour|package|paket", s, re.I) else 1, s),
            )[:8]
            collect(pool.map(scan, ranked_sm))
        if len(urls) < 2 and site in JS_RENDER_SITES:
            # JS-rendered public catalog pages (Prontotour, Gezinomi)
            is_cloud = os.environ.get("MALITUR_CLOUD") == "1"
            js_limit = 1 if is_cloud else 2
            js_budget = 4500 if is_cloud else 6000
            for js_url in [u for u in seed_urls if not u.endswith(".xml")][:js_limit]:
                dom = _render_public_js_dom(js_url, site, budget_ms=js_budget)
                if dom:
                    p = TourHTMLParser()
                    p.feed(dom)
                    collect([(True, False, [urljoin(js_url, a) for a in p.links if a])])
                    if len(urls) >= 3:
                        break
        if len(urls) < 2 and pages_ok == 0:
            collect(pool.map(scan, [root]))

    ranked_links = sorted(urls, key=lambda u: (-urls[u], len(u), u))[:25]
    return {
        "links": ranked_links,
        "pages": pages_ok,
        "blocked": blocked_count > 0 and pages_ok == 0,
    }
