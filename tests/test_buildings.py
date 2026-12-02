"""New buildings are put up by beaver builders over real days, and anyone watching /live sees how far along they are."""
from fastapi.testclient import TestClient

from gino import brain, buildings, db, server, vitals

DAY = buildings.DAY
client = TestClient(server.app)


def test_the_museum_site_starts_once_and_takes_three_real_days():
    buildings.ensure(1000.0)
    buildings.ensure(5000.0)   # a restart doesn't start the clock again
    (b,) = buildings.all_(1000.0 + 1.5 * DAY)
    assert b["key"] == "museum" and b["started"] == 1000.0 and b["opens"] == 1000.0 + 3 * DAY
    assert b["progress"] == 0.5
    assert buildings.all_(1000.0 + 10 * DAY)[0]["progress"] == 1.0
    assert len(db.q("SELECT 1 FROM buildings")) == 1


def test_live_page_shows_the_building_site():
    data = client.get("/api/live").json()
    (b,) = data["buildings"]
    assert b["key"] == "museum" and b["name"] == "Gino's Museum" and 0 <= b["progress"] < 0.01
    assert set(b) == {"key", "name", "started", "opens", "progress"}


def test_gino_hears_how_the_building_is_going_then_that_it_opened():
    buildings.ensure(0.0)
    early = buildings.context_lines(0.2 * DAY)
    assert "beaver builders" in early and "digging" in early and "opens in about 3 days" in early
    assert "about 4 hours" in buildings.context_lines(3 * DAY - 4 * 3600)
    opened = buildings.context_lines(3 * DAY + 3600)
    assert "is finished and open" in opened
    assert buildings.context_lines(6 * DAY) == ""


def test_gino_sees_the_building_work_each_turn():
    assert "Building work in your meadow" in brain.context(vitals.load())
