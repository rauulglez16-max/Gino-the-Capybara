"""Making Gino's days add up: lasting interests, old memories that come back when they matter, and projects
that run over several days.

Nothing here costs money: it only decides which bits of his own past Gino gets to see each turn.

- Interests grow out of the topics he tags his memories with. A topic he keeps coming back to over several days
  becomes a "lasting interest"; one he hasn't touched for a while shows up as something he may want to return to.
- Older memories that connect to what he's doing now (his active projects and his interests) are pulled back
  into view, even if they are weeks old and would otherwise have scrolled away.
- Every so often one older memory simply surfaces, the way memories do.
- Projects (goals) show how long he's been at them and when he last worked on them.
- When one theme has filled most of his week (Saturn, rings, benches...), he gets a gentle nudge to try something
  else too, with a few sparks to pick from. Only a nudge: he stays free to carry on.
"""
import random
import re
import time

from . import db

STOP = set("""about after again also always another around because been before being best better between both
could does doing done down each even ever every first from going good have having here into just keep know
last like little long look made make many maybe more most much myself need never next nice only other over
really should since some something still such sure than that their them then there these thing things think
this those through today together tomorrow very want were what when where which while will with would your
yours really maybe dad's gino gino's""".split())
DAY = 86400


def topics(tags: str) -> list[str]:
    """'Astronomy, the moon; telescopes' -> ['astronomy', 'the moon', 'telescopes']"""
    out = []
    for t in re.split(r"[,;#/|\n]+", (tags or "").lower()):
        t = " ".join(re.findall(r"[\w'-]+", t))
        if 2 <= len(t) <= 40 and t not in out:
            out.append(t)
    return out


def _ago(ts: float, now: float) -> str:
    d = (now - ts) / DAY
    if d < 1:
        return "today"
    if d < 2:
        return "yesterday"
    return f"{int(d)} days ago"


def interests(now: float | None = None, limit: int = 8) -> list[dict]:
    """His interests, strongest first. Strength grows with how often, how importantly and over how many
    different days a topic came up, and slowly fades if he leaves it alone."""
    now = now or time.time()
    by_topic: dict[str, dict] = {}
    for m in db.q("SELECT ts,importance,tags FROM memories WHERE tags!='' ORDER BY ts DESC LIMIT 3000"):
        for t in topics(m["tags"]):
            it = by_topic.setdefault(t, {"topic": t, "count": 0, "first": m["ts"], "last": m["ts"],
                                         "days": set(), "score": 0.0})
            it["count"] += 1
            it["first"], it["last"] = min(it["first"], m["ts"]), max(it["last"], m["ts"])
            it["days"].add(int(m["ts"] // DAY))
            age_days = (now - m["ts"]) / DAY
            it["score"] += m["importance"] * (0.5 ** (age_days / 21))  # a memory's weight halves every 3 weeks
    out = []
    for it in by_topic.values():
        it["n_days"] = len(it.pop("days"))
        it["score"] *= 1 + 0.4 * (it["n_days"] - 1)  # coming back on different days is what makes a passion
        if it["count"] >= 2:
            out.append(it)
    out.sort(key=lambda i: i["score"], reverse=True)
    return out[:limit]


def _keywords(*texts: str) -> set[str]:
    words = set()
    for t in texts:
        for w in re.findall(r"[a-zA-Z][a-zA-Z'-]{3,}", t or ""):
            w = w.lower().strip("'-")
            if w not in STOP:
                words.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return words


def connected_memories(goals: list[dict], tops: list[dict], exclude: set[int], limit: int = 6) -> list[dict]:
    """Older memories that connect to his active projects or his interests, best matches first."""
    want = _keywords(*(f"{g['title']} {g.get('steps', '')}" for g in goals)) | {t["topic"] for t in tops[:4]}
    if not want:
        return []
    scored = []
    for m in db.q("SELECT id,ts,text,importance,tags FROM memories ORDER BY ts DESC LIMIT 3000"):
        if m["id"] in exclude:
            continue
        have = _keywords(m["text"]) | set(topics(m["tags"]))
        hits = len(want & have)
        if hits:
            scored.append((hits * 2 + m["importance"], m))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in scored[:limit]]


def surfacing_memory(exclude: set[int], now: float | None = None) -> dict | None:
    """Now and then an older memory just comes back to him (about one turn in three)."""
    now = now or time.time()
    if random.random() > 0.35:
        return None
    rows = [r for r in db.q("SELECT id,ts,text,importance FROM memories WHERE importance>=3 AND ts<? "
                            "ORDER BY RANDOM() LIMIT 8", (now - 2 * DAY,)) if r["id"] not in exclude]
    return rows[0] if rows else None


# words that are just his everyday life, never "too much of one thing"
EVERYDAY = set("""dad family friend friends duck ducks meadow home grass food eat eating snack snacks sleep sleeping
nap napping mood feeling feelings morning evening night today life world love happy sad capybara pond""".split())
# sparks for a fresh direction: small, doable things in his meadow or on the internet
FRESH = ["learn a new song or make up a tune", "cook up a new snack recipe", "write a short poem or a tiny story",
         "plant something and look after it", "watch the clouds or the weather and write down what you see",
         "learn about an animal you know nothing about", "build something useful for your duck friend",
         "draw a map of your meadow", "try a new art style or colours you never use", "invent a game",
         "read about a faraway country and its food", "make a gift for someone", "learn a few words of a new language",
         "study bugs, moss or mushrooms up close", "rearrange a corner of your home", "start a little collection",
         "try a silly experiment and see what happens", "write a letter to your future self"]


def week_theme(now: float | None = None) -> dict | None:
    """The one theme that has filled his past week, if there is one: the word that turns up in at least 35% of
    what he remembered (memory tags), made (creation titles) and built (new things in his world), at least 6
    times, on at least 3 different days. None when his week was varied."""
    now = now or time.time()
    since = now - 7 * DAY
    things = [(m["ts"], " ".join(topics(m["tags"].replace("'s", ""))))
              for m in db.q("SELECT ts,tags FROM memories WHERE ts>? AND tags!=''", (since,))]
    things += [(c["ts"], c["title"].replace("'s", ""))
               for c in db.q("SELECT ts,title FROM creations WHERE ts>?", (since,))]
    things += [(h["ts"], h["name"].replace("'s", ""))
               for h in db.q("SELECT ts,name FROM habitat WHERE ts>?", (since,))]
    if len(things) < 8:
        return None
    seen: dict[str, dict] = {}
    for ts, text in things:
        for w in _keywords(text) - EVERYDAY:
            it = seen.setdefault(w, {"topic": w, "count": 0, "days": set()})
            it["count"] += 1
            it["days"].add(int(ts // DAY))
    best = max(seen.values(), key=lambda i: (i["count"], len(i["days"])), default=None)
    if not best or best["count"] < 6 or best["count"] < 0.35 * len(things) or len(best["days"]) < 3:
        return None
    # words that always come together (saturn + ring) are one theme
    words = sorted(w for w, i in seen.items() if i["count"] == best["count"] and i["days"] == best["days"])[:2]
    return {"topic": " and ".join(words), "words": words, "count": best["count"], "total": len(things),
            "days": len(best["days"])}


def variety_lines(now: float | None = None) -> str:
    """A gentle nudge when one theme has filled his week, with a few sparks to choose from (the same all day)."""
    now = now or time.time()
    th = week_theme(now)
    if not th:
        return ""
    rng = random.Random(int(now // DAY))
    quiet = [t["topic"] for t in interests(now) if now - t["last"] > 4 * DAY and not any(w in t["topic"] for w in th["words"])]
    sparks = ([f"go back to {quiet[0]}, which you haven't touched for a while"] if quiet else [])
    sparks += rng.sample([f for f in FRESH if not any(w in f for w in th["words"])], 3 - len(sparks))
    return ("\n## A gentle thought about variety\n"
            f"Lately a lot of your days have been about {th['topic']}: it came up in {th['count']} of the "
            f"{th['total']} things you remembered, made or built this past week, on {th['days']} different days. "
            "That's lovely if it still makes your heart jump, and finishing a project you're in the middle of is "
            "great too. But a curious mind likes fresh air: today might be a good day to try something different "
            "or brand new. A few sparks, if you want one: " + "; ".join(sparks) + ". It's only a nudge: you choose.")


def goal_line(g: dict, now: float | None = None) -> str:
    """'started 4 days ago, last worked on yesterday'"""
    now = now or time.time()
    started = _ago(g["ts"], now)
    if not g.get("progress"):
        return f"started {started}, no steps yet"
    line = f"started {started}, last worked on {_ago(g['updated'], now)}"
    if now - g["updated"] > 3 * DAY:
        line += " (it's been a while: pick it back up, change the plan, or drop it if the spark is gone)"
    return line


def context_lines(goals: list[dict], shown_ids: set[int], now: float | None = None) -> str:
    """The part of Gino's turn that keeps his past alive."""
    now = now or time.time()
    tops = interests(now)
    lines = []
    if tops:
        lines.append("\n## Your lasting interests (from the topics you tag your memories with)")
        for t in tops[:6]:
            since = _ago(t["first"], now)
            quiet = (f" Not touched since {_ago(t['last'], now)}: does it still call you?"
                     if now - t["last"] > 4 * DAY else "")
            lines.append(f"- {t['topic']}: {t['count']} memories over {t['n_days']} different days, "
                         f"first {since}.{quiet}")
        if not goals:
            lines.append("A passion can grow into a project that takes days: set a goal with steps.")
    linked = connected_memories(goals, tops, shown_ids)
    if linked:
        lines.append("\n## Older memories that connect to your projects and interests")
        lines += [f"- ({_ago(m['ts'], now)}) {m['text'][:300]}" for m in linked]
        shown_ids = shown_ids | {m["id"] for m in linked}
    m = surfacing_memory(shown_ids, now)
    if m:
        lines.append(f"\n## A memory surfaces\n- ({_ago(m['ts'], now)}) {m['text'][:300]}")
    nudge = variety_lines(now)
    if nudge:
        lines.append(nudge)
    return "\n".join(lines)
