"""Christmas Day in Gino's meadow: presents under his tree, a present he makes for dad, and a Christmas video.

From mid-December his turns count down to Christmas. Wrapped presents wait under his tree with his name on them:
two from Father Christmas, one from his duck friend (if he has one) and one from dad, if dad wraps one on his private
page (he types what's inside). No peeking: they only open from Christmas morning, with his open_present tool, one at a
time, and each one he unwraps becomes a real thing in his 3D world with a little story. He can also make dad a present
himself (anything he made: a drawing, a poem, a song...) and wrap it with wrap_gift_for_dad. Dad sees it wrapped on his
private page and can only open it on Christmas Day. On Christmas morning his morning video is a Christmas special
(clips.py, kind 'christmas'): him opening his presents.

Nothing here costs money: it all happens with his own tools in ordinary turns. Stored in the kv table, one entry per
Christmas ("christmas-2026").
"""
import datetime as dt
import random
import re
import time

from . import db, keepsakes, public

SHOW_FROM = (12, 14)   # his turns start counting down to Christmas
DAY = (12, 25)
LAST = (1, 6)          # presents he hasn't opened yet can still be opened until Twelfth Night

# Father Christmas's presents (called Santa in public: the privacy filter keeps family words like "father" off his site): things that fit his meadow (each one a real 3D shape there).
# (name, emoji, 3D kind, colour, what the parcel is like before it's opened)
SANTA = [
    ("little telescope", "🔭", "telescope", "", "a long, heavy parcel"),
    ("toy piano", "🎹", "piano", "#c8202a", "a wide box that plinks when it's shaken"),
    ("star lantern", "🏮", "lamp", "#f2c14e", "a light box that glows a little at the seams"),
    ("tree swing", "🌳", "swing", "", "a parcel with two ropes poking out"),
    ("cosy hammock", "🌴", "hammock", "#c8202a", "a soft, squishy parcel"),
    ("painting easel", "🎨", "easel", "", "a flat parcel that smells of paint"),
    ("shelf of storybooks", "📚", "bookshelf", "", "a heavy, square parcel"),
    ("red letterbox", "📬", "mailbox", "#c8202a", "a parcel that goes clunk"),
    ("little rowing boat", "⛵", "boat", "#3f8fd0", "an enormous parcel shaped like a banana"),
    ("garden bench", "🪑", "bench", "#2f8f4e", "a long, flat, heavy parcel"),
]
DUCK = [
    ("shiny pond pebble", "🪨", "rock", "#9fb4c8", 0.5, "a tiny parcel, wrapped a bit badly, with a feather on top"),
    ("sprig of holly", "🌿", "bush", "#2f8f4e", 0.6, "a small, prickly parcel tied with pond weed"),
    ("pine cone star", "⭐", "", "", 0.7, "a little lumpy parcel that smells of the forest"),
]
PAPER = [("#d62f2f", "#f2c14e"), ("#2f6fd6", "#f5f5f5"), ("#2f8f4e", "#d62f2f"), ("#9b3fb8", "#f2c14e"),
         ("#f27ca0", "#ffffff")]
FROM = {"santa": "Father Christmas", "duck": "your duck friend", "dad": "dad"}
PUBLIC_FROM = {"santa": "From Santa 🎅", "duck": "From his duck friend 🦆",
               "dad": "From someone who loves him 💝"}


def _now(now: dt.datetime | None = None) -> dt.datetime:
    if now is not None:
        return now
    from .brain import local_now  # late import: brain imports this module
    return local_now()


def year_of(now: dt.datetime | None = None) -> int:
    """Which Christmas this is (the first days of January still belong to last year's)."""
    now = _now(now)
    return now.year - 1 if (now.month, now.day) <= LAST else now.year


def season(now: dt.datetime | None = None) -> str:
    """'' (not Christmas time), 'coming' (mid-December to Christmas Eve), 'day' (Christmas Day) or 'after'."""
    md = (_now(now).month, _now(now).day)
    if md == DAY:
        return "day"
    if SHOW_FROM <= md < DAY:
        return "coming"
    if md > DAY or md <= LAST:
        return "after"
    return ""


def can_open(now: dt.datetime | None = None) -> bool:
    return season(now) in ("day", "after")


def days_to_go(now: dt.datetime | None = None) -> int:
    now = _now(now)
    return (dt.date(now.year, *DAY) - now.date()).days


def _key(year: int) -> str:
    return f"christmas-{year}"


def load(now: dt.datetime | None = None) -> dict:
    """This Christmas: the presents under his tree (chosen once, the first time anyone looks) and his gift for dad."""
    year = year_of(now)
    data = db.get(_key(year))
    if not data:
        data = {"year": year, "presents": _choose(year), "gift": None, "video": False}
        db.put(_key(year), data)
    _duck_present(data)
    return data


def save(data: dict) -> None:
    db.put(_key(data["year"]), data)


def _present(frm: str, name: str, emoji: str, kind: str, color: str, size: float, hint: str, i: int) -> dict:
    paper, ribbon = PAPER[i % len(PAPER)]
    return {"from": frm, "name": name, "emoji": emoji, "kind": kind, "color": color, "size": size, "hint": hint,
            "paper": paper, "ribbon": ribbon, "opened": None, "reaction": "", "item_id": None}


def _choose(year: int) -> list[dict]:
    """Two presents from Father Christmas: things he hasn't got yet (the same two all season)."""
    have = {r["kind"] for r in db.q("SELECT kind FROM habitat")}
    rng = random.Random(f"gino-christmas-{year}")
    pool = [g for g in SANTA if g[2] not in have] or list(SANTA)
    rng.shuffle(pool)
    return [_present("santa", n, e, k, c, 1.0, h, i) for i, (n, e, k, c, h) in enumerate(pool[:2])]


def _duck_present(data: dict) -> None:
    """His duck friend wraps something small too (once Gino has a duck)."""
    from . import duck
    if not duck.enabled() or any(p["from"] == "duck" for p in data["presents"]):
        return
    n, e, k, c, s, h = random.Random(f"duck-{data['year']}").choice(DUCK)
    data["presents"].append(_present("duck", n, e, k, c, s, h, 2))
    save(data)


def _clean(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def dad_wraps(what: str, emoji: str = "", now: dt.datetime | None = None) -> str:
    """Dad puts a present for Gino under the tree (he types what's inside). He can change it until Gino opens it."""
    what = _clean(what, 60).strip(" .")
    if not what:
        return "Say what's inside the present."
    if not season(now):
        return "The presents go under his tree from mid-December."
    emoji = emoji if emoji and len(emoji) <= 8 and not re.search(r"[\w<>&\"']", emoji) else "🎁"
    data = load(now)
    mine = next((p for p in data["presents"] if p["from"] == "dad"), None)
    if mine and mine["opened"]:
        return "Gino has already opened your present."
    name = re.sub(r"^(an?|the|some)\s+", "", what, flags=re.I)
    if mine:
        mine.update(name=name, emoji=emoji)
    else:
        data["presents"].append(_present("dad", name, emoji, "", "", 1.0, "a parcel with a label in your dad's "
                                         "handwriting", 3))
        db.event("gift", "Dad put a present for Gino under the Christmas tree.")
    save(data)
    return "Your present is under Gino's tree. He'll open it on Christmas morning."


# ---------------------------------------------------------------- Gino's tools

TOOLS = [
    {"name": "open_present", "description": "Open one of the Christmas presents under your tree (only from Christmas "
     "morning). Unwrap them one at a time and enjoy each one. Whatever is inside appears in your 3D world. Then say "
     "how you feel about it in 'reaction', in your own words.",
     "input_schema": {"type": "object", "properties": {
         "number": {"type": "integer", "description": "Which present (its number in the Christmas list)"},
         "reaction": {"type": "string", "description": "What you think and feel about it, in a sentence or two"}},
         "required": ["number"]}},
    {"name": "wrap_gift_for_dad", "description": "Wrap a Christmas present for dad: something you made yourself (a "
     "drawing, poem, song, story...). Make it first with create, then wrap it here with a little note for the gift "
     "tag. It waits wrapped on his page and he can only open it on Christmas Day. Wrapping again swaps it for "
     "another one (until he opens it).",
     "input_schema": {"type": "object", "properties": {
         "creation_id": {"type": "integer", "description": "The creation you're giving him"},
         "note": {"type": "string", "description": "What you write on the gift tag"}},
         "required": ["creation_id", "note"]}},
]


def tools(now: dt.datetime | None = None) -> list[dict]:
    return TOOLS if season(now) else []


def open_present(body: dict, a: dict, now: dt.datetime | None = None) -> str:
    if not season(now):
        return "It isn't Christmas time."
    if not can_open(now):
        return (f"No peeking! Christmas is in {days_to_go(now)} day{'s' if days_to_go(now) != 1 else ''}. "
                "The waiting is part of the fun.")
    data = load(now)
    try:
        n = int(a.get("number") or 0)
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= len(data["presents"]):
        return f"There are {len(data['presents'])} presents under your tree: pick a number from 1 to {len(data['presents'])}."
    p = data["presents"][n - 1]
    reaction = _clean(a.get("reaction"), 600)
    if p["opened"]:
        if reaction:
            p["reaction"] = reaction
            save(data)
            return "Noted how you feel about it."
        return f"You already opened that one: a {p['name']} {p['emoji']}."
    ts = time.time()
    p["opened"], p["reaction"] = ts, reaction
    pos = body.get("pos") or [7, 5]
    placed = keepsakes.place(p["name"], p["emoji"], int(pos[0]), int(pos[1]), kind=p["kind"], color=p["color"],
                             size=p["size"], description=f"A Christmas present ({FROM[p['from']]})"[:300]
                             if p["from"] != "dad" else "A Christmas present",
                             story=f"A Christmas present Gino unwrapped on {keepsakes.when(ts)}.",
                             origin=f"christmas:{data['year']}:{n}")
    where = ""
    if placed:
        p["item_id"] = placed[0]
        where = f" It's in your meadow now, at ({placed[1]},{placed[2]})."
    save(data)
    body["fun"] = min(100.0, body.get("fun", 50) + 10)
    body["comfort"] = min(100.0, body.get("comfort", 50) + 4)
    if p["from"] == "dad":
        body["social"] = min(100.0, body.get("social", 50) + 10)
    body["activity"] = "opening his Christmas presents"
    db.event("gift", f"opened a Christmas present: a {p['name']} {p['emoji']}")
    db.x("INSERT INTO memories(ts,text,importance,tags) VALUES(?,?,?,?)",
         (ts, f"Christmas {data['year']}: I opened a present from {FROM[p['from']]}. It was a {p['name']} "
              f"{p['emoji']}." + (f" {reaction}" if reaction else ""), 4, "christmas"))
    left = sum(1 for q in data["presents"] if not q["opened"])
    return (f"You tear off the paper... it's a {p['name']} {p['emoji']}! From {FROM[p['from']]}.{where} "
            + (f"{left} more to open." if left else "That was the last one under the tree.")
            + ("" if reaction else " How do you feel about it? (open_present again with a reaction)"))


def wrap_gift(body: dict, a: dict, now: dt.datetime | None = None) -> str:
    if not season(now):
        return "It isn't Christmas time."
    data = load(now)
    g = data.get("gift")
    if g and g.get("opened"):
        return "Dad already opened your present."
    try:
        cid = int(a.get("creation_id") or 0)
    except (TypeError, ValueError):
        cid = 0
    rows = db.q("SELECT id,kind,title FROM creations WHERE id=?", (cid,))
    if not rows:
        return f"You don't have a creation #{cid}. Make something first (create), then wrap it."
    note = _clean(a.get("note"), 500)
    data["gift"] = {"creation_id": cid, "title": rows[0]["title"], "kind": rows[0]["kind"], "note": note,
                    "ts": time.time(), "opened": None}
    save(data)
    body["activity"] = "wrapping a Christmas present for dad"
    body["fun"] = min(100.0, body.get("fun", 50) + 5)
    db.event("gift", f"wrapped a Christmas present for dad ({'swapped' if g else 'new'}).")
    when = "He can open it right away." if can_open(now) else "He'll open it on Christmas Day."
    return f"Wrapped! '{rows[0]['title']}' is under the tree for dad, with your note on the tag. {when}"


def dad_opens(now: dt.datetime | None = None) -> dict | None:
    """Dad unwraps Gino's present (only from Christmas Day). Returns the present, or None if he can't yet."""
    if not can_open(now):
        return None
    data = load(now)
    g = data.get("gift")
    if not g:
        return None
    if not g.get("opened"):
        g["opened"] = time.time()
        save(data)
        db.event("gift", "Dad opened the Christmas present Gino made him.")
    return g


# ---------------------------------------------------------------- what Gino knows in his turn

def _list(data: dict, now: dt.datetime | None) -> list[str]:
    out = []
    for i, p in enumerate(data["presents"], 1):
        if p["opened"]:
            out.append(f"- #{i} from {FROM[p['from']]}: opened, a {p['name']} {p['emoji']}"
                       + (f" (you said: {p['reaction'][:120]})" if p["reaction"] else " (you haven't said how you feel)"))
        elif can_open(now):
            out.append(f"- #{i} from {FROM[p['from']]}: {p['hint']}. Not opened yet!")
        else:
            out.append(f"- #{i} from {FROM[p['from']]}: {p['hint']}")
    return out


def context_lines(now: dt.datetime | None = None, turn: bool = True) -> str:
    s = season(now)
    if not s:
        return ""
    data = load(now)
    unopened = [p for p in data["presents"] if not p["opened"]]
    if s == "after" and not unopened and (data.get("gift") or {}).get("opened"):
        return ""
    lines = []
    if s == "coming":
        n = days_to_go(now)
        lines.append("## Christmas is coming 🎄\n" + ("Tomorrow is Christmas Day!" if n == 1 else
                     f"Christmas Day is in {n} days (25 December).")
                     + f" {len(data['presents'])} presents are waiting under your Christmas tree with your name on "
                     "them. No peeking: they only open on Christmas morning.")
    elif s == "day":
        lines.append("## It's Christmas Day! 🎄\n" + (
            "Your presents are waiting under your tree. Open them one at a time with open_present, and say how you "
            "feel about each one." if unopened else "You've opened all your presents."))
    else:
        lines.append("## Christmas 🎄\n" + ("Some of your presents are still wrapped under the tree "
                                            "(open_present)." if unopened else "Christmas has been and gone."))
    lines += _list(data, now)
    g = data.get("gift")
    if g and g.get("opened"):
        lines.append(f"Your present for dad, '{g['title']}', was opened by him.")
    elif g:
        lines.append(f"Your present for dad, '{g['title']}', is wrapped and waiting"
                     + (" (he can open it now)." if can_open(now) else " for Christmas Day."))
    elif turn and s != "after":
        lines.append("Would you like to give dad a Christmas present? Anything you make yourself: a drawing, a poem, a "
                     "song, a story. Make it with create, then wrap it with wrap_gift_for_dad and a note for the tag."
                     " Only if you want to.")
    return "\n" + "\n".join(lines)


# ---------------------------------------------------------------- for visitors and for dad

def public_story(origin: str, item: dict) -> str:
    """The story of an unwrapped present for /live: when he opened it, and his words if they're fine to share."""
    try:
        _, year, n = origin.split(":")
        p = db.get(_key(int(year)), {})["presents"][int(n) - 1]
    except (ValueError, KeyError, IndexError, TypeError):
        return keepsakes.PRIVATE_STORY
    out = f"A Christmas present Gino unwrapped on {keepsakes.when(p['opened'] or item.get('ts') or time.time())}."
    if p["from"] != "dad":
        out += " " + PUBLIC_FROM[p["from"]].rsplit(" ", 1)[0] + "."
    if p["reaction"] and not public.check(p["reaction"]):
        out += f" He said: “{p['reaction']}”"
    return out[:900]


def for_dad(now: dt.datetime | None = None) -> dict:
    """What dad's private page shows: the countdown, the presents under the tree and Gino's present for him."""
    s = season(now)
    if not s:
        return {"season": ""}
    data = load(now)
    g = data.get("gift")
    gift = None
    if g:
        gift = {"wrapped": True, "ts": g["ts"], "opened": g.get("opened"), "can_open": can_open(now)}
        if g.get("opened"):
            fn = db.q("SELECT filename FROM creations WHERE id=?", (g["creation_id"],))
            gift.update(title=g["title"], kind=g["kind"], note=g["note"],
                        filename=fn[0]["filename"] if fn else "")
    return {
        "season": s, "days": days_to_go(now) if s == "coming" else 0, "year": data["year"],
        "presents": [{"from": p["from"], "who": FROM[p["from"]].replace("your duck friend", "his duck friend"),
                      "paper": p["paper"], "ribbon": p["ribbon"], "opened": p["opened"],
                      # a surprise for dad too, until Gino opens it (except dad's own present)
                      **({"name": p["name"], "emoji": p["emoji"], "reaction": p["reaction"]}
                         if p["opened"] or p["from"] == "dad" else {})} for p in data["presents"]],
        "gift": gift,
    }


def for_video(now: dt.datetime | None = None) -> dict | None:
    """The presents for his Christmas video (public words only), or None outside Christmas."""
    if not can_open(now):
        return None
    data = load(now)
    out = []
    for i, p in enumerate(data["presents"], 1):
        name = _clean(p["name"], 40)
        if public.check(name):
            name = "a lovely surprise"
        out.append({"n": i, "from": PUBLIC_FROM[p["from"]], "name": name, "emoji": p["emoji"], "kind": p["kind"],
                    "color": p["color"], "size": p["size"], "paper": p["paper"], "ribbon": p["ribbon"]})
    return {"year": data["year"], "presents": out, "gift_for_dad": bool(data.get("gift"))}
