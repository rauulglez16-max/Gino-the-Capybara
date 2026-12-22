"""Gino's advent tradition: from 1 to 25 December he adds one little Christmas thing a day to his meadow.

He picks what it is (a bauble, a candle, a tiny snowman...) and can say why, and the things gather in a little row
near his Christmas tree, so visitors watching /live see it grow day by day. It's his own habit, not a chore: if a
day goes by and he hasn't got round to it by the evening, his paws add one anyway before bed (the way habits do),
so the row never has a gap. Nothing here costs money.

Stored in kv under "advent-<year>" as a list of {day, kind, note, ts}. The row stays up for as long as his world
wears its Christmas look (until 6 January), then it's packed away until next year.
"""
import datetime as dt
import random
import time

from . import db, public

LAST_DAY = 25  # Christmas day itself gets the last one
EVENING = 20   # after this hour (dad's local time) a forgotten day is filled in by habit

KINDS = {
    "bauble": "a shiny bauble",
    "star": "a glowing star",
    "present": "a little wrapped present",
    "candle": "a candle",
    "snowman": "a tiny snowman",
    "candy cane": "a candy cane",
    "lights": "a string of fairy lights",
    "wreath": "a holly wreath",
    "stocking": "a stocking",
    "gingerbread": "a gingerbread capybara",
    "bell": "a golden bell",
    "lantern": "a warm lantern",
}


def _now() -> dt.datetime:
    from .brain import local_now  # imported late: brain imports tools, which imports this file
    return local_now()


def active(now: dt.datetime | None = None) -> bool:
    """True from 1 to 25 December: the days he adds something."""
    now = now or _now()
    return now.month == 12 and 1 <= now.day <= LAST_DAY


def _key(year: int) -> str:
    return f"advent-{year}"


def items(year: int) -> list[dict]:
    return db.get(_key(year), []) or []


def today(now: dt.datetime | None = None) -> dict | None:
    now = now or _now()
    return next((i for i in items(now.year) if i["day"] == now.day), None) if active(now) else None


def _save(now: dt.datetime, kind: str, note: str, by: str) -> dict:
    row = {"day": now.day, "kind": kind, "note": note, "ts": time.time(), "by": by}
    db.put(_key(now.year), items(now.year) + [row])
    return row


def add(kind: str, note: str = "", now: dt.datetime | None = None) -> str:
    """Gino adds today's thing. One a day."""
    now = now or _now()
    if not active(now):
        return "Advent is from 1 to 25 December. It isn't advent time right now."
    kind = str(kind or "").strip().lower()
    if kind not in KINDS:
        return "Pick one of: " + ", ".join(KINDS) + "."
    done = today(now)
    if done:
        return f"You already added {KINDS[done['kind']]} today. Tomorrow brings the next one!"
    note = " ".join(str(note or "").split())[:120]
    if note and public.check(note):  # visitors can read the note when they look at it on /live
        return "Not added. The note: " + public.check(note)
    _save(now, kind, note, "gino")
    db.event("advent", f"added {KINDS[kind]} to his advent row (day {now.day})" + (f": {note}" if note else ""))
    left = LAST_DAY - now.day
    return (f"You added {KINDS[kind]} to your advent row. "
            + ("It's Christmas day, the row is complete! 🎄" if not left else f"{left} more days until Christmas."))


def catch_up(now: dt.datetime | None = None) -> bool:
    """In the evening, if today has nothing yet, his habit adds something (one he's used least so far)."""
    now = now or _now()
    if not active(now) or now.hour < EVENING or today(now):
        return False
    used = [i["kind"] for i in items(now.year)]
    least = min(used.count(k) for k in KINDS)
    kind = random.choice([k for k in KINDS if used.count(k) == least])
    _save(now, kind, "", "habit")
    db.event("advent", f"before bed, out of habit, he set {KINDS[kind]} on his advent row (day {now.day})")
    return True


def context_lines(now: dt.datetime | None = None) -> str:
    """What Gino sees about his tradition during advent (nothing the rest of the year)."""
    now = now or _now()
    if not active(now):
        return ""
    row = items(now.year)
    lines = ["\n## Your advent tradition 🎄",
             f"Every day from 1 to {LAST_DAY} December you add one Christmas thing to the little row by your tree "
             f"(advent_add). Today is {now:%d} December."]
    done = today(now)
    if done:
        lines.append(f"Today's is done: {KINDS[done['kind']]}.")
    else:
        lines.append("You haven't added today's yet. Whenever you like today; there's no rush"
                     + (", but the evening is coming." if now.hour >= 17 else "."))
    if row:
        lines.append("Your row so far: " + ", ".join(f"{i['day']}: {i['kind']}" for i in row[-12:]))
    return "\n".join(lines)


def public_state(now: dt.datetime | None = None) -> list[dict]:
    """The row for /live, while his world wears its Christmas look (1 December to 6 January)."""
    now = now or _now()
    if now.month == 12:
        year = now.year
    elif now.month == 1 and now.day <= 6:
        year = now.year - 1
    else:
        return []
    return [{"day": i["day"], "kind": i["kind"], "note": i.get("note", "")} for i in items(year)][:LAST_DAY]
