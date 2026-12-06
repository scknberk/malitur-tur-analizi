"""
Professional styled .xlsx Excel workbook generator for Malitur Tur Analizi v2.1.
4 Sheets:
  1. Özet ve Karşılaştırma (KPI strip + Scope + Date diff in days + Price & % diff + Links)
  2. Tarih ve Periyot Farkları (Date x Firm price matrix + Period-over-Period min/max spread)
  3. Tüm Dönemler (Full sorted offers list with period-to-period price delta & date diff vs Malitur)
  4. Program ve Hizmetler (Includes, extras, itinerary notes, clickable links)
Pure Python standard library only.
"""

from __future__ import annotations

import datetime
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from scraper import DOMAINS, is_official_url

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"

ST_DEFAULT = 0
ST_BANNER = 1
ST_SUBBANNER = 2
ST_KPI_LABEL = 3
ST_KPI_VAL = 4
ST_THEAD = 5
ST_CELL = 6
ST_CELL_CENTER = 7
ST_LINK = 8
ST_BASE_ROW = 9
ST_BASE_NUM_TRY = 10
ST_BASE_NUM_EUR = 11
ST_BASE_NUM_USD = 12
ST_NUM_TRY = 13
ST_NUM_EUR = 14
ST_NUM_USD = 15
ST_DIFF_GOOD_TRY = 16
ST_DIFF_GOOD_EUR = 17
ST_DIFF_GOOD_USD = 18
ST_DIFF_BAD_TRY = 19
ST_DIFF_BAD_EUR = 20
ST_DIFF_BAD_USD = 21
ST_DIFF_NEUTRAL = 22
ST_BADGE_WARN = 23
ST_BADGE_GOOD = 24
ST_BADGE_MUTED = 25
ST_PCT_GOOD = 26
ST_PCT_BAD = 27
ST_PCT_NEUTRAL = 28
ST_FIRM_MALITUR = 29
ST_FIRM_JOLLY = 30
ST_FIRM_TATILBUDUR = 31
ST_FIRM_PRONTO = 32
ST_FIRM_SSC = 33
ST_FIRM_GEZINOMI = 34


def _firm_style(name: str) -> int:
    n = (name or "").lower()
    if "malitur" in n:
        return ST_FIRM_MALITUR
    if "jolly" in n:
        return ST_FIRM_JOLLY
    if "tatilbudur" in n:
        return ST_FIRM_TATILBUDUR
    if "pronto" in n:
        return ST_FIRM_PRONTO
    if "ssc" in n:
        return ST_FIRM_SSC
    if "gezinomi" in n:
        return ST_FIRM_GEZINOMI
    return ST_CELL


def _clean_xml_text(val) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(val if val is not None else ""))[:32767]


def _col_letter(idx_1based: int) -> str:
    s = ""
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


def _child(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})


def _currency_style(cur: str, kind: str) -> int:
    c = (cur or "TRY").upper()
    if kind == "base":
        return {"EUR": ST_BASE_NUM_EUR, "USD": ST_BASE_NUM_USD}.get(c, ST_BASE_NUM_TRY)
    if kind == "good":
        return {"EUR": ST_DIFF_GOOD_EUR, "USD": ST_DIFF_GOOD_USD}.get(c, ST_DIFF_GOOD_TRY)
    if kind == "bad":
        return {"EUR": ST_DIFF_BAD_EUR, "USD": ST_DIFF_BAD_USD}.get(c, ST_DIFF_BAD_TRY)
    return {"EUR": ST_NUM_EUR, "USD": ST_NUM_USD}.get(c, ST_NUM_TRY)


def _to_float(v) -> float | None:
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _parse_iso(s: str) -> datetime.date | None:
    if not s:
        return None
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _day_diff_label(target_iso: str, base_iso: str) -> tuple[str, int | None]:
    d1 = _parse_iso(target_iso)
    d0 = _parse_iso(base_iso)
    if not d1 or not d0:
        return "—", None
    delta = (d1 - d0).days
    if delta == 0:
        return "Aynı gün (0 gün)", 0
    return (f"+{delta} gün sonra" if delta > 0 else f"{delta} gün önce"), delta


def _firm_offers(firm: dict, default_cur: str) -> list[dict]:
    today_iso = datetime.date.today().isoformat()
    offers = []
    for off in (firm.get("offers") or []):
        p = _to_float(off.get("price"))
        dt = str(off.get("date") or "").strip()
        if dt and dt < today_iso:
            continue
        if p and p > 0:
            offers.append({
                "date": dt,
                "price": round(p, 2),
                "currency": (off.get("currency") or firm.get("currency") or default_cur).upper(),
                "priceBasis": str(off.get("priceBasis") or firm.get("priceBasis") or ""),
            })
    cur_p = _to_float(firm.get("price"))
    cur_d = str(firm.get("date") or "").strip()
    cur_c = (firm.get("currency") or default_cur).upper()
    if cur_p and cur_p > 0 and (not cur_d or cur_d >= today_iso):
        if not any(o["date"] == cur_d and o["currency"] == cur_c for o in offers):
            offers.append({
                "date": cur_d,
                "price": round(cur_p, 2),
                "currency": cur_c,
                "priceBasis": str(firm.get("priceBasis") or "Seçili dönem"),
            })
    offers.sort(key=lambda o: (o["date"] or "9999-99-99", o["price"]))
    return offers


def _build_styles_xml() -> bytes:
    styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS_MAIN}">
  <numFmts count="7">
    <numFmt numFmtId="164" formatCode="#,##0.00 &quot;₺&quot;"/>
    <numFmt numFmtId="165" formatCode="#,##0.00 &quot;€&quot;"/>
    <numFmt numFmtId="166" formatCode="#,##0.00 &quot;$&quot;"/>
    <numFmt numFmtId="167" formatCode="+#,##0.00 &quot;₺&quot;;-#,##0.00 &quot;₺&quot;;0.00 &quot;₺&quot;"/>
    <numFmt numFmtId="168" formatCode="+#,##0.00 &quot;€&quot;;-#,##0.00 &quot;€&quot;;0.00 &quot;€&quot;"/>
    <numFmt numFmtId="169" formatCode="+#,##0.00 &quot;$&quot;;-#,##0.00 &quot;$&quot;;0.00 &quot;$&quot;"/>
    <numFmt numFmtId="170" formatCode="+0.0%;-0.0%;0.0%"/>
  </numFmts>
  <fonts count="16">
    <font><sz val="10"/><color rgb="FF1F242B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="14"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><sz val="10"/><color rgb="FF6E2034"/><name val="Segoe UI"/></font>
    <font><b/><sz val="9"/><color rgb="FF64748B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="11"/><color rgb="FF1E293B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Segoe UI"/></font>
    <font><u/><sz val="10"/><color rgb="FF1D4ED8"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF166534"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF991B1B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF92400E"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF991B1B"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF9A3412"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF1E40AF"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF5B21B6"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF115E59"/><name val="Segoe UI"/></font>
    <font><b/><sz val="10"/><color rgb="FF9D174D"/><name val="Segoe UI"/></font>
  </fonts>
  <fills count="16">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF9A0D19"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFDF0F1"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF8FAFC"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFDCFCE7"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFEF3C7"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFF1F2"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFE4E6"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFEDD5"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFDBEAFE"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFEDE9FE"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFCCFBF1"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFCE7F3"/></patternFill></fill>
  </fills>
  <borders count="3">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFE2E8F0"/></left>
      <right style="thin"><color rgb="FFE2E8F0"/></right>
      <top style="thin"><color rgb="FFE2E8F0"/></top>
      <bottom style="thin"><color rgb="FFE2E8F0"/></bottom>
    </border>
    <border>
      <left style="thin"><color rgb="FF702538"/></left>
      <right style="thin"><color rgb="FF702538"/></right>
      <top style="medium"><color rgb="FF702538"/></top>
      <bottom style="medium"><color rgb="FF702538"/></bottom>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="35">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="4" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="5" fillId="2" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="top" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="6" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="4" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="4" fillId="9" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="4" fillId="9" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="4" fillId="9" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="166" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="167" fontId="7" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="168" fontId="7" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="169" fontId="7" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="167" fontId="8" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="168" fontId="8" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="169" fontId="8" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="8" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
    <xf numFmtId="0" fontId="9" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="7" fillId="5" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="3" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="170" fontId="7" fillId="5" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="170" fontId="8" fillId="6" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="170" fontId="0" fillId="8" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="center"/></xf>
    <xf numFmtId="0" fontId="10" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="11" fillId="11" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="12" fillId="12" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="13" fillId="13" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="14" fillId="14" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
    <xf numFmtId="0" fontId="15" fillId="15" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>
  </cellXfs>
</styleSheet>"""
    return styles.encode("utf-8")


def _add_str_cell(row_el, col_idx: int, row_num: int, text: str, style: int):
    addr = f"{_col_letter(col_idx)}{row_num}"
    c = _child(row_el, "c", r=addr, t="inlineStr", s=style)
    _child(_child(c, "is"), "t").text = _clean_xml_text(text)
    return addr


def _add_num_cell(row_el, col_idx: int, row_num: int, num: float, style: int):
    addr = f"{_col_letter(col_idx)}{row_num}"
    c = _child(row_el, "c", r=addr, s=style)
    _child(c, "v").text = str(num)
    return addr


def _build_comparison_sheet(report: dict) -> tuple[ET.Element, ET.Element | None]:
    firms = report.get("firms") or []
    currency = (report.get("currency") or "TRY").upper()
    scope_label = "Yurtdışı Tur" if report.get("scope") == "abroad" else "Yurtiçi Tur"
    analysis_name = report.get("name") or (firms[0].get("title") if firms else "Tur Analizi") or "Tur Analizi"
    generated_at = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")

    base = firms[0] if firms else {}
    base_price = _to_float(base.get("price"))
    base_date = str(base.get("date") or "")

    rival_prices = []
    for f in firms[1:]:
        p = _to_float(f.get("price"))
        fc = (f.get("currency") or currency).upper()
        if p and p > 0 and fc == currency:
            rival_prices.append((p, f.get("name", "")))

    min_rival = min(rival_prices, key=lambda x: x[0]) if rival_prices else None
    avg_rival = (sum(x[0] for x in rival_prices) / len(rival_prices)) if rival_prices else None

    sheet = ET.Element("worksheet", {"xmlns": NS_MAIN, "xmlns:r": NS_REL})
    view = _child(_child(sheet, "sheetViews"), "sheetView", workbookViewId=0)
    _child(view, "pane", ySplit=6, topLeftCell="A7", state="frozen")

    widths = [16, 38, 14, 17, 16, 10, 18, 12, 24, 16, 18, 48, 42, 19]
    cols_el = _child(sheet, "cols")
    for idx, w in enumerate(widths, 1):
        _child(cols_el, "col", min=idx, max=idx, width=w, customWidth=1)

    data = _child(sheet, "sheetData")
    merges = ET.Element("mergeCells")
    hlinks = ET.Element("hyperlinks")
    rels = ET.Element("Relationships", xmlns=NS_PKG)

    r1 = _child(data, "row", r=1, ht=32, customHeight=1)
    _add_str_cell(r1, 1, 1, f"MALİTUR TUR ANALİZİ ({scope_label.upper()}) — {analysis_name.upper()}", ST_BANNER)
    for col in range(2, len(widths) + 1):
        _add_str_cell(r1, col, 1, "", ST_BANNER)
    _child(merges, "mergeCell", ref=f"A1:{_col_letter(len(widths))}1")

    r2 = _child(data, "row", r=2, ht=22, customHeight=1)
    subtitle = (
        f"Kapsam: {scope_label}  |  Rapor Tarihi: {generated_at}  |  Fiyat Esası: 2 Kişilik Odada Kişi Başı (DBL)  |  "
        f"Birim: {currency}  |  Fark = Malitur − Rakip"
    )
    _add_str_cell(r2, 1, 2, subtitle, ST_SUBBANNER)
    for col in range(2, len(widths) + 1):
        _add_str_cell(r2, col, 2, "", ST_SUBBANNER)
    _child(merges, "mergeCell", ref=f"A2:{_col_letter(len(widths))}2")

    r3 = _child(data, "row", r=3, ht=19, customHeight=1)
    r4 = _child(data, "row", r=4, ht=24, customHeight=1)
    kpi_blocks = [
        (1, 2, "MALİTUR REFERANS FİYAT", base_price, "num"),
        (3, 4, "REFERANS TARİH & KAPSAM", f"{base_date or '—'} · {scope_label}", "str"),
        (5, 7, "EN UCUZ RAKİP", f"{min_rival[1]}" if min_rival else "—", "min_rival"),
        (8, 10, "RAKİP ORTALAMASI", avg_rival, "num"),
        (11, 14, "MALİTUR POZİSYONU", "", "position"),
    ]
    for c1, c2, lbl, val, mode in kpi_blocks:
        _add_str_cell(r3, c1, 3, lbl, ST_KPI_LABEL)
        for c in range(c1 + 1, c2 + 1):
            _add_str_cell(r3, c, 3, "", ST_KPI_LABEL)
        _child(merges, "mergeCell", ref=f"{_col_letter(c1)}3:{_col_letter(c2)}3")

        if mode == "num" and isinstance(val, (int, float)):
            _add_num_cell(r4, c1, 4, round(val, 2), _currency_style(currency, "base"))
        elif mode == "min_rival" and min_rival:
            _add_str_cell(r4, c1, 4, f"{min_rival[0]:,.2f} {currency} ({min_rival[1]})", ST_KPI_VAL)
        elif mode == "position":
            if base_price and avg_rival:
                diff = base_price - avg_rival
                pct = (diff / avg_rival) * 100
                txt = (
                    f"Ortalamanın {abs(diff):,.0f} {currency} ({abs(pct):.1f}%) ALTINDA · Avantajlı"
                    if diff < 0
                    else (f"Ortalamanın {diff:,.0f} {currency} ({pct:.1f}%) ÜSTÜNDE" if diff > 0 else "Rakip ortalamasıyla eşit")
                )
                _add_str_cell(r4, c1, 4, txt, ST_BADGE_GOOD if diff <= 0 else ST_KPI_VAL)
            else:
                _add_str_cell(r4, c1, 4, "Karşılaştırma için rakip fiyatı bekleniyor", ST_KPI_VAL)
        else:
            _add_str_cell(r4, c1, 4, str(val), ST_KPI_VAL)
        for c in range(c1 + 1, c2 + 1):
            _add_str_cell(r4, c, 4, "", ST_KPI_VAL)
        _child(merges, "mergeCell", ref=f"{_col_letter(c1)}4:{_col_letter(c2)}4")

    _child(data, "row", r=5, ht=10, customHeight=1)

    headers = [
        "Firma", "Tur Programı", "Hareket Tarihi", "Tarih Farkı (Gün)", "Kişi Başı Fiyat", "Birim",
        "Fark (Malitur − Rakip)", "Fark (%)", "Karşılaştırma Durumu", "Süre / Ulaşım",
        "Dönem Sayısı / Yayılım", "Resmi Kaynak", "Rota & Karşılaştırma Notu", "Kontrol Zamanı",
    ]
    r6 = _child(data, "row", r=6, ht=28, customHeight=1)
    for col_idx, h in enumerate(headers, 1):
        _add_str_cell(r6, col_idx, 6, h, ST_THEAD)

    row_num = 6
    for idx, f in enumerate(firms):
        row_num += 1
        row_el = _child(data, "row", r=row_num, ht=26, customHeight=1)
        is_base = idx == 0
        f_cur = (f.get("currency") or currency).upper()
        f_price = _to_float(f.get("price"))
        f_date = str(f.get("date") or "")
        f_url = str(f.get("url") or "")
        f_status = str(f.get("statusText") or ("Referans" if is_base else "—"))
        meta_str = " · ".join(x for x in [f.get("duration"), f.get("transport"), f.get("departureCity")] if x)

        offers = _firm_offers(f, f_cur)
        same_cur_offers = [o for o in offers if o["currency"] == f_cur]
        if len(same_cur_offers) >= 2:
            lo = min(o["price"] for o in same_cur_offers)
            hi = max(o["price"] for o in same_cur_offers)
            spread_txt = f"{len(same_cur_offers)} dönem ({lo:,.0f}–{hi:,.0f} {f_cur})"
        elif len(same_cur_offers) == 1:
            spread_txt = "1 dönem"
        else:
            spread_txt = "—"

        day_lbl, day_num = ("Referans", 0) if is_base else _day_diff_label(f_date, base_date)

        base_st = ST_BASE_ROW if is_base else ST_CELL
        _add_str_cell(row_el, 1, row_num, f.get("name", ""), _firm_style(f.get("name", "")))
        _add_str_cell(row_el, 2, row_num, f.get("title", ""), base_st)
        _add_str_cell(row_el, 3, row_num, f_date or "—", ST_BASE_ROW if is_base else ST_CELL_CENTER)
        day_st = ST_BASE_ROW if is_base else (ST_BADGE_GOOD if day_num == 0 else (ST_BADGE_WARN if day_num is not None else ST_BADGE_MUTED))
        _add_str_cell(row_el, 4, row_num, day_lbl, day_st)

        if f_price and f_price > 0:
            _add_num_cell(row_el, 5, row_num, round(f_price, 2), _currency_style(f_cur, "base" if is_base else "std"))
        else:
            _add_str_cell(row_el, 5, row_num, "—", ST_BADGE_MUTED)

        _add_str_cell(row_el, 6, row_num, f_cur if (f_price and f_price > 0) else "—", ST_CELL_CENTER)

        if not is_base and base_price and f_price and f_price > 0 and f_cur == currency:
            diff = round(base_price - f_price, 2)
            pct = round((base_price - f_price) / f_price, 4)
            d_st = _currency_style(currency, "good" if diff < 0 else ("bad" if diff > 0 else "std"))
            p_st = ST_PCT_GOOD if diff < 0 else (ST_PCT_BAD if diff > 0 else ST_PCT_NEUTRAL)
            _add_num_cell(row_el, 7, row_num, diff, d_st)
            _add_num_cell(row_el, 8, row_num, pct, p_st)
        elif not is_base and base_price and f_price and f_cur != currency:
            _add_str_cell(row_el, 7, row_num, "Farklı birim", ST_BADGE_WARN)
            _add_str_cell(row_el, 8, row_num, "—", ST_BADGE_MUTED)
        else:
            _add_str_cell(row_el, 7, row_num, "Referans" if is_base else "—", ST_BASE_ROW if is_base else ST_DIFF_NEUTRAL)
            _add_str_cell(row_el, 8, row_num, "0%" if is_base else "—", ST_BASE_ROW if is_base else ST_DIFF_NEUTRAL)

        if is_base:
            st_style = ST_BASE_ROW
        elif "Farklı" in f_status:
            st_style = ST_BADGE_WARN
        elif "Aynı hareket" in f_status or "Doğrulandı" in f_status:
            st_style = ST_BADGE_GOOD
        else:
            st_style = ST_BADGE_MUTED
        _add_str_cell(row_el, 9, row_num, f_status, st_style)
        _add_str_cell(row_el, 10, row_num, meta_str or "—", ST_CELL_CENTER)
        _add_str_cell(row_el, 11, row_num, spread_txt, ST_CELL_CENTER)

        if f_url.startswith("https://") and any(is_official_url(f_url, k) for k in range(len(DOMAINS))):
            addr = _add_str_cell(row_el, 12, row_num, f_url, ST_LINK)
            rid = f"hl{row_num}"
            _child(hlinks, "hyperlink", ref=addr, **{"r:id": rid})
            _child(rels, "Relationship", Id=rid, Type=NS_REL + "/hyperlink", Target=f_url, TargetMode="External")
        else:
            _add_str_cell(row_el, 12, row_num, f_url or "—", ST_CELL)

        _add_str_cell(row_el, 13, row_num, f.get("notes") or "", ST_CELL)
        _add_str_cell(row_el, 14, row_num, f.get("checkedAt") or "", ST_CELL_CENTER)

    _child(sheet, "autoFilter", ref=f"A6:{_col_letter(len(widths))}{row_num}")
    if len(merges):
        merges.set("count", str(len(merges)))
        sheet.append(merges)
    if len(hlinks):
        sheet.append(hlinks)
        return sheet, rels
    return sheet, None


def _build_period_matrix_sheet(report: dict) -> ET.Element:
    """Sheet 2: Date x Firm comparison matrix + Per-firm Period Spread summary."""
    firms = report.get("firms") or []
    currency = (report.get("currency") or "TRY").upper()
    base = firms[0] if firms else {}
    base_date = str(base.get("date") or "")

    # Collect per-firm dated offers map: firm_idx -> {date -> price}
    firm_maps: list[dict[str, float]] = []
    all_dates_set: set[str] = set()
    for f in firms:
        mp: dict[str, float] = {}
        for o in _firm_offers(f, currency):
            if o["date"] and o["currency"] == currency:
                if o["date"] not in mp or o["price"] < mp[o["date"]]:
                    mp[o["date"]] = o["price"]
                all_dates_set.add(o["date"])
        firm_maps.append(mp)

    all_dates = sorted(all_dates_set)

    sheet = ET.Element("worksheet", {"xmlns": NS_MAIN, "xmlns:r": NS_REL})
    view = _child(_child(sheet, "sheetViews"), "sheetView", workbookViewId=0)
    _child(view, "pane", ySplit=3, topLeftCell="A4", state="frozen")

    # Columns: Date | Date Diff vs Ref | Malitur | Rival1..5 | En Ucuz Rakip | Malitur − En Ucuz | Önceki Malitur Dönemi Farkı
    col_count = 2 + len(firms) + 3
    widths = [15, 18] + [16] * len(firms) + [16, 18, 22]
    cols_el = _child(sheet, "cols")
    for idx, w in enumerate(widths, 1):
        _child(cols_el, "col", min=idx, max=idx, width=w, customWidth=1)

    data = _child(sheet, "sheetData")
    merges = ET.Element("mergeCells")

    r1 = _child(data, "row", r=1, ht=28, customHeight=1)
    _add_str_cell(r1, 1, 1, f"TÜM TARİHLER, TARİH FARKLARI VE FİYAT PERİYOT MATRİSİ ({currency})", ST_BANNER)
    for c in range(2, col_count + 1):
        _add_str_cell(r1, c, 1, "", ST_BANNER)
    _child(merges, "mergeCell", ref=f"A1:{_col_letter(col_count)}1")

    r2 = _child(data, "row", r=2, ht=20, customHeight=1)
    _add_str_cell(r2, 1, 2, "Tüm firmalarda tespit edilen hareket tarihleri kronolojik listelenir; tarih farkları Malitur referans tarihine göre gün bazındadır.", ST_SUBBANNER)
    for c in range(2, col_count + 1):
        _add_str_cell(r2, c, 2, "", ST_SUBBANNER)
    _child(merges, "mergeCell", ref=f"A2:{_col_letter(col_count)}2")

    r3 = _child(data, "row", r=3, ht=26, customHeight=1)
    headers = ["Hareket Tarihi", "Referansa Tarih Farkı"] + [f.get("name", f"Firma {i+1}") for i, f in enumerate(firms)] + ["En Ucuz Rakip", "Malitur − En Ucuz", "Malitur Periyot Farkı"]
    for ci, h in enumerate(headers, 1):
        _add_str_cell(r3, ci, 3, h, ST_THEAD)

    row_num = 3
    prev_malitur_price: float | None = None
    for dt in all_dates:
        row_num += 1
        row_el = _child(data, "row", r=row_num, ht=23, customHeight=1)
        is_ref_date = dt == base_date
        day_lbl, day_num = _day_diff_label(dt, base_date)

        _add_str_cell(row_el, 1, row_num, dt, ST_BASE_ROW if is_ref_date else ST_CELL_CENTER)
        _add_str_cell(row_el, 2, row_num, day_lbl, ST_BADGE_GOOD if day_num == 0 else (ST_BADGE_WARN if day_num is not None else ST_BADGE_MUTED))

        m_price = firm_maps[0].get(dt) if firm_maps else None
        rival_vals = []
        for fi in range(len(firms)):
            val = firm_maps[fi].get(dt)
            col_i = 3 + fi
            if val is not None:
                _add_num_cell(row_el, col_i, row_num, val, _currency_style(currency, "base" if fi == 0 else "std"))
                if fi > 0:
                    rival_vals.append(val)
            else:
                _add_str_cell(row_el, col_i, row_num, "—", ST_BADGE_MUTED)

        min_r = min(rival_vals) if rival_vals else None
        col_min = 3 + len(firms)
        if min_r is not None:
            _add_num_cell(row_el, col_min, row_num, min_r, _currency_style(currency, "std"))
        else:
            _add_str_cell(row_el, col_min, row_num, "—", ST_BADGE_MUTED)

        if m_price is not None and min_r is not None:
            diff = round(m_price - min_r, 2)
            _add_num_cell(row_el, col_min + 1, row_num, diff, _currency_style(currency, "good" if diff < 0 else ("bad" if diff > 0 else "std")))
        else:
            _add_str_cell(row_el, col_min + 1, row_num, "—", ST_BADGE_MUTED)

        if m_price is not None and prev_malitur_price is not None:
            pdiff = round(m_price - prev_malitur_price, 2)
            _add_num_cell(row_el, col_min + 2, row_num, pdiff, _currency_style(currency, "good" if pdiff < 0 else ("bad" if pdiff > 0 else "std")))
        else:
            _add_str_cell(row_el, col_min + 2, row_num, "Başlangıç" if m_price is not None else "—", ST_DIFF_NEUTRAL)

        if m_price is not None:
            prev_malitur_price = m_price

    # Section 2: Per-firm period spread summary below matrix
    row_num += 2
    rs_head = _child(data, "row", r=row_num, ht=24, customHeight=1)
    _add_str_cell(rs_head, 1, row_num, "FİRMA BAZLI FİYAT PERİYOT FARKLARI (EN DÜŞÜK ↔ EN YÜKSEK DÖNEM YAYILIMI)", ST_SUBBANNER)
    for c in range(2, 9):
        _add_str_cell(rs_head, c, row_num, "", ST_SUBBANNER)
    _child(merges, "mergeCell", ref=f"A{row_num}:H{row_num}")

    row_num += 1
    rt_head = _child(data, "row", r=row_num, ht=25, customHeight=1)
    for ci, h in enumerate(["Firma", "Dönem Sayısı", "İlk Tarih", "Son Tarih", "En Düşük Fiyat", "En Yüksek Fiyat", "Periyot Farkı (Max − Min)", "Artış (%)"], 1):
        _add_str_cell(rt_head, ci, row_num, h, ST_THEAD)

    for fi, f in enumerate(firms):
        offers = [o for o in _firm_offers(f, currency) if o["currency"] == currency]
        row_num += 1
        row_el = _child(data, "row", r=row_num, ht=23, customHeight=1)
        _add_str_cell(row_el, 1, row_num, f.get("name", ""), _firm_style(f.get("name", "")))
        _add_str_cell(row_el, 2, row_num, str(len(offers)), ST_CELL_CENTER)
        dated = [o["date"] for o in offers if o["date"]]
        _add_str_cell(row_el, 3, row_num, dated[0] if dated else "—", ST_CELL_CENTER)
        _add_str_cell(row_el, 4, row_num, dated[-1] if dated else "—", ST_CELL_CENTER)
        if offers:
            lo = min(o["price"] for o in offers)
            hi = max(o["price"] for o in offers)
            spread = round(hi - lo, 2)
            pct = round((hi - lo) / lo, 4) if lo > 0 else 0.0
            _add_num_cell(row_el, 5, row_num, lo, _currency_style(currency, "std"))
            _add_num_cell(row_el, 6, row_num, hi, _currency_style(currency, "std"))
            _add_num_cell(row_el, 7, row_num, spread, _currency_style(currency, "bad" if spread > 0 else "std"))
            _add_num_cell(row_el, 8, row_num, pct, ST_PCT_BAD if spread > 0 else ST_PCT_NEUTRAL)
        else:
            for ci in range(5, 9):
                _add_str_cell(row_el, ci, row_num, "—", ST_BADGE_MUTED)

    if len(merges):
        merges.set("count", str(len(merges)))
        sheet.append(merges)
    return sheet


def _build_periods_sheet(report: dict) -> ET.Element:
    """Sheet 3: Full per-period breakdown with step-by-step price delta & day diff vs Malitur."""
    firms = report.get("firms") or []
    currency = (report.get("currency") or "TRY").upper()
    base = firms[0] if firms else {}
    base_date = str(base.get("date") or "")

    sheet = ET.Element("worksheet", {"xmlns": NS_MAIN, "xmlns:r": NS_REL})
    view = _child(_child(sheet, "sheetViews"), "sheetView", workbookViewId=0)
    _child(view, "pane", ySplit=1, topLeftCell="A2", state="frozen")

    widths = [16, 38, 15, 18, 16, 10, 18, 12, 28]
    cols_el = _child(sheet, "cols")
    for idx, w in enumerate(widths, 1):
        _child(cols_el, "col", min=idx, max=idx, width=w, customWidth=1)

    data = _child(sheet, "sheetData")
    r1 = _child(data, "row", r=1, ht=26, customHeight=1)
    for col_idx, h in enumerate([
        "Firma", "Tur Programı", "Hareket Tarihi", "Referansa Tarih Farkı",
        "Kişi Başı Fiyat", "Birim", "Önceki Döneme Fark", "Dönem Değişim %", "Fiyat Kaynağı",
    ], 1):
        _add_str_cell(r1, col_idx, 1, h, ST_THEAD)

    row_num = 1
    for f in firms:
        offers = _firm_offers(f, currency)
        prev_by_cur: dict[str, float] = {}
        for off in offers:
            row_num += 1
            cur = off["currency"]
            p = off["price"]
            day_lbl, day_num = _day_diff_label(off["date"], base_date)
            row_el = _child(data, "row", r=row_num)
            _add_str_cell(row_el, 1, row_num, f.get("name", ""), _firm_style(f.get("name", "")))
            _add_str_cell(row_el, 2, row_num, f.get("title", ""), ST_CELL)
            _add_str_cell(row_el, 3, row_num, off["date"] or "—", ST_CELL_CENTER)
            _add_str_cell(row_el, 4, row_num, day_lbl, ST_BADGE_GOOD if day_num == 0 else (ST_BADGE_WARN if day_num is not None else ST_BADGE_MUTED))
            _add_num_cell(row_el, 5, row_num, p, _currency_style(cur, "std"))
            _add_str_cell(row_el, 6, row_num, cur, ST_CELL_CENTER)

            prev_p = prev_by_cur.get(cur)
            if prev_p is not None and prev_p > 0:
                diff = round(p - prev_p, 2)
                pct = round((p - prev_p) / prev_p, 4)
                _add_num_cell(row_el, 7, row_num, diff, _currency_style(cur, "good" if diff < 0 else ("bad" if diff > 0 else "std")))
                _add_num_cell(row_el, 8, row_num, pct, ST_PCT_GOOD if diff < 0 else (ST_PCT_BAD if diff > 0 else ST_PCT_NEUTRAL))
            else:
                _add_str_cell(row_el, 7, row_num, "İlk dönem", ST_DIFF_NEUTRAL)
                _add_str_cell(row_el, 8, row_num, "0%", ST_DIFF_NEUTRAL)
            prev_by_cur[cur] = p

            _add_str_cell(row_el, 9, row_num, off["priceBasis"] or "—", ST_CELL)

    _child(sheet, "autoFilter", ref=f"A1:{_col_letter(len(widths))}{row_num}")
    return sheet


def _build_details_sheet(report: dict) -> tuple[ET.Element, ET.Element | None]:
    firms = report.get("firms") or []
    sheet = ET.Element("worksheet", {"xmlns": NS_MAIN, "xmlns:r": NS_REL})
    view = _child(_child(sheet, "sheetViews"), "sheetView", workbookViewId=0)
    _child(view, "pane", ySplit=1, topLeftCell="A2", state="frozen")

    widths = [16, 24, 96, 52]
    cols_el = _child(sheet, "cols")
    for idx, w in enumerate(widths, 1):
        _child(cols_el, "col", min=idx, max=idx, width=w, customWidth=1)

    data = _child(sheet, "sheetData")
    hlinks = ET.Element("hyperlinks")
    rels = ET.Element("Relationships", xmlns=NS_PKG)

    r1 = _child(data, "row", r=1, ht=26, customHeight=1)
    for col_idx, h in enumerate(["Firma", "Bölüm", "Detay", "Resmi Kaynak"], 1):
        _add_str_cell(r1, col_idx, 1, h, ST_THEAD)

    row_num = 1
    for f in firms:
        name = f.get("name", "")
        url = str(f.get("url") or "")
        for label, text in [
            ("Fiyata Dahil Hizmetler", f.get("includes") or ""),
            ("Ekstra / Hariç Hizmetler", f.get("extras") or ""),
            ("Rota ve Program Notu", f.get("notes") or ""),
        ]:
            for line in str(text).splitlines():
                line = line.strip()
                if not line:
                    continue
                row_num += 1
                row_el = _child(data, "row", r=row_num)
                _add_str_cell(row_el, 1, row_num, name, _firm_style(name))
                _add_str_cell(row_el, 2, row_num, label, ST_CELL)
                _add_str_cell(row_el, 3, row_num, line, ST_CELL)
                if url.startswith("https://") and any(is_official_url(url, k) for k in range(len(DOMAINS))):
                    addr = _add_str_cell(row_el, 4, row_num, url, ST_LINK)
                    rid = f"dh{row_num}"
                    _child(hlinks, "hyperlink", ref=addr, **{"r:id": rid})
                    _child(rels, "Relationship", Id=rid, Type=NS_REL + "/hyperlink", Target=url, TargetMode="External")
                else:
                    _add_str_cell(row_el, 4, row_num, url or "—", ST_CELL)

    _child(sheet, "autoFilter", ref=f"A1:D{row_num}")
    if len(hlinks):
        sheet.append(hlinks)
        return sheet, rels
    return sheet, None


def build_workbook(report: dict) -> bytes:
    if not isinstance(report, dict) or not isinstance(report.get("firms"), list) or not report["firms"]:
        raise ValueError("Excel raporu için geçerli analiz verisi gerekli.")

    sheet1, rels1 = _build_comparison_sheet(report)
    sheet2 = _build_period_matrix_sheet(report)
    sheet3 = _build_periods_sheet(report)
    sheet4, rels4 = _build_details_sheet(report)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put_xml(path: str, el: ET.Element):
            z.writestr(path, ET.tostring(el, encoding="utf-8", xml_declaration=True))

        types = ET.Element("Types", xmlns=NS_CT)
        _child(types, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
        _child(types, "Default", Extension="xml", ContentType="application/xml")
        _child(types, "Override", PartName="/xl/workbook.xml", ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml")
        _child(types, "Override", PartName="/xl/styles.xml", ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml")

        pkg_rels = ET.Element("Relationships", xmlns=NS_PKG)
        _child(pkg_rels, "Relationship", Id="r1", Type=NS_REL + "/officeDocument", Target="xl/workbook.xml")
        put_xml("_rels/.rels", pkg_rels)

        wb = ET.Element("workbook", {"xmlns": NS_MAIN, "xmlns:r": NS_REL})
        sheets_el = _child(wb, "sheets")
        wb_rels = ET.Element("Relationships", xmlns=NS_PKG)
        _child(wb_rels, "Relationship", Id="rStyles", Type=NS_REL + "/styles", Target="styles.xml")

        sheets_spec = [
            (1, "Özet ve Karşılaştırma", sheet1, rels1),
            (2, "Tarih ve Periyot Farkları", sheet2, None),
            (3, "Tüm Dönemler", sheet3, None),
            (4, "Program ve Hizmetler", sheet4, rels4),
        ]
        for idx, name, sh_el, sh_rels in sheets_spec:
            rel_path = f"worksheets/sheet{idx}.xml"
            _child(types, "Override", PartName="/xl/" + rel_path, ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
            rid = f"r{idx}"
            _child(sheets_el, "sheet", name=name, sheetId=idx, **{"r:id": rid})
            _child(wb_rels, "Relationship", Id=rid, Type=NS_REL + "/worksheet", Target=rel_path)
            put_xml("xl/" + rel_path, sh_el)
            if sh_rels is not None:
                put_xml(f"xl/worksheets/_rels/sheet{idx}.xml.rels", sh_rels)

        z.writestr("xl/styles.xml", _build_styles_xml())
        put_xml("xl/workbook.xml", wb)
        put_xml("xl/_rels/workbook.xml.rels", wb_rels)
        put_xml("[Content_Types].xml", types)

    return buf.getvalue()
