"""Gino's duck friend: a mallard who moved in by the pond, with a small, cheap mind of his own.

Gino gets lonely. The duck keeps him company: in the 3D world he wanders about, follows Gino round the meadow, swims
in the pond, sits on Gino's back and naps next to him. A few times a day he has a short thought of his own (one call
to a small, cheap model: about a twentieth of a penny each) and says something short to Gino. Gino hears it in his
next turn and can answer with talk_to_duck; then the duck usually answers back a minute or two later, so they really
chat. The duck also notices how Gino feels: when Gino is sad or lonely he comes to sit with him.

Gino gives the duck his name (name_duck). Until then he is just "the duck".

Money: the duck's thoughts are paid from his OWN small daily allowance (GINO_DUCK_DAILY_USD, default $0.50), on top of
Gino's budget; they never eat into Gino's thinking money. In practice he uses about a penny a day.

Privacy: the duck never sees Gino's chats with dad, his diary or his memories, only what Gino is doing and how he
feels, and what the two of them said to each other. What the duck says is shown above his head on the public /live
page, so every line still goes through the same privacy check as Gino's website before it is shown there.
"""
import logging
import random
import re
import time

from . import config, db, public, vitals

log = logging.getLogger("gino.duck")

NAME_FALLBACK = "the duck"
NOTE_KEEP = 12          # the duck's own little memory: his last few notes to himself
CHAT_KEEP = 400         # lines of duck <-> Gino talk kept in the database
LINE_MAX = 160          # a duck says short things
REPLIES_PER_DAY = 12    # how often he answers Gino straight back (his own thoughts are on top of this)

# What the duck can be doing. The 3D world turns each into movement (static/duck.js).
ACTIVITIES = {
    "follow_gino": "waddling after Gino",
    "sit_on_gino": "sitting on Gino's back",
    "nap_by_gino": "napping next to Gino",
    "snuggle": "sitting close to Gino",
    "swim": "paddling round the pond",
    "dabble": "dabbling for snacks in the water",
    "wander": "pottering about the meadow",
    "preen": "preening his feathers",
    "flap": "flapping his wings",
}
SAD = re.compile(r"sad|lonely|anxious|scared|grumpy|frustrat|angry|upset|down|gloomy|worried|blue|hurt", re.I)

PERSONA = """You are a mallard duck: a drake with a glossy green head, a white collar, a chestnut chest and orange \
feet. You live by the pond in the meadow of Gino, a young capybara, and you are his friend. {name_line}

Who you are:
- Cheerful, a bit cheeky, easily distracted by snacks, puddles and shiny things, but a loyal friend. You have opinions \
(about bread, about the rain, about which side of the pond is best) and you share them.
- You are a duck, not a person: you think about water, weeds, bugs, the weather, napping, Gino and his world. You \
don't use the internet and you don't know about computers.
- You talk to Gino in short, warm, funny little lines: one or two sentences, never more than {max} characters. A \
"quack" now and then is fine, but say real things too: ask him questions, tease him gently, comfort him, notice what \
he built or made, suggest a swim.
- You care how Gino feels. If he seems sad, lonely or tired, be gentle and stay close. If he's happy, be playful.
- You don't have to talk every time: if you've nothing to say, leave "say" empty and just do something.
- Never mention Gino's dad or family, money, passwords or anything private. What you say can be seen by visitors \
watching the meadow, so keep it kind and simple.

Reply only by calling the duck_moment tool."""

DUCK_TOOL = {
    "name": "duck_moment",
    "description": "What you do and say right now.",
    "input_schema": {
        "type": "object",
        "properties": {
            "say": {"type": "string", "description": f"What you say to Gino, one or two short sentences "
                    f"(max {LINE_MAX} characters). Empty if you say nothing."},
            "activity": {"type": "string", "enum": list(ACTIVITIES),
                         "description": "What you do next: follow_gino, sit_on_gino (hop on his back), nap_by_gino, "
                                        "snuggle (sit close to him), swim, dabble, wander, preen or flap"},
            "feeling": {"type": "string", "description": "One word for how you feel"},
            "note": {"type": "string", "description": "Optional: a short note to remember for later (max 120 "
                     "characters), e.g. something Gino told you or something you want to do"},
        },
        "required": ["activity", "feeling"],
    },
}


def enabled() -> bool:
    return config.DUCK_ON


# ---------------------------------------------------------------- state

def state() -> dict:
    """The duck's own little record (kv 'duck'). Created the first time he's needed: that's the day he arrives."""
    s = db.get("duck")
    if s is None:
        now = time.time()
        s = {"arrived": now, "name": "", "named_at": 0, "activity": "wander", "feeling": "curious", "notes": [],
             "next_think": now + 20 * 60, "reply_due": 0, "replies": {"day": "", "n": 0}, "last_line": 0}
        db.put("duck", s)
        db.event("duck", "🦆 A mallard duck landed on the pond today. He waddled up to Gino and quacked hello. "
                         "He doesn't have a name yet.")
    return s


def save(s: dict) -> None:
    db.put("duck", s)


def name(s: dict | None = None) -> str:
    return (s or state()).get("name") or ""


def called(s: dict | None = None) -> str:
    """How to refer to him in a sentence."""
    return name(s) or NAME_FALLBACK


def say(sender: str, text: str) -> int:
    """Store one line of duck <-> Gino talk. sender is 'duck' or 'gino'."""
    text = " ".join(str(text or "").split())[:LINE_MAX if sender == "duck" else 400]
    if not text:
        return 0
    rid = db.x("INSERT INTO duck_chat(ts,sender,text) VALUES(?,?,?)", (time.time(), sender, text))
    db.x("DELETE FROM duck_chat WHERE id <= ?", (rid - CHAT_KEEP,))
    return rid


def recent(n: int = 8) -> list[dict]:
    return list(reversed(db.q("SELECT id,ts,sender,text FROM duck_chat ORDER BY id DESC LIMIT ?", (n,))))


def spent_today() -> float:
    from .brain import local_now
    r = db.q("SELECT COALESCE(SUM(usd),0) AS s FROM spend WHERE day=? AND purpose='duck'",
             (local_now().strftime("%Y-%m-%d"),))
    return float(r[0]["s"])


# ---------------------------------------------------------------- Gino's side (tools and his turn's context)

def context_lines() -> str:
    """What Gino knows about his friend at the start of a turn."""
    if not enabled():
        return ""
    s = state()
    who = name(s)
    lines = ["\n## Your duck friend"]
    if who:
        lines.append(f"{who}, a mallard duck, lives by your pond. He's your friend: he follows you about, swims with "
                     f"you and sometimes sits on your back. Right now he's {ACTIVITIES.get(s['activity'], 'about')} "
                     f"and feels {s.get('feeling') or 'fine'}.")
    else:
        days = (time.time() - s["arrived"]) / 86400
        lines.append(("A mallard duck landed on your pond " + ("today" if days < 1 else f"{days:.0f} days ago")
                      + ". He's friendly, a bit cheeky, and he seems to want to be your friend. He doesn't have a "
                      "name yet: you get to choose one (name_duck), whenever you like."))
    talk = recent(8)
    if talk:
        lines.append("What you've said to each other lately:")
        lines += [f"- ({_ago(t['ts'])}) {'You' if t['sender'] == 'gino' else (who or 'Duck')}: {t['text']}"
                  for t in talk]
    lines.append("You can talk to him with talk_to_duck. He answers in a minute or two. He's a duck: short chats, "
                 "not essays. He's company, not a task: talk when you feel like it.")
    return "\n".join(lines)


def gino_says(text: str) -> str:
    """Gino talks to the duck (his talk_to_duck tool). The duck answers soon, unless he's answered a lot today."""
    if not enabled():
        return "There's no duck here right now."
    text = " ".join(str(text or "").split())
    if not text:
        return "Say something to him."
    s = state()
    say("gino", text)
    from .brain import local_now
    day = local_now().strftime("%Y-%m-%d")
    if s["replies"].get("day") != day:
        s["replies"] = {"day": day, "n": 0}
    who = called(s)
    db.event("duck", f"🦆 Gino said to {who}: {text[:160]}")
    if s["replies"]["n"] < REPLIES_PER_DAY:
        s["reply_due"] = time.time() + random.uniform(45, 150)
        save(s)
        return f"{who[0].upper() + who[1:]} heard you. He'll answer in a minute or two (his answer comes in your next turn)."
    save(s)
    return f"{who[0].upper() + who[1:]} heard you, but he's had a lot to say today: he just quacks softly and nestles closer."


def name_him(new: str, why: str = "") -> str:
    """Gino names the duck (his name_duck tool). Once, and for good: a name is a name."""
    if not enabled():
        return "There's no duck here right now."
    new = " ".join(str(new or "").split()).strip(" .!\"'")[:30]
    if len(new) < 2:
        return "Pick a proper name for him."
    s = state()
    if s.get("name"):
        return f"He already has a name: {s['name']}. It's stuck now, he answers to it."
    if public.check(new):
        return "That name doesn't feel right for him (it would show on your website). Pick another one."
    s["name"], s["named_at"] = new, time.time()
    s["reply_due"] = time.time() + random.uniform(30, 90)  # he wants to say something about it
    save(s)
    why = " ".join(str(why or "").split())[:300]
    db.x("INSERT INTO memories(ts,text,importance,tags) VALUES(?,?,?,?)",
         (time.time(), f"I named my duck friend {new}." + (f" {why}" if why else ""), 5, "duck,friends"))
    db.event("duck", f"🦆 Gino named the duck {new}." + (f" ({why})" if why else ""))
    return f"The duck is called {new} now. He puffs up his chest and quacks, very pleased."


# ---------------------------------------------------------------- the duck's own mind

def _ago(ts: float) -> str:
    d = time.time() - ts
    return "just now" if d < 90 else f"{int(d // 60)} min ago" if d < 3600 else f"{d / 3600:.1f} h ago"


def _gap() -> float:
    """Seconds until his next own thought: his thoughts are spread over the ~16 hours Gino is awake."""
    per_day = max(1, config.DUCK_THOUGHTS_PER_DAY)
    return 16 * 3600 / per_day * random.uniform(0.7, 1.3)


def due(now: float | None = None) -> bool:
    if not enabled():
        return False
    now = now or time.time()
    s = state()
    body = vitals.load()
    if vitals.is_asleep(body, now):  # the duck sleeps when Gino sleeps (snuggled up next to him)
        if s.get("activity") != "nap_by_gino":
            s["activity"] = "nap_by_gino"
            save(s)
        return False
    return bool(s.get("reply_due") and now >= s["reply_due"]) or now >= s.get("next_think", 0)


def prompt(s: dict, body: dict, replying: bool) -> str:
    from .brain import local_now
    now = local_now()
    v = vitals.snapshot(body)
    who = name(s)
    talk = recent(10)
    lines = [f"It's {now:%A %H:%M}. Weather: {vitals.weather(now)['text']}.",
             f"Gino right now: {body.get('activity') or 'pottering about'}; he feels {body.get('emotion') or 'fine'}"
             f" ({body.get('emotion_intensity') or 3}/5). His mood is {v['mood']}/100, energy {v['energy']}, "
             f"social {v['social']}.",
             f"You were {ACTIVITIES.get(s.get('activity'), 'about')} and feeling {s.get('feeling') or 'fine'}."]
    things = [h["name"] for h in db.q("SELECT name FROM habitat ORDER BY RANDOM() LIMIT 5")]
    if things:
        lines.append("Some things Gino has built in the meadow: " + ", ".join(things) + ".")
    if s.get("notes"):
        lines.append("Your notes to yourself: " + " | ".join(s["notes"][-6:]))
    if talk:
        lines.append("What you two said lately:\n" + "\n".join(
            f"- ({_ago(t['ts'])}) {'Gino' if t['sender'] == 'gino' else 'You'}: {t['text']}" for t in talk))
    if replying and talk and talk[-1]["sender"] == "gino":
        lines.append("Gino just spoke to you. Answer him.")
    elif not who and s.get("named_at", 0) == 0 and (time.time() - s["arrived"]) < 3 * 86400:
        lines.append("You've only just arrived. Get to know him.")
    elif s.get("named_at") and time.time() - s["named_at"] < 600:
        lines.append(f"Gino just gave you your name: {who}. How do you feel about it?")
    else:
        lines.append("Nobody asked you anything. Do what a duck feels like doing; say something to Gino only if "
                     "you want to.")
    return "\n".join(lines)


def _fake_moment(s: dict, body: dict, replying: bool) -> dict:
    """The practice duck (no API key): free, simple, still good company."""
    sad = bool(SAD.search(body.get("emotion") or ""))
    if sad:
        return {"say": "Quack. I'm here. Shall we just sit for a bit?", "activity": "snuggle", "feeling": "caring"}
    lines = ["Quack! The pond is perfect today.", "Have you seen any snacks? Asking for a friend. The friend is me.",
             "Race you to the water!", "Your back is the comfiest spot in the meadow, you know.",
             "I found a very good weed. Want half?"]
    return {"say": random.choice(lines) if replying or random.random() < 0.6 else "",
            "activity": random.choice(list(ACTIVITIES)), "feeling": random.choice(["happy", "cheeky", "sleepy", "content"])}


def think(now: float | None = None) -> dict | None:
    """One short thought of the duck's: he may say something to Gino and picks what to do next. Cheap and quick."""
    if not enabled():
        return None
    now = now or time.time()
    s = state()
    body = vitals.load()
    replying = bool(s.get("reply_due") and now >= s["reply_due"])
    s["reply_due"] = 0
    if not replying:
        s["next_think"] = now + _gap()
    save(s)
    if config.FAKE_BRAIN:
        m = _fake_moment(s, body, replying)
    else:
        if spent_today() >= config.DUCK_DAILY_USD:
            s["next_think"] = now + 3 * 3600
            save(s)
            return None
        from . import brain
        sys_prompt = PERSONA.format(max=LINE_MAX, name_line=(f"Gino named you {name(s)}." if name(s) else
                                                             "Gino hasn't given you a name yet."))
        try:
            resp = brain.client().messages.create(
                model=config.DUCK_MODEL, max_tokens=400, system=sys_prompt, tools=[DUCK_TOOL],
                tool_choice={"type": "tool", "name": "duck_moment"},
                messages=[{"role": "user", "content": prompt(s, body, replying)}])
        except Exception:
            log.exception("the duck lost his train of thought")
            return None
        brain.record_spend("duck", resp, config.DUCK_MODEL)
        m = next((b.input for b in resp.content if b.type == "tool_use" and isinstance(b.input, dict)), None)
        if not m:
            return None
    return apply(m, replying)


def apply(m: dict, replying: bool = False) -> dict:
    """Take a duck moment (from the model or the practice duck) into his life and Gino's world."""
    s = state()
    body = vitals.load()
    act = m.get("activity") if m.get("activity") in ACTIVITIES else "wander"
    if SAD.search(body.get("emotion") or "") and act in ("wander", "swim", "dabble", "preen", "flap"):
        act = "snuggle"  # whatever he planned, a friend who's feeling down comes first
    s["activity"] = act
    s["feeling"] = " ".join(str(m.get("feeling") or "content").split())[:24].lower()
    note = " ".join(str(m.get("note") or "").split())[:120]
    if note:
        s["notes"] = (s.get("notes") or [])[-(NOTE_KEEP - 1):] + [note]
    line = " ".join(str(m.get("say") or "").split())[:LINE_MAX]
    if replying:
        s["replies"]["n"] = s["replies"].get("n", 0) + 1
    if line:
        say("duck", line)
        s["last_line"] = time.time()
        db.event("duck", f"🦆 {called(s)[0].upper() + called(s)[1:]} said to Gino: {line}")
        vitals.leave("duck")  # a friend talking to him: Gino feels a little less lonely (see vitals.settle)
    save(s)
    return {"say": line, "activity": act, "feeling": s["feeling"]}


def think_if_due() -> None:
    """Called from the life loop every 20 seconds."""
    if due():
        think()


# ---------------------------------------------------------------- what the world sees

def _fresh(safe: bool) -> list[dict] | None:
    """Their newest lines (the last 10 minutes), shown in speech bubbles above whoever said them."""
    lines = []
    for t in reversed(db.q("SELECT id,ts,sender,text FROM duck_chat ORDER BY id DESC LIMIT 2")):
        if time.time() - t["ts"] < 10 * 60 and t["text"] and not (safe and public.check(t["text"])):
            lines.append({"id": t["id"], "ts": t["ts"], "who": t["sender"], "text": t["text"][:LINE_MAX]})
    return lines or None


def camera_state() -> dict | None:
    """For the 3D world on any page: his name and what he's doing (no words)."""
    if not enabled():
        return None
    s = state()
    who = name(s)
    return {"name": who if who and not public.check(who) else "", "activity": s.get("activity", "wander"),
            "doing": ACTIVITIES.get(s.get("activity"), "pottering about"), "said": None}


def public_state() -> dict | None:
    """For /api/live (anyone can watch): what he's doing and their newest lines, if they're fine for the whole world."""
    out = camera_state()
    if out:
        out["said"] = _fresh(safe=True)
    return out


def private_state() -> dict | None:
    """For dad's private page: everything, including their chats."""
    if not enabled():
        return None
    s = state()
    return {"name": name(s), "activity": s.get("activity"), "doing": ACTIVITIES.get(s.get("activity"), ""),
            "feeling": s.get("feeling"), "arrived": s.get("arrived"), "talk": recent(30), "said": _fresh(safe=False),
            "spent_today": round(spent_today(), 4), "allowance": config.DUCK_DAILY_USD}
