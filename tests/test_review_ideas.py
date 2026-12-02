"""Ideas from Gino's November review: variety, #tags on Bluesky, and his advent tradition."""
import datetime as dt
import time

from gino import advent, brain, config, continuity, db, live, social, tools, vitals

DAY = 86400


def remember(text, tags, days_ago):
    db.x("INSERT INTO memories(ts,text,importance,tags) VALUES(?,?,?,?)",
         (time.time() - days_ago * DAY, text, 3, tags))


# ---------------------------------------------------------------- a gentle nudge toward something new

def test_a_week_full_of_one_theme_gets_a_gentle_nudge():
    for i in range(9):
        remember(f"Looked at Saturn again #{i}", "Saturn, rings" if i % 2 else "Saturn's rings, astronomy", i * 0.7)
    remember("Ate a carrot", "food", 1)
    th = continuity.week_theme()
    assert th and "saturn" in th["words"] and th["days"] >= 3
    text = brain.context(vitals.load())
    assert "A gentle thought about variety" in text and "saturn" in text
    assert "only a nudge: you choose" in text


def test_a_varied_week_gets_no_nudge():
    for i, tag in enumerate(["moss", "poems", "Saturn", "cooking", "duck races", "clouds", "maps", "music", "bugs"]):
        remember(f"Did something with {tag}", tag, i * 0.7)
    assert continuity.week_theme() is None
    assert "variety" not in continuity.variety_lines()


def test_everyday_life_is_never_too_much_of_one_thing():
    for i in range(10):
        remember("Swam with my duck friend", "duck, pond, dad", i * 0.6)
    assert continuity.week_theme() is None


# ---------------------------------------------------------------- #tags on Bluesky

def test_posts_without_tags_get_capybara_and_a_fitting_one():
    assert social.with_tags("I painted the sunset over my pond today.").endswith("#capybara #AIart")
    assert social.with_tags("Had the strangest dream about clouds.").endswith("#capybara #dreams")
    assert social.with_tags("Just sitting here.").endswith("\n\n#capybara")


def test_his_own_tags_are_kept_and_too_many_are_refused():
    mine = "Moss is soft #nature"
    assert social.with_tags(mine) == mine
    assert "Too many" in social.problem("hi #a1 #b2 #c3 #d4")
    assert social.problem("A calm day #capybara #cozy") is None


def test_tags_never_push_a_post_over_the_limit():
    long = "x" * (social.MAX_CHARS - 5)
    assert social.with_tags(long) == long
    nearly = "y" * (social.MAX_CHARS - 12)
    assert len(social.with_tags(nearly + " painting")) <= social.MAX_CHARS


def test_tags_are_clickable_and_links_stay_links(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_URL", "https://example.org")
    text = "My new page https://example.org/blog#top 🌙 #capybara #AIart"
    f = social._facets(text)
    kinds = [x["features"][0]["$type"].split("#")[1] for x in f]
    assert kinds == ["link", "tag", "tag"]
    raw = text.encode()
    tag = f[1]["index"]
    assert raw[tag["byteStart"]:tag["byteEnd"]].decode() == "#capybara"
    assert f[2]["features"][0]["tag"] == "AIart"


# ---------------------------------------------------------------- advent

def dec(day, hour=12):
    return dt.datetime(2026, 12, day, hour, 0)


def test_advent_is_only_in_december_up_to_christmas():
    assert advent.active(dec(1)) and advent.active(dec(25))
    assert not advent.active(dec(26)) and not advent.active(dt.datetime(2026, 11, 30, 12))


def test_one_thing_a_day_and_the_row_grows():
    assert advent.add("candle", "for the dark evenings", dec(2)).startswith("You added")
    assert "already" in advent.add("bauble", "", dec(2))
    assert advent.add("rocket", "", dec(3)).startswith("Pick one of")
    assert advent.add("bauble", "", dec(3)).startswith("You added")
    row = advent.public_state(dec(3))
    assert [(i["day"], i["kind"]) for i in row] == [(2, "candle"), (3, "bauble")]
    assert row[0]["note"] == "for the dark evenings"
    assert advent.public_state(dt.datetime(2027, 1, 5, 12)) == row      # still up until the 6th of January
    assert advent.public_state(dt.datetime(2027, 1, 7, 12)) == []        # then packed away
    assert "Christmas day" in advent.add("star", "", dec(25))


def test_private_notes_are_refused():
    assert advent.add("present", "for Raul", dec(4)).startswith("Not added")
    assert advent.today(dec(4)) is None


def test_habit_fills_a_forgotten_day_in_the_evening():
    assert not advent.catch_up(dec(5, 15))      # still time for him to do it himself
    assert advent.catch_up(dec(5, 21))
    assert advent.today(dec(5, 21))["by"] == "habit"
    assert not advent.catch_up(dec(5, 22))      # only one a day


def test_advent_tool_and_context_only_in_advent(monkeypatch):
    monkeypatch.setattr(brain, "local_now", lambda: dec(6, 10))
    assert "advent_add" in [t["name"] for t in tools.all_tools()]
    assert "Your advent tradition" in brain.context(vitals.load())
    body = vitals.load()
    assert tools.run("advent_add", {"kind": "wreath"}, body).startswith("You added")
    assert live.build()["advent"][0]["kind"] == "wreath"
    monkeypatch.setattr(brain, "local_now", lambda: dt.datetime(2026, 11, 20, 10))
    assert "advent_add" not in [t["name"] for t in tools.all_tools()]
    assert "advent tradition" not in brain.context(vitals.load())
