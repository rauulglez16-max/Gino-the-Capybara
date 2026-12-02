"""Gino's museum: a public gallery wall at /museum where Gino hangs the drawings he's proudest of.

He chooses every piece himself with the `museum` tool and writes the little card that hangs next to it, the way a
real museum has a label beside each painting. He can pick one favourite for the middle of the wall, move a piece to
another room, rewrite a card or take a piece down again. Rooms are made for him from his art: his dream paintings,
his invention sketches and one room for each of his art periods (or a room name of his own).

Only what he hangs shows up, and every title, card and drawing goes through the same privacy check as his website
(public.check), both when he hangs it and again every time the page is shown. No extra AI calls: hanging happens
with his own tool during ordinary turns.
"""
import datetime as dt
import html
import re
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response

from . import config, db, public

router = APIRouter()
E = html.escape

MAX_PIECES = 40  # a small museum: he has to choose
MAX_CARD = 400
DREAMS, INVENTIONS, EARLY = "Dream paintings", "Invention sketches", "Early drawings"

def _txt(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def _drawing(cid) -> dict | None:
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        return None
    rows = db.q("SELECT c.id,c.ts,c.kind,c.title,c.filename,c.dream_id,c.invention_id,p.name AS period "
                "FROM creations c LEFT JOIN art_periods p ON p.id=c.period_id WHERE c.id=?", (cid,))
    return rows[0] if rows else None


def room_for(c: dict, own: str = "") -> str:
    """Which room a piece hangs in: the room Gino named, else one that fits what it is."""
    if own:
        return own
    if c.get("dream_id"):
        return DREAMS
    if c.get("invention_id"):
        return INVENTIONS
    return c.get("period") or EARLY


def act(a: dict) -> str:
    """The museum tool: hang, rewrite_card, move, favourite or take_down one of his drawings."""
    action = str(a.get("action") or "hang")
    c = _drawing(a.get("creation_id"))
    if not c:
        return f"You don't have a creation #{a.get('creation_id')}."
    if c["kind"] != "svg":
        return "Only drawings hang in your museum. Poems and stories can go on a page of your website instead."
    hung = db.q("SELECT * FROM museum WHERE creation_id=?", (c["id"],))
    now = time.time()
    if action == "take_down":
        if not hung:
            return f"'{c['title']}' isn't on your walls."
        db.x("DELETE FROM museum WHERE creation_id=?", (c["id"],))
        db.event("museum", f"took '{c['title']}' down from his museum walls")
        return f"Took '{c['title']}' down. It's safe in your creations."
    if action not in ("hang", "rewrite_card", "move", "favourite"):
        return "The museum tool can hang, rewrite_card, move, favourite or take_down a drawing."
    if action != "hang" and not hung:
        return f"'{c['title']}' isn't hanging yet. Hang it first, with a card."
    card = _txt(a.get("card"), MAX_CARD) or (hung[0]["card"] if hung else "")
    room = _txt(a.get("room"), 40) or (hung[0]["room"] if hung else "")
    if not card:
        return ("Every piece in your museum has a little card next to it. Write one: a sentence or two about the "
                "drawing, in your own voice (what it is, why you made it, how it makes you feel).")
    problem = public.check(card, room, public.creation_text(c))
    if problem:
        return "Not hung: anyone can visit your museum. " + problem
    if hung:
        db.x("UPDATE museum SET card=?, room=?, updated=? WHERE creation_id=?", (card, room, now, c["id"]))
    else:
        n = db.q("SELECT COUNT(*) AS n FROM museum")[0]["n"]
        if n >= MAX_PIECES:
            return (f"Your walls are full ({MAX_PIECES} pieces). Take one down first: a good museum chooses "
                    "carefully.")
        db.x("INSERT INTO museum(ts,updated,creation_id,card,room) VALUES(?,?,?,?,?)", (now, now, c["id"], card, room))
    if action == "favourite":
        db.x("UPDATE museum SET favourite=(creation_id=?)", (c["id"],))
        db.event("museum", f"made '{c['title']}' the favourite in his museum")
        return f"'{c['title']}' now hangs in the middle of the main wall, as your favourite."
    where = room_for(c, room)
    if action == "hang" and not hung:
        db.event("museum", f"hung '{c['title']}' in his museum ({where})")
        return f"Hung '{c['title']}' in your museum, in the room '{where}', with your card next to it."
    db.event("museum", f"updated the card for '{c['title']}' in his museum")
    return f"Updated '{c['title']}' in your museum ({where})."


_PIECES = ("SELECT m.creation_id AS id,m.card,m.room,m.favourite,c.ts,c.kind,c.title,c.filename,c.dream_id,"
           "c.invention_id,p.name AS period FROM museum m JOIN creations c ON c.id=m.creation_id "
           "LEFT JOIN art_periods p ON p.id=c.period_id")


def _safe(r: dict) -> bool:
    """Checked again every time it's shown, in case the privacy rules changed since it was hung."""
    path = config.DATA_DIR / "creations" / r["filename"]
    if r["kind"] != "svg" or not path.exists() or public.check(r["card"], r["room"], public.creation_text(r)):
        return False
    if r["period"] and public.check(r["period"]):
        r["period"] = ""
    r["where"] = room_for(r, r["room"])
    if public.check(r["where"]):
        r["where"] = EARLY
    return True


def pieces() -> list[dict]:
    """Everything on the walls that's safe to show the world, favourite first, then newest drawings first."""
    return [r for r in db.q(_PIECES + " ORDER BY m.favourite DESC, c.ts DESC") if _safe(r)]


def context_lines() -> str:
    """What Gino sees about his museum each turn, and a few drawings he hasn't hung yet."""
    rows = db.q("SELECT m.creation_id,m.favourite,c.title FROM museum m JOIN creations c ON c.id=m.creation_id "
                "ORDER BY m.ts DESC")
    out = ["\n## Your museum (anyone can visit it on your website)"]
    if rows:
        fav = next((r["title"] for r in rows if r["favourite"]), "")
        out.append(f"{len(rows)} of {MAX_PIECES} spaces on your walls are filled"
                   + (f"; your favourite in the middle is '{fav}'" if fav else "; no favourite chosen yet") + ".")
        out.append("Hanging now: " + "; ".join(f"#{r['creation_id']} {r['title']}" for r in rows[:8]))
    else:
        out.append("Your walls are empty. When you're proud of a drawing, hang it with the museum tool and write "
                   "the little card that goes next to it.")
    waiting = db.q("SELECT id,title FROM creations WHERE kind='svg' AND id NOT IN (SELECT creation_id FROM museum) "
                   "ORDER BY ts DESC LIMIT 4")
    if waiting:
        out.append("Drawings not on your walls: " + "; ".join(f"#{w['id']} {w['title']}" for w in waiting)
                   + ". Only hang the ones you really love.")
    return "\n".join(out)


# ---------------------------------------------------------------- the public page

SVG_HEADERS = {**public.HEADERS, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}


@router.get("/museum/art/{cid}.svg")
def art(cid: int):
    """A drawing, but only while it hangs in his museum and passes the privacy check."""
    rows = db.q(_PIECES + " WHERE m.creation_id=?", (cid,))
    if not rows or not _safe(rows[0]):
        raise HTTPException(404)
    p = rows[0]
    path = config.DATA_DIR / "creations" / p["filename"]
    return Response(path.read_bytes(), media_type="image/svg+xml", headers=SVG_HEADERS)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "room"


def _date(ts: float) -> str:
    d = dt.datetime.fromtimestamp(ts)
    return f"{d.day} {d:%b %Y}"


FRAMES = ("wood", "white", "gold", "wood", "white")

CSS = """
.wallbox{position:relative;background:var(--wall);border:2px solid var(--line);border-radius:22px;padding:34px 28px 0;
  box-shadow:6px 6px 0 var(--shade);overflow:hidden;transition:background-color .6s}
.wallbox::after{content:"";display:block;height:46px;margin:24px -28px 0;background:linear-gradient(var(--floor1),var(--floor2));
  border-top:2px solid var(--line)}
.rooms{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 6px}
.rooms a{background:var(--paper);border:2px solid var(--line);border-radius:999px;padding:5px 14px;
  font:600 14px system-ui,sans-serif;color:var(--ink);text-decoration:none;box-shadow:2px 2px 0 var(--shade)}
.rooms a:hover{background:var(--accent);color:var(--accent-ink)}
.room{margin-top:30px}.room:first-of-type{margin-top:10px}
.room h2{font-size:30px;margin:0 0 4px}
.room .sub{margin:0 0 6px}
.hang{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,230px));justify-content:center;gap:44px 40px;align-items:start;padding:28px 4px 4px}
.piece{position:relative;text-align:center;margin:0}
.piece::before{content:"";position:absolute;left:50%;top:-34px;width:130px;height:110px;transform:translateX(-50%);
  background:radial-gradient(ellipse at top,var(--lamp),transparent 70%);pointer-events:none}
.hang.main{grid-template-columns:minmax(0,520px);justify-content:center}
.piece .pframe{display:block;background:#6b4a2c;padding:10px;box-shadow:0 12px 22px rgba(30,20,10,.32),inset 0 0 0 3px #8a643f;
  transform:rotate(var(--r,0deg));transition:transform .25s}
.piece .pframe:hover{transform:rotate(0) scale(1.02)}
.piece .pframe.white{background:#f5efe3;box-shadow:0 12px 22px rgba(30,20,10,.25),inset 0 0 0 3px #fff}
.piece .pframe.gold{background:#c9a14a;box-shadow:0 12px 22px rgba(30,20,10,.32),inset 0 0 0 3px #e2c27a}
.piece .mat{display:block;background:#fffaf0;padding:12px}
.piece img{display:block;width:100%;aspect-ratio:1;object-fit:contain;background:#fff}
.piece .ribbon{position:absolute;top:-13px;left:50%;transform:translateX(-50%);z-index:2;background:var(--accent);
  color:var(--accent-ink);font:700 11px system-ui,sans-serif;letter-spacing:.08em;padding:4px 12px;border-radius:4px;white-space:nowrap}
.label{display:block;margin:16px auto 0;width:92%;text-align:left;background:#fffdf7;color:#3a2a1c;border:1px solid #d9c7a4;
  padding:9px 12px;box-shadow:0 2px 4px rgba(0,0,0,.1)}
.label b{display:block;font:700 15px/1.25 Fraunces,Georgia,serif}
.label i{display:block;font:12px/1.35 system-ui,sans-serif;font-style:normal;color:#76624c;margin:2px 0 5px}
.label p{margin:0;font-size:20px;line-height:1.08}
.piece.fav .label{width:86%}
.emptywall{padding:40px 10px 20px;text-align:center}
.emptywall .bubble{display:inline-block;background:var(--paper);border:2px solid var(--line);border-radius:22px;padding:14px 22px;
  box-shadow:5px 5px 0 var(--shade);font-size:26px;transform:rotate(-1.5deg)}
:root{--wall:#ecdfc6;--floor1:#a57a4d;--floor2:#8b6239;--lamp:rgba(255,240,200,.8)}
:root[data-theme=dark]{--wall:#2a2f45;--floor1:#4a3524;--floor2:#3a2a1c;--lamp:rgba(255,226,160,.22)}
@media (max-width:540px){.wallbox{padding:24px 16px 0}.wallbox::after{margin:20px -16px 0}
  .hang{grid-template-columns:repeat(2,minmax(0,1fr));gap:34px 14px}.hang.main{grid-template-columns:minmax(0,340px)}
  .piece .pframe{padding:6px}.piece .mat{padding:6px}.label{width:100%;padding:7px 8px}.label p{font-size:17px}}
"""


def _piece(p: dict, i: int) -> str:
    fav = bool(p["favourite"])
    frame = "gold" if fav else FRAMES[p["id"] % len(FRAMES)]
    tilt = ("-.8deg", ".6deg", "-.3deg", ".9deg")[p["id"] % 4]
    what = "dream painting" if p["dream_id"] else ("invention sketch" if p["invention_id"] else (p["period"] or "drawing"))
    return (f'<figure class="piece{" fav" if fav else ""} rv" data-d="{(i % 4) * 80}">'
            + ('<div class="ribbon">GINO\'S FAVOURITE</div>' if fav else "")
            + f'<a class="pframe {frame}" style="--r:{tilt}" href="/museum/art/{p["id"]}.svg">'
            f'<span class="mat"><img src="/museum/art/{p["id"]}.svg" alt="{E(p["title"])}" loading="lazy"></span></a>'
            f'<figcaption class="label"><b>{E(p["title"])}</b><i>{_date(p["ts"])} · {E(what)}</i>'
            f'<p class="hand">“{E(p["card"])}”</p></figcaption></figure>')


def page() -> str:
    from .comic import shell  # the picture-book page shared with his comic
    ps = pieces()
    rooms: dict[str, list[dict]] = {}
    fav = [p for p in ps if p["favourite"]]
    for p in ps:
        if not p["favourite"]:
            rooms.setdefault(p["where"], []).append(p)
    n_rooms = len(rooms) + (1 if fav else 0)
    chips = [f'<span class="chip"><b>{len(ps)}</b> {"piece" if len(ps) == 1 else "pieces"} on the walls</span>',
             f'<span class="chip"><b>{n_rooms}</b> {"room" if n_rooms == 1 else "rooms"}</span>',
             '<span class="chip">free entry, <b>always open</b></span>']
    if not ps:
        main = ('<div class="wallbox"><div class="emptywall"><div class="bubble hand">The walls are still bare. Gino '
                'hasn\'t picked his first piece yet… come back soon!</div></div></div>')
    else:
        main = ['<div class="wallbox">']
        if len(rooms) > 1:
            main.append('<nav class="rooms" aria-label="Rooms">' + "".join(
                f'<a href="#{_slug(r)}">{E(r)}</a>' for r in rooms) + "</nav>")
        if fav:
            main.append('<section class="room" id="main-hall"><h2>Main hall</h2><p class="sub">Gino\'s favourite '
                        f'piece right now.</p><div class="hang main">{_piece(fav[0], 0)}</div></section>')
        for name, its in rooms.items():
            body = "".join(_piece(p, i) for i, p in enumerate(its))
            main.append(f'<section class="room" id="{_slug(name)}"><h2>{E(name)}</h2><div class="hang">{body}</div></section>')
        main.append("</div>")
        main = "".join(main)
    return shell(
        title="Gino's Museum",
        desc="The gallery of Gino the Capybara: the drawings and dream paintings he's proudest of, each with a "
             "little card he wrote himself.",
        hello="open every day · free entry ✿", h1="Gino's Museum",
        lead="Gino chooses every piece on these walls himself and writes the little card that hangs beside it. "
             "Some are dreams he painted the morning after, some are sketches of things he wants to invent.",
        chips="".join(chips), main=main, css=CSS, current="/museum")


@router.get("/museum", response_class=HTMLResponse)
def museum_page():
    from .welcome import HEADERS
    return HTMLResponse(page(), headers=HEADERS)
