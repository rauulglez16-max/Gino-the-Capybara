"""Gino's videos: the story of each clip, what goes in it (only public-safe things) and the TikTok rules."""
import time

import pytest

from gino import clips, config, db, public, tiktok, tools, vitals


def body():
    b = vitals.load()
    b.update(energy=90, fun=50, pos=[5, 5])
    return b


def words(job) -> str:
    """Every bit of text a clip shows or posts."""
    caps = [c["text"] for s in job["shots"] for c in s.get("captions", [])]
    return "\n".join([job["title"], job["caption"], *job["end"], *caps])


def paint(title, dream=False, publish=True):
    b = body()
    did = None
    if dream:
        from gino import dreams
        did = dreams.save(b, {"title": title, "story": "I floated over the lake.", "feeling": "dreamy"}, 3)
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'
    tools.run("create", {"kind": "svg", "title": title, "content": svg, **({"dream_id": did} if did else {})}, b)
    cid = db.q("SELECT id FROM creations ORDER BY id DESC LIMIT 1")[0]["id"]
    if publish:
        public.write_page(title, "A painting.", creation_id=cid)
    return cid


@pytest.fixture(autouse=True)
def no_clips():
    db.x("DELETE FROM clips")
    yield


@pytest.mark.parametrize("kind", clips.KINDS)
def test_every_kind_of_clip_is_a_short_vertical_story(kind):
    job = clips.plan(kind)
    total = sum(s["dur"] for s in job["shots"])
    assert 15 <= total <= 30
    assert (job["width"], job["height"]) == (1080, 1920)  # full HD by default
    assert job["detail"] == "fur" and job["film"] and job["crf"] <= 20
    assert 23 <= job["fps"] <= 30
    assert "#capybara" in job["caption"] and len(job["caption"]) <= 2000
    assert public.check(words(job)) is None
    # the sounds cover the whole clip, one piece after another
    assert job["sounds"][0][1] == 0 and job["sounds"][-1][2] == pytest.approx(total)


def test_a_dream_clip_only_shows_paintings_that_are_already_public():
    paint("Secret dream", dream=True, publish=False)
    assert clips.plan("dream")["kind"] == "night"  # nothing public to show, so a different story
    cid = paint("Moon soup", dream=True)
    job = clips.plan("dream")
    assert job["kind"] == "dream" and job["source"] == f"art:{cid}"
    assert any(s.get("art") == f"/blog/art/{cid}.svg" for s in job["shots"])
    assert "Moon soup" in job["caption"]


def test_private_names_never_reach_a_clip():
    tools.run("build", {"name": "Dad's bench", "emoji": "🪑", "x": 3, "y": 2, "kind": "bench",
                        "story": "Raul and I sit here in Valencia."}, body())
    job = clips.plan("made")
    text = words(job)
    assert "Dad" not in text and "Raul" not in text and "Valencia" not in text
    assert "bench" in text  # the harmless part of the name survives


def test_the_daily_pick_prefers_fresh_dreams_then_new_things():
    assert clips.best_kind() in clips.EVERYDAY
    tools.run("build", {"name": "lantern", "emoji": "🏮", "x": 1, "y": 1}, body())
    assert clips.best_kind() == "made"
    paint("Starfish rain", dream=True)
    assert clips.best_kind() == "dream"


def test_the_sound_follows_day_night_and_rain():
    plan = clips._sound_plan([{"dur": 5, "hour": [8, 10]}, {"dur": 5, "hour": [12, 17]},
                              {"dur": 5, "hour": [22, 23]}, {"dur": 5, "hour": [23, 24], "weather": "rain"}])
    assert [p[0] for p in plan] == ["day", "night", "rain"]
    assert plan[0][1:] == [0, 10]
    args, graph = clips._audio_args(plan, 20)
    assert args.count("-i") == 3 and graph.count("acrossfade") == 2 and graph.endswith("[aout]")


def test_the_camera_is_off_by_default():
    assert not clips.available()
    with pytest.raises(RuntimeError):
        clips.make("day")
    assert "make_clip" not in [t["name"] for t in tools.all_tools()]


def test_gino_cant_film_with_a_private_caption(monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    started = []
    monkeypatch.setattr(clips, "make", lambda kind, by, caption: started.append((kind, by, caption)) or 7)
    r = tools.run("make_clip", {"story": "day", "caption": "Filmed for my dad Raul"}, body())
    assert r.startswith("Not filmed") and not started
    r = tools.run("make_clip", {"story": "night", "caption": "My night under the stars"}, body())
    assert "#7" in r and started == [("night", "gino", "My night under the stars")]


def test_old_videos_are_tidied_away(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    for i in range(clips.KEEP + 3):
        name = f"gino-{i}.mp4"
        (tmp_path / name).write_bytes(b"x")
        db.x("INSERT INTO clips(ts,kind,title,status,filename) VALUES(?,?,?,?,?)",
             (time.time(), "day", "t", "ready", name))
    clips._tidy()
    assert len(list(tmp_path.iterdir())) == clips.KEEP
    assert db.q("SELECT COUNT(*) AS n FROM clips WHERE filename=''")[0]["n"] == 3


# ---------------------------------------------------------------- TikTok

def test_tiktok_is_off_until_set_up():
    s = tiktok.status()
    assert not s["configured"] and not s["connected"] and s["mode"] == "drafts" and not s["auto"]
    with pytest.raises(RuntimeError):
        tiktok.connect_url()


def test_tiktok_connect_needs_the_state_from_dads_page(monkeypatch):
    monkeypatch.setattr(config, "TIKTOK_CLIENT_KEY", "ck")
    monkeypatch.setattr(config, "TIKTOK_CLIENT_SECRET", "cs")
    monkeypatch.setattr(config, "PUBLIC_URL", "https://ginothecapybara.com")
    url = tiktok.connect_url()
    assert "video.upload" in url and "video.publish" not in url
    assert "redirect_uri=https%3A%2F%2Fginothecapybara.com%2Ftiktok%2Fcallback" in url
    with pytest.raises(RuntimeError, match="old"):
        tiktok.finish_connect("code", "forged-state")


def test_tiktok_refuses_a_private_caption(monkeypatch, tmp_path):
    monkeypatch.setattr(tiktok, "connected", lambda: True)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0" * 20000)
    monkeypatch.setattr(clips, "path", lambda cid: video)
    cid = db.x("INSERT INTO clips(ts,kind,title,caption,status,filename) VALUES(?,?,?,?,?,?)",
               (time.time(), "day", "t", "A day 🌿", "ready", "v.mp4"))
    monkeypatch.setattr(tiktok, "_api", lambda *a, **k: pytest.fail("nothing should be sent"))
    with pytest.raises(RuntimeError, match="private"):
        tiktok.send(cid, title="Hi from Raul's capybara")


def test_direct_posts_are_labelled_ai_and_respect_tiktoks_choices(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TIKTOK_MODE", "direct")
    monkeypatch.setattr(tiktok, "connected", lambda: True)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0" * 20000)
    monkeypatch.setattr(clips, "path", lambda cid: video)
    cid = db.x("INSERT INTO clips(ts,kind,title,caption,status,filename,seconds) VALUES(?,?,?,?,?,?,?)",
               (time.time(), "day", "t", "A day 🌿", "ready", "v.mp4", 20))
    calls = []

    def api(path, body=None):
        calls.append((path, body))
        if path.endswith("creator_info/query/"):
            return {"creator_nickname": "Gino", "privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"],
                    "comment_disabled": True, "max_video_post_duration_sec": 600}
        return {"publish_id": "p1", "upload_url": "https://upload.example/x"}
    monkeypatch.setattr(tiktok, "_api", api)
    monkeypatch.setattr(tiktok, "_http", lambda *a, **k: (201, {}))
    monkeypatch.setattr(tiktok, "_watch", lambda *a: None)
    with pytest.raises(RuntimeError, match="Choose who"):
        tiktok.send(cid, privacy="")
    db.x("UPDATE clips SET tiktok_status='' WHERE id=?", (cid,))
    msg = tiktok.send(cid, privacy="PUBLIC_TO_EVERYONE", allow_comment=True)
    assert "Sent" in msg
    init = [b for p, b in calls if p.endswith("/video/init/")][-1]
    assert init["post_info"]["is_aigc"] is True
    assert init["post_info"]["disable_comment"] is True  # TikTok says comments are off for this account
    assert init["source_info"] == {"source": "FILE_UPLOAD", "video_size": 20000, "chunk_size": 20000,
                                   "total_chunk_count": 1}
    with pytest.raises(RuntimeError, match="already"):
        tiktok.send(cid, privacy="PUBLIC_TO_EVERYONE")


def test_the_caption_and_hashtags_go_with_a_direct_post_and_drafts_tell_dad_to_paste(monkeypatch, tmp_path):
    monkeypatch.setattr(tiktok, "connected", lambda: True)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0" * 20000)
    monkeypatch.setattr(clips, "path", lambda cid: video)
    cap = f"A day in Gino's life 🌿 {clips.HASHTAGS}"
    calls = []

    def api(path, body=None):
        calls.append((path, body))
        if path.endswith("creator_info/query/"):
            return {"privacy_level_options": ["SELF_ONLY"], "max_video_post_duration_sec": 600}
        return {"publish_id": "p1", "upload_url": "https://upload.example/x"}
    monkeypatch.setattr(tiktok, "_api", api)
    monkeypatch.setattr(tiktok, "_http", lambda *a, **k: (201, {}))
    monkeypatch.setattr(tiktok, "_watch", lambda *a: None)
    add = lambda: db.x("INSERT INTO clips(ts,kind,title,caption,status,filename,seconds) VALUES(?,?,?,?,?,?,?)",
                       (time.time(), "day", "t", cap, "ready", "v.mp4", 20))

    monkeypatch.setattr(config, "TIKTOK_MODE", "direct")
    tiktok.send(add(), privacy="SELF_ONLY")
    title = [b for p, b in calls if p.endswith("/video/init/")][-1]["post_info"]["title"]
    assert title == cap and "#capybara" in title

    monkeypatch.setattr(config, "TIKTOK_MODE", "drafts")
    cid = add()
    msg = tiktok.send(cid, title="My own words #capybara")
    assert "paste" in msg  # TikTok drafts can't carry words, so dad pastes them in the app
    assert [b for p, b in calls][-1] == {"source_info": {"source": "FILE_UPLOAD", "video_size": 20000,
                                                         "chunk_size": 20000, "total_chunk_count": 1}}
    assert db.q("SELECT caption FROM clips WHERE id=?", (cid,))[0]["caption"] == "My own words #capybara"


# ---------------------------------------------------------------- polishing on dad's PC (FilmCraft)

def ready_clip(tmp_path, kind="day", **cols):
    (tmp_path / f"gino-x-{kind}.mp4").write_bytes(b"\0\0\0\x18ftypisom" + b"\0" * 20_000)
    names = ["ts", "kind", "title", "caption", "status", "filename", *cols]
    vals = [time.time(), kind, "A day in Gino's life", "cap", "ready", f"gino-x-{kind}.mp4", *cols.values()]
    return db.x(f"INSERT INTO clips({','.join(names)}) VALUES({','.join('?' * len(names))})", tuple(vals))


def test_the_script_has_every_caption_at_the_right_moment():
    job = clips.plan("day")
    s = clips.script(job)
    assert s["seconds"] == pytest.approx(sum(sh["dur"] for sh in job["shots"]))
    texts = [c["text"] for sh in job["shots"] for c in sh.get("captions", [])]
    assert [l["text"] for l in s["lines"]] == texts
    assert s["lines"][0] == {"text": "Good morning! ☀️", "at": 0.25, "until": 2.3, "speech": True}  # he says it
    assert s["lines"][1]["at"] == pytest.approx(job["shots"][0]["dur"] + 0.3) and "speech" not in s["lines"][1]
    assert all(0 <= l["at"] < l["until"] <= s["seconds"] for l in s["lines"])


def test_a_polished_video_replaces_the_original_everywhere(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    cid = ready_clip(tmp_path)
    assert [c["id"] for c in clips.polish_queue()] == [cid] and clips.polisher_on()
    with pytest.raises(RuntimeError):
        clips.save_polished(cid, b"<html>not a video</html>" * 1000)
    video = b"\0\0\0\x18ftypisom" + b"\1" * 30_000
    clips.save_polished(cid, video)
    assert clips.path(cid).read_bytes() == video  # the Videos tab and TikTok get the polished one
    assert clips.path(cid, raw=True).name == "gino-x-day.mp4"
    assert clips.listing()[0]["polished"] is True
    assert clips.polish_queue() == []  # not polished twice


def test_clips_already_on_tiktok_or_that_failed_arent_polished(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    sent = ready_clip(tmp_path, tiktok_status="posted")
    with pytest.raises(RuntimeError):
        clips.save_polished(sent, b"\0\0\0\x18ftypisom" + b"\1" * 30_000)
    bad = ready_clip(tmp_path, "night")
    clips.polish_failed(bad, "FilmCraft crashed")
    assert clips.polish_queue() == []


def test_the_daily_video_waits_for_the_polisher_only_while_dads_pc_is_on(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TIKTOK_AUTO", True)
    monkeypatch.setattr(tiktok, "connected", lambda: True)
    sent, waited = [], []
    monkeypatch.setattr(tiktok, "_auto_send", lambda cid: sent.append(cid))
    monkeypatch.setattr(tiktok.threading, "Thread", lambda target, args, **k: type(
        "T", (), {"start": lambda self: waited.append(args[0])})())
    cid = db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)", (time.time(), "day", "t", "ready", "auto"))
    db.put("polisher_seen", 0)
    tiktok.after_clip(cid)
    assert sent == [cid] and waited == []  # PC off: straight away, as before
    db.put("polisher_seen", time.time())
    tiktok.after_clip(cid)
    assert waited == [cid]
    db.x("UPDATE clips SET polished='p.mp4' WHERE id=?", (cid,))
    tiktok._send_when_polished(cid, wait=5, step=0.01)
    assert sent == [cid, cid]


def test_the_polisher_needs_the_password(monkeypatch):
    from fastapi.testclient import TestClient
    from gino import server
    monkeypatch.setattr(config, "PASSWORD", "pw")
    c = TestClient(server.app)
    assert c.get("/api/clips/polish").status_code == 401
    assert c.put("/api/clips/1/polished", content=b"x").status_code == 401
    assert c.get("/api/clips/polish", headers={"x-gino-key": "pw"}).json() == {"clips": []}


@pytest.mark.parametrize("kind", clips.KINDS)
def test_every_clip_opens_and_ends_on_his_face(kind):
    paint("Moon soup", dream=True)
    job = clips.plan(kind)
    first, last = job["shots"][0], job["shots"][-1]
    assert first["cam"]["around"] == "face" and first["cam"]["from"] == clips.FACE  # opens close on his face...
    assert first["cam"]["to"][0] > first["cam"]["from"][0]                           # ...then pulls back
    assert last["cam"]["around"] == "face" and last["cam"]["to"] == clips.FACE      # ends zoomed back in: it loops
    assert last["dur"] > job["end_seconds"] and not last.get("asleep")
    # a quick cut to his face somewhere in the middle, and (when awake) words beside his face
    assert any(s.get("face") for s in job["shots"][1:-1])
    assert any(c.get("style") == "speech" for s in job["shots"] for c in s["captions"])


def build(name, kind, x, y, story=""):
    db.x("INSERT INTO habitat(ts,name,emoji,x,y,kind,story) VALUES(?,?,?,?,?,?,?)",
         (time.time(), name, "✨", x, y, kind, story))


def test_a_new_thing_he_built_gets_carried_to_its_spot():
    build("Little Burrow House", "house", 3, 2)
    build("Star lamp", "lamp", 10, 7)
    job = clips.plan("made")
    item = db.q("SELECT id FROM habitat WHERE name='Star lamp'")[0]["id"]
    assert job["carry"]["id"] == item and job["carry"]["to"] == [10, 7]
    fx, fy = job["carry"]["from"]
    assert (fx, fy) != (10, 7) and 0 <= fx < 16 and 0 <= fy < 10 and (fx, fy) != (3, 2)  # a free square nearby
    assert job["start"]["facing"] == [fx, fy]
    assert sum(1 for s in job["shots"] if s.get("carry")) == 1
    follow = next(s for s in job["shots"] if s.get("carry"))
    assert follow["cam"]["around"] == "gino" and follow["cam"]["track"]  # the camera tags along behind him


def test_big_things_arent_carried_but_he_still_walks_over():
    build("Big pond", "pond", 9, 5)
    job = clips.plan("made")
    assert "carry" not in job
    assert any(s.get("go") for s in job["shots"])


def test_private_words_never_reach_a_speech_bubble():
    build("Valencia lamp", "lamp", 10, 7)
    assert public.check(words(clips.plan("made"))) is None


def test_ordinary_days_take_turns_between_the_everyday_stories():
    day = 86400
    # an empty home can't fill a tour or a "watch it grow" clip yet
    assert {clips.best_kind(time.time() + d * day) for d in range(30)} == {"day", "cute", "night"}
    for i, (kind, x) in enumerate([("bench", 2), ("lamp", 5), ("hammock", 8), ("flowers", 11), ("pond", 13)]):
        build(f"thing {i}", kind, x, 3)
    db.x("UPDATE habitat SET ts=0")  # not new any more, so they don't need a "made" clip
    # (song videos need his voice, which is off in these tests: test_song.py has them)
    assert {clips.best_kind(time.time() + d * day) for d in range(30)} == set(clips.EVERYDAY) - {"song"}
    # the story he filmed last isn't picked again straight away
    db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "cute", "x", "ready"))
    assert "cute" not in {clips.best_kind(time.time() + d * day) for d in range(30)}


def test_a_cute_clip_is_quick_cuts_of_his_poses():
    build("Lily pond", "pond", 12, 6)
    build("Tulips", "flowers", 4, 7)
    job = clips.plan("cute")
    assert job["kind"] == "cute"
    poses = [s for s in job["shots"] if not s.get("face")]
    assert len(poses) == 5 and len({s["pose"] for s in poses}) >= 4  # different moments, not the same one again
    acts = {a for a, *_ in clips.CUTE_FREE} | {a for a, *_ in clips.CUTE_AT}
    assert all(s["pose"] in acts for s in poses)
    assert {"roll", "swim"} <= {s["pose"] for s in poses}  # the cutest ones are always in
    assert poses[-1]["pose"] == "swim"  # the soak is last, so he isn't left standing in the pond
    assert all(s.get("cute") in ("hop", "roll", "orange", "stretch", "sit", "dance", "curl", "sniff")
               for s in poses if not s.get("near"))  # his own cute poses, struck facing the camera
    for s in poses:
        if s.get("near"):  # done at one of his things: right in the pond for a soak, else beside it
            item = db.q("SELECT kind FROM habitat WHERE id=?", (s["near"]["id"],))[0]["kind"]
            assert (s["near"]["dist"] == 0) == (s["pose"] == "swim") and (item == "pond") == (s["pose"] == "swim")
    # a different day, a different order
    orders = {tuple(s["pose"] for s in clips.plan("cute", d * 86400)["shots"] if not s.get("face")) for d in range(5)}
    assert len(orders) > 1


def test_a_home_tour_visits_his_things_and_tells_their_stories():
    build("Old bench", "bench", 2, 2, story="I sat here the day it first snowed.")
    build("Lantern", "lamp", 9, 3)
    build("Hammock", "hammock", 13, 6)
    build("Path", "path", 6, 6)
    job = clips.plan("tour")
    assert job["kind"] == "tour"
    stops = [s for s in job["shots"] if s.get("near")]
    assert len(stops) == 3  # the path isn't a stop
    first = db.q("SELECT id FROM habitat WHERE name='Old bench'")[0]["id"]
    assert stops[0]["near"]["id"] == first  # things with a story come first
    text = words(job)
    assert "This is my Old bench" in text and "first snowed" in text
    for s in stops:  # the camera looks at the thing, with Gino standing beside it
        it = db.q("SELECT x, y FROM habitat WHERE id=?", (s["near"]["id"],))[0]
        assert s["cam"]["around"] == [it["x"], it["y"]] and s["near"]["dist"] > 1


def test_a_tour_needs_a_few_things_to_show():
    build("Lantern", "lamp", 9, 3)
    assert clips.plan("tour")["kind"] == "cute"
    assert clips.plan("grow")["kind"] == "cute"


def test_watch_my_home_grow_starts_empty_and_counts_the_days():
    b = vitals.load()
    b["born"] = time.time() - 10 * 86400
    vitals.save(b)
    for i in range(6):
        build(f"thing {i}", "lamp", i * 2, 4)
    db.x("UPDATE habitat SET ts=? WHERE name='thing 0'", (time.time() - 9.5 * 86400,))
    job = clips.plan("grow")
    assert job["kind"] == "grow"
    ids = [r["id"] for r in db.q("SELECT id FROM habitat ORDER BY id")]
    assert [job["grow"]["order"][str(i)] for i in ids] == list(range(6))  # in the order he built them
    assert job["grow"]["labels"][0] == "Day 1" and job["grow"]["labels"][-1] == "Day 11"
    assert job["shots"][0]["grown"] == 0 and sum(1 for s in job["shots"] if s.get("grow")) == 1
    assert "6 things" in words(job)


def test_gino_can_choose_every_kind_of_video():
    schema = str(tools.CLIP_TOOL)
    for k in clips.KINDS:
        assert f"'{k}'" in schema
    for k in clips.KINDS:
        assert k in clips.KIND_NAMES


def test_no_more_three_at_once():
    assert not hasattr(clips, "make_set")
    page = (clips.config.ROOT / "gino" / "static" / "index.html").read_text()
    assert "clipMake3" not in page and "3 at once" not in page


def _at(hour: int, minute: int = 0) -> float:
    from gino.brain import local_now
    return local_now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


def test_he_films_one_video_each_morning_and_one_each_night(monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips.config, "CLIPS_PER_DAY", 2)
    monkeypatch.setattr(clips.config, "CLIP_MORNING_HOUR", 7)
    monkeypatch.setattr(clips.config, "CLIP_HOUR", 19)
    made = []

    def fake_make(kind="", by="auto", caption=""):
        made.append((by, kind))
        return db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)",
                    (time.time(), kind, "t", "ready", by))
    monkeypatch.setattr(clips, "make", fake_make)
    monkeypatch.setattr(clips.time, "time", lambda: _at(6, 30))
    clips.maybe_auto(_at(6, 30))
    assert made == []  # too early
    for h in (7, 9, 13):
        monkeypatch.setattr(clips.time, "time", lambda h=h: _at(h, 5))
        clips.maybe_auto(_at(h, 5))
    assert [by for by, _ in made] == ["morning"]  # only one in the morning
    assert made[0][1] != "night"  # mornings get a daytime story
    for h in (19, 21, 23):
        monkeypatch.setattr(clips.time, "time", lambda h=h: _at(h, 5))
        clips.maybe_auto(_at(h, 5))
    assert [by for by, _ in made] == ["morning", "night"]
    assert made[1][1] == "night"  # "While you sleep" at night (none filmed lately)


def test_the_next_night_tells_a_different_story(monkeypatch):
    db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)", (_at(19, 10) - 86400 + 3600 * 5,
                                                                            "night", "t", "ready", "night"))
    db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)", (_at(7, 5), "day", "t", "ready",
                                                                            "morning"))
    kind = clips.slot_kind("night", _at(19, 10))
    assert kind not in ("night", "day")


def test_a_busy_camera_or_dads_video_doesnt_use_up_his_turn(monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips.config, "CLIPS_PER_DAY", 2)
    db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)", (time.time(), "day", "t", "making", "dad"))
    made = []
    monkeypatch.setattr(clips, "make", lambda kind="", by="auto", caption="": made.append(by))
    clips.maybe_auto(_at(8))
    assert made == []  # dad's video is still filming: wait
    db.x("UPDATE clips SET status='ready'")
    assert clips.slot_due(_at(8)) == "morning"  # dad's video doesn't count as Gino's morning one


def test_the_old_evening_video_counts_as_tonights(monkeypatch):
    db.x("INSERT INTO clips(ts,kind,title,status,made_by) VALUES(?,?,?,?,?)", (_at(19, 1), "day", "t", "ready", "auto"))
    assert clips.slot_due(_at(20)) == ""


def test_daily_off_means_only_when_asked(monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips.config, "CLIPS_PER_DAY", 0)
    made = []
    monkeypatch.setattr(clips, "make", lambda kind="", by="auto", caption="": made.append(by))
    clips.maybe_auto(_at(8))
    assert made == []


def test_two_at_once_are_refused(monkeypatch):
    monkeypatch.setattr(clips, "available", lambda: True)
    db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    with pytest.raises(RuntimeError):
        clips.make("day")


def test_the_basic_look_is_still_there_for_a_slow_server():
    assert clips.LOOKS["basic"]["detail"] == "low" and clips.LOOKS["basic"]["film"] is None
    job = {"detail": "fur"}
    assert "unsharp" in clips._video_filter(job)[1] and "bt709" in clips._video_filter(job)[1]


def test_dads_page_says_what_a_video_is_waiting_for(monkeypatch, tmp_path):
    """"Waiting for the camera" says why: an old clip's finishing touch, a photo, or another video."""
    import threading
    from gino import photo, polish
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    seen = []

    class Render:  # stands in for the browser: notes what dad's page said, then fails quietly
        def __init__(self, *a, **k):
            seen.append(clips.progress.get(7))
            self.stdin = type("In", (), {"write": lambda s, b: None, "close": lambda s: None})()
            self.stderr, self.returncode = iter([]), 1

        def wait(self):
            return 1
    monkeypatch.setattr(clips.subprocess, "Popen", Render)
    db.x("INSERT OR REPLACE INTO clips(id, ts, kind, title, status) VALUES(7, ?, 'day', 'Day', 'making')", (time.time(),))
    polish._lock.acquire(); clips._busy.acquire()  # an old clip is being polished
    t = threading.Thread(target=clips._film, args=(7, {"kind": "day"}))
    t.start()
    for _ in range(200):
        if clips._waiting:
            break
        time.sleep(0.01)
    assert clips.camera_wanted()  # the polish sees this and steps aside
    assert "finishing touch" in clips.progress[7]
    clips._busy.release(); polish._lock.release()
    t.join(5)
    assert seen == ["setting up the camera (about a minute)"] and clips._waiting == 0
    db.x("DELETE FROM clips WHERE id=7")


def test_videos_cut_off_by_a_restart_are_filmed_again(monkeypatch, tmp_path):
    """An update or a `gino ...` setting restarts the server: the videos it cut off start again by themselves."""
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips, "FILMING_MARK", tmp_path / "filming")
    filmed = []
    monkeypatch.setattr(clips, "_film", lambda cid, job: filmed.append((cid, job["kind"])) or
                        db.x("UPDATE clips SET status='ready' WHERE id=?", (cid,)))
    monkeypatch.setattr(clips.threading, "Thread", lambda target, args=(), **k: type(
        "T", (), {"start": lambda self: None})())
    ids = [clips._add(k, "dad")[0] for k in ("day", "cute", "night")]  # the server restarts before they're filmed
    old = db.q("SELECT id FROM clips WHERE job=''")  # (rows from before this change can't be filmed again)
    assert not old
    tired = db.x("INSERT INTO clips(ts,kind,title,status,job,tries) VALUES(?,?,?,?,?,?)",
                 (time.time(), "day", "x", "making", '{"kind": "day"}', clips.MAX_TRIES))
    lost = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    monkeypatch.setattr(clips.threading, "Thread", lambda target, args=(), **k: type(
        "T", (), {"start": lambda self: target(*args)})())
    assert clips.resume(delay=0) == ids
    assert [cid for cid, _ in filmed] == ids  # all three, in order
    rows = {r["id"]: r for r in db.q("SELECT id, status, error, tries FROM clips")}
    assert all(rows[i]["status"] == "ready" and rows[i]["tries"] == 1 for i in ids)
    assert rows[tired]["status"] == "failed" and "too many" in rows[tired]["error"]
    assert rows[lost]["status"] == "failed"
    assert not (tmp_path / "filming").exists()  # the auto-update can go ahead again


def test_the_auto_update_waits_while_a_video_is_filming(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips, "FILMING_MARK", tmp_path / "filming")
    marked = []
    monkeypatch.setattr(clips, "_film", lambda cid, job: marked.append((tmp_path / "filming").exists()) or
                        db.x("UPDATE clips SET status='ready' WHERE id=?", (cid,)))
    monkeypatch.setattr(clips.threading, "Thread", lambda target, args, **k: type(
        "T", (), {"start": lambda self: target(*args)})())
    clips.make("day")
    assert marked == [True] and not (tmp_path / "filming").exists()
    update = (clips.config.ROOT / "deploy" / "update.sh").read_text()
    assert "data/filming" in update


def test_the_filming_browser_never_touches_the_list():
    """The browser that films (and the polish) import this module too: that mustn't fail the videos being made."""
    import subprocess
    import sys
    cid = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    subprocess.run([sys.executable, "-c", "import gino.clips, gino.polish"], check=True, cwd=str(clips.config.ROOT),
                   env={**__import__("os").environ, "GINO_DATA_DIR": str(clips.config.DATA_DIR)})
    assert db.q("SELECT status FROM clips WHERE id=?", (cid,))[0]["status"] == "making"


def test_a_photo_never_waits_hours_for_the_camera(monkeypatch):
    """While videos film (three in a row can take hours on the small server), a photo for Bluesky gives up quickly.
    It used to wait for the camera inside Gino's turn, which froze his mind: no replies to dad, no turns."""
    from gino import photo, social
    monkeypatch.setattr(photo, "available", lambda: True)
    monkeypatch.setattr(photo, "WAIT_FOR_CAMERA", 0.05)
    monkeypatch.setattr(photo.subprocess, "run", lambda *a, **k: pytest.fail("no photo while the camera films"))
    photo._lock.acquire()  # a video is filming
    try:
        t0 = time.time()
        with pytest.raises(RuntimeError, match="busy filming"):
            photo.take("selfie")
        assert time.time() - t0 < 2
        monkeypatch.setattr(social, "configured", lambda: True)
        monkeypatch.setattr(social, "wait_minutes", lambda: 0)
        sent = []
        monkeypatch.setattr(social, "_send", lambda text, jpeg=b"", alt="": sent.append((text, jpeg)) or "at://x")
        monkeypatch.setattr(social.threading, "Thread", lambda target, args, **k: type(
            "T", (), {"start": lambda self: target(*args)})())
        said = social.post("A sunny afternoon by the lake.", "selfie", "Gino by the lake")
        assert said.startswith("Posting")  # the photo is taken in the background, his turn carries straight on
        assert sent == [("A sunny afternoon by the lake.\n\n#capybara", b"")]  # camera busy: words still go up
        assert not social._photo_post["busy"]
    finally:
        photo._lock.release()


def test_filming_gives_way_to_gino_and_his_website(monkeypatch, tmp_path):
    """The browser and ffmpeg run at low priority, in their own group, so a stuck one can be stopped whole."""
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    started = []

    class Render:
        def __init__(self, cmd, **k):
            started.append((cmd, k))
            self.pid, self.returncode = 0, 1
            self.stdin = type("In", (), {"write": lambda s, b: None, "close": lambda s: None})()
            self.stderr = iter([])

        def wait(self):
            return 1
    monkeypatch.setattr(clips.subprocess, "Popen", Render)
    cid = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    clips._film(cid, {"kind": "day"})
    cmd, kw = started[0]
    assert cmd[:3] == ["nice", "-n", "10"] and "render" in cmd and kw["start_new_session"] is True
    assert config.CLIP_TIMEOUT >= 2 * 3600 or config.CLIP_LOOK == "basic"  # an HD video takes ~1 h on 2 processors


class FakeRender:
    """Stands in for the filming browser: prints frame lines (each after a pause), then ends with a return code."""
    def __init__(self, lines, pause=0.0, code=0, out=None):
        self.lines, self.pause, self.code, self.out = lines, pause, code, out
        self.pid, self.returncode, self.killed = 0, None, False
        self.stdin = type("In", (), {"write": lambda s, b: None, "close": lambda s: None})()

    @property
    def stderr(self):
        for line in self.lines:
            if self.killed:
                return
            time.sleep(self.pause)
            yield line.encode() + b"\n"
        if self.out and not self.killed:
            self.out.write_bytes(b"x" * 20_000)

    def wait(self):
        self.returncode = -9 if self.killed else self.code
        return self.returncode

    def kill(self):
        self.killed = True


def test_a_slow_video_is_left_to_finish_but_a_stuck_one_is_stopped(monkeypatch, tmp_path):
    """Filming in HD on the small server is slow. A video that keeps moving on is never cut off for being slow
    (that's what failed most videos with "it took too long"); one that stops moving on is stopped."""
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    monkeypatch.setattr(clips, "FILMING_MARK", tmp_path / "filming")
    monkeypatch.setattr(clips, "WATCH_EVERY", 0.02)
    monkeypatch.setattr(config, "CLIP_STALL", 0.3)
    monkeypatch.setattr(__import__("gino.tiktok").tiktok, "after_clip", lambda cid: None)
    from gino import polish
    monkeypatch.setattr(polish, "maybe_polish", lambda: None)
    monkeypatch.setattr(clips, "_stop", lambda p: p.kill())
    monkeypatch.setattr(config, "CLIP_TIMEOUT", 5)  # the very long overall limit isn't reached here
    slow = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    frames = [f"clip: frame {i}/10" for i in range(1, 11)]
    monkeypatch.setattr(clips.subprocess, "Popen", lambda *a, **k: FakeRender(
        frames, pause=0.1, out=tmp_path / f"gino-{slow}-day.mp4"))
    assert clips._film(slow, {"kind": "day"}) == "ok"  # 1 s in all, but never 0.3 s without a new frame
    assert db.q("SELECT status FROM clips WHERE id=?", (slow,))[0]["status"] == "ready"
    assert (tmp_path / "filming").exists()  # the mark was kept fresh, so the auto-update kept waiting

    stuck = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "x", "making"))
    monkeypatch.setattr(clips.subprocess, "Popen", lambda *a, **k: FakeRender(["clip: frame 1/10"] * 2, pause=1.0))
    assert clips._film(stuck, {"kind": "day"}) == "stuck"
    assert db.q("SELECT error FROM clips WHERE id=?", (stuck,))[0]["error"] == "the camera got stuck"


def test_running_out_of_memory_films_it_again_in_the_lighter_look(monkeypatch, tmp_path):
    """If Linux has to stop the HD filming for lack of memory, the same story is filmed again in 720p."""
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    monkeypatch.setattr(clips, "FILMING_MARK", tmp_path / "filming")
    monkeypatch.setattr(__import__("gino.tiktok").tiktok, "after_clip", lambda cid: None)
    from gino import polish
    monkeypatch.setattr(polish, "maybe_polish", lambda: None)
    monkeypatch.setattr(clips, "_watch", lambda *a: None)  # (threads run straight away in this test)
    kills = iter([3, 4, 4, 4])  # one process stopped for lack of memory during the first (HD) try
    monkeypatch.setattr(clips, "_oom_kills", lambda: next(kills))
    jobs = []

    def render(cmd, **k):
        r = FakeRender(["clip: frame 1/1"], code=1)
        jobs.append(r)
        if len(jobs) == 2:
            r.code, r.out = 0, tmp_path / cmd[-1].rsplit("/", 1)[-1]
        return r
    seen = []
    monkeypatch.setattr(clips.subprocess, "Popen", render)
    real = clips._film
    monkeypatch.setattr(clips, "_film", lambda cid, job: seen.append(job["detail"]) or real(cid, job))
    monkeypatch.setattr(clips.threading, "Thread", lambda target, args=(), **k: type(
        "T", (), {"start": lambda self: target(*args)})())
    cid = clips.make("day", by="dad")
    assert seen == [clips.LOOKS["hd"]["detail"], "low"]
    row = db.q("SELECT status, tries, job FROM clips WHERE id=?", (cid,))[0]
    assert row["status"] == "ready" and row["tries"] == 2
    assert __import__("json").loads(row["job"])["width"] == 720


def test_gino_keeps_running_when_a_helper_runs_out_of_memory():
    """systemd's default restarts the whole of Gino when any of his processes is stopped for lack of memory: that
    restarted the server in the middle of filming. Gino's service must carry on instead."""
    unit = (config.ROOT / "deploy" / "systemd" / "gino.service").read_text()
    assert "OOMPolicy=continue" in unit
    update = (config.ROOT / "deploy" / "update.sh").read_text()
    assert update.index("pip\" install") < update.index("reset --quiet --hard \"$target\"")  # libraries first


def test_a_small_server_films_in_the_lighter_look_unless_dad_chooses():
    assert config._clip_look("auto", 0.9, 1) == "basic"  # Gino's 1 GB, 1-processor server
    assert config._clip_look("auto", 3.8, 2) == "hd"
    assert config._clip_look("hd", 0.9, 1) == "hd" and config._clip_look("basic", 8, 4) == "basic"
    job = clips.lighter({"kind": "day", "width": 1080, "height": 1920, "detail": "fur"})
    assert (job["width"], job["height"], job["detail"], job["kind"]) == (720, 1280, "low", "day")


# ---------------------------------------------------------------- dad deletes videos

def test_dad_can_delete_a_video_and_its_files_go(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    keep, cid = ready_clip(tmp_path, "night"), ready_clip(tmp_path)
    clips.save_polished(cid, b"\0\0\0\x18ftypisom" + b"\1" * 30_000)
    (tmp_path / f"gino-{cid}-day-finished.mp4").write_bytes(b"x")  # a server finishing touch left behind
    assert clips.delete(cid) == "Deleted."
    assert not (tmp_path / "gino-x-day.mp4").exists() and not list(tmp_path.glob(f"gino-{cid}-*"))
    assert [c["id"] for c in clips.listing()] == [keep]  # gone from his Videos tab
    assert clips.path(cid) is None and clips.polish_queue() and clips.polish_queue()[0]["id"] == keep
    with pytest.raises(RuntimeError):
        clips.save_polished(cid, b"\0\0\0\x18ftypisom" + b"\1" * 30_000)  # his PC can't bring it back
    with pytest.raises(RuntimeError, match="already gone"):
        clips.delete(cid)


def test_a_deleted_daily_video_still_counts_so_gino_doesnt_film_another(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    monkeypatch.setattr(clips, "available", lambda: True)
    monkeypatch.setattr(config, "CLIPS_PER_DAY", 1)
    monkeypatch.setattr(config, "CLIP_HOUR", 0)
    made = []
    monkeypatch.setattr(clips, "make", lambda **k: made.append(k))
    cid = ready_clip(tmp_path, made_by="auto")
    clips.delete(cid)
    clips.maybe_auto()
    assert made == []


def test_a_video_waiting_its_turn_can_be_cancelled_but_not_the_one_filming(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    now = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "day", "a", "making"))
    later = db.x("INSERT INTO clips(ts,kind,title,status) VALUES(?,?,?,?)", (time.time(), "night", "b", "making"))
    monkeypatch.setattr(clips, "_filming", now)
    rows = {c["id"]: c for c in clips.listing()}
    assert rows[now]["can_delete"] is False and rows[later]["can_delete"] is True
    with pytest.raises(RuntimeError, match="filming this one"):
        clips.delete(now)
    clips.delete(later)
    assert db.q("SELECT status FROM clips WHERE id=?", (later,))[0]["status"] == "failed"
    filmed = []
    monkeypatch.setattr(clips, "_film", lambda cid, job: filmed.append(cid))
    clips._film_all([(later, {})])
    assert filmed == []  # the camera skips it


def test_a_video_on_tiktok_is_only_deleted_here(monkeypatch, tmp_path):
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    sending = ready_clip(tmp_path, tiktok_status="sending")
    with pytest.raises(RuntimeError):
        clips.delete(sending)
    posted = ready_clip(tmp_path, "night", tiktok_status="posted")
    assert "TikTok app" in clips.delete(posted)


def test_only_dad_can_delete_videos(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from gino import server
    monkeypatch.setattr(clips, "CLIPS_DIR", tmp_path)
    monkeypatch.setattr(config, "PASSWORD", "pw")
    cid = ready_clip(tmp_path)
    c = TestClient(server.app)
    assert c.delete(f"/api/clips/{cid}").status_code == 401
    assert c.delete(f"/api/clips/{cid}", headers={"x-gino-key": "pw"}).json() == {"message": "Deleted."}
    assert c.delete(f"/api/clips/{cid}", headers={"x-gino-key": "pw"}).status_code == 409


# ---------------------------------------------------------------- the cartoon look

def test_videos_are_drawn_as_a_cartoon_unless_dad_picks_real(monkeypatch):
    assert config._clip_style("cartoon") == "cartoon" and config._clip_style("") == "glossy"
    assert config._clip_style(" Real ") == "real" and config._clip_style("anything") == "glossy"
    monkeypatch.setattr(config, "CLIP_STYLE", "cartoon")
    job = clips.plan("day")
    assert job["style"] == "cartoon" and clips.camera_page(job) == "cartoon.html"
    monkeypatch.setattr(config, "CLIP_STYLE", "real")
    assert clips.camera_page(clips.plan("day")) == "clip.html"
    # a video planned before the cartoon look (refilmed after a restart) is filmed in 3D, as planned
    assert clips.camera_page({"kind": "day"}) == "clip.html"
    # the lighter look on a small server keeps the cartoon
    assert clips.lighter({"kind": "day", "style": "cartoon", "width": 1080, "height": 1920})["style"] == "cartoon"


def test_the_plush_cartoon_stays_a_choice(monkeypatch):
    """Dad's pick of 2026-12-09: a soft 3D kids' cartoon. Still there with `gino clips style plush`."""
    assert config._clip_style(" Plush ") == "plush"
    monkeypatch.setattr(config, "CLIP_STYLE", "plush")
    job = clips.plan("day")
    assert job["style"] == "plush" and clips.camera_page(job) == "plush.html"
    assert "unsharp" not in clips._video_filter({"detail": "fur", "style": "plush"})[1]
    assert clips.lighter({**job, "width": 1080, "height": 1920})["style"] == "plush"
    from gino import polish
    assert polish._is_cartoon('{"style": "plush"}')  # clean colours, no film effects


def test_plush_gino_talks_too(monkeypatch):
    from gino import voice
    monkeypatch.setattr(config, "CLIP_STYLE", "plush")
    monkeypatch.setattr(voice, "fetch_soon", lambda: None)
    monkeypatch.setattr(voice, "ready", lambda: True)
    assert clips.plan("day")["voice"] is True


def test_the_plush_camera_has_the_same_controls_and_its_gino():
    import json
    import shutil
    import subprocess
    from gino import server
    page = (server.STATIC / "plush.html").read_text(encoding="utf-8")
    for need in ("window.setupClip", "window.clipFrame", "window.clipReady = true", "/static/plush/world.js",
                 "/static/cartoon/draw.js"):
        assert need in page
    meta = json.loads((server.STATIC / "plush" / "gino.json").read_text())
    size = (server.STATIC / "plush" / "gino.bin").stat().st_size
    for part in ("body", "head"):
        for key in ("pos", "idx"):
            start, n = meta[part][key]
            assert start % 2 == 0 and start + n * 2 <= size  # int16 positions and uint16 triangles, inside the file
    assert size < 1_000_000  # small enough to load quickly
    node = shutil.which("node")
    if node:   # the world is a module: check it parses
        p = subprocess.run([node, "--check", "--input-type=module"], input=(server.STATIC / "plush" / "world.js").read_text(),
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stderr


def test_videos_are_a_glossy_kids_show_by_default(monkeypatch):
    """Dad's pick (2026-12-16): a shiny 3D kids' show with a happy tune. The other looks stay as choices."""
    assert config._clip_style(" Glossy ") == "glossy" and config.CLIP_STYLES[0] == "glossy"
    monkeypatch.setattr(config, "CLIP_STYLE", "glossy")
    from gino import voice
    monkeypatch.setattr(voice, "fetch_soon", lambda: None)
    monkeypatch.setattr(voice, "ready", lambda: True)
    job = clips.plan("day")
    assert job["style"] == "glossy" and clips.camera_page(job) == "glossy.html" and job["voice"] is True
    assert "unsharp" not in clips._video_filter({"detail": "fur", "style": "glossy"})[1]
    assert clips.lighter({**job, "width": 1080, "height": 1920})["style"] == "glossy"
    from gino import polish
    assert polish._is_cartoon('{"style": "glossy"}')


def test_the_kids_tune_plays_in_daytime_glossy_videos():
    day, night = [["day", 0, 12], ["night", 12, 15]], [["day", 0, 4], ["night", 4, 15]]
    assert clips._tune("glossy", day) and not clips._tune("glossy", night) and not clips._tune("plush", day)
    assert (clips.SOUNDS / "kids.mp3").exists()
    args, graph = clips._audio_args(day, 15, tune=True)
    assert args.count("-i") == 3 and str(clips.SOUNDS / "kids.mp3") in args and "[2:a]atrim" in graph
    assert graph.endswith("[aout]") and graph.count("[aout]") == 1  # the voice is mixed in after it, as before
    assert "kids.mp3" not in " ".join(clips._audio_args(day, 15)[0])


def test_the_glossy_camera_has_the_same_controls_and_its_gino():
    import json
    import shutil
    import subprocess
    from gino import server
    page = (server.STATIC / "glossy.html").read_text(encoding="utf-8")
    for need in ("window.setupClip", "window.clipFrame", "window.clipReady = true", "/static/glossy/world.js",
                 "/static/cartoon/draw.js", "/static/glossy/fredoka.ttf"):
        assert need in page
    meta = json.loads((server.STATIC / "glossy" / "gino.json").read_text())
    size = (server.STATIC / "glossy" / "gino.bin").stat().st_size
    for part in ("body", "head", "arm", "leg", "nose"):
        for key, width in (("pos", 2), ("idx", 4), ("nrm", 1)):
            start, n = meta[part][key]
            assert start % 4 == 0 and start + n * width <= size  # aligned and inside the file
        assert meta[part]["pos"][1] == meta[part]["nrm"][1]  # one normal per point
    assert size < 2_000_000  # small enough to load quickly
    node = shutil.which("node")
    if node:   # the world is a module: check it parses
        p = subprocess.run([node, "--check", "--input-type=module"], input=(server.STATIC / "glossy" / "world.js").read_text(),
                           capture_output=True, text=True)
        assert p.returncode == 0, p.stderr


def test_cartoon_lines_arent_sharpened():
    assert "unsharp" not in clips._video_filter({"detail": "fur", "style": "cartoon"})[1]
    assert "unsharp" in clips._video_filter({"detail": "fur", "style": "real"})[1]


def test_the_cartoon_camera_has_the_same_controls_as_the_3d_one():
    from gino import server
    page = (server.STATIC / "cartoon.html").read_text(encoding="utf-8")
    for need in ("window.setupClip", "window.clipFrame", "window.clipReady = true"):
        assert need in page
    for script in ("cartoon/draw.js", "cartoon/world.js"):
        assert f"/static/{script}?v=" in page and (server.STATIC / script).exists()


def test_the_cartoon_drawings_are_valid_javascript():
    import shutil
    import subprocess
    from gino import server
    node = shutil.which("node")
    if not node:
        pytest.skip("node isn't installed here")
    for script in ("cartoon/draw.js", "cartoon/world.js"):
        p = subprocess.run([node, "--check", str(server.STATIC / script)], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr


# ---------------------------------------------------------------- cartoon Gino's voice

def test_cartoon_gino_says_his_bubbles_once_his_voice_is_here(monkeypatch):
    from gino import voice
    monkeypatch.setattr(config, "CLIP_STYLE", "cartoon")
    monkeypatch.setattr(voice, "fetch_soon", lambda: None)
    monkeypatch.setattr(voice, "ready", lambda: False)
    assert clips.plan("day")["voice"] is False  # not here yet: the video is made without it
    monkeypatch.setattr(voice, "ready", lambda: True)
    job = clips.plan("day")
    assert job["voice"] is True
    said = [l for l in clips.script(job)["lines"] if l.get("speech")]
    assert said and all(l["voiced"] for l in said)  # so the polish doesn't read them a second time
    assert all(not l.get("voiced") for l in clips.script(job)["lines"] if not l.get("speech"))
    monkeypatch.setattr(config, "CLIP_STYLE", "real")
    assert clips.plan("day")["voice"] is False  # only the cartoon talks


def test_he_only_says_his_own_bubbles_in_plain_words():
    from gino import voice
    job = {"shots": [{"dur": 3, "captions": [{"text": "Good morning! ☀️", "at": 0.25, "style": "speech"},
                                              {"text": "A caption, not his words", "at": 1}]},
                     {"dur": 2, "captions": [{"text": "🥹✨", "at": 0.1, "style": "speech"},
                                              {"text": "I made that! 🥹", "at": 0.5, "style": "speech"}]}]}
    got = voice.lines(job)
    assert [l["say"] for l in got] == ["Good morning!", "I made that!"]
    assert got[0]["at"] == pytest.approx(0.35) and got[1]["at"] == pytest.approx(3.6)


def test_his_voice_is_off_when_dad_says_so(monkeypatch):
    from gino import voice
    monkeypatch.setattr(config, "CLIP_VOICE", False)
    assert not voice.ready()
    started = []
    monkeypatch.setattr(voice.threading, "Thread", lambda *a, **k: started.append(1))
    voice.fetch_soon()
    assert not started  # and it isn't downloaded either


def test_the_first_cartoon_video_fetches_his_voice_before_filming(monkeypatch):
    """A cartoon video planned before his voice was on the server (the very first one) still talks: the voice is
    fetched just before filming, and the saved script says his lines are said out loud."""
    from gino import voice
    monkeypatch.setattr(clips.config, "CLIP_STYLE", "cartoon")
    monkeypatch.setattr(voice, "fetch_soon", lambda: None)
    here = []
    monkeypatch.setattr(voice, "wanted", lambda: True)
    monkeypatch.setattr(voice, "installed", lambda: True)
    monkeypatch.setattr(voice, "path", lambda: "/v.onnx" if here else "")
    monkeypatch.setattr(voice, "fetch", lambda: here.append(1) or True)
    job = clips.plan("day")
    assert job["voice"] is False
    got = clips.with_voice(job)
    assert here and got["voice"] is True
    assert clips.with_voice({**job, "style": "real"})["voice"] is False  # only the cartoon talks


def test_no_voice_says_why(monkeypatch, tmp_path):
    from gino import voice
    monkeypatch.setattr(voice, "folder", lambda: tmp_path)
    monkeypatch.setattr(voice, "wanted", lambda: True)
    monkeypatch.setattr(voice, "installed", lambda: False)
    assert "library" in voice.status()
    assert voice.fetch() is False  # nothing is downloaded when it couldn't be used anyway
    monkeypatch.setattr(voice, "installed", lambda: True)
    assert "next cartoon video" in voice.status()
    (tmp_path / NAME_ONNX).write_bytes(b"x"); (tmp_path / (NAME_ONNX + ".json")).write_text("{}")
    assert voice.status() == "ready"
    monkeypatch.setattr(voice, "wanted", lambda: False)
    assert voice.status().startswith("off")


NAME_ONNX = "en-us-kathleen-low.onnx"


def test_a_rushed_line_is_said_quicker_not_dropped():
    from gino import voice
    _, parts = voice.mix([("a.wav", 1.0, 2.0, 1.3), ("b.wav", 3.5, 1.0)], 2, 16000)
    assert f"atempo={voice.TEMPO * 1.3:.4f}" in parts[0] and f"atempo={voice.TEMPO:.4f}" in parts[1]
    assert "adelay=3500" in parts[1]


def test_gino_also_says_the_captions_in_his_own_words(monkeypatch):
    from gino import voice
    monkeypatch.setattr(clips.config, "CLIP_STYLE", "cartoon")
    monkeypatch.setattr(voice, "fetch_soon", lambda: None)
    monkeypatch.setattr(voice, "ready", lambda: True)
    job = clips.plan("cute")
    said = [l["say"] for l in voice.lines(job)]
    assert "Belly up!" in said  # a cute moment, in his own words
    assert all(l.get("voiced") for l in clips.script(job)["lines"] if l["text"].startswith("Belly up"))
    night = [l["say"] for l in voice.lines(clips.plan("night"))]
    assert not any(s.startswith("Gino curls up") for s in night)  # the story lines stay silent


@pytest.mark.parametrize("kind", clips.KINDS)
def test_on_his_birthday_every_video_opens_with_him_saying_so(kind, monkeypatch):
    real = vitals.weather
    monkeypatch.setattr(vitals, "weather", lambda now, born=None: {**real(now), "party": {"kind": "birthday", "years": 2}})
    job = clips.plan(kind)
    assert job["state"]["weather"]["party"]["years"] == 2   # the camera page puts up the party and his party hat
    assert job["shots"][0]["captions"][0]["text"] == "It's my birthday! 🎂"
    assert job["caption"].startswith("It's Gino's birthday! 🎂🥳 He's 2 years old today.")
    assert job["title"] == "Gino's birthday" and public.check(words(job)) is None


def test_his_100th_day_video():
    shots = [{"captions": []}]
    text, title = clips._party_words({"kind": "100days", "days": 100}, shots, "A day in Gino's life.", "A day")
    assert shots[0]["captions"][0]["text"] == "It's my 100th day! 🎉" and title == "Gino's 100th day"
    assert text.startswith("It's Gino's 100th day!")
