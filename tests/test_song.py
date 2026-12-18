"""Gino's songs: writing them (only public-safe words), the tune, and singing them in his song videos."""
import math
import wave

import numpy as np
import pytest

from gino import clips, db, song, tools, vitals

GOOD = ["The sun came up on my meadow", "I splashed around in my pond",
        "I built a little wooden bench", "And now I sit and sing along"]


@pytest.fixture(autouse=True)
def fresh():
    db.x("DELETE FROM songs")
    db.x("DELETE FROM clips")
    yield


@pytest.fixture
def sings(monkeypatch):
    monkeypatch.setattr(clips, "can_sing", lambda: True)
    monkeypatch.setattr(clips.config, "CLIP_STYLE", "glossy")


def test_syllables():
    assert [song.syllables(w) for w in ("sun", "meadow", "little", "capybara", "home", "splashed")] == [1, 2, 2, 4, 1, 1]


def test_write_keeps_a_good_song():
    sid, msg = song.write("Pond Day", GOOD, "happy")
    assert sid and "Pond Day" in msg
    assert song.get(sid)["lines"] == GOOD


@pytest.mark.parametrize("lines, why", [
    (GOOD[:3], "4 short lines"),
    (GOOD[:3] + ["I love my dad so very much"], "dad"),
    (GOOD[:3] + ["Hi"], "too short"),
    (GOOD[:3] + ["And now I sit and sing along with all my friends forever and ever"], "too long"),
])
def test_write_turns_away_bad_songs(lines, why):
    sid, msg = song.write("A Song", lines)
    assert sid is None and why in msg
    assert not db.q("SELECT 1 FROM songs")


def test_tune_fits_the_words():
    tune = song.compose(GOOD, seed=3)
    assert len(tune["lines"]) == 4
    for i, line in enumerate(tune["lines"]):
        notes = [n for w in line["words"] for n in w["notes"]]
        assert len(notes) == sum(song.syllables(w) for w in song.words(GOOD[i]))
        assert all(m in song.SCALE for m, _a, _d in notes)
        assert all(line["start"] - 1e-3 <= a and a + d <= line["end"] + 1e-3 for _m, a, d in notes)
        assert all(n2[1] >= n1[1] + n1[2] - 1e-3 for n1, n2 in zip(notes, notes[1:]))  # one after another
    assert tune["lines"][-1]["words"][-1]["notes"][-1][0] == 60  # it ends at home, on C
    assert tune["seconds"] > tune["lines"][-1]["end"]


def test_karaoke_words_light_up_in_order():
    tune = song.compose(GOOD, seed=1)
    a, _b = song.line_cuts(tune)[0]
    c = song.karaoke(tune["lines"][0], a)
    assert c["style"] == "karaoke" and [w[0] for w in c["words"]] == GOOD[0].split()
    starts = [w[1] for w in c["words"]]
    assert starts == sorted(starts) and starts[0] >= song.LEAD - 1e-6


def test_sung_word_hits_its_note():
    """A plain 'aah' at 200 Hz, sung on A (440 Hz) for half a second."""
    sr = 16000
    t = np.arange(int(0.35 * sr)) / sr
    x = sum(np.sin(2 * np.pi * 200 * h * t) / h for h in range(1, 12)) * 0.3
    y = song.sing_word(x, sr, [[69, 0.0, 0.5]], 1.0)
    assert abs(len(y) / sr - 0.47) < 0.02
    mid = y[int(0.15 * sr):int(0.35 * sr)]
    ac = np.correlate(mid, mid, "full")[len(mid) - 1:]
    lag = int(sr / 900) + int(np.argmax(ac[int(sr / 900):int(sr / 150)]))
    assert abs(1200 * math.log2(sr / lag / 440)) < 60  # within about half a semitone


def test_song_without_voice_still_has_the_band(tmp_path):
    tune = song.compose(GOOD, seed=2)
    out = song.render(tune, "", str(tmp_path / "s.wav"))
    with wave.open(out) as w:
        assert abs(w.getnframes() / w.getframerate() - tune["seconds"]) < 0.05


def test_song_video(sings):
    sid, _ = song.write("Pond Day", GOOD)
    assert clips.best_kind() == "song"  # a fresh song: he can't wait to sing it
    job = clips.plan("song")
    assert job["kind"] == "song" and job["source"] == f"song:{sid}" and "Pond Day" in job["title"]
    assert not job["tune"] and job["song"]["at"] == clips.SONG_AT
    sung = [c for s in job["shots"] for c in s.get("captions", []) if c.get("style") == "karaoke"]
    assert [c["text"] for c in sung] == GOOD
    # the shots line up with the song: each line's shot starts just before he sings it
    t, starts = 0.0, []
    for s in job["shots"]:
        if any(c.get("style") == "karaoke" for c in s.get("captions", [])):
            starts.append(t)
        t += s["dur"]
    for st, line in zip(starts, job["song"]["tune"]["lines"]):
        assert abs(st - (clips.SONG_AT + line["start"] - song.LEAD)) < 0.01
    assert t >= clips.SONG_AT + job["song"]["tune"]["seconds"]
    # the words are sung, so the polish never reads them out
    lines = clips.script(job)["lines"]
    assert sum(1 for l in lines if l.get("sung") and l.get("voiced")) == 4
    assert "Pond Day" in job["caption"] and "#capybara" in job["caption"]


def test_song_video_once_per_song(sings):
    song.write("Pond Day", GOOD)
    job = clips.plan("song")
    db.x("INSERT INTO clips(ts,kind,title,status,source) VALUES(?,?,?,?,?)",
         (0, "song", job["title"], "ready", job["source"]))
    assert clips.best_kind() != "song"


def test_no_song_yet_one_is_written_for_the_video(sings):
    job = clips.plan("song")  # practice brain: a song from the templates
    assert job["kind"] == "song"
    row = db.q("SELECT * FROM songs")[0]
    assert row["by"] == "helper" and job["source"] == f"song:{row['id']}"


def test_no_song_videos_in_other_looks(monkeypatch):
    monkeypatch.setattr(clips.config, "CLIP_STYLE", "plush")
    song.write("Pond Day", GOOD)
    assert not clips.can_sing()
    assert clips.plan("song")["kind"] == "cute"


def test_write_song_tool(sings, monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    assert "write_song" in [t["name"] for t in tools.all_tools()]
    b = vitals.load()
    r = tools.run("write_song", {"title": "Pond Day", "lines": GOOD, "mood": "happy"}, b)
    assert "You wrote 'Pond Day'" in r
    r = tools.run("write_song", {"title": "Secret", "lines": GOOD[:3] + ["My password is in my den"]}, b)
    assert r.startswith("Not kept")
    assert "Pond Day" in clips.context_lines()
