"""Gino's duck friend: arrives, gets named by Gino, chats, comforts him, pays from his own allowance, stays private."""
import time

from gino import brain, config, db, duck, live, tools, vitals


def body():
    return vitals.load()


def test_duck_arrives_unnamed_and_gino_can_name_him_once():
    s = duck.state()
    assert s["name"] == "" and duck.called() == "the duck"
    assert any("duck landed" in e["text"] for e in db.q("SELECT text FROM events"))
    names = [t["name"] for t in tools.all_tools()]
    assert "name_duck" in names and "talk_to_duck" in names
    assert "doesn't have a name yet" in duck.context_lines()

    out = tools.run("name_duck", {"name": "Pancake", "why": "round and golden"}, body())
    assert "Pancake" in out and duck.name() == "Pancake"
    assert db.q("SELECT 1 FROM memories WHERE text LIKE '%named my duck friend Pancake%' AND importance=5")
    assert "already has a name" in tools.run("name_duck", {"name": "Waddles"}, body())
    assert duck.name() == "Pancake"
    assert "name_duck" not in [t["name"] for t in tools.all_tools()]   # once named, the tool goes away
    assert "Pancake, a mallard duck" in duck.context_lines()


def test_private_name_is_refused():
    duck.state()
    assert "doesn't feel right" in duck.name_him("Raul junior")
    assert duck.name() == ""


def test_gino_talks_and_the_duck_answers_soon():
    duck.state()
    out = tools.run("talk_to_duck", {"text": "Fancy a swim?"}, body())
    assert "answer" in out
    s = duck.state()
    assert s["reply_due"] > time.time()
    assert not duck.due(time.time())  # not yet...
    assert duck.due(s["reply_due"] + 1)  # ...but in a minute or two
    m = duck.think(s["reply_due"] + 1)
    assert m and m["say"]  # the practice duck always answers when spoken to
    talk = duck.recent()
    assert [t["sender"] for t in talk] == ["gino", "duck"]
    assert "Fancy a swim?" in duck.context_lines()


def test_duck_comforts_a_sad_gino_and_cheers_him_up():
    b = body()
    b["emotion"], b["social"] = "lonely", 20
    vitals.save(b)
    duck.state()
    m = duck.apply({"say": "Quack, I'm here.", "activity": "swim", "feeling": "caring"})
    assert m["activity"] == "snuggle"  # a friend who's feeling down comes first
    b = vitals.settle(vitals.load())
    assert b["social"] == 24  # a friend's word helps a little


def test_duck_sleeps_when_gino_sleeps():
    s = duck.state()
    s["next_think"] = 0
    duck.save(s)
    b = body()
    b["asleep_until"] = time.time() + 3600
    vitals.save(b)
    assert not duck.due()
    assert duck.state()["activity"] == "nap_by_gino"


def test_duck_has_his_own_allowance(monkeypatch):
    day = brain.local_now().strftime("%Y-%m-%d")
    db.x("INSERT INTO spend(ts,day,purpose,model,usd) VALUES(?,?,?,?,?)", (time.time(), day, "duck", "claude-haiku-5-5", 0.02))
    db.x("INSERT INTO spend(ts,day,purpose,model,usd) VALUES(?,?,?,?,?)", (time.time(), day, "turn", "claude-opus-5-5", 1.0))
    assert round(brain.spent_today(), 3) == 1.0  # the duck never eats into Gino's thinking money
    assert round(duck.spent_today(), 3) == 0.02
    # with a real brain, an empty allowance means no thought (and no call)
    monkeypatch.setattr(config, "FAKE_BRAIN", False)
    monkeypatch.setattr(config, "DUCK_DAILY_USD", 0.01)
    monkeypatch.setattr(brain, "client", lambda: (_ for _ in ()).throw(AssertionError("should not call")))
    assert duck.think() is None


def test_real_brain_moment_is_recorded(monkeypatch):
    class Block:
        type = "tool_use"
        input = {"say": "That weed was delicious.", "activity": "dabble", "feeling": "Happy", "note": "Gino likes swims"}

    class Usage:
        input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens, server_tool_use = 900, 80, 0, 0, None

    class Resp:
        content, usage, model = [Block()], Usage(), "claude-haiku-5-5"

    seen = {}

    class Msgs:
        def create(self, **kw):
            seen.update(kw)
            return Resp()

    class Client:
        messages = Msgs()

    monkeypatch.setattr(config, "FAKE_BRAIN", False)
    monkeypatch.setattr(brain, "client", lambda: Client())
    duck.state()
    m = duck.think()
    assert m == {"say": "That weed was delicious.", "activity": "dabble", "feeling": "happy"}
    assert seen["model"] == config.DUCK_MODEL and seen["tool_choice"]["name"] == "duck_moment"
    assert "Raul" not in seen["messages"][0]["content"]  # the duck never hears about dad
    assert duck.state()["notes"] == ["Gino likes swims"]
    assert 0 < duck.spent_today() < 0.001


def test_live_page_only_shows_safe_lines():
    duck.state()
    duck.say("gino", "My dad Raul made me a bench")
    duck.say("duck", "Quack! Race you to the pond.")
    live._cache["data"] = None
    d = live.state()["duck"]
    assert d["activity"] and d["doing"]
    texts = [x["text"] for x in d["said"]]
    assert texts == ["Quack! Race you to the pond."]


def test_practice_brain_names_and_chats():
    duck.state()
    b = body()
    b["energy"], b["fullness"] = 90, 90
    vitals.save(b)
    brain.fake_turn(b)
    assert duck.name() == "Pancake"


def test_duck_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "DUCK_ON", False)
    names = [t["name"] for t in tools.all_tools()]
    assert "talk_to_duck" not in names
    assert duck.public_state() is None and duck.context_lines() == ""
