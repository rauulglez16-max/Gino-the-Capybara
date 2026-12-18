"""Gino's home on the web: a small server that keeps him alive and lets dad visit."""
import asyncio
import contextlib
import logging
import re
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import (advent, artstyle, brain, christmas, clips, comic, config, db, dreams, duck, inside, live, museum, news, polish, public, roadmap,
               shop, stream, telegram, tiktok, timeline, vitals, welcome, whatsapp)

log = logging.getLogger("gino")
STATIC = config.ROOT / "gino" / "static"
from . import recap  # noqa: E402  ("since your last visit")
from . import review  # noqa: E402  (monthly review numbers)


def shop_news(check: bool = True) -> bool:
    """Every few minutes, ask Stripe about new sales and tell Gino (and dad's phone) about them.
    Returns False if Gino was busy thinking, so the news waits for the next heartbeat. It never waits for him: asking
    Stripe takes a moment, a turn could start meanwhile, and waiting here used to stop his whole heartbeat (no body
    ticks, no videos, no polishing) until that turn was over."""
    if not config.STRIPE_KEY:
        return True
    if check:
        shop.check_sales()
    if not brain.mind_lock.acquire(blocking=False):
        return False
    try:
        sold = shop.news_for_gino()
        if not sold:
            return True
        body = vitals.load()
        body["fun"] = vitals.clamp(body["fun"] + min(30, 10 * len(sold)))
        body["social"] = vitals.clamp(body["social"] + 5)
        vitals.save(body)
    finally:
        brain.mind_lock.release()
    telegram.send("🛒 Gino's shop: someone bought " + ", ".join(f"'{t}'" for t in sold)
                  + ". The money is in your Stripe account.")
    return True


async def life_loop():
    """Gino's heartbeat: keeps his body ticking and gives him turns when he wants them."""
    await asyncio.sleep(2)
    last_shop, shop_told = 0.0, True
    last_tiktok = 0.0
    while True:
        try:
            await asyncio.to_thread(clips.maybe_auto)  # his morning and night videos, filmed in the background
        except Exception:
            log.exception("Starting today's video failed; trying again later")
        try:
            await asyncio.to_thread(polish.maybe_polish)  # the finishing touch for new videos (see gino polish)
        except Exception:
            log.exception("Polishing a video failed; trying again later")
        try:
            if time.time() - last_tiktok > 600:  # videos a restart kept from reaching TikTok go now
                last_tiktok = time.time()
                await asyncio.to_thread(tiktok.catch_up)
        except Exception:
            log.exception("Catching up on TikTok sends failed; trying again later")
        try:
            if time.time() - last_shop > 600 and not brain.mind_lock.locked():
                last_shop = time.time()
                shop_told = await asyncio.to_thread(shop_news)
            elif not shop_told and not brain.mind_lock.locked():  # he was busy last time: tell him now
                shop_told = await asyncio.to_thread(shop_news, False)
        except Exception:
            log.exception("Checking the shop's sales failed; trying again later")
        try:
            advent.catch_up()  # a December evening with nothing on his advent row yet: his habit adds one
        except Exception:
            log.exception("The advent row check failed; trying again later")
        try:
            if duck.due():  # his duck friend has a short thought of his own (or answers Gino)
                await asyncio.to_thread(duck.think)
        except Exception:
            log.exception("The duck's thought failed; he'll try again later")
        try:
            if brain.mind_lock.acquire(blocking=False):  # not while he's chatting with dad (that saves his body too)
                try:
                    body = vitals.settle(vitals.tick(vitals.load()))  # plus any pets and gifts dad left meanwhile
                    vitals.save(body)
                finally:
                    brain.mind_lock.release()
                now = time.time()
                if dreams.due(body, now):
                    await asyncio.to_thread(dreams.dream_now)
                elif inside.reflect_due(body, now):  # once a night he looks back over his days
                    await asyncio.to_thread(inside.reflect_now)
                elif not vitals.is_asleep(body, now) and now >= body.get("next_wake", 0):
                    await asyncio.to_thread(brain.take_turn)
        except Exception:
            log.exception("Gino's turn failed; trying again in a few minutes")
            with contextlib.suppress(Exception):
                b = vitals.load()
                b["next_wake"] = time.time() + 300
                vitals.save(b)
                db.event("mind", "Gino got confused for a moment (an error happened). He'll try again soon.")
        await asyncio.sleep(20)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    vitals.save(vitals.load())
    if whatsapp.enabled():
        log.info("Gino's WhatsApp line is on.")
    mode = "practice brain (no API key)" if config.FAKE_BRAIN else config.MODEL
    log.info("Gino is awake. Brain: %s. Daily budget: $%.2f", mode, config.DAILY_BUDGET_USD)
    task = asyncio.create_task(life_loop())
    brain.THINKING_MARK.unlink(missing_ok=True)  # left over from before a restart: he isn't thinking yet
    clips.resume()  # videos cut off by a restart (an update or a setting change) are filmed again
    phone = telegram.start()  # dad's phone line, if set up
    yield
    task.cancel()
    if phone:
        phone.set()


app = FastAPI(title="Gino", lifespan=lifespan)
class FreshStatic(StaticFiles):
    """Static files, but browsers must check back before reusing the site's own code and model files, so phones
    pick up a new Gino straight after an update instead of keeping an old copy for days. Unchanged files still
    come back as a tiny "not modified"."""
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if path.endswith((".js", ".html", ".css", ".json", ".glb")):
            response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/static", FreshStatic(directory=STATIC), name="static")
app.include_router(welcome.router)  # /: the welcome page that introduces Gino to everyone
app.include_router(timeline.router)  # /timeline: Gino's story so far, from gino/timeline.json
app.include_router(museum.router)  # /museum: the drawings Gino chose to hang, with the cards he wrote
app.include_router(comic.router)  # /comic: the comic strip Gino draws every week
app.include_router(roadmap.router)  # /roadmap: what's coming next for Gino, from gino/roadmap.json
app.include_router(inside.router)  # /mind: inside Gino's head, filtered like his website
app.include_router(public.router)  # Gino's public website at /blog: no password, only what he chose to publish
app.include_router(shop.router)  # /blog/shop: Gino's drawings for sale; payments happen on Stripe's own checkout
app.include_router(artstyle.router)  # /blog/periods: his art periods, with drawings he already made public
app.include_router(live.router)  # /live: anyone can watch his 3D world, nobody can talk to him there
app.include_router(stream.router)  # /stream: the picture his live TV stream shows (filmed by OBS or the server)
app.include_router(whatsapp.router)  # WhatsApp webhook: only signed requests from Meta, only dad's number
app.include_router(review.router)  # /api/review: month numbers for dad's monthly review (off until `gino review key`)


def auth(request: Request):
    if not config.PASSWORD:
        return
    given = request.headers.get("x-gino-key") or request.query_params.get("key") or ""
    if not secrets.compare_digest(given, config.PASSWORD):
        raise HTTPException(401, "Gino doesn't know you.")


@app.get("/private", response_class=HTMLResponse)
def index():  # dad's private page (chat, gifts, petting); its API calls need the password
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/api/state", dependencies=[Depends(auth)])
def state():
    body = vitals.load()
    now = time.time()
    recap.seen(now)  # dad is here
    return {
        "vitals": vitals.snapshot(body),
        "emotion": body.get("emotion"), "emotion_intensity": body.get("emotion_intensity"),
        "emotion_reason": body.get("emotion_reason"), "thought": body.get("thought"),
        "activity": body.get("activity"), "asleep": vitals.is_asleep(body, now),
        "thinking": brain.mind_lock.locked(),
        "next_wake_in": max(0, int(body.get("next_wake", now) - now)),
        "pantry": body.get("pantry", {}), "pos": body.get("pos", [7, 5]),
        "age_days": round((now - body.get("born", now)) / 86400, 2),
        "self": db.get("self", {}),
        "habitat": db.q("SELECT id,ts,name,emoji,x,y,description,kind,color,size,story,origin FROM habitat ORDER BY id"),
        "goals": db.q("SELECT id,title,why,steps,progress,status FROM goals ORDER BY status='active' DESC, updated DESC LIMIT 30"),
        "brain": "practice" if config.FAKE_BRAIN else config.MODEL,
        "spent_today": round(brain.spent_today(), 3), "budget": config.DAILY_BUDGET_USD,
        "foods": {k: v[2] for k, v in vitals.FOODS.items()},
        "weather": vitals.weather(brain.local_now()),
        "art": [r["filename"] for r in db.q("SELECT filename FROM creations WHERE kind='svg' ORDER BY ts DESC LIMIT 6")],
        "news": {"today": news.today(brain.local_now()), "recent": news.recent(7)} if news.enabled() else None,
        "duck": duck.private_state(),
        "advent": advent.public_state(brain.local_now()),
    }


@app.get("/api/recap", dependencies=[Depends(auth)])
def since_last_visit():
    """'Since your last visit...': what Gino did while dad was away (free: built from his own records)."""
    return recap.for_dad()


@app.get("/api/life", dependencies=[Depends(auth)])
def life():
    """Keepsakes with stories, dream inventions, time capsules and art periods, for dad's private page.
    A capsule's contents stay sealed (even from dad) until Gino digs it up."""
    caps = []
    for c in db.q("SELECT * FROM capsules ORDER BY ts DESC"):
        sealed = c["opened"] is None
        caps.append({"id": c["id"], "ts": c["ts"], "open_after": c["open_after"], "opened": c["opened"],
                     **({} if sealed else {k: c[k] for k in ("favourite", "prediction", "letter", "reflection")})})
    return {
        "keepsakes": db.q("SELECT id,ts,name,emoji,story,origin FROM habitat WHERE story!='' ORDER BY ts DESC"),
        "inventions": db.q("SELECT i.id,i.ts,i.name,i.idea,i.emoji,i.status,i.sessions,i.needed,i.twist,i.opinion,"
                           "i.log,c.filename AS sketch FROM inventions i LEFT JOIN creations c ON c.id=i.sketch_id "
                           "ORDER BY i.ts DESC"),
        "capsules": caps,
        "periods": artstyle.overview(public_only=False),
    }


@app.get("/api/feed", dependencies=[Depends(auth)])
def feed(kind: str = "events", limit: int = 60):
    limit = max(1, min(limit, 300))
    tables = {
        "events": "SELECT ts,kind,text FROM events",
        "journal": "SELECT ts,text,emotion FROM journal",
        "memories": "SELECT ts,text,importance,tags FROM memories",
        "creations": "SELECT id,ts,kind,title,filename,note FROM creations",
        "chat": "SELECT id,ts,sender,text FROM chat",
        "dreams": "SELECT d.id,d.ts,d.title,d.story,d.symbols,d.feeling,d.longing,d.strangeness,c.filename "
                  "FROM dreams d LEFT JOIN creations c ON c.id=d.creation_id",
    }
    if kind not in tables:
        raise HTTPException(404)
    rows = db.q(tables[kind] + (" ORDER BY d.ts" if kind == "dreams" else " ORDER BY ts") + " DESC LIMIT ?", (limit,))
    return list(reversed(rows)) if kind == "chat" else rows


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/chat", dependencies=[Depends(auth)])
async def chat(msg: ChatIn):
    reply = await asyncio.to_thread(brain.chat, msg.text.strip())
    return {"reply": reply}


class GiftIn(BaseModel):
    food: str


@app.post("/api/gift", dependencies=[Depends(auth)])
def gift(g: GiftIn):
    food = g.food.lower().strip()
    if food not in vitals.FOODS:
        raise HTTPException(400, "Gino doesn't know that food.")
    vitals.leave("gift", food)
    db.event("gift", f"Dad left a {food} in the pantry.")
    _settle_if_free()
    return {"ok": True}


@app.post("/api/pet", dependencies=[Depends(auth)])
def pet():
    """Dad petted Gino in the 3D world."""
    vitals.leave("pet")
    _settle_if_free()
    return {"ok": True}


def _settle_if_free() -> None:
    """Hand dad's pet or gift to Gino now if he isn't busy thinking. If he is, never wait: it's written down and
    he gets it the moment he's free (see vitals.leave). Waiting here used to freeze the whole website."""
    if brain.mind_lock.acquire(blocking=False):
        try:
            vitals.save(vitals.settle(vitals.load()))
        finally:
            brain.mind_lock.release()


@app.post("/api/nudge", dependencies=[Depends(auth)])
def nudge():
    """Let Gino take a turn now (handy for testing)."""
    body = vitals.load()
    body["next_wake"] = 0
    body["asleep_until"] = 0
    vitals.save(body)
    return {"ok": True}


# ---------------------------------------------------------------- Christmas (christmas.py)

@app.get("/api/christmas", dependencies=[Depends(auth)])
def christmas_state():
    """The countdown, the presents under Gino's tree and the present he wrapped for dad (sealed until Christmas)."""
    return christmas.for_dad()


class PresentIn(BaseModel):
    what: str = Field(min_length=1, max_length=60)
    emoji: str = Field(default="", max_length=8)


@app.post("/api/christmas/present", dependencies=[Depends(auth)])
def christmas_present(p: PresentIn):
    """Dad puts a present for Gino under the tree (he types what's inside)."""
    msg = christmas.dad_wraps(p.what, p.emoji)
    if not msg.startswith("Your present"):
        raise HTTPException(409, msg)
    return {"ok": True, "message": msg, **christmas.for_dad()}


@app.post("/api/christmas/open", dependencies=[Depends(auth)])
def christmas_open():
    """Dad unwraps the present Gino made him (only from Christmas Day)."""
    if not christmas.dad_opens():
        raise HTTPException(409, "Not yet! It opens on Christmas Day.")
    return christmas.for_dad()


@app.get("/creations/{filename}", dependencies=[Depends(auth)])
def creation(filename: str):
    if not re.fullmatch(r"[a-z0-9\-]+\.(svg|md|txt)", filename):
        raise HTTPException(404)
    path = config.DATA_DIR / "creations" / filename
    if not path.exists():
        raise HTTPException(404)
    if filename.endswith(".svg"):
        return FileResponse(path, media_type="image/svg+xml",
                            headers={"Content-Security-Policy": "script-src 'none'"})
    return PlainTextResponse(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- videos (clips) and TikTok

@app.get("/api/clips", dependencies=[Depends(auth)])
def clip_list():
    return {"on": clips.available(), "clips": clips.listing(), "kinds": clips.KIND_NAMES, "tiktok": tiktok.status(),
            "polisher": polish.mode(), "look": config.CLIP_LOOK}


class ClipIn(BaseModel):
    kind: str = ""


@app.post("/api/clips", dependencies=[Depends(auth)])
def clip_make(c: ClipIn):
    try:
        return {"id": clips.make(c.kind, by="dad")}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@app.get("/clips/{cid}.mp4", dependencies=[Depends(auth)])
def clip_video(cid: int, download: int = 0, raw: int = 0):
    path = clips.path(cid, raw=bool(raw))
    if not path:
        raise HTTPException(404)
    return FileResponse(path, media_type="video/mp4", filename=path.name if download else None,
                        content_disposition_type="attachment" if download else "inline")


@app.delete("/api/clips/{cid}", dependencies=[Depends(auth)])
def clip_delete(cid: int):
    try:
        return {"message": clips.delete(cid)}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@app.get("/api/clips/polish", dependencies=[Depends(auth)])
def clip_polish_queue():
    """Dad's PC asks which clips it should polish in FilmCraft."""
    return {"clips": clips.polish_queue()}


@app.put("/api/clips/{cid}/polished", dependencies=[Depends(auth)])
async def clip_polished(cid: int, request: Request, failed: int = 0):
    """Dad's PC sends back the polished video (or, with failed=1, a short note saying why it couldn't)."""
    size = int(request.headers.get("content-length") or 0)
    if size > clips.MAX_POLISHED:
        raise HTTPException(413, "That video is too big.")
    data = await request.body()
    if failed:
        clips.polish_failed(cid, data[:300].decode(errors="replace"))
        return {"message": "Noted. Gino will use the original."}
    try:
        return {"message": await asyncio.to_thread(clips.save_polished, cid, data)}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@app.get("/api/tiktok/connect", dependencies=[Depends(auth)])
def tiktok_connect():
    try:
        return {"url": tiktok.connect_url()}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@app.get("/tiktok/callback", response_class=HTMLResponse)
def tiktok_callback(code: str = "", state: str = "", error: str = ""):
    """TikTok sends dad back here after he says yes. The one-time 'state' proves he started it from his page."""
    import html as _h
    if error or not code:
        msg = "TikTok wasn't connected (you pressed cancel, or TikTok said no). You can try again from your page."
    else:
        try:
            name = tiktok.finish_connect(code, state)
            msg = f"🎉 TikTok is connected{(' as ' + name) if name else ''}! You can close this and go back to Gino."
        except RuntimeError as e:
            msg = str(e)
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                        f"<title>Gino and TikTok</title><body style='font:18px system-ui;max-width:520px;margin:15vh auto;"
                        f"padding:0 16px;text-align:center'><p>{_h.escape(msg)}</p><p><a href='/private'>Back to Gino</a></p>",
                        headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})


@app.post("/api/tiktok/disconnect", dependencies=[Depends(auth)])
def tiktok_disconnect():
    tiktok.disconnect()
    return {"ok": True}


@app.get("/api/tiktok/creator", dependencies=[Depends(auth)])
def tiktok_creator():
    try:
        return tiktok.creator()
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


class TikTokIn(BaseModel):
    title: str = Field(default="", max_length=2200)
    privacy: str = ""
    allow_comment: bool = False
    allow_duet: bool = False
    allow_stitch: bool = False
    consent: bool = False


@app.post("/api/clips/{cid}/tiktok", dependencies=[Depends(auth)])
def clip_to_tiktok(cid: int, t: TikTokIn):
    if not t.consent:
        raise HTTPException(400, "Please agree to TikTok's terms first.")
    try:
        return {"message": tiktok.send(cid, t.title, t.privacy, t.allow_comment, t.allow_duet, t.allow_stitch)}
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None
