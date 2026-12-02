"""Videos that a restart kept from reaching TikTok go later, and none stay 'sending' for ever."""
import time

from gino import config, db, polish, tiktok


def _clip(ts, status="ready", made_by="auto", tiktok_status="", tiktok_id="", tiktok_ts=None, polished=""):
    return db.x("INSERT INTO clips(ts,kind,title,caption,status,filename,made_by,tiktok_status,tiktok_id,tiktok_ts,"
                "polished) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ts, "day", "t", "c", status, "v.mp4", made_by, tiktok_status, tiktok_id, tiktok_ts, polished))


def _setup(monkeypatch, sent):
    db.x("DELETE FROM clips")
    monkeypatch.setattr(tiktok, "configured", lambda: True)
    monkeypatch.setattr(tiktok, "connected", lambda: True)
    monkeypatch.setattr(config, "TIKTOK_AUTO", True)
    monkeypatch.setattr(polish, "expected", lambda cid: False)
    def fake_send(cid):
        sent.append(cid)
        db.x("UPDATE clips SET tiktok_status='sent' WHERE id=?", (cid,))
    monkeypatch.setattr(tiktok, "_auto_send", fake_send)

    class Now:  # run the background send straight away so the test can see it
        def __init__(self, target, args, **k):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)
    monkeypatch.setattr(tiktok.threading, "Thread", Now)


def test_missed_daily_videos_go_later_but_not_old_or_dads_ones(monkeypatch):
    sent = []
    _setup(monkeypatch, sent)
    now = time.time()
    db.put("tiktok_auto_since", None)
    assert tiktok.catch_up(now) == []  # first time on: just remembers when automatic sending started
    since = db.get("tiktok_auto_since")
    missed = _clip(since + 10)
    _clip(since + 20, made_by="dad")  # dad's own videos wait for him
    _clip(since - 3600)  # from before automatic sending was on
    _clip(since + 30, status="failed")
    _clip(since + 40, tiktok_status="sent")
    assert tiktok.catch_up(now + 60) == [missed] and sent == [missed]


def test_waits_for_the_finishing_touch_first(monkeypatch):
    sent = []
    _setup(monkeypatch, sent)
    monkeypatch.setattr(polish, "expected", lambda cid: True)
    now = time.time()
    db.put("tiktok_auto_since", now - 86400)
    fresh = _clip(now - 600)
    polished = _clip(now - 600, polished="p.mp4")
    assert tiktok.catch_up(now) == [polished]
    assert tiktok.catch_up(now + tiktok.POLISH_WAIT + 4 * 3600) == [fresh]


def test_stuck_sending_is_cleared(monkeypatch):
    sent = []
    _setup(monkeypatch, sent)
    monkeypatch.setattr(config, "TIKTOK_AUTO", False)
    now = time.time()
    cut_off = _clip(now - 7200, tiktok_status="sending", tiktok_ts=now - 7200)
    asked = _clip(now - 7200, tiktok_status="sending", tiktok_id="p9", tiktok_ts=now - 7200)
    recent = _clip(now - 60, tiktok_status="sending", tiktok_id="p8", tiktok_ts=now - 60)
    monkeypatch.setattr(tiktok, "_api", lambda path, body: {"status": "SEND_TO_USER_INBOX"})
    tiktok.catch_up(now)
    st = {r["id"]: r["tiktok_status"] for r in db.q("SELECT id, tiktok_status FROM clips")}
    assert st[cut_off] == "" and st[asked] == "sent" and st[recent] == "sending"


def test_a_failed_automatic_send_shows_instead_of_vanishing(monkeypatch):
    db.x("DELETE FROM clips")
    cid = _clip(time.time())
    monkeypatch.setattr(tiktok, "send", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("That clip isn't ready.")))
    tiktok._auto_send(cid)
    r = db.q("SELECT tiktok_status, tiktok_note FROM clips WHERE id=?", (cid,))[0]
    assert r["tiktok_status"] == "failed" and "isn't ready" in r["tiktok_note"]
