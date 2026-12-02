"""The private visitor counter: public pages only, no robots, no addresses kept, totals in the review."""
from fastapi.testclient import TestClient

from gino import db, server, visits

BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/605.1"


def _clear():
    visits._schema()
    for t in ("visit_days", "visit_people", "visit_unique", "visit_from"):
        db.x(f"DELETE FROM {t}")


def test_counts_pages_people_and_where_they_came_from():
    _clear()
    now = 1796200000.0
    assert visits.count("/blog", "1.2.3.4", BROWSER, "https://bsky.app/profile/x", "ginothecapybara.com", now)
    assert visits.count("/mind", "1.2.3.4", BROWSER, "https://ginothecapybara.com/blog", "ginothecapybara.com", now)
    assert visits.count("/blog/diary/2026-11-20", "5.6.7.8", BROWSER, "https://www.tiktok.com/@g", "ginothecapybara.com", now)
    assert not visits.count("/api/live", "1.2.3.4", BROWSER, now=now)  # not a page
    assert not visits.count("/private", "1.2.3.4", BROWSER, now=now)  # dad's page isn't counted
    assert not visits.count("/blog", "9.9.9.9", "Bluesky Cardyb/1.1", now=now)  # link preview robot
    day = visits.dt.datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    s = visits.summary(day, day)
    assert s["page_views"] == 3 and s["visitor_days"] == 2
    assert {r["site"]: r["visits"] for r in s["came_from"]} == {"Bluesky": 1, "TikTok": 1}
    assert {r["page"] for r in s["pages"]} == {"/blog", "/mind", "/blog/diary"}
    stored = str(db.q("SELECT * FROM visit_people"))
    assert "1.2.3.4" not in stored and "5.6.7.8" not in stored


def test_the_website_counts_real_page_views_only(monkeypatch):
    _clear()
    c = TestClient(server.app)
    c.get("/roadmap", headers={"user-agent": BROWSER, "x-forwarded-for": "8.8.8.8"})
    c.get("/static/world.js", headers={"user-agent": BROWSER})
    rows = db.q("SELECT page, views FROM visit_days")
    assert rows == [{"page": "/roadmap", "views": 1}]


def test_review_includes_the_website(monkeypatch):
    _clear()
    monkeypatch.setenv("GINO_REVIEW_KEY", "k" * 32)
    visits.count("/", "1.1.1.1", BROWSER)
    d = TestClient(server.app).get("/api/review", headers={"x-review-key": "k" * 32}).json()
    assert d["website"]["page_views"] == 1 and d["website"]["visitor_days"] == 1
