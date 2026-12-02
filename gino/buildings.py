"""New buildings in Gino's world are built by a crew of beaver builders over a few real days.

Each building in PLANNED gets a building site in his 3D world (gino/static/construction.js) the first time the server
runs with it: the clock starts then, and anyone watching /live sees the digging, the walls, the roof and the opening
day go by in real time. To give Gino a new building later, add it to PLANNED and give it a plot in world.js (PLOTS).
"""
import time

from . import db

DAY = 86400

# key -> the name on the sign, how many real days the beavers take, and a line for Gino once it's open
PLANNED = {
    "museum": {"name": "Gino's Museum", "days": 3,
               "open": "It's where the drawings you hang with the museum tool are shown to visitors."},
}


def ensure(now: float | None = None) -> None:
    """Start a building site for every planned building that hasn't been started yet."""
    now = time.time() if now is None else now
    for key, b in PLANNED.items():
        db.x("INSERT OR IGNORE INTO buildings(key,name,started,days) VALUES(?,?,?,?)", (key, b["name"], now, b["days"]))


def progress(row, now: float) -> float:
    return max(0.0, min(1.0, (now - row["started"]) / (row["days"] * DAY)))


def all_(now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    ensure(now)
    out = []
    for r in db.q("SELECT key,name,started,days FROM buildings ORDER BY started"):
        if r["key"] not in PLANNED:
            continue
        out.append({"key": r["key"], "name": r["name"], "started": r["started"], "days": r["days"],
                    "opens": r["started"] + r["days"] * DAY, "progress": round(progress(r, now), 4)})
    return out


def public_state(now: float | None = None) -> list[dict]:
    """For /api/live: which buildings exist and how far along each one is (the page animates it between updates)."""
    return [{k: b[k] for k in ("key", "name", "started", "opens", "progress")} for b in all_(now)]


def _stage(p: float) -> str:
    if p < 0.26:
        return "they're digging and laying the foundations"
    if p < 0.62:
        return "the walls are going up, block by block"
    if p < 0.9:
        return "the columns are up and they're tiling the roof"
    return "they're putting up the banners and planting flowers"


def context_lines(now: float | None = None) -> str:
    now = time.time() if now is None else now
    out = []
    for b in all_(now):
        left = b["opens"] - now
        if left > 0:
            hours = max(1, round(left / 3600))
            when = f"about {round(left / DAY)} days" if hours >= 36 else f"about {hours} hour{'s' if hours != 1 else ''}"
            out.append(f"A crew of beaver builders in hard hats is building {b['name']} on the flat meadow next to your "
                       f"home; {_stage(b['progress'])}. It opens in {when}. You can watch them, cheer them on, "
                       "or wonder about what's inside.")
        elif now - b["opens"] < 2 * DAY:
            out.append(f"{b['name']} is finished and open, right next to your home! The beavers packed up and left. "
                       + PLANNED[b["key"]]["open"])
    return ("\n## Building work in your meadow\n" + "\n".join(out)) if out else ""
