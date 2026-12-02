"""What Gino wants to learn next: when he masters something, he picks new skills to train for.

Gino masters things in two ways (both shown on /mind):
- a lasting interest reaches the top of its ladder (Curious, Hobby, Loves it, Mastered), or
- a skill he practises gets to "mastered" (enough goes at building, painting, writing...).

Each time that happens (checked at the start of every turn, no Claude call):
- any learning goal he set for it ("Learn to draw") is marked as reached, with a happy note, and
- his next turn tells him what he mastered and asks him to think up 2 or 3 skills he could train for next, in his
  own words, with the suggest_next_skills tool. They show on /mind under "What he wants to learn next", and in his
  turns afterwards, so he can turn one into a goal whenever he likes.
Nothing is ever forced: the suggestions are his, and he decides if and when to start one.
"""
import re
import time

from . import continuity, db, inside

KEY = "mastery"
MAX_WAITING, MAX_PATHS = 3, 12
LEARNING = re.compile(r"\b(learn|learning|practi[cs]e|practi[cs]ing|get better|getting better|improve|improving|"
                      r"master|mastering|train|training|become good|get good|good at|skill)", re.I)
# words that mean the same craft, so mastering "drawing" also reaches "Learn to paint" and the Painting skill
SAME = [{"draw", "paint", "art", "sketch", "doodl"}, {"writ", "poem", "poetry", "story", "stori", "poet"},
        {"build", "construct", "craft"}, {"film", "video", "clip"}, {"forag", "food", "snack"},
        {"read", "internet", "web"}, {"invent", "invention", "gadget"}, {"swim", "swam"}, {"sing", "song", "music"}]
SKILL_WORDS = {"Building": "build", "Painting": "paint", "Writing": "writ", "Inventing": "invent",
               "Foraging": "forag", "Reading the internet": "read", "Filming": "film"}
NATURAL = 0.8  # the level where a skill's bar says "mastered"


def _stem(w: str) -> str:
    w = w.lower().strip("'-")
    for end in ("ings", "ing", "ed", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[:-len(end)]
            break
    if len(w) > 3 and w[-1] == w[-2]:  # swimm -> swim
        w = w[:-1]
    if len(w) > 4 and w.endswith("e"):  # write -> writ, invente -> invent
        w = w[:-1]
    return w


def _words(text: str) -> set[str]:
    out = {_stem(w) for w in re.findall(r"[a-zA-Z][a-zA-Z'-]{1,}", text or "") if len(w) >= 3}
    for group in SAME:
        if out & group:
            out |= group
    return out


def mastered() -> list[dict]:
    """Everything he has mastered right now: {key, name, kind}."""
    out = []
    for it in continuity.interests(limit=30):
        if inside.stage(it) == 3:
            out.append({"key": "interest:" + it["topic"].lower(), "name": it["topic"], "kind": "interest"})
    for s in inside.practice():
        if s["level"] >= NATURAL:
            out.append({"key": "skill:" + s["label"].lower(), "name": s["label"].lower(), "kind": "skill"})
    return out


def load() -> dict:
    m = db.get(KEY, {}) or {}
    return {"seen": m.get("seen", {}), "waiting": m.get("waiting", []), "paths": m.get("paths", [])}


def _close_goals(thing: dict, now: float) -> list[str]:
    """Mark his learning goals for something he just mastered as reached. Returns their titles."""
    want = _words(thing["name"] + " " + SKILL_WORDS.get(thing["name"].capitalize(), ""))
    closed = []
    stamp = time.strftime("%b %d", time.localtime(now))
    for g in db.q("SELECT id,title,progress FROM goals WHERE status='active'"):
        if not LEARNING.search(g["title"]) or not (_words(g["title"]) & want):
            continue
        progress = (g["progress"] + f"\n[{stamp}] I did it: I've mastered {thing['name']}!").strip()[-3000:]
        db.x("UPDATE goals SET progress=?, status='done', updated=? WHERE id=?", (progress, now, g["id"]))
        db.event("goal", f"achieved goal: {g['title']} (he has mastered {thing['name']})")
        closed.append(g["title"])
    return closed


def check(now: float | None = None) -> list[dict]:
    """Notice anything newly mastered: close its learning goals and ask him (next turn) what he'd like to learn next.
    Cheap: no Claude call. Returns what was newly mastered."""
    now = now or time.time()
    m = load()
    new = [t for t in mastered() if t["key"] not in m["seen"]]
    for t in new:
        m["seen"][t["key"]] = now
        closed = _close_goals(t, now)
        db.event("mind", f"Gino has mastered {t['name']}!" + (f" Goal reached: {closed[0]}." if closed else ""))
        if all(w["key"] != t["key"] for w in m["waiting"]):
            m["waiting"].append({**t, "ts": now, "closed": closed})
    m["waiting"] = m["waiting"][-MAX_WAITING:]
    if new:
        db.put(KEY, m)
    return new


def suggest(body: dict, a: dict) -> str:
    """The suggest_next_skills tool: Gino names what he'd like to train for next."""
    now = time.time()
    m = load()
    what = " ".join(str(a.get("mastered") or "").split())[:60]
    if not what and m["waiting"]:
        what = m["waiting"][0]["name"]
    skills = []
    for s in (a.get("skills") or [])[:4]:
        if isinstance(s, str):
            s = {"skill": s}
        if not isinstance(s, dict):
            continue
        name = " ".join(str(s.get("skill") or "").split())[:60]
        why = " ".join(str(s.get("why") or "").split())[:160]
        if name and all(name.lower() != x["skill"].lower() for x in skills):
            skills.append({"skill": name, "why": why})
    if len(skills) < 2:
        return "Name at least 2 skills you could train for next, each with a few words on why."
    low = _words(what)
    left = [w for w in m["waiting"] if not (_words(w["name"]) & low)]
    m["waiting"] = left if len(left) < len(m["waiting"]) else m["waiting"][1:]  # no match: the oldest is answered
    m["paths"] = ([p for p in m["paths"] if p["mastered"].lower() != what.lower()]
                  + [{"ts": now, "mastered": what or "something", "skills": skills}])[-MAX_PATHS:]
    db.put(KEY, m)
    body["fun"] = min(100, body.get("fun", 50) + 5)
    db.event("mind", f"Gino mastered {what or 'something'} and wondered what to learn next: "
             + ", ".join(s["skill"] for s in skills) + ".")
    return ("Lovely. Those are on your list of things to learn next. Whenever one really calls to you, make it a "
            "goal with set_goal and start practising.")


def context_lines() -> str:
    """For every turn: what he just mastered (asking him what's next), and the skills he said he'd like to try."""
    m = load()
    out = []
    if m["waiting"]:
        names = [w["name"] for w in m["waiting"]]
        closed = [c for w in m["waiting"] for c in w.get("closed", [])]
        out.append("\n## You've mastered something! 🏅\nYou've practised so much that you've now mastered: "
                   + ", ".join(names) + "."
                   + (" Goal reached: " + "; ".join(closed) + "." if closed else "")
                   + "\nTake a moment to feel proud. Then think about what you could train for next: a skill that "
                   "grows out of it, or something completely new that tempts you. Use suggest_next_skills to name "
                   "2 or 3 of them in your own words, with why (one call for each thing you mastered).")
    if m["paths"]:
        last = m["paths"][-3:]
        out.append("## Skills you said you'd like to learn next\n" + "\n".join(
            f"- after mastering {p['mastered']}: " + ", ".join(s["skill"] for s in p["skills"]) for p in last)
            + "\nNo rush. Make one a goal when it really calls to you.")
    return "\n".join(out)


def page_items() -> list[dict]:
    """For /mind: what he mastered and the skills he picked to train for next (newest first, public-safe).
    Something he mastered but hasn't picked for yet shows with no skills ("thinking about what's next")."""
    m, out = load(), []
    for w in reversed(m["waiting"]):
        if what := inside._clean(w["name"], 60):
            out.append({"mastered": what[:1].upper() + what[1:], "emoji": inside._emoji(what),
                        "when": time.strftime("%d %b", time.localtime(w["ts"])), "skills": []})
    for p in reversed(m["paths"]):
        what = inside._clean(p["mastered"], 60)
        skills = [{"skill": n, "why": inside._clean(s.get("why"), 160)} for s in p["skills"]
                  if (n := inside._clean(s["skill"], 60))]
        if what and skills:
            out.append({"mastered": what[:1].upper() + what[1:], "emoji": inside._emoji(what),
                        "when": time.strftime("%d %b", time.localtime(p["ts"])), "skills": skills})
    return out[:6]
