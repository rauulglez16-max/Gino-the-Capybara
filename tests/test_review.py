"""The monthly review numbers: off without a key, read-only, and never shows what dad and Gino said."""
import time

from fastapi.testclient import TestClient

from gino import db, review, server


def test_off_without_key(monkeypatch):
    monkeypatch.delenv("GINO_REVIEW_KEY", raising=False)
    assert TestClient(server.app).get("/api/review").status_code == 404


def test_needs_the_right_key(monkeypatch):
    monkeypatch.setenv("GINO_REVIEW_KEY", "k" * 32)
    c = TestClient(server.app)
    assert c.get("/api/review").status_code == 401
    assert c.get("/api/review", headers={"x-review-key": "nope"}).status_code == 401
    assert c.get("/api/review?key=" + "k" * 32).status_code == 401  # never from the address (it ends up in logs)
    assert c.get("/api/review?month=bad", headers={"x-review-key": "k" * 32}).status_code == 400


def test_counts_the_month_without_chat_words(monkeypatch):
    monkeypatch.setenv("GINO_REVIEW_KEY", "k" * 32)
    now = time.time()
    db.x("INSERT INTO chat(ts,sender,text) VALUES(?,?,?)", (now, "dad", "a very secret thing"))
    db.x("INSERT INTO memories(ts,text,importance) VALUES(?,?,4)", (now, "saw Saturn"))
    db.x("INSERT INTO spend(ts,day,purpose,model,usd) VALUES(?,?,?,?,?)", (now, "2026-11-30", "turn", "m", 2.9))
    db.x("INSERT INTO events(ts,kind,text) VALUES(?,?,?)", (now, "turn", "x"))
    r = TestClient(server.app).get("/api/review", headers={"x-review-key": "k" * 32})
    assert r.status_code == 200
    d = r.json()
    assert d["month"] == review.month_bounds()[0]
    assert d["life"]["memories_added"] == 1 and d["life"]["important_memories"] == 1
    assert d["dad"]["messages"] == {"dad": 1} and d["dad"]["days_chatted"] == 1
    assert d["money"]["total_usd"] == 2.9 and d["money"]["days_at_or_over_95pct_budget"] == 1
    assert d["life"]["turns"] == 1
    assert "secret" not in r.text and "k" * 32 not in r.text
    assert "cpus" in d["server"]


def test_month_bounds():
    label, a, b = review.month_bounds("2026-12")
    assert label == "2026-12" and 30 * 86400 < b - a < 32 * 86400
