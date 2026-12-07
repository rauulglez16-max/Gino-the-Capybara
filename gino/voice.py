"""Cartoon Gino's own voice: in his cartoon videos he says his speech bubbles out loud.

An offline voice (Piper, "kathleen", about 60 MB), made higher and a little quicker so it sounds like a small, cheerful
cartoon character (the voice dad picked, "A: Bright"). No AI service and nothing from his budget. The server fetches
the voice by itself the first time it's needed; until it's there (or if it can't be fetched), videos are made as
before, just without his voice. `gino clips voice off` turns it off.

Only his speech bubbles and the captions in his own words are spoken, and they went through public.check() when the
clip was planned.
"""
import logging
import os
import re
import tarfile
import tempfile
import threading
import time
import urllib.request
import wave

from . import config

log = logging.getLogger("gino.voice")

URL = "https://github.com/rhasspy/piper/releases/download/v0.0.2/voice-en-us-kathleen-low.tar.gz"
NAME = "en-us-kathleen-low.onnx"
PITCH, TEMPO = 1.28, 0.82  # higher (and so quicker), then slowed a touch: a small, bright cartoon voice
VOLUME = 1.8               # over his meadow sounds (a limiter keeps the loud bits from crackling)
FASTEST = 1.35            # a line that has little time is said up to this much quicker
RETRY = 6 * 3600           # after a failed fetch, wait this long before trying again
_fetching = threading.Lock()

_NOT_SPOKEN = re.compile(r"[^\w\s.,!?'’\-:;()&%]", re.UNICODE)


def folder():
    return config.DATA_DIR / "voices"


def path() -> str:
    """His voice file, or '' while it isn't on this server (or the voice library isn't installed)."""
    p = folder() / NAME
    if not (p.exists() and (folder() / (NAME + ".json")).exists()):
        return ""
    return str(p) if installed() else ""


def installed() -> bool:
    """Is the voice library (piper-tts, in requirements.txt) on this server?"""
    import importlib.util
    return importlib.util.find_spec("piper") is not None


def wanted() -> bool:
    return config.CLIP_VOICE


def ready() -> bool:
    return wanted() and bool(path())


def fetch_soon() -> None:
    """Fetch his voice in the background if it isn't here yet (so the next video has it). Never blocks."""
    if not wanted() or path() or not installed() or _fetching.locked():
        return
    failed = folder() / ".failed"
    if failed.exists() and time.time() - failed.stat().st_mtime < RETRY:
        return
    threading.Thread(target=fetch, daemon=True, name="gino-voice").start()


def fetch() -> bool:
    """Download and unpack his voice. True if it's here afterwards."""
    with _fetching:
        if path():
            return True
        if not installed():
            log.warning("Gino's voice needs the voice library (piper-tts): pip install -r requirements.txt")
            return False
        d = folder()
        d.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=d) as tmp:
                tgz = os.path.join(tmp, "v.tgz")
                with urllib.request.urlopen(URL, timeout=60) as r, open(tgz, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                with tarfile.open(tgz) as t:
                    for want in (NAME, NAME + ".json"):
                        member = t.getmember(want)  # only these two files, nothing else from the archive
                        src = t.extractfile(member)
                        with open(os.path.join(tmp, want), "wb") as f:
                            f.write(src.read())
                for want in (NAME + ".json", NAME):  # the .onnx last: path() checks for it
                    os.replace(os.path.join(tmp, want), d / want)
            (d / ".failed").unlink(missing_ok=True)
            log.info("Gino's cartoon voice is installed")
            return True
        except Exception as e:  # noqa: BLE001  (no voice is fine: videos are made without it)
            log.warning("Couldn't fetch Gino's voice: %s", e)
            (d / ".failed").touch()
            return False


def status() -> str:
    """One line for `gino clips`: is cartoon Gino's voice ready, and if not, why."""
    if not wanted():
        return "off (gino clips voice on)"
    if path():
        return "ready"
    if not installed():
        return "the voice library isn't installed yet (gino update)"
    failed = folder() / ".failed"
    if failed.exists():
        return "couldn't download it last time; it tries again with the next cartoon video"
    return "not downloaded yet; it downloads with the next cartoon video (about a minute)"


def speakable(text: str) -> str:
    """What he says: the bubble's words without emoji or fancy quotes."""
    text = str(text or "").replace("…", ".").replace("“", "").replace("”", "")
    text = " ".join(_NOT_SPOKEN.sub(" ", text).split()).strip(" -:;,")
    return text if re.search(r"[A-Za-z]{2}", text) else ""


def lines(job: dict) -> list[dict]:
    """His speech bubbles (and the captions in his own words), in order: {shot, caption, at (seconds into the video), say}."""
    out, t = [], 0.0
    for si, s in enumerate(job.get("shots", [])):
        for ci, c in enumerate(s.get("captions", [])):
            if (c.get("style") == "speech" or c.get("his")) and speakable(c.get("text")):
                out.append({"shot": si, "caption": ci, "at": t + float(c.get("at") or 0) + 0.1,
                            "say": speakable(c["text"])})
        t += s["dur"]
    return sorted(out, key=lambda l: l["at"])


def speak(job: dict, tmp: str) -> list[tuple[str, float, float, float]]:
    """Say each bubble: [(wav file, start, seconds, speed)]. Every bubble is said: a line that would run into the next
    one (or past the end of the video) is said a little quicker, and if it still doesn't fit it starts a moment later.
    Also writes how long each line lasts into the job's captions ("said"), so his cartoon mouth moves for as long as
    he talks."""
    from piper import PiperVoice, SynthesisConfig
    voice = PiperVoice.load(path())
    cfg = SynthesisConfig(length_scale=0.95, noise_scale=0.75, noise_w_scale=0.8)
    total = sum(s["dur"] for s in job["shots"])
    said = lines(job)
    out, free = [], 0.0
    for i, line in enumerate(said):
        f = os.path.join(tmp, f"gino{i}.wav")
        with wave.open(f, "wb") as w:
            voice.synthesize_wav(line["say"], w, syn_config=cfg)
        with wave.open(f) as w:
            secs = w.getnframes() / float(w.getframerate()) / (PITCH * TEMPO)
        start = max(line["at"], free + 0.1)
        end = said[i + 1]["at"] if i + 1 < len(said) else total - 0.3  # when the next line wants to start
        room = max(end - start, 0.1)
        speed = min(max(secs / room, 1.0), FASTEST)  # quicker only when it has to be, and never squeaky-fast
        secs /= speed
        if start > total - 0.6:  # no time left at all
            break
        out.append((f, round(start, 3), round(secs, 3), round(speed, 3)))
        free = start + secs
        cap = job["shots"][line["shot"]]["captions"][line["caption"]]
        cap["said"] = round(start - (line["at"] - 0.1), 3), round(secs, 3)  # (delay after the bubble, length)
    return out


def mix(voices: list[tuple], first_input: int, rate: int) -> tuple[list[str], list[str]]:
    """ffmpeg inputs and filter parts that put his lines in place: labels [gv0], [gv1]..."""
    args, parts = [], []
    for i, (f, start, _secs, *speed) in enumerate(voices):
        args += ["-i", f]
        tempo = TEMPO * (speed[0] if speed else 1.0)
        parts.append(f"[{first_input + i}:a]asetrate={rate}*{PITCH},aresample=48000,atempo={tempo:.4f},"
                     f"volume={VOLUME},adelay={int(start * 1000)}:all=1[gv{i}]")
    return args, parts


def rate() -> int:
    import json
    try:
        with open(path() + ".json") as f:
            return int(json.load(f)["audio"]["sample_rate"])
    except (OSError, ValueError, KeyError):
        return 16000
