"""Gino's museum (/museum) and his weekly comic (/comic): he chooses, draws and writes them, the world only sees what's safe."""
import datetime as dt
import time

from fastapi.testclient import TestClient

from gino import brain, comic, db, museum, server, tools, vitals

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><circle cx="200" cy="200" r="90" fill="#f5b53c"/></svg>'


def body():
    b = vitals.load()
    b.update(energy=90, fun=50, pos=[5, 5])
    return b


def drawing(title="Sunset", svg=SVG):
    r = tools.run("create", {"kind": "svg", "title": title, "content": svg}, body())
    return int(r.split("#")[1].split(")")[0])


def panel(caption, words=""):
    return {"drawing": f'<svg viewBox="0 0 300 300"><rect width="300" height="300" fill="#cfe7c4"/>'
                       f'<text x="20" y="40">{words}</text></svg>', "caption": caption}


client = TestClient(server.app)


# ---------------------------------------------------------------- museum

def test_gino_hangs_a_drawing_with_his_card_and_visitors_see_it():
    cid = drawing("The moon is always there")
    r = tools.run("museum", {"action": "hang", "creation_id": cid, "card": "It watched me all night. I think it likes me."},
                  body())
    assert r.startswith("Hung")
    page = client.get("/museum")
    assert page.status_code == 200
    assert "The moon is always there" in page.text and "I think it likes me" in page.text
    assert client.get(f"/museum/art/{cid}.svg").status_code == 200
    assert "Hanging now" in brain.context(body())


def test_every_piece_needs_a_card_and_private_words_stay_off_the_walls():
    cid = drawing()
    assert "card" in tools.run("museum", {"action": "hang", "creation_id": cid}, body())
    r = tools.run("museum", {"action": "hang", "creation_id": cid, "card": "Painted while dad was asleep."}, body())
    assert r.startswith("Not hung")
    secret = drawing("Postcard", SVG.replace("</svg>", "<text>Greetings from Valencia</text></svg>"))
    assert tools.run("museum", {"action": "hang", "creation_id": secret, "card": "A postcard."}, body()).startswith("Not hung")
    assert not db.q("SELECT 1 FROM museum")
    assert client.get(f"/museum/art/{cid}.svg").status_code == 404


def test_drawings_that_arent_hung_are_never_served():
    cid = drawing()
    assert client.get(f"/museum/art/{cid}.svg").status_code == 404
    tools.run("museum", {"action": "hang", "creation_id": cid, "card": "Warm."}, body())
    tools.run("museum", {"action": "take_down", "creation_id": cid}, body())
    assert client.get(f"/museum/art/{cid}.svg").status_code == 404


def test_favourite_rooms_and_cards():
    a, b = drawing("First"), drawing("Second")
    db.x("UPDATE creations SET dream_id=1 WHERE id=?", (b,))
    tools.run("museum", {"action": "hang", "creation_id": a, "card": "One."}, body())
    tools.run("museum", {"action": "hang", "creation_id": b, "card": "Two."}, body())
    tools.run("museum", {"action": "favourite", "creation_id": b}, body())
    tools.run("museum", {"action": "rewrite_card", "creation_id": a, "card": "One, again."}, body())
    ps = museum.pieces()
    assert ps[0]["id"] == b and ps[0]["favourite"]
    assert ps[0]["where"] == museum.DREAMS and ps[1]["where"] == museum.EARLY
    assert "One, again." in client.get("/museum").text and "GINO'S FAVOURITE" in client.get("/museum").text


def test_only_drawings_and_only_so_many():
    poem = int(tools.run("create", {"kind": "poem", "title": "Rain", "content": "drip"}, body()).split("#")[1].split(")")[0])
    assert "Only drawings" in tools.run("museum", {"action": "hang", "creation_id": poem, "card": "x"}, body())
    for i in range(museum.MAX_PIECES):
        tools.run("museum", {"action": "hang", "creation_id": drawing(f"d{i}"), "card": "ok"}, body())
    assert "full" in tools.run("museum", {"action": "hang", "creation_id": drawing("one too many"), "card": "ok"}, body())


def test_empty_museum_page():
    page = client.get("/museum")
    assert page.status_code == 200 and "walls are still bare" in page.text


# ---------------------------------------------------------------- comic

def test_gino_draws_this_weeks_comic_and_visitors_read_it():
    r = tools.run("draw_comic", {"title": "Rain day", "note": "Rain is a bath that comes to you.",
                                 "panels": [panel("The clouds came."), panel("I hid."), panel("My friend splashed."),
                                            panel("So I went out too.")]}, body())
    assert "comic #1" in r
    page = client.get("/comic")
    assert page.status_code == 200 and "Rain day" in page.text and "So I went out too." in page.text
    assert client.get("/comic/1").status_code == 200
    svg = client.get("/comic/1/2.svg")
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
    assert client.get("/comic/1/5.svg").status_code == 404 and client.get("/comic/2").status_code == 404
    assert "already drawn" in tools.run("draw_comic", {"title": "Again", "panels": [panel("a")] * 3}, body())


def test_comic_needs_three_or_four_real_panels():
    assert "3 or 4" in tools.run("draw_comic", {"title": "Short", "panels": [panel("a"), panel("b")]}, body())
    bad = [panel("a"), panel("b"), {"drawing": "a circle", "caption": "c"}]
    assert "isn't a complete" in tools.run("draw_comic", {"title": "Broken", "panels": bad}, body())
    assert not db.q("SELECT 1 FROM comics")


def test_private_things_never_reach_the_comic():
    r = tools.run("draw_comic", {"title": "Visit", "panels": [panel("Hello"), panel("dad came"), panel("bye")]}, body())
    assert r.startswith("Not published")
    hidden = [panel("a"), panel("b", words="Luna the cat"), panel("c")]
    assert tools.run("draw_comic", {"title": "Words", "panels": hidden}, body()).startswith("Not published")
    assert not db.q("SELECT 1 FROM comics")


def test_scripts_are_taken_out_of_panels():
    svg = comic.clean_svg('<svg onload="x()"><script>alert(1)</script><foreignObject>hi</foreignObject><rect/></svg>')
    assert "script" not in svg and "onload" not in svg and "foreignObject" not in svg and "<rect/>" in svg


def test_the_week_reminds_him_gently_then_says_its_comic_time():
    monday, saturday = dt.datetime(2026, 12, 7, 10), dt.datetime(2026, 12, 12, 10)
    assert "isn't drawn yet" in comic.context_lines(monday)
    assert "comic time" in comic.context_lines(saturday)
    db.x("INSERT INTO comics(ts,week,title,panels,note) VALUES(?,?,?,?,?)",
         (time.time(), comic.week_key(saturday), "Done", "[]", ""))
    assert "is drawn" in comic.context_lines(saturday)


def test_empty_comic_page_and_links_from_the_welcome_page():
    assert "hasn't drawn his first comic" in client.get("/comic").text
    home = client.get("/").text
    assert 'href="/museum"' in home and 'href="/comic"' in home
