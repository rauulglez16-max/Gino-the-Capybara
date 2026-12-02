"""Gino's weekly comic: once a week Gino draws a short comic strip about something that happened to him.

He draws it himself, panel by panel (3 or 4 little drawings, each with a caption underneath, in his own style), with
the `draw_comic` tool during an ordinary turn, so it costs no extra AI calls. One comic per week (Monday to Sunday,
dad's local time). Through the week his context reminds him gently; from Friday on it tells him it's comic time.

The comics are public at /comic (the newest) and /comic/<number>. Everything in them, words inside the drawings
included, goes through the website's privacy check (public.check) when he draws it and again whenever it's shown.

This file also holds `shell()`, the picture-book page (same look as the welcome page and the timeline) that the
comic and the museum share.
"""
import html
import json
import re
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response

from . import db, public

router = APIRouter()
E = html.escape

MIN_PANELS, MAX_PANELS = 3, 4
MAX_SVG = 40000  # characters per panel: plenty for a little drawing, stops a runaway one
COMIC_DAYS = 4  # from Friday (weekday 4) the reminder turns into "it's comic time"


def _now():
    from .brain import local_now  # imported late: brain imports tools, which imports this file
    return local_now()


def week_key(now=None) -> str:
    y, w, _ = (now or _now()).isocalendar()
    return f"{y}-W{w:02d}"


def clean_svg(text: str) -> str:
    """The <svg> document inside what he wrote, with anything that could run or reach out taken out."""
    m = re.search(r"<svg[\s\S]*</svg>", str(text or ""))
    if not m:
        return ""
    svg = re.sub(r"<script[\s\S]*?</script>|<foreignObject[\s\S]*?</foreignObject>", "", m.group(0), flags=re.I)
    svg = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", svg, flags=re.I)
    return svg


def _txt(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def draw(body: dict, a: dict) -> str:
    """The draw_comic tool."""
    title, note = _txt(a.get("title"), 80), _txt(a.get("note"), 400)
    raw = a.get("panels") if isinstance(a.get("panels"), list) else []
    if not title:
        return "Your comic needs a title."
    if not MIN_PANELS <= len(raw) <= MAX_PANELS:
        return f"A comic strip has {MIN_PANELS} or {MAX_PANELS} panels. You gave {len(raw)}."
    week = week_key()
    if db.q("SELECT 1 FROM comics WHERE week=?", (week,)):
        return "You've already drawn this week's comic. Next week brings a new one!"
    panels = []
    for i, p in enumerate(raw, 1):
        p = p if isinstance(p, dict) else {}
        svg, caption = clean_svg(p.get("drawing")), _txt(p.get("caption"), 160)
        if not svg:
            return f"Panel {i} isn't a complete <svg>...</svg> drawing. Try again."
        if len(svg) > MAX_SVG:
            return f"Panel {i} is too big a drawing. Keep each panel simple: a few shapes say a lot."
        if not caption:
            return f"Panel {i} needs a caption: a short line underneath it that tells the story."
        panels.append({"svg": svg, "caption": caption})
    problem = public.check(title, note, *[p["caption"] for p in panels], *[public.svg_text(p["svg"]) for p in panels])
    if problem:
        return "Not published: anyone can read your comic. " + problem
    db.x("INSERT INTO comics(ts,week,title,panels,note) VALUES(?,?,?,?,?)",
               (time.time(), week, title, json.dumps(panels), note))
    n = db.q("SELECT COUNT(*) AS n FROM comics")[0]["n"]
    from . import vitals
    body["fun"] = vitals.clamp(body["fun"] + 10)
    body["energy"] = vitals.clamp(body["energy"] - 4)
    body["activity"] = f"drawing this week's comic: {title}"
    db.event("comic", f"drew his weekly comic #{n}: {title}")
    return f"Your comic '{title}' (comic #{n}) is on your website now, for anyone to read."


def context_lines(now=None) -> str:
    now = now or _now()
    week = week_key(now)
    done = db.q("SELECT title FROM comics WHERE week=?", (week,))
    past = db.q("SELECT title FROM comics ORDER BY ts DESC LIMIT 3")
    out = ["\n## Your weekly comic"]
    if done:
        out.append(f"This week's comic is drawn: '{done[0]['title']}'. The next one is for next week.")
    elif now.weekday() >= COMIC_DAYS:
        out.append("It's comic time! You haven't drawn this week's comic yet and the week ends on Sunday night. "
                   "Pick one thing that happened to you this week (funny, small or quiet) and tell it in 3 or 4 "
                   "panels with draw_comic, in your own drawing style.")
    else:
        out.append("This week's comic isn't drawn yet. Some time before Sunday night, tell one thing from your week "
                   "in 3 or 4 little panels with draw_comic. Keep an eye out for a moment worth drawing.")
    if past:
        out.append("Your last comics: " + "; ".join(p["title"] for p in past))
    return "\n".join(out)


# ---------------------------------------------------------------- what visitors see

def _safe(c: dict) -> dict | None:
    panels = json.loads(c["panels"])
    if public.check(c["title"], c["note"], *[p["caption"] for p in panels], *[public.svg_text(p["svg"]) for p in panels]):
        return None
    return {**c, "panels": panels}


def comics() -> list[dict]:
    """Every comic that's safe to show, oldest first, numbered from 1."""
    out = []
    for n, c in enumerate(db.q("SELECT id,ts,week,title,panels,note FROM comics ORDER BY ts"), 1):
        c = _safe(c)
        if c:
            out.append({**c, "n": n})
    return out


def _one(n: int) -> dict | None:
    rows = db.q("SELECT id,ts,week,title,panels,note FROM comics ORDER BY ts LIMIT 1 OFFSET ?", (max(n - 1, 0),))
    c = _safe(rows[0]) if rows and n >= 1 else None
    return {**c, "n": n} if c else None


NAV = [("/", "Home"), ("/live", "Live"), ("/blog", "Diary"), ("/museum", "Museum"), ("/comic", "Comic"),
       ("/timeline", "His story"), ("/roadmap", "Coming soon")]


def shell(title: str, desc: str, hello: str, h1: str, lead: str, chips: str, main: str, css: str, current: str) -> str:
    """A page in the welcome page's picture-book look, with its day/night switch."""
    from . import shop
    from .timeline import CSS as TL_CSS, SCRIPT
    from .welcome import EARLY, HILLS, SLEEPY, _capy
    links = NAV + ([("/blog/shop", "Shop")] if shop.configured() else [])
    nav = "".join(f'<a href="{h}"{" aria-current=page" if h == current else ""}>{E(t)}</a>' for h, t in links)
    foot = " · ".join(f'<a href="{h}">{E(t)}</a>' for h, t in links if h != current)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<script>{EARLY}</script>
<meta name="description" content="{E(desc)}">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta name="theme-color" content="#f7efdf">
<link rel="preload" href="/static/welcome/fonts/fraunces.woff2" as="font" type="font/woff2" crossorigin>
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🌿</text></svg>">
<style>{TL_CSS}{css}</style></head><body>
<div class="sky small">
  <div class="stars" id="stars" aria-hidden="true"></div>
  <div class="orb" aria-hidden="true"></div>
  <div class="bits" id="bits" aria-hidden="true"></div>
  <div class="wrap">
    <nav class="top"><a class="brand" href="/">{_capy(w=46)} Gino</a>
      <div class="links">{nav}
        <button id="theme" type="button" aria-label="Switch day or night"><span class="sun">☀️</span><span class="moon">🌙</span></button>
      </div></nav>
    <header class="intro">
      <p class="hello hand">{E(hello)}</p>
      <h1>{E(h1)}</h1>
      <p class="lead">{E(lead)}</p>
      <div class="chips">{chips}</div>
    </header>
  </div>
  {HILLS.format(cls="hills", front='<path class="h3" d="M0 124 C 300 104, 620 112, 900 124 S 1300 136, 1440 120 V140 H0Z"/>')}
</div>
<main class="wrap">
{main}
</main>
<footer>
  {HILLS.format(cls="ground", front="")}
  <div class="lower" aria-hidden="true"></div>
  <div class="walker" aria-hidden="true">{_capy(walk=True, w=74)}</div>
  <div class="sleeper" aria-hidden="true">{SLEEPY}<div class="zz hand"><span>z</span><span>z</span><span>Z</span></div></div>
  <div class="txt">🌿 Gino the Capybara · {foot}</div>
</footer>
<script>{SCRIPT}</script>
</body></html>"""


CSS = """
.sheet{position:relative;background:#fffaf0;color:#3a2a1c;border:2px solid var(--line);border-radius:6px;padding:30px 30px 24px;
  box-shadow:6px 6px 0 var(--shade);transform:rotate(-.4deg);margin-top:20px}
.sheet::before,.sheet::after{content:"";position:absolute;top:-13px;width:110px;height:28px;background:var(--tape)}
.sheet::before{left:38px;transform:rotate(-4deg)}.sheet::after{right:38px;transform:rotate(3deg)}
.sheet .head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.sheet h2{font-size:52px;line-height:1;margin:0;font-weight:600}
.sheet .by{font-size:26px;color:#76624c}
.strip{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:18px}
.panel{margin:0}
.panel img{display:block;width:100%;aspect-ratio:1;object-fit:contain;background:#fff;border:4px solid #3a2a1c;border-radius:6px}
.panel figcaption{font-size:24px;line-height:1.08;margin-top:8px}
.note{margin:22px 0 0;display:flex;gap:12px;align-items:flex-start}
.note .bubble{background:var(--paper);border:2px solid var(--line);border-radius:18px;padding:10px 16px;font-size:24px;line-height:1.1;
  box-shadow:3px 3px 0 var(--shade)}
.pager{display:flex;justify-content:space-between;gap:10px;margin:26px 0 0;font:600 15px system-ui,sans-serif}
.older{margin-top:34px}
.older h3{font-size:26px;margin:0 0 10px}
.older ol{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.older a{display:flex;gap:10px;align-items:center;background:var(--paper);border:2px solid var(--line);border-radius:14px;padding:8px 10px;
  color:var(--ink);text-decoration:none;box-shadow:3px 3px 0 var(--shade);font:600 15px system-ui,sans-serif}
.older img{width:56px;height:56px;border-radius:6px;border:2px solid var(--line);background:#fff;flex:none}
.older small{display:block;font-weight:400;color:var(--muted)}
.blank{padding:40px 10px 20px;text-align:center}
.blank .bubble{display:inline-block;background:var(--paper);border:2px solid var(--line);border-radius:22px;padding:14px 22px;
  box-shadow:5px 5px 0 var(--shade);font-size:26px;transform:rotate(-1.5deg)}
@media (max-width:760px){.strip{grid-template-columns:repeat(2,minmax(0,1fr))}.sheet h2{font-size:40px}.sheet{padding:26px 18px 20px}}
"""


def page(n: int | None = None) -> str | None:
    all_ = comics()
    c = (_one(n) if n else (all_[-1] if all_ else None))
    if n and not c:
        return None
    chips = (f'<span class="chip"><b>{len(all_)}</b> {"comic" if len(all_) == 1 else "comics"} so far</span>'
             '<span class="chip">a new one <b>every week</b></span>')
    if not c:
        main = ('<div class="blank"><div class="bubble hand">Gino hasn\'t drawn his first comic yet. He\'s keeping '
                'an eye out for a good story… come back at the weekend!</div></div>')
    else:
        panels = "".join(f'<figure class="panel"><img src="/comic/{c["n"]}/{i}.svg" alt="Panel {i}: {E(p["caption"])}">'
                         f'<figcaption class="hand">{E(p["caption"])}</figcaption></figure>'
                         for i, p in enumerate(c["panels"], 1))
        note = (f'<div class="note">{_mini()}<div class="bubble hand">{E(c["note"])}</div></div>' if c["note"] else "")
        when = time.strftime("%d %B %Y", time.localtime(c["ts"])).lstrip("0")
        prev = f'<a href="/comic/{c["n"] - 1}">← comic {c["n"] - 1}</a>' if c["n"] > 1 else "<span></span>"
        nxt = (f'<a href="/comic/{c["n"] + 1}">comic {c["n"] + 1} →</a>' if all_ and c["n"] < all_[-1]["n"]
               else "<span></span>")
        main = (f'<article class="sheet"><div class="head"><h2 class="hand">{E(c["title"])}</h2>'
                f'<div class="by hand">by Gino · comic {c["n"]} · {when}</div></div>'
                f'<div class="strip" style="--n:{len(c["panels"])}">{panels}</div>{note}</article>'
                f'<nav class="pager">{prev}{nxt}</nav>')
        older = [o for o in reversed(all_) if o["n"] != c["n"]][:12]
        if older:
            main += ('<section class="older"><h3>More of his comics</h3><ol>' + "".join(
                f'<li><a href="/comic/{o["n"]}"><img src="/comic/{o["n"]}/1.svg" alt="" loading="lazy">'
                f'<span>{E(o["title"])}<small>comic {o["n"]}</small></span></a></li>' for o in older) + "</ol></section>")
    return shell(
        title=f"{c['title']} · Gino's comic" if c else "Gino's weekly comic",
        desc="Every week Gino the Capybara draws a little comic strip about something that happened to him.",
        hello="drawn by Gino himself ✿", h1="Gino's weekly comic",
        lead="Every week Gino picks one thing that happened to him, funny or quiet, and draws it himself in a few "
             "little panels.",
        chips=chips, main=main, css=CSS, current="/comic")


def _mini() -> str:
    from .welcome import _capy
    return f'<span aria-hidden="true" style="flex:none">{_capy(w=54)}</span>'


@router.get("/comic", response_class=HTMLResponse)
def latest():
    from .welcome import HEADERS
    return HTMLResponse(page(), headers=HEADERS)


@router.get("/comic/{n}", response_class=HTMLResponse)
def one(n: int):
    from .welcome import HEADERS
    html_ = page(n)
    if html_ is None:
        raise HTTPException(404, "No such comic.")
    return HTMLResponse(html_, headers=HEADERS)


@router.get("/comic/{n}/{i}.svg")
def panel(n: int, i: int):
    c = _one(n)
    if not c or not 1 <= i <= len(c["panels"]):
        raise HTTPException(404)
    return Response(c["panels"][i - 1]["svg"], media_type="image/svg+xml",
                    headers={**public.HEADERS, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
