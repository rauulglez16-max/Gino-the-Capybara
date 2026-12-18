"""Gino's songs: he writes little songs about his day, and in his cartoon videos he sings them.

Writing: Gino writes a song himself whenever he feels like it (the write_song tool, in his own words). If he hasn't
written one for a while, a quick, cheap helper writes one from his day for his next song video, in his voice
(SONG_MODEL, a few tenths of a cent). Every line goes through public.check() first: his songs are for the whole world.

Singing: no AI service and nothing from his budget. Each word is said by his own cartoon voice (Piper "kathleen",
voice.py), then moved onto the note of a tune that is made up for the song (a happy major key, four chords) and
stretched to the note's length, with a little vibrato on long notes, so he really sings it. A cheerful backing track
(marimba, plucked strings, bass and a soft beat) is made at the same time, so the tune and the backing always fit.
Everything is numpy, on the server's own computer, in a few seconds.
"""
import json
import logging
import math
import os
import random
import re
import time
import wave

from . import config, db, public

log = logging.getLogger("gino.song")

SR = 44100                 # the finished song
BPM = 104                  # a bouncy kids'-song tempo
BEAT = 60 / BPM
BAR = 4 * BEAT
CHORDS = [[48, 55, 64], [43, 55, 62], [45, 57, 64], [41, 53, 60]]  # C, G, Am, F: the happiest four chords there are
CHORD_TONES = [{0, 4, 7}, {7, 11, 2}, {9, 0, 4}, {5, 9, 0}]
SCALE = [60, 62, 64, 65, 67, 69, 71, 72, 74]  # C major, middle C up to the D above: easy for a small voice
LINES, MAX_LINE = 4, 60    # four short lines (two little verses that rhyme)
MIN_SYLLABLES, MAX_SYLLABLES = 3, 12
INTRO_BARS, LINE_BARS, OUTRO_BARS = 1, 2, 1
VOICE_GAIN = 1.0
FRESH_DAYS = 3             # a song he wrote in the last few days is worth a video


def _schema() -> None:
    db.x("""CREATE TABLE IF NOT EXISTS songs (
      id INTEGER PRIMARY KEY, ts REAL NOT NULL, title TEXT NOT NULL, lines TEXT NOT NULL,
      mood TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT 'gino')""")


_schema()

# ---------------------------------------------------------------- the words

_WORD = re.compile(r"[A-Za-z][A-Za-z'’]*|\d+")


def words(line: str) -> list[str]:
    return [w.replace("’", "'") for w in _WORD.findall(line or "")]


def syllables(word: str) -> int:
    """A good guess at how many syllables a word has (how many notes it gets)."""
    w = word.lower().strip("'")
    if w.isdigit():
        return max(1, len(w))
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$", "", w)  # silent endings: "cakes", "named", "home"
    w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]{1,2}", w)))


def clean_lines(lines) -> list[str]:
    out = []
    for line in lines or []:
        line = " ".join(str(line or "").split())[:MAX_LINE].strip()
        if words(line):
            out.append(line)
    return out


def check(title: str, lines: list[str]) -> str | None:
    """Why this song can't be sung, or None if it's fine."""
    if len(lines) != LINES:
        return f"A song is {LINES} short lines (two little verses)."
    for line in lines:
        n = sum(syllables(w) for w in words(line))
        if not MIN_SYLLABLES <= n <= MAX_SYLLABLES:
            return (f"'{line}' is too {'short' if n < MIN_SYLLABLES else 'long'} to sing: keep every line between "
                    f"{MIN_SYLLABLES} and {MAX_SYLLABLES} syllables (about 4 to 8 words).")
    return public.check(title, *lines)


def write(title: str, lines, mood: str = "", by: str = "gino") -> tuple[int | None, str]:
    """Keep a new song. Returns (id, what happened) or (None, why not)."""
    title = " ".join(str(title or "").split())[:50]
    lines = clean_lines(lines)
    why = check(title, lines) if title else "Your song needs a title."
    if why:
        return None, why
    sid = db.x("INSERT INTO songs(ts,title,lines,mood,by) VALUES(?,?,?,?,?)",
               (time.time(), title, json.dumps(lines, ensure_ascii=False), str(mood or "")[:30], by))
    db.event("song", f"wrote a song: '{title}'")
    return sid, f"You wrote '{title}'. You'll sing it in your next song video."


def _row(r: dict) -> dict:
    return {**r, "lines": json.loads(r["lines"])}


def get(sid: int) -> dict | None:
    rows = db.q("SELECT * FROM songs WHERE id=?", (sid,))
    return _row(rows[0]) if rows else None


def recent(n: int = 5) -> list[dict]:
    return [_row(r) for r in db.q("SELECT * FROM songs ORDER BY id DESC LIMIT ?", (n,))]


def unsung(since: float = 0, sung=lambda sid: False) -> list[dict]:
    """His songs not filmed yet (newest first)."""
    return [_row(r) for r in db.q("SELECT * FROM songs WHERE ts>=? ORDER BY id DESC", (since,)) if not sung(r["id"])]


# ---- when he hasn't written one: a quick helper writes one in his voice, from his day

SONG_TOOL = {"name": "song", "description": "A little song.", "input_schema": {
    "type": "object", "required": ["title", "lines"], "properties": {
        "title": {"type": "string", "description": "2 to 5 words"},
        "lines": {"type": "array", "items": {"type": "string"}, "minItems": LINES, "maxItems": LINES,
                  "description": "4 short lines, 5 to 9 syllables each; lines 1+2 rhyme and lines 3+4 rhyme"},
        "mood": {"type": "string"}}}}

_PROMPT = """You are Gino, a cheerful capybara who lives in a little meadow world of his own. Write a tiny, sweet
song (for a kids' cartoon) about your day, in your own words, first person. Four short lines, 5 to 9 syllables each,
simple words a child knows, lines 1 and 2 rhyme, lines 3 and 4 rhyme. Use one or two real things from your day below.
No emoji, no hashtags, no people's names, nothing about anyone else.

Your day:
{day}"""


def _fallback(day: list[str], rng: random.Random) -> tuple[str, list[str], str]:
    """Without a model (practice mode): a song from a few templates, with one real thing from his day."""
    thing = next((d for d in day if d.startswith("I built")), "")
    m = re.match(r"I built an? (.+)", thing)
    made = (m.group(1) if m else "").split()[:2]
    made_line = f"I built a {' '.join(made)} today" if made else "I nibbled grass today"
    return rng.choice([
        ("My Happy Day", ["The sun is warm, the grass is green", "The comfiest meadow you have seen",
                          made_line, "And now I sing hooray"], "happy"),
        ("Splish Splash", ["I splash and paddle in my pond", "Of all my things I'm very fond",
                           made_line, "Hip hip hip hooray"], "joyful"),
        ("Little Capybara", ["A little capybara, that is me", "As happy as can be",
                             made_line, "Come back and play"], "cheerful"),
    ])


def day_facts() -> list[str]:
    """A few safe things from his day to sing about."""
    since = time.time() - 86400
    facts = [f"I built a {r['name']}" for r in db.q(
        "SELECT name FROM habitat WHERE ts>=? ORDER BY id DESC LIMIT 2", (since,))]
    try:
        from . import vitals
        v = vitals.load()
        if v.get("emotion"):
            facts.append(f"I feel {v['emotion']}")
        if v.get("activity"):
            facts.append(f"Lately I was {v['activity']}")
    except Exception:  # noqa: BLE001
        pass
    for r in db.q("SELECT kind FROM habitat ORDER BY RANDOM() LIMIT 3"):
        facts.append(f"I have a {r['kind']} in my meadow")
    return [f for f in facts if not public.check(f)]


def compose_for_video() -> dict | None:
    """A new song for his song video, when he hasn't written one lately. None if it can't be done."""
    day = day_facts()
    rng = random.Random(int(time.time()))
    title, lines, mood, by = "", [], "", "helper"
    from . import brain
    if not config.FAKE_BRAIN and brain.spent_today() < config.DAILY_BUDGET_USD:  # (out of budget: a template song)
        try:
            resp = brain.client().messages.create(
                model=config.SONG_MODEL, max_tokens=300, tools=[SONG_TOOL],
                tool_choice={"type": "tool", "name": "song"},
                messages=[{"role": "user", "content": _PROMPT.format(day="\n".join(f"- {d}" for d in day) or
                                                                     "- a quiet, cosy day")}])
            brain.record_spend("song", resp, config.SONG_MODEL)
            m = next((b.input for b in resp.content if b.type == "tool_use" and isinstance(b.input, dict)), {})
            title, lines, mood = m.get("title") or "", m.get("lines") or [], m.get("mood") or ""
        except Exception:  # noqa: BLE001
            log.exception("couldn't write a song")
    sid = None
    if title:
        sid, why = write(title, lines, mood, by)
        if not sid:
            log.info("The helper's song couldn't be used: %s", why)
    if not sid:
        sid, _ = write(*_fallback(day, rng), by="helper")
    return get(sid) if sid else None


def context_lines() -> str:
    """For Gino's turn: his songs, and the idea of writing one."""
    last = recent(1)
    if not last:
        return ("You can write songs now: write_song keeps a little four-line song about your day, and in your next "
                "song video you sing it in your cartoon voice.")
    days = (time.time() - last[0]["ts"]) / 86400
    return f"Your newest song: '{last[0]['title']}' ({'today' if days < 1 else f'{int(days)} days ago'})."


# ---------------------------------------------------------------- the tune

def _rhythm(n: int, slots: int) -> list[int]:
    """How many slots (eighth notes) each of n syllables gets, filling a line: bouncy long-short, last note held."""
    if n > slots:  # very wordy: some syllables share
        return [1] * n
    d = [1] * n
    spare = slots - n
    hold = min(spare, 4 if n <= 6 else 3 if n <= 9 else 2)
    d[-1] += hold
    spare -= hold
    i = 0
    order = list(range(0, n - 1, 2)) + list(range(1, n - 1, 2))  # every other syllable a little longer first
    while spare > 0 and order:
        d[order[i % len(order)]] += 1
        spare -= 1
        i += 1
    return d


# each line's shape on the scale (0 = C ... 8 = the high D): (where it starts, its high point, how far in, where it ends)
SHAPES = [(2, 5, 0.5, 4), (4, 7, 0.35, 2), (2, 6, 0.55, 4), (4, 7, 0.4, 0)]


def _shape(li: int, x: float) -> float:
    a, top, at, end = SHAPES[li % len(SHAPES)]
    return a + (top - a) * x / at if x < at else top + (end - top) * (x - at) / (1 - at)


def compose(lines: list[str], seed: int = 0) -> dict:
    """The song's tune and timing: when each word starts and which notes it gets (seconds from the song's start).
    Lines 1 and 3 share a tune (so it's catchy), line 2 ends up on G (a question), line 4 comes home to C."""
    rng = random.Random(seed)
    out = {"bpm": BPM, "bars": INTRO_BARS + LINES * LINE_BARS + OUTRO_BARS, "lines": []}
    contour: dict[int, list[int]] = {}
    for li, line in enumerate(lines):
        ws = words(line)
        sy = [syllables(w) for w in ws]
        n = sum(sy)
        slots = 14 if n <= 14 else 28  # eighths (sixteenths for a wordy line), leaving the last beat to breathe
        unit = BEAT / 2 if slots == 14 else BEAT / 4
        dur = _rhythm(n, slots)
        start = (INTRO_BARS + li * LINE_BARS) * BAR
        # the notes: a little walk on the scale, on the chord at strong beats; the last note lands home
        shape = contour.get(li % 2)
        pitches, pos, same = [], 0, 0
        for k in range(n):
            bar = int(pos * unit // BAR) + li * LINE_BARS
            tones = CHORD_TONES[bar % 4]
            strong = (pos * unit) % BEAT < 1e-6
            if shape and k < len(shape) - 1 and li >= 2:  # lines 3 and 4 echo the tune of lines 1 and 2
                p = shape[k]
            else:
                i = round(_shape(li, k / max(1, n - 1)) + rng.choice((-1, 0, 0, 1)))
                p = SCALE[max(0, min(len(SCALE) - 1, i))]
            if strong and (p % 12) not in tones:  # on the beat: a note of the chord
                p = min((m for m in SCALE if (m % 12) in tones), key=lambda m: (abs(m - p), m))
            if pitches and p == pitches[-1]:
                same += 1
                if same >= 2:  # not the same note three times running
                    up = _shape(li, min(1, (k + 1) / max(1, n - 1))) >= SCALE.index(p) if p in SCALE else True
                    p = SCALE[min(len(SCALE) - 1, SCALE.index(p) + 1)] if up else SCALE[max(0, SCALE.index(p) - 1)]
                    same = 0
            else:
                same = 0
            pitches.append(p)
            pos += dur[k]
        pitches[-1] = SCALE[SHAPES[li % len(SHAPES)][3]]
        if len(pitches) > 1 and abs(pitches[-2] - pitches[-1]) > 5:
            pitches[-2] = min(SCALE, key=lambda m: abs(m - (pitches[-1] + 2)))
        if li < 2:
            contour[li % 2] = pitches
        # words and their notes
        k, pos, wout = 0, 0, []
        for w, s in zip(ws, sy):
            notes = []
            for _ in range(s):
                notes.append([pitches[k], round(start + pos * unit, 4), round(dur[k] * unit, 4)])
                pos += dur[k]
                k += 1
            wout.append({"w": w, "notes": notes})
        out["lines"].append({"text": line, "start": start, "end": start + LINE_BARS * BAR, "words": wout})
    out["seconds"] = out["bars"] * BAR + 1.2  # the last chord rings out
    return out


LEAD = 0.15  # each line's shot starts this long before he sings it, so the words are already up


def line_cuts(tune: dict) -> list[tuple[float, float]]:
    """Where the video cuts for each line (seconds from the song's start): from just before he sings it until just
    before the next one (the last one until just before the ending bar)."""
    starts = [l["start"] - LEAD for l in tune["lines"]]
    return [(round(a, 3), round(starts[i + 1] if i + 1 < len(starts) else tune["lines"][-1]["end"] - LEAD, 3))
            for i, a in enumerate(starts)]


def karaoke(line: dict, shot_start: float) -> dict:
    """The words on screen for one sung line, lighting up as he sings them. Times from the shot's start.
    words: [[word as written, from, to]], notes: [[from, seconds]] (his mouth opens for each one)."""
    sung = line["words"]
    shown, k = [], 0
    for token in line["text"].split():
        n = len(words(token))
        if n and k < len(sung):
            first, last = sung[k], sung[min(len(sung), k + n) - 1]
            a, b = first["notes"][0][1], last["notes"][-1][1] + last["notes"][-1][2]
            k += n
        else:  # an emoji or a dash: lights up with the word before it
            a, b = (shown[-1][1], shown[-1][2]) if shown else (line["start"], line["start"])
        shown.append([token, round(a - shot_start, 3), round(b - shot_start, 3)])
    notes = [[round(n[1] - shot_start, 3), n[2]] for w in sung for n in w["notes"]]
    return {"text": line["text"], "style": "karaoke", "at": 0.05, "words": shown, "notes": notes}


# ---------------------------------------------------------------- the singing (numpy)

def _hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _f0(x, sr: int):
    """His natural pitch, frame by frame (every 5 ms): (pitch periods in samples or 0 when not voiced, hop)."""
    import numpy as np
    hop, size = sr // 200, int(sr * 0.04)
    lo, hi = int(sr / 500), int(sr / 110)
    n = max(1, (len(x) - size) // hop + 1)
    per = np.zeros(n)
    loud = np.sqrt(np.mean(x ** 2)) * 0.25 + 1e-4
    for i in range(n):
        f = x[i * hop:i * hop + size]
        if len(f) < size or np.sqrt(np.mean(f ** 2)) < loud:
            continue
        f = f - f.mean()
        ac = np.correlate(f, f, "full")[size - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] > 0.45:
            per[i] = lag
    # tidy: fill one-frame gaps, drop lonely voiced frames
    for i in range(1, n - 1):
        if not per[i] and per[i - 1] and per[i + 1]:
            per[i] = (per[i - 1] + per[i + 1]) / 2
        elif per[i] and not per[i - 1] and not per[i + 1]:
            per[i] = 0
    return per, hop


def _marks(x, per, hop):
    """Pitch marks: one per glottal pulse where he's voiced, one every 5 ms where he isn't."""
    import numpy as np
    marks, voiced, i = [], [], 0
    while i < len(x):
        p = per[min(len(per) - 1, int(i) // hop)]
        if p:
            if marks and voiced[-1]:  # the next pulse is about one period after the last one
                a, b = int(marks[-1] + 0.8 * p), int(marks[-1] + 1.2 * p)
            else:
                a, b = int(i), int(i + p)
            b = min(len(x), b)
            if b <= a:
                break
            j = a + int(np.argmax(np.abs(x[a:b])))
            marks.append(j)
            voiced.append(p)
            i = j + 0.5 * p
        else:
            marks.append(int(i))
            voiced.append(0)
            i += hop
    return np.array(marks, dtype=float), np.array(voiced, dtype=float)


def sing_word(x, sr: int, notes: list, pre: float):
    """One word, sung: his spoken word moved onto its notes and stretched to fit them (TD-PSOLA).
    notes: [[midi, start, seconds], ...] for this word. pre: the voice is later played `pre` times faster (his
    cartoon voice), so here it's made that much lower and longer."""
    import numpy as np
    x = np.asarray(x, dtype=float)
    keep = np.nonzero(np.abs(x) > 0.02 * (np.abs(x).max() + 1e-9))[0]
    if len(keep):
        x = x[max(0, keep[0] - int(0.01 * sr)):keep[-1] + int(0.02 * sr)]
    per, hop = _f0(x, sr)
    marks, mper = _marks(x, per, hop)
    t0 = notes[0][1]
    total = (notes[-1][1] + notes[-1][2] - t0) * 0.94  # a tiny breath before the next word
    want = int(total * pre * sr)
    if want < 8 or len(marks) < 2:
        return np.zeros(max(1, want))
    # the time map: vowels (voiced) stretch to fill the notes, consonants keep their natural length
    frames = len(per)
    v = per > 0
    nv = max(1, int(v.sum()))
    k = (want - (frames - nv) * hop) / (nv * hop)
    w = np.where(v, k, 1.0) if k >= 1 else np.full(frames, want / (frames * hop))
    out_t = np.concatenate([[0], np.cumsum(w) * hop])        # output sample where each input frame starts
    in_t = np.arange(frames + 1) * hop
    # the target pitch over the output: each note in turn, with a quick glide between them and vibrato on long ones
    edges = np.array([(n[1] - t0) * pre * sr for n in notes] + [want])
    edges = edges * want / max(1.0, edges[-1])
    y = np.zeros(want + 4 * sr // 100)
    ts = 0.0
    while ts < want:
        ta = float(np.interp(ts, out_t, in_t))
        mi = int(np.clip(np.searchsorted(marks, ta), 1, len(marks) - 1))
        if abs(marks[mi - 1] - ta) < abs(marks[mi] - ta):
            mi -= 1
        pa = mper[mi]
        ni = int(np.clip(np.searchsorted(edges, ts, side="right") - 1, 0, len(notes) - 1))
        target = notes[ni][0]
        into = (ts - edges[ni]) / sr / pre
        if ni > 0 and into < 0.05:  # glide up/down from the last note
            target = notes[ni - 1][0] + (target - notes[ni - 1][0]) * (into / 0.05)
        elif ni == 0 and into < 0.04:  # scoop into the first note
            target -= 1.0 * (1 - into / 0.04)
        long = (edges[ni + 1] - edges[ni]) / sr / pre
        if long > 0.35 and into > 0.18:  # vibrato on a held note
            target += 0.35 * math.sin(2 * math.pi * 5.6 * (into - 0.18)) * min(1, (into - 0.18) / 0.2)
        if pa:
            step = sr / (_hz(target) / pre)
            half = int(pa)
            gain = min(1.4, step / pa)
        else:
            step, half, gain = hop, hop, 1.0
        c = int(marks[mi])
        a, b = max(0, c - half), min(len(x), c + half)
        if b - a > 2:
            g = x[a:b] * np.hanning(b - a) * gain
            o = int(ts) - (c - a)
            lo, hi = max(0, o), min(len(y), o + len(g))
            if hi > lo:
                y[lo:hi] += g[lo - o:hi - o]
        ts += step
    y = y[:want]
    # soft edges, so words don't click
    f = min(len(y) // 4, int(0.012 * sr))
    if f > 1:
        y[:f] *= np.linspace(0, 1, f)
        y[-f:] *= np.linspace(1, 0, f)
    return y


def _resample(x, sr_in: float, sr_out: int):
    import numpy as np
    n = int(len(x) * sr_out / sr_in)
    return np.interp(np.arange(n) * sr_in / sr_out, np.arange(len(x)), x) if n > 1 else np.zeros(1)


def vocals(tune: dict, voice_path: str):
    """His singing voice for the whole song, at SR."""
    import numpy as np
    from piper import PiperVoice, SynthesisConfig
    from . import voice as v
    pv = PiperVoice.load(voice_path)
    cfg = SynthesisConfig(length_scale=1.0, noise_scale=0.5, noise_w_scale=0.6)
    sr = pv.config.sample_rate
    out = np.zeros(int(tune["seconds"] * SR) + SR)
    for line in tune["lines"]:
        for w in line["words"]:
            pcm = b"".join(chunk.audio_int16_bytes for chunk in pv.synthesize(w["w"], syn_config=cfg))
            x = np.frombuffer(pcm, dtype=np.int16).astype(float) / 32768
            if not len(x):
                continue
            y = sing_word(x, sr, w["notes"], v.PITCH)
            y = _resample(y, sr * v.PITCH, SR)  # played quicker: up to his notes, in his bright cartoon voice
            at = int(w["notes"][0][1] * SR)
            j = min(len(out), at + len(y))
            out[at:j] += y[:j - at]
    peak = np.abs(out).max() or 1
    out = out / peak * 0.8
    # a little room around his voice (two soft echoes), like singing in a cosy studio
    room = out.copy()
    for d, g in ((0.075, 0.22), (0.16, 0.12), (0.27, 0.06)):
        k = int(d * SR)
        room[k:] += out[:-k] * g
    return room * VOICE_GAIN


def _env(n, a, d):
    import numpy as np
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def _tone(f, dur, kind):
    import numpy as np
    n = int(SR * dur)
    t = np.arange(n) / SR
    if kind == "marimba":
        return (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.05)) * _env(n, 0.002, 0.25)
    if kind == "bass":
        return (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)) * _env(n, 0.005, 0.35)
    # a plucked string (ukulele-ish): bright harmonics that fade quickly, the top ones quicker
    x = sum(np.sin(2 * np.pi * f * h * t) * np.exp(-t * (3 + 4 * h)) / h for h in range(1, 7))
    return x * np.minimum(1, t / 0.003)


def backing(tune: dict):
    """The band: marimba plays his tune softly with him, plucks and bass play the chords, a soft kick and claps."""
    import numpy as np
    n = int(tune["seconds"] * SR) + SR
    mix = np.zeros(n)

    def put(x, at, gain):
        i = int(at * SR)
        j = min(n, i + len(x))
        if j > i:
            mix[i:j] += x[:j - i] * gain

    m = lambda k: _hz(k)  # noqa: E731
    for line in tune["lines"]:
        for w in line["words"]:
            for midi, at, dur in w["notes"]:
                put(_tone(m(midi + 12), dur + 0.3, "marimba"), at, 0.10)
    bars = tune["bars"]
    for b in range(bars):
        chord = CHORDS[0] if b == bars - 1 else CHORDS[(b - INTRO_BARS) % 4] if b >= INTRO_BARS else CHORDS[0]
        last = b == bars - 1
        for k in range(1 if last else 4):
            at = b * BAR + k * BEAT
            put(_tone(m(chord[0]), 2.0 if last else 0.45, "bass"), at, 0.3)
            for i, c in enumerate(chord[1:] + [chord[0] + 12]):
                put(_tone(m(c + 12), 2.5 if last else 0.4, "pluck"), at + (0 if last else BEAT / 2) + i * 0.012, 0.06)
        if b < INTRO_BARS and not last:  # the intro: the tune's first notes on the marimba, to get going
            for k, note in enumerate((72, 76, 79, 76)):
                put(_tone(m(note), 0.5, "marimba"), b * BAR + k * BEAT, 0.16)
    t = np.arange(int(0.25 * SR)) / SR
    kick = np.sin(2 * np.pi * (55 + 90 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.12)
    rng = np.random.default_rng(3)
    clap = rng.uniform(-1, 1, int(0.15 * SR)) * np.exp(-np.arange(int(0.15 * SR)) / SR / 0.04)
    for i in range(bars * 4 - 3):
        put(kick, i * BEAT, 0.32)
        if i % 2:
            put(clap, i * BEAT, 0.1)
    return mix


def render(tune: dict, voice_path: str, out: str) -> str:
    """The finished song (his singing over the band) as a WAV file."""
    import numpy as np
    band = backing(tune)
    sung = vocals(tune, voice_path) if voice_path else np.zeros_like(band)
    n = max(len(band), len(sung))
    mix = np.zeros(n)
    mix[:len(band)] += band / (np.abs(band).max() or 1) * 0.42
    mix[:len(sung)] += sung * 0.75
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)  # gentle limiter: loud bits don't crackle
    mix = mix[:int(tune["seconds"] * SR)]
    f = int(0.8 * SR)
    mix[-f:] *= np.linspace(1, 0, f)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    return out


if __name__ == "__main__":  # python -m gino.song out.wav "line 1" "line 2" "line 3" "line 4"  (try a song out)
    import sys
    from . import voice as _v
    t = compose(sys.argv[2:6], seed=1)
    print(json.dumps(t, indent=1)[:2000])
    render(t, os.environ.get("GINO_VOICE_FILE") or _v.path(), sys.argv[1])
    print("wrote", sys.argv[1])
