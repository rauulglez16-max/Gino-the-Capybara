"""Gino's monthly check-up numbers, for dad's end-of-month review.

Read-only: this file only counts things. It never changes Gino, never shows chat words, never shows passwords or keys.
It is off until dad makes a review key on the server (`gino review key`). With the key, GET /api/review?month=YYYY-MM
(header `x-review-key`) returns the month's numbers as JSON. Without a key the address doesn't exist at all.

On the server, `gino review` (or `python -m gino.review 2026-11`) prints the same numbers as plain text, so dad can
also just copy and paste them.
"""
import datetime as dt
import json
import os
import secrets
import shutil
import sqlite3
import sys
import time

from fastapi import APIRouter, HTTPException, Request

from . import config, db

router = APIRouter()


def key() -> str:
    return os.environ.get("GINO_REVIEW_KEY", "").strip()


def _tz():
    from . import brain  # late import: brain is heavy and imports a lot
    return brain.tz()


def month_bounds(month: str = "") -> tuple[str, float, float]:
    """'2026-11' -> ('2026-11', start ts, end ts) in Gino's own time zone. Empty = the month we're in now."""
    tz = _tz()
    if month:
        try:
            start = dt.datetime.strptime(month, "%Y-%m").replace(tzinfo=tz)
        except ValueError:
            raise ValueError("month must look like 2026-11")
    else:
        now = dt.datetime.now(tz)
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return start.strftime("%Y-%m"), start.timestamp(), end.timestamp()


def _q(sql: str, args: tuple = ()) -> list[dict]:
    """A query that quietly gives nothing when a table doesn't exist yet (e.g. the shop was never set up)."""
    try:
        return db.q(sql, args)
    except sqlite3.OperationalError:
        return []


def _n(sql: str, args: tuple = ()) -> int:
    r = _q(sql, args)
    return int(r[0]["n"] or 0) if r else 0


def _server() -> dict:
    out: dict = {"cpus": os.cpu_count()}
    try:
        out["load_1_5_15"] = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        pass
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.split()[0])
        out["memory_mb"] = {"total": mem["MemTotal"] // 1024, "available": mem["MemAvailable"] // 1024,
                            "swap_used": (mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) // 1024}
    except (OSError, KeyError, ValueError):
        pass
    try:
        with open("/proc/uptime") as f:
            out["uptime_days"] = round(float(f.read().split()[0]) / 86400, 1)
    except (OSError, ValueError):
        pass
    try:
        du = shutil.disk_usage(config.DATA_DIR)
        out["disk_gb"] = {"total": round(du.total / 1e9, 1), "free": round(du.free / 1e9, 1)}
        size = sum(p.stat().st_size for p in config.DATA_DIR.rglob("*") if p.is_file())
        out["gino_data_gb"] = round(size / 1e9, 2)
    except OSError:
        pass
    return out


def build(month: str = "") -> dict:
    """All of the month's numbers. Counts and totals only (titles for his own public things are fine)."""
    label, a, b = month_bounds(month)
    w = (a, b)

    # money and thinking
    days = _q("SELECT day, ROUND(SUM(usd),3) AS usd, COUNT(*) AS calls FROM spend WHERE ts>=? AND ts<? "
              "GROUP BY day ORDER BY day", w)
    by_purpose = _q("SELECT purpose, ROUND(SUM(usd),3) AS usd, COUNT(*) AS calls FROM spend WHERE ts>=? AND ts<? "
                    "GROUP BY purpose ORDER BY usd DESC", w)
    by_model = _q("SELECT model, ROUND(SUM(usd),3) AS usd FROM spend WHERE ts>=? AND ts<? GROUP BY model", w)
    cache = _q("SELECT SUM(input_tokens) AS fresh, SUM(cache_read) AS cached, SUM(cache_write) AS written, "
               "SUM(output_tokens) AS out FROM spend WHERE ts>=? AND ts<?", w)
    total = round(sum(d["usd"] for d in days), 2)
    budget = config.DAILY_BUDGET_USD
    money = {
        "daily_budget_usd": budget, "total_usd": total, "days_with_spend": len(days),
        "average_per_day_usd": round(total / len(days), 2) if days else 0,
        "days_at_or_over_95pct_budget": sum(1 for d in days if d["usd"] >= 0.95 * budget),
        "per_day": days, "by_purpose": by_purpose, "by_model": by_model, "tokens": cache[0] if cache else {},
    }

    # his life
    goals = {s: _n("SELECT COUNT(*) AS n FROM goals WHERE status=? AND updated>=? AND updated<?", (s, *w))
             for s in ("active", "done", "dropped")}
    goals["new"] = _n("SELECT COUNT(*) AS n FROM goals WHERE ts>=? AND ts<?", w)
    goals["still_open"] = [r["title"] for r in _q("SELECT title FROM goals WHERE status='active' ORDER BY ts")]
    life = {
        "memories_added": _n("SELECT COUNT(*) AS n FROM memories WHERE ts>=? AND ts<?", w),
        "important_memories": _n("SELECT COUNT(*) AS n FROM memories WHERE ts>=? AND ts<? AND importance>=4", w),
        "journal_entries": _n("SELECT COUNT(*) AS n FROM journal WHERE ts>=? AND ts<?", w),
        "diary_posts": _n("SELECT COUNT(*) AS n FROM posts WHERE kind='diary' AND ts>=? AND ts<?", w),
        "pages": _n("SELECT COUNT(*) AS n FROM posts WHERE kind='page' AND ts>=? AND ts<?", w),
        "creations_by_kind": {r["kind"]: r["n"] for r in _q(
            "SELECT kind, COUNT(*) AS n FROM creations WHERE ts>=? AND ts<? GROUP BY kind", w)},
        "habitat_items_added": _n("SELECT COUNT(*) AS n FROM habitat WHERE ts>=? AND ts<?", w),
        "habitat_items_total": _n("SELECT COUNT(*) AS n FROM habitat"),
        "dreams": _n("SELECT COUNT(*) AS n FROM dreams WHERE ts>=? AND ts<?", w),
        "inventions": {r["status"]: r["n"] for r in _q(
            "SELECT status, COUNT(*) AS n FROM inventions WHERE ts>=? AND ts<? GROUP BY status", w)},
        "time_capsules_buried": _n("SELECT COUNT(*) AS n FROM capsules WHERE ts>=? AND ts<?", w),
        "goals": goals,
        "turns": _n("SELECT COUNT(*) AS n FROM events WHERE kind='turn' AND ts>=? AND ts<?", w),
        "events_by_kind": {r["kind"]: r["n"] for r in _q(
            "SELECT kind, COUNT(*) AS n FROM events WHERE ts>=? AND ts<? GROUP BY kind ORDER BY n DESC", w)},
    }

    # dad (counts only: what was said stays private)
    chat = {r["sender"]: r["n"] for r in _q(
        "SELECT sender, COUNT(*) AS n FROM chat WHERE ts>=? AND ts<? GROUP BY sender", w)}
    chat_days = _n("SELECT COUNT(DISTINCT date(ts,'unixepoch')) AS n FROM chat WHERE ts>=? AND ts<?", w)

    # sharing with the world
    bluesky = {r["status"]: r["n"] for r in _q(
        "SELECT status, COUNT(*) AS n FROM social_posts WHERE ts>=? AND ts<? GROUP BY status", w)}
    clips = {
        "by_status": {r["status"]: r["n"] for r in _q(
            "SELECT status, COUNT(*) AS n FROM clips WHERE ts>=? AND ts<? GROUP BY status", w)},
        "by_kind": {r["kind"]: r["n"] for r in _q(
            "SELECT kind, COUNT(*) AS n FROM clips WHERE ts>=? AND ts<? GROUP BY kind ORDER BY n DESC", w)},
        "polished_by": {(r["polished_by"] or "not polished"): r["n"] for r in _q(
            "SELECT polished_by, COUNT(*) AS n FROM clips WHERE ts>=? AND ts<? AND status='ready' "
            "GROUP BY polished_by", w)},
        "tiktok": {(r["tiktok_status"] or "not sent"): r["n"] for r in _q(
            "SELECT tiktok_status, COUNT(*) AS n FROM clips WHERE ts>=? AND ts<? GROUP BY tiktok_status", w)},
        "failure_reasons": [r["error"][:160] for r in _q(
            "SELECT error FROM clips WHERE ts>=? AND ts<? AND status='failed' ORDER BY ts DESC LIMIT 8", w)],
    }
    sales = _q("SELECT COUNT(*) AS n, COALESCE(SUM(amount_pence),0) AS pence, MAX(currency) AS currency "
               "FROM shop_sales WHERE ts>=? AND ts<?", w)
    shop = {
        "items_listed": _n("SELECT COUNT(*) AS n FROM shop_items WHERE status='listed'"),
        "items_added": _n("SELECT COUNT(*) AS n FROM shop_items WHERE ts>=? AND ts<?", w),
        "sales": int(sales[0]["n"]) if sales else 0,
        "takings": round((sales[0]["pence"] if sales else 0) / 100, 2),
        "currency": (sales[0]["currency"] if sales and sales[0]["currency"] else "gbp"),
        "best_sellers": _q("SELECT i.title, COUNT(*) AS n FROM shop_sales s JOIN shop_items i ON i.id=s.item_id "
                           "WHERE s.ts>=? AND s.ts<? GROUP BY i.id ORDER BY n DESC LIMIT 5", w),
    }
    switches = {k: os.environ.get(v, "") for k, v in (
        ("bluesky", "GINO_SOCIAL"), ("photos", "GINO_PHOTOS"), ("videos", "GINO_CLIPS"),
        ("videos_per_day", "GINO_CLIPS_PER_DAY"), ("tiktok_mode", "GINO_TIKTOK_MODE"),
        ("tiktok_auto", "GINO_TIKTOK_AUTO"), ("shop", "GINO_SHOP"), ("dreams", "GINO_DREAMS"), ("news", "GINO_NEWS"))}
    switches["video_look"] = config.CLIP_LOOK
    switches["polisher"] = config.POLISHER

    first = dt.datetime.fromtimestamp(a, _tz()).strftime("%Y-%m-%d")
    last = (dt.datetime.fromtimestamp(b, _tz()) - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    from . import visits
    website = visits.summary(first, last)

    return {"month": label, "website": website, "made": int(time.time()), "model": config.MODEL, "money": money, "life": life,
            "dad": {"messages": chat, "days_chatted": chat_days}, "bluesky_posts": bluesky, "videos": clips,
            "shop": shop, "switches": switches, "server": _server()}


@router.get("/api/review")
def review(request: Request, month: str = ""):
    k = key()
    if not k:
        raise HTTPException(404, "Not Found")  # off: pretend it isn't here
    given = request.headers.get("x-review-key", "")
    if not secrets.compare_digest(given, k):
        raise HTTPException(401, "Wrong review key.")
    try:
        return build(month)
    except ValueError as e:
        raise HTTPException(400, str(e))


if __name__ == "__main__":  # python -m gino.review [2026-11]
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else ""), indent=1, ensure_ascii=False, default=str))
