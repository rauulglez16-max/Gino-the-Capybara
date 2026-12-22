"""Gino's Bluesky account: he can post short updates about his day. Post only, nothing else.

Safety rules, all enforced here rather than trusted to the model:
- Gino can only create new top-level posts. There is no code to reply, quote, like, follow, DM or read
  mentions, so nobody on Bluesky can talk to him through it.
- Every post goes through the same privacy filter as his public website (public.check), plus a few extra
  rules: no @mentions and no links except to his own website.
- At most GINO_SOCIAL_MAX_PER_DAY posts in any 24 hours, at least GINO_SOCIAL_MIN_GAP_MINUTES apart.
- It's off unless dad switches it on (GINO_SOCIAL=1) and gives it a handle and an app password.
- Every post is saved in the `social_posts` table and shown on his public website.
- Posts carry one or two #tags (his own, or a fitting pair added here) so people who follow #capybara and the like
  can find him. Tags are made clickable for Bluesky's search. At most MAX_TAGS, so posts never look like spam.

Uses Bluesky's public HTTP API (https://docs.bsky.app) with the standard library, so no new dependencies.
"""
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request

from . import config, db, photo, public

log = logging.getLogger("gino.social")

MAX_CHARS = 300  # Bluesky's limit is 300 graphemes; counting characters is stricter, so always safe
_MENTION = re.compile(r"(?<![\w/])@[\w.-]+")
_URL = re.compile(r"https?://[^\s<>\"')\]]*[^\s<>\"')\].,!?;:]")
_TAG = re.compile(r"(?<![\w&#/])#([A-Za-z][A-Za-z0-9_]{1,40})")
MAX_TAGS = 3
# a fitting tag for what a post is about (first match wins); #capybara goes on every post that has no tags of its own
TOPIC_TAGS = [
    (r"\b(paint|painting|painted|drew|draw|drawing|sketch|art|artwork|colou?rs?)\b", "AIart"),
    (r"\b(dream|dreams|dreamed|dreamt)\b", "dreams"),
    (r"\b(advent|christmas|xmas|santa|bauble|festive)\b", "Christmas"),
    (r"\b(snow|snowy|snowman|snowflakes?)\b", "snow"),
    (r"\b(moon|stars?|saturn|planets?|telescope|comet|galaxy|sky at night)\b", "astronomy"),
    (r"\b(duck|ducks|duckling)\b", "duck"),
    (r"\b(poem|poems|poetry|haiku|verse)\b", "poetry"),
    (r"\b(garden|gardening|flowers?|tulips?|seeds?|sprouts?|veg(etables?)?)\b", "gardening"),
    (r"\b(blossom|sakura|cherry)\b", "sakura"),
    (r"\b(autumn|leaves|pumpkins?)\b", "autumn"),
    (r"\b(pond|swim|swimming|bath|spa|hot spring)\b", "chill"),
    (r"\b(nap|napping|sleepy|snooze|cosy|cozy)\b", "cozy"),
    (r"\b(built|build|building|made|making|invent\w*)\b", "AIart"),
]


def configured() -> bool:
    return bool(config.SOCIAL_ON and config.BLUESKY_HANDLE and config.BLUESKY_APP_PASSWORD)


def profile_url() -> str:
    return f"https://bsky.app/profile/{config.BLUESKY_HANDLE}" if config.BLUESKY_HANDLE else ""


# ---------------------------------------------------------------- rules

def _recent(seconds: float) -> list[dict]:
    return db.q("SELECT ts FROM social_posts WHERE status='posted' AND ts>? ORDER BY ts DESC",
                (time.time() - seconds,))


def wait_minutes() -> int:
    """0 if Gino may post now, else how many minutes until he can."""
    if _photo_post["busy"]:  # a photo post is on its way: it counts as one just made
        return max(1, config.SOCIAL_MIN_GAP_MINUTES)
    now = time.time()
    day = _recent(24 * 3600)
    waits = []
    if len(day) >= config.SOCIAL_MAX_PER_DAY:
        waits.append(day[config.SOCIAL_MAX_PER_DAY - 1]["ts"] + 24 * 3600 - now)
    if day and now - day[0]["ts"] < config.SOCIAL_MIN_GAP_MINUTES * 60:
        waits.append(day[0]["ts"] + config.SOCIAL_MIN_GAP_MINUTES * 60 - now)
    return max(0, int(max(waits, default=0) // 60) + (1 if waits else 0))


def problem(text: str) -> str | None:
    """Why this can't go on Bluesky, or None if it's fine."""
    if not text:
        return "The post was empty."
    if len(text) > MAX_CHARS:
        return f"Too long: {len(text)} characters, Bluesky allows {MAX_CHARS}. Make it shorter."
    found = public.check(text)
    if found:
        return found.replace("public website", "Bluesky account")
    if len(_TAG.findall(text)) > MAX_TAGS:
        return f"Too many #tags: {MAX_TAGS} at most, one or two is best."
    if _MENTION.search(text):
        return "No @mentions: you only post about your own day, you don't talk to other accounts."
    home = config.PUBLIC_URL.rstrip("/")
    for url in _URL.findall(text):
        if not home or not (url == home or url.startswith(home + "/")):
            return ("The only links you may post are to your own website"
                    + (f" ({home}/blog)." if home else ", and its address isn't set up, so no links for now."))
    return None


# ---------------------------------------------------------------- Bluesky API

def _call(method: str, body: dict, token: str = "") -> dict:
    req = urllib.request.Request(
        f"{config.BLUESKY_SERVICE.rstrip('/')}/xrpc/{method}", data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "gino-capybara",
                 **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError(f"Bluesky said {e.code} {msg}".strip()) from None


def _login() -> dict:
    return _call("com.atproto.server.createSession",
                 {"identifier": config.BLUESKY_HANDLE, "password": config.BLUESKY_APP_PASSWORD})


def _facets(text: str) -> list[dict]:
    """Make links and #tags clickable. Bluesky wants byte offsets in UTF-8."""
    out = []
    for m in _URL.finditer(text):
        start = len(text[:m.start()].encode())
        out.append({"index": {"byteStart": start, "byteEnd": start + len(m.group(0).encode())},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": m.group(0)}]})
    links = [(f["index"]["byteStart"], f["index"]["byteEnd"]) for f in out]
    for m in _TAG.finditer(text):
        start = len(text[:m.start()].encode())
        end = start + len(m.group(0).encode())
        if any(a <= start < b for a, b in links):  # a # inside one of his own links is part of the link
            continue
        out.append({"index": {"byteStart": start, "byteEnd": end},
                    "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1)}]})
    return sorted(out, key=lambda f: f["index"]["byteStart"])


def with_tags(text: str) -> str:
    """Add one or two fitting #tags if Gino didn't write any himself (only when they fit in the post)."""
    if _TAG.search(text):
        return text
    low = _URL.sub(" ", text.lower())
    tags = ["capybara"]
    for pattern, tag in TOPIC_TAGS:
        if re.search(pattern, low):
            tags.append(tag)
            break
    for n in (len(tags), 1):
        tagged = text.rstrip() + "\n\n" + " ".join("#" + t for t in tags[:n])
        if len(tagged) <= MAX_CHARS:
            return tagged
    return text


def _upload(jpeg: bytes, token: str) -> dict:
    req = urllib.request.Request(f"{config.BLUESKY_SERVICE.rstrip('/')}/xrpc/com.atproto.repo.uploadBlob",
                                 data=jpeg, method="POST", headers={"Content-Type": "image/jpeg",
                                 "User-Agent": "gino-capybara", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["blob"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Bluesky said {e.code} to the photo") from None


def _send(text: str, jpeg: bytes = b"", alt: str = "") -> str:
    s = _login()
    record = {"$type": "app.bsky.feed.post", "text": text, "langs": ["en"],
              "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())}
    facets = _facets(text)
    if facets:
        record["facets"] = facets
    if jpeg:
        w, h = photo.SIZE
        record["embed"] = {"$type": "app.bsky.embed.images", "images": [
            {"alt": alt, "image": _upload(jpeg, s["accessJwt"]), "aspectRatio": {"width": w, "height": h}}]}
    r = _call("com.atproto.repo.createRecord",
              {"repo": s["did"], "collection": "app.bsky.feed.post", "record": record}, s["accessJwt"])
    return r.get("uri", "")


def web_link(uri: str) -> str:
    """at://did/app.bsky.feed.post/rkey -> https://bsky.app/profile/did/post/rkey"""
    m = re.fullmatch(r"at://([^/]+)/app\.bsky\.feed\.post/([\w~.:-]+)", uri or "")
    return f"https://bsky.app/profile/{m.group(1)}/post/{m.group(2)}" if m else ""


# ---------------------------------------------------------------- what Gino calls

DEFAULT_ALT = "A photo from Gino's 3D world: a small brown capybara in his meadow by the lake."


def post(text: str, take_photo: str = "", alt: str = "") -> str:
    """take_photo: '' for text only, 'selfie' (close-up of Gino) or 'wide' (his whole home)."""
    text, alt = str(text or "").strip(), " ".join(str(alt or "").split())[:900]
    if not configured():
        return "You don't have a Bluesky account switched on right now."
    why = problem(text)
    if why:
        return "Not posted. " + why
    text = with_tags(text)  # one or two #tags so people who like capybaras can find him
    if take_photo and alt and public.check(alt):
        return "Not posted. The photo description: " + public.check(alt).replace("public website", "Bluesky account")
    if take_photo and not photo.available():
        return "Not posted: your camera isn't set up yet, so you can't add photos. Post without one."
    wait = wait_minutes()
    if wait:
        return (f"Not posted: you can post at most {config.SOCIAL_MAX_PER_DAY} times a day, at least "
                f"{config.SOCIAL_MIN_GAP_MINUTES} minutes apart. You can post again in about {wait} minutes.")
    if take_photo:
        # The photo is taken in the background. A server photo takes a minute or more (several while a video films),
        # and taking it inside Gino's turn kept his whole mind busy all that time: dad's messages waited, and so did
        # everything else he wanted to do. The picture is of his world as it is right now, when he asked for it.
        with _photo_lock:
            if _photo_post["busy"]:
                return "Not posted: your last photo post is still on its way. Give it a few minutes."
            _photo_post["busy"] = True
        try:
            state = photo.scene_state()
            threading.Thread(target=_post_with_photo, args=(text, take_photo, alt or DEFAULT_ALT, state),
                             daemon=True, name="bluesky-photo").start()
        except Exception:
            _photo_post["busy"] = False
            raise
        return ("Posting on Bluesky with your photo! 🦋 Your camera is taking it now and the post goes up in a few "
                "minutes (if the camera can't manage, it goes up without the photo).")
    return _publish(text)


_photo_lock = threading.Lock()
_photo_post = {"busy": False}  # a photo post is on its way (counts as a post for the gap between posts)


def _post_with_photo(text: str, shot: str, alt: str, state: dict) -> None:
    try:
        try:
            jpeg = photo.take(shot, state)
        except RuntimeError as e:
            log.info("No photo for the Bluesky post (%s); posting without one", e)
            db.event("social", f"his camera couldn't take the photo ({e}), so the post went up without it")
            jpeg = b""
        _publish(text, jpeg, alt)
    except Exception:  # noqa: BLE001  (never let a background post take anything else down)
        log.exception("Bluesky photo post failed")
    finally:
        _photo_post["busy"] = False


def _publish(text: str, jpeg: bytes = b"", alt: str = "") -> str:
    try:
        uri = _send(text, jpeg, alt)
    except Exception as e:  # network trouble or Bluesky refusing: tell Gino, never crash his turn
        log.warning("Bluesky post failed: %s", e)
        db.x("INSERT INTO social_posts(ts,text,uri,status) VALUES(?,?,?,?)", (time.time(), text, "", "failed"))
        db.event("social", "Bluesky didn't take his post (maybe it was down)")
        return "Bluesky didn't take the post (maybe it's down). Try again another time."
    pid = db.x("INSERT INTO social_posts(ts,text,uri,status,alt) VALUES(?,?,?,?,?)",
               (time.time(), text, uri, "posted", alt if jpeg else ""))
    if jpeg:
        db.x("UPDATE social_posts SET photo=? WHERE id=?", (photo.save(pid, jpeg), pid))
    db.event("social", ("posted a photo on Bluesky: " if jpeg else "posted on Bluesky: ") + text[:120])
    return "Posted on Bluesky" + (" with your photo" if jpeg else "") + "! 🦋"


def context_lines() -> str:
    """What Gino sees about his Bluesky account each turn."""
    if not configured():
        return ""
    last = db.q("SELECT ts,text FROM social_posts WHERE status='posted' ORDER BY ts DESC LIMIT 3")
    wait = wait_minutes()
    lines = [f"\n## Your Bluesky account (@{config.BLUESKY_HANDLE}, public)",
             "You can post now with social_post." if not wait else f"You can post again in about {wait} minutes."]
    if photo.available():
        lines.append("Your camera works: social_post can attach a selfie or a wide photo of your home.")
    if last:
        lines.append("Your latest posts: " + " | ".join(
            f"({time.strftime('%d %b %H:%M', time.localtime(p['ts']))}) {p['text'][:140]}" for p in last))
    return "\n".join(lines)


def recent_public(n: int = 5) -> list[dict]:
    return db.q("SELECT id,ts,text,uri,photo,alt FROM social_posts WHERE status='posted' ORDER BY ts DESC LIMIT ?",
                (n,))


if __name__ == "__main__":  # `python -m gino.social test` checks the login without posting anything
    import sys
    if sys.argv[1:] == ["test"]:
        if not (config.BLUESKY_HANDLE and config.BLUESKY_APP_PASSWORD):
            sys.exit("No Bluesky handle or app password set.")
        try:
            print(f"Logged in to Bluesky as @{_login().get('handle', config.BLUESKY_HANDLE)}. Nothing was posted.")
        except Exception as e:
            sys.exit(f"Couldn't log in: {e}")
    else:
        print("usage: python -m gino.social test")
