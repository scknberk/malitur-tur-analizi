"""Persistent storage for Malitur Tur Analizi history and auto-saved draft."""

from __future__ import annotations

import datetime
import json
import threading
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
HISTORY_FILE = DATA_DIR / "history.json"
DRAFT_FILE = DATA_DIR / "draft.json"
_LOCK = threading.Lock()


def _ensure_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _read_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, data) -> None:
    _ensure_dir()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_draft() -> dict | None:
    with _LOCK:
        data = _read_json(DRAFT_FILE, None)
        return data if isinstance(data, dict) else None


def save_draft(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Geçersiz taslak verisi.")
    with _LOCK:
        payload = dict(payload)
        payload["updatedAt"] = datetime.datetime.now().isoformat(timespec="seconds")
        _write_json(DRAFT_FILE, payload)
        return {"ok": True, "updatedAt": payload["updatedAt"]}


def list_history() -> list[dict]:
    with _LOCK:
        items = _read_json(HISTORY_FILE, [])
        if not isinstance(items, list):
            return []
        summaries = []
        for item in items:
            if not isinstance(item, dict):
                continue
            firms = item.get("firms") or []
            base = firms[0] if firms else {}
            priced_rivals = [
                f for f in firms[1:]
                if isinstance(f, dict) and _pos_num(f.get("price"))
            ]
            summaries.append({
                "id": item.get("id", ""),
                "name": item.get("name") or base.get("title") or "İsimsiz Analiz",
                "savedAt": item.get("savedAt", ""),
                "scope": item.get("scope") or ("abroad" if (item.get("currency") or base.get("currency") or "TRY") in ("EUR", "USD", "GBP") else "domestic"),
                "currency": item.get("currency") or base.get("currency") or "TRY",
                "baseDate": base.get("date", ""),
                "basePrice": base.get("price", ""),
                "rivalCount": len(priced_rivals),
                "terms": item.get("terms", ""),
            })
        return summaries


def get_history_item(item_id: str) -> dict | None:
    with _LOCK:
        items = _read_json(HISTORY_FILE, [])
        for item in items:
            if isinstance(item, dict) and item.get("id") == item_id:
                return item
        return None


def save_history_item(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Geçersiz analiz verisi.")
    with _LOCK:
        items = _read_json(HISTORY_FILE, [])
        if not isinstance(items, list):
            items = []
        item_id = str(payload.get("id") or "").strip() or uuid.uuid4().hex[:12]
        now = datetime.datetime.now().isoformat(timespec="seconds")
        firms = payload.get("firms") or []
        base_title = firms[0].get("title", "") if firms and isinstance(firms[0], dict) else ""
        record = dict(payload)
        record["id"] = item_id
        record["name"] = (str(payload.get("name") or "").strip() or base_title or "Tur Analizi")[:140]
        record["savedAt"] = now

        updated = False
        for idx, existing in enumerate(items):
            if isinstance(existing, dict) and existing.get("id") == item_id:
                items[idx] = record
                updated = True
                break
        if not updated:
            items.insert(0, record)
        else:
            # Move updated record to top
            items = [record] + [x for x in items if isinstance(x, dict) and x.get("id") != item_id]

        items = items[:100]
        _write_json(HISTORY_FILE, items)
        return {"ok": True, "id": item_id, "name": record["name"], "savedAt": now}


def delete_history_item(item_id: str) -> bool:
    with _LOCK:
        items = _read_json(HISTORY_FILE, [])
        if not isinstance(items, list):
            return False
        new_items = [x for x in items if isinstance(x, dict) and x.get("id") != item_id]
        if len(new_items) == len(items):
            return False
        _write_json(HISTORY_FILE, new_items)
        return True


def _pos_num(val) -> bool:
    try:
        return float(val) > 0
    except (TypeError, ValueError):
        return False
