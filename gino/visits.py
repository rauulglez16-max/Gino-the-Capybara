"""A small private visitor counter for Gino's public website, for dad's monthly review.

Counts page views of the public pages (welcome, live, diary, mind, timeline, roadmap, shop) per day, how many
different visitors there were each day, and which sites sent them (Bluesky, TikTok, a search engine...).

Kind to visitors: no cookies, nothing added to the pages, no IP addresses stored. A visitor is told apart only by a
one-way scramble of their address and browser mixed with a secret that changes every day and is thrown away, so the
same person can't be followed from one day to the next. Robots and link previews aren't counted. Only the totals are
kept; the day's scrambles are deleted after two days. The numbers are private: only `gino review` and the monthly
review key can read them.
"""
import datetime as dt
import hashlib
import secrets
import threading
import time
from urllib.parse import urlsplit

from . import db

PAGES = ("/", "/live", "/blog", "/mind", "/timeline", "/roadmap")  # and everything under /blog/
BOTS = ("bot", "crawl", "spider", "slurp", "preview", "facebookexternalhit", "embedly", "curl", "wget", "python",
        "headless", "monitor", "uptime", "lighthouse", "bsky", "bluesky", "cardyb", "go-http", "okhttp", "java/")
_lock = threading.Lock()
_salt: dict[str, str] = {}
_ready = False


def _schema() -> None:
    global _ready
    if _ready:
        return
    db.x("CREATE TABLE IF NOT EXISTS visit_days (day TEXT NOT NULL, page TEXT NOT NULL, views INTEGER NOT NULL, "
         "PRIMARY KEY (day, page))")
    db.x("CREATE TABLE IF NOT EXISTS visit_people (day TEXT NOT NULL, who TEXT NOT NULL, PRIMARY KEY (day, who))")
    db.x("CREATE TABLE IF NOT EXISTS visit_unique (day TEXT PRIMARY KEY, people INTEGER NOT NULL)")
    db.x("CREATE TABLE IF NOT EXISTS visit_from (day TEXT NOT NULL, site TEXT NOT NULL, visits INTEGER NOT NULL, "
         "PRIMARY KEY (day, site))")
    _ready = True


def page_of(path: str) -> str | None:
    """Which public page a request is for (None = not counted)."""
    path = path.rstrip("/") or "/"
    if path in PAGES:
        return path
    if path.startswith("/blog/") and not path.startswith(("/blog/art/", "/blog/photo/", "/blog/shop/art/",
                                                           "/blog/shop/download/", "/blog/feed")):
        return "/blog/shop" if path.startswith("/blog/shop") else "/blog/diary" if path.startswith("/blog/diary") else "/blog"
    return None


def is_bot(agent: str) -> bool:
    a = (agent or "").lower()
    return "mozilla" not in a or any(b in a for b in BOTS)  # real browsers all say Mozilla


def site_of(referer: str, own_host: str) -> str:
    host = (urlsplit(referer or "").hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if not host or host == own_host.lower().removeprefix("www."):
        return ""
    for name, keys in (("Bluesky", ("bsky.app", "bsky.social")), ("TikTok", ("tiktok.com",)),
                       ("Google", ("google.",)), ("Bing", ("bing.com",)), ("DuckDuckGo", ("duckduckgo.com",))):
        if any(k in host for k in keys):
            return name
    return host[:60]


def count(path: str, ip: str, agent: str, referer: str = "", own_host: str = "", now: float | None = None) -> bool:
    """Count one page view. Returns True if it was counted."""
    page = page_of(path)
    if not page or is_bot(agent):
        return False
    _schema()
    day = dt.datetime.fromtimestamp(now or time.time()).strftime("%Y-%m-%d")
    with _lock:
        if day not in _salt:
            _salt.clear()
            _salt[day] = secrets.token_hex(16)  # never written down: after a restart the day just starts a new one
            db.x("DELETE FROM visit_people WHERE day<?",
                 ((dt.date.fromisoformat(day) - dt.timedelta(days=2)).isoformat(),))
        who = hashlib.sha256(f"{_salt[day]}|{ip}|{agent}".encode()).hexdigest()[:20]
        new = not db.q("SELECT 1 FROM visit_people WHERE day=? AND who=?", (day, who))
        if new:
            db.x("INSERT INTO visit_people(day,who) VALUES(?,?)", (day, who))
    db.x("INSERT INTO visit_days(day,page,views) VALUES(?,?,1) ON CONFLICT(day,page) DO UPDATE SET views=views+1",
         (day, page))
    if new:
        db.x("INSERT INTO visit_unique(day,people) VALUES(?,1) ON CONFLICT(day) DO UPDATE SET people=people+1", (day,))
        site = site_of(referer, own_host)
        if site:  # where a new visitor came from (counted once per visitor a day)
            db.x("INSERT INTO visit_from(day,site,visits) VALUES(?,?,1) "
                 "ON CONFLICT(day,site) DO UPDATE SET visits=visits+1", (day, site))
    return True


def summary(first_day: str, last_day: str) -> dict:
    """Totals between two days (inclusive), for the monthly review."""
    _schema()
    w = (first_day, last_day)
    per_day = db.q("SELECT d.day, SUM(d.views) AS views, COALESCE(u.people,0) AS people FROM visit_days d "
                   "LEFT JOIN visit_unique u ON u.day=d.day WHERE d.day>=? AND d.day<=? GROUP BY d.day ORDER BY d.day", w)
    return {
        "page_views": sum(r["views"] for r in per_day),
        "visitor_days": sum(r["people"] for r in per_day),  # a person who came on 3 days counts 3 times
        "per_day": per_day,
        "pages": db.q("SELECT page, SUM(views) AS views FROM visit_days WHERE day>=? AND day<=? GROUP BY page "
                      "ORDER BY views DESC", w),
        "came_from": db.q("SELECT site, SUM(visits) AS visits FROM visit_from WHERE day>=? AND day<=? GROUP BY site "
                          "ORDER BY visits DESC LIMIT 10", w),
    }
