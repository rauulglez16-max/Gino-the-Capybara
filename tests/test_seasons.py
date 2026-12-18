import datetime as dt

from gino import config, vitals


def d(m, day):
    return dt.datetime(2026, m, day, 12, 0)


def test_looks_follow_the_calendar(monkeypatch):
    monkeypatch.setattr(config, "HEMISPHERE", "north")
    assert vitals.look(d(12, 1)) == "christmas"
    assert vitals.look(d(1, 6)) == "christmas"
    assert vitals.look(d(1, 7)) == "winter"
    assert vitals.look(d(3, 15)) == "spring"
    assert vitals.look(d(4, 10)) == "sakura"
    assert vitals.look(d(7, 1)) == "summer"
    assert vitals.look(d(10, 31)) == "autumn"
    assert vitals.look(d(11, 30)) == "autumn"


def test_south_gets_blossom_in_october(monkeypatch):
    monkeypatch.setattr(config, "HEMISPHERE", "south")
    assert vitals.look(d(10, 5)) == "sakura"
    assert vitals.look(d(4, 5)) == "autumn"
    assert vitals.look(d(12, 20)) == "christmas"


def test_weather_carries_the_look(monkeypatch):
    monkeypatch.setattr(config, "HEMISPHERE", "north")
    w = vitals.weather(d(12, 24))
    assert w["look"] == "christmas" and "Christmas" in w["text"]
    assert vitals.weather(d(7, 1))["look"] == "summer"


def test_birthday_is_the_day_he_was_created():
    born = d(11, 15).timestamp()
    assert vitals.party(dt.datetime(2026, 11, 15, 12), born) is None   # the day he was created is not a birthday yet
    assert vitals.party(dt.datetime(2027, 11, 15, 9), born) == {"kind": "birthday", "years": 1}
    assert vitals.party(dt.datetime(2029, 11, 15, 23), born) == {"kind": "birthday", "years": 3}
    assert vitals.party(dt.datetime(2027, 11, 16, 9), born) is None


def test_hundredth_day():
    born = d(11, 15).timestamp()
    assert vitals.party(dt.datetime(2027, 2, 22, 10), born) == {"kind": "100days", "days": 100}
    assert vitals.party(dt.datetime(2027, 2, 21, 10), born) is None


def test_leap_day_birthday_kept_on_28_february():
    born = dt.datetime(2028, 2, 29, 12).timestamp()
    assert vitals.party(dt.datetime(2029, 2, 28, 12), born)["kind"] == "birthday"
    assert vitals.party(dt.datetime(2032, 2, 29, 12), born)["years"] == 4


def test_weather_mentions_the_party(monkeypatch):
    monkeypatch.setattr(config, "HEMISPHERE", "north")
    w = vitals.weather(dt.datetime(2027, 11, 15, 12), born=d(11, 15).timestamp())
    assert w["party"]["kind"] == "birthday" and "birthday" in w["text"]
    assert "party" not in vitals.weather(dt.datetime(2027, 11, 20, 12), born=d(11, 15).timestamp())


def test_brain_knows_its_birthday():
    from gino import brain
    assert "birthday" in brain._big_day(dt.datetime(2027, 11, 15, 12), {"born": d(11, 15).timestamp()})
    assert brain._big_day(dt.datetime(2027, 11, 14, 12), {"born": d(11, 15).timestamp()}) == ""
