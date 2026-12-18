"""Christmas in Gino's meadow: presents under his tree (no peeking), a present he makes for dad, and his Christmas
morning video."""
import datetime as dt

import pytest

from gino import brain, christmas, clips, db, live, public, tools, vitals

EVE = dt.datetime(2026, 12, 20, 10, 0)
DAY = dt.datetime(2026, 12, 25, 8, 0)


def body():
    b = vitals.load()
    b.update(energy=90, fun=50, pos=[5, 5])
    return b


@pytest.fixture
def at(monkeypatch):
    """Pretend it's a given day (for Gino's tools, his turn and his videos)."""
    def set_(when):
        monkeypatch.setattr(christmas, "_now", lambda now=None: now or when)
        monkeypatch.setattr(brain, "local_now", lambda: when)
        monkeypatch.setattr(clips, "_local", lambda ts: when)
    return set_


def drawing(title="Us by the pond"):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'
    tools.run("create", {"kind": "svg", "title": title, "content": svg}, body())
    return db.q("SELECT id FROM creations ORDER BY id DESC LIMIT 1")[0]["id"]


def test_the_season_runs_from_mid_december_to_twelfth_night():
    assert christmas.season(dt.datetime(2026, 12, 1)) == ""
    assert christmas.season(EVE) == "coming" and christmas.days_to_go(EVE) == 5
    assert christmas.season(DAY) == "day"
    assert christmas.season(dt.datetime(2027, 1, 3)) == "after" and christmas.year_of(dt.datetime(2027, 1, 3)) == 2026
    assert christmas.season(dt.datetime(2027, 1, 7)) == ""
    assert christmas.tools(dt.datetime(2026, 11, 30)) == [] and christmas.tools(EVE)


def test_santa_brings_things_he_hasnt_got_and_they_stay_the_same(at):
    at(EVE)
    tools.run("build", {"name": "stargazing spot", "emoji": "🔭", "x": 1, "y": 1, "kind": "telescope"}, body())
    first = christmas.load()["presents"]
    assert [p["from"] for p in first] == ["santa", "santa", "duck"]  # and one from his duck friend
    assert "telescope" not in {p["kind"] for p in first}
    assert christmas.load()["presents"] == first  # chosen once for the whole season


def test_no_peeking_before_christmas_morning(at):
    at(EVE)
    b = body()
    assert "No peeking" in tools.run("open_present", {"number": 1}, b)
    assert not db.q("SELECT 1 FROM habitat")
    assert "Christmas Day is in 5 days" in brain.context(b, turn=True)
    assert "open_present" in {t["name"] for t in tools.all_tools()}


def test_on_christmas_morning_each_present_becomes_part_of_his_world(at):
    at(DAY)
    b = body()
    p = christmas.load()["presents"][0]
    r = tools.run("open_present", {"number": 1, "reaction": "I'm going to use it every single day!"}, b)
    assert p["name"] in r and "2 more to open" in r
    item = db.q("SELECT * FROM habitat")[0]
    assert item["name"] == p["name"] and item["origin"] == "christmas:2026:1"
    assert db.q("SELECT 1 FROM memories WHERE tags='christmas'")
    assert "already opened" in tools.run("open_present", {"number": 1}, b)
    live._cache["data"] = None
    story = next(h for h in live.state()["habitat"] if h["name"] == p["name"])["story"]
    assert "Christmas present" in story and "every single day" in story and "Santa" in story


def test_dads_present_goes_under_the_tree_and_stays_private_on_the_website(at):
    at(EVE)
    assert christmas.dad_wraps("a red bicycle", "🚲").startswith("Your present")
    assert christmas.dad_wraps("a blue bicycle", "🚲").startswith("Your present")  # he can change his mind
    mine = [p for p in christmas.load()["presents"] if p["from"] == "dad"]
    assert len(mine) == 1 and mine[0]["name"] == "blue bicycle"
    shown = christmas.for_dad()["presents"]
    assert "name" not in shown[0] and shown[-1]["name"] == "blue bicycle"  # Santa's stay a surprise, even for dad
    at(DAY)
    b = body()
    tools.run("open_present", {"number": 4, "reaction": "Dad gave me a bike!! Ring ring!"}, b)
    assert b["social"] > vitals.load()["social"] - 1
    live._cache["data"] = None
    story = next(h for h in live.state()["habitat"] if h["name"] == "blue bicycle")["story"]
    assert public.check(story) is None and "Ring ring" not in story  # his words mention dad, so they stay home
    assert "already opened" in christmas.dad_wraps("a kite")


def test_gino_wraps_something_he_made_and_dad_opens_it_on_christmas_day(at):
    at(EVE)
    b = body()
    assert "Make something first" in tools.run("wrap_gift_for_dad", {"creation_id": 99, "note": "x"}, b)
    assert "give dad a Christmas present" in brain.context(b, turn=True)
    cid = drawing()
    r = tools.run("wrap_gift_for_dad", {"creation_id": cid, "note": "Merry Christmas dad!"}, b)
    assert "Wrapped" in r and "Christmas Day" in r
    seen = christmas.for_dad()["gift"]
    assert seen["wrapped"] and not seen["can_open"] and "title" not in seen  # still a surprise
    assert christmas.dad_opens() is None
    at(DAY)
    assert christmas.dad_opens()["title"] == "Us by the pond"
    g = christmas.for_dad()["gift"]
    assert g["note"] == "Merry Christmas dad!" and g["filename"].endswith(".svg")
    assert "was opened by him" in brain.context(b, turn=True)


def test_his_morning_video_on_christmas_day_is_him_opening_his_presents(at):
    at(DAY)
    christmas.dad_wraps("a teddy for dad's boy", "🧸")
    job = clips.plan("christmas")
    gifts = [s["gift"] for s in job["shots"] if s.get("gift")]
    assert job["kind"] == "christmas" and len(gifts) == len(christmas.load()["presents"]) == 4
    assert 15 <= sum(s["dur"] for s in job["shots"]) <= 30
    text = "\n".join([job["title"], job["caption"], *(c["text"] for s in job["shots"] for c in s["captions"])])
    assert public.check(text) is None and "a lovely surprise" in text  # the private name never reaches the video
    assert clips.slot_kind("morning") == "christmas"
    db.x("INSERT INTO clips(ts,kind,title,caption,status,made_by,source,seconds,script,job) "
         "VALUES(1,'christmas','t','c','ready','morning','christmas:2026',20,'{}','{}')")
    assert clips.slot_kind("morning") != "christmas"  # only once


def test_before_christmas_the_christmas_video_is_an_ordinary_one(at):
    at(EVE)
    assert clips.plan("christmas")["kind"] != "christmas"


def test_the_practice_brain_joins_in(at):
    at(DAY)
    drawing()
    b = body()
    brain._fake_christmas(b)
    data = christmas.load()
    assert data["gift"] and all(p["opened"] for p in data["presents"])
