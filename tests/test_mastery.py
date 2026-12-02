"""When Gino masters something, his learning goal for it is reached and he picks new skills to train for next."""
import time

from gino import brain, db, inside, mastery, tools, vitals


def _master(topic="drawing", days=15, per_day=2):
    for d in range(days):
        for _ in range(per_day):
            db.x("INSERT INTO memories(ts,text,importance,tags) VALUES(?,?,?,?)",
                 (time.time() - (d + 0.1) * 86400, "I drew the pond again", 3, topic))


def _goal(title):
    return tools.run("set_goal", {"title": title, "why": "I want to"}, vitals.load())


def test_mastering_an_interest_closes_its_learning_goal_and_asks_whats_next():
    _goal("Learn to draw")
    _goal("Learn to swim faster")  # a different craft: stays open
    _goal("Draw a big mural")  # not a learning goal: stays open
    assert mastery.check() == []  # nothing mastered yet
    _master()
    new = mastery.check()
    assert [t["name"] for t in new] == ["drawing"]
    goals = {g["title"]: g["status"] for g in db.q("SELECT title,status FROM goals")}
    assert goals == {"Learn to draw": "done", "Learn to swim faster": "active", "Draw a big mural": "active"}
    ctx = brain.context(vitals.load(), turn=True)
    assert "You've mastered something" in ctx and "drawing" in ctx and "suggest_next_skills" in ctx
    assert mastery.check() == []  # only noticed once


def test_his_picks_go_on_his_list_and_on_the_mind_page():
    _master()
    mastery.check()
    body = vitals.load()
    assert "at least 2" in tools.run("suggest_next_skills", {"mastered": "drawing", "skills": [{"skill": "x"}]}, body)
    out = tools.run("suggest_next_skills", {"mastered": "drawing", "skills": [
        {"skill": "Painting with watercolours", "why": "Colours that bleed like a sunset"},
        {"skill": "Carving little wooden ducks", "why": "So my friend has a twin"}]}, body)
    assert "set_goal" in out
    m = mastery.load()
    assert m["waiting"] == [] and m["paths"][0]["skills"][0]["skill"] == "Painting with watercolours"
    ctx = mastery.context_lines()
    assert "You've mastered something" not in ctx and "Carving little wooden ducks" in ctx
    html = inside.page()
    assert "What he wants to learn next" in html and "Painting with watercolours" in html
    assert inside.glow()["wants"] == 1.0


def test_page_shows_a_mastery_he_is_still_thinking_about_and_hides_private_words():
    _master()
    mastery.check()
    assert "Thinking about what to learn next" in inside.page()
    tools.run("suggest_next_skills", {"mastered": "drawing", "skills": [
        {"skill": "Drawing Raul", "why": "for my dad"}, {"skill": "Sculpting clay", "why": "Mud is fun"}]},
        vitals.load())
    html = inside.page()
    assert "Sculpting clay" in html and "Raul" not in html and "for my dad" not in html


def test_mastering_a_skill_counts_too():
    goes = {"forage": 40}
    db.put("mind_glow", {"parts": {}, "goes": goes})
    _goal("Get better at foraging")
    new = mastery.check()
    assert any(t["key"] == "skill:foraging" for t in new)
    assert db.q("SELECT status FROM goals")[0]["status"] == "done"
    assert {s["label"]: s["word"] for s in inside.practice()}["Foraging"] == "mastered 🏅"


def test_practice_brain_picks_next_skills():
    _master()
    body = vitals.load()
    body.update(energy=90, fullness=90)
    vitals.save(body)
    mastery.check()
    brain.fake_turn(vitals.load())
    m = mastery.load()
    assert m["waiting"] == [] and len(m["paths"][0]["skills"]) == 2
