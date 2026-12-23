"""Run: python -m modules.tests.test_simpleedit (needs ffmpeg and ffprobe)"""
import json
import subprocess
import tempfile
from pathlib import Path

from modules.core.cuts import Cuts
from modules.core.ffmpeg import audio_args, ffmpeg_args, thumbnail_args
from modules.core.update import DOWNLOADS, newer_release, numbers, release_notes
from modules.ui import settings
from modules.ui.timeline import label, ruler_step
from modules.ui.waveform import level


def clips(cuts):
    """Shorter to compare: (start, end, keep) for a clip, or ([ranges], keep) for a merged one."""
    return [(*clip.ranges[0], clip.keep) if len(clip.ranges) == 1 else ([*clip.ranges], clip.keep)
            for clip in cuts.clips]


def cut_at(duration, *positions, removed=()):
    cuts = Cuts(duration)
    for pos in positions:
        cuts.split(pos)
    if removed:
        cuts.toggle(*removed)
    return cuts


cuts = cut_at(10000, 3000, 3000, 6000)  # splitting on an existing edge does nothing
assert len(cuts.clips) == 3
assert cuts.kept() == ((0, 10000),)
cuts.toggle(3000)
assert cuts.kept() == ((0, 3000), (6000, 10000))
cuts.trim(1000, True)
cuts.trim(9000, False)
assert cuts.kept() == ((1000, 3000), (6000, 9000))
cuts.toggle(4000)
assert cuts.kept() == ((1000, 9000),)
cuts.toggle(4000)

history = Cuts(10000)
history.undo()  # nothing to undo yet
history.apply(history.split, 4000)
history.apply(history.split, 4000)  # changes nothing, so it is not an undo step
history.apply(history.toggle, 5000)
assert history.kept() == ((0, 4000),)
history.undo()
assert history.kept() == ((0, 10000),) and len(history.clips) == 2
history.undo()
assert len(history.clips) == 1
history.redo()
history.redo()
history.redo()  # nothing left to redo
assert history.kept() == ((0, 4000),)
history.undo()
history.apply(history.trim, 2000, True)  # a new edit drops the redo steps
history.redo()
assert history.kept() == ((2000, 10000),)

group = cut_at(9000, 3000, 6000, removed=[3000])
group.toggle(0, 3000)  # one is already removed, so only the other changes
assert group.kept() == ((6000, 9000),)
group.toggle(0, 3000)  # both are removed, so both come back
assert group.kept() == ((0, 9000),)

jumps = cut_at(10000, 2000, 4000, 6000, 8000, removed=[0, 4000, 8000])  # kept: 2000-4000 and 6000-8000
assert [jumps.previous_clip(pos) for pos in (9000, 7000, 6000, 5000, 3000, 2000, 500)] == [
    6000, 6000, 2000, 2000, 2000, 2000, 2000]
assert [jumps.next_clip(pos) for pos in (0, 2000, 5000, 6000, 9000)] == [2000, 6000, 6000, 7999, 7999]
jumps.toggle(2000, 6000)
assert jumps.previous_clip(5000) == jumps.next_clip(5000) == 5000  # nothing kept


def dragged(cuts, *edge):
    cuts.move_edge(*edge)
    return clips(cuts)


def gap():
    return cut_at(9000, 3000, 4000, 6000, removed=[3000, 4000])


assert dragged(Cuts(9000), 0, True, -3000) == [(0, 6000, True), (6000, 9000, False)]
assert dragged(Cuts(9000), 0, False, 2000) == [(0, 2000, False), (2000, 9000, True)]
assert dragged(Cuts(9000), 0, True, 99999) == dragged(Cuts(9000), 0, False, -5) == [(0, 9000, True)]
assert dragged(Cuts(9000), 0, True, -9000) == [(0, 100, True), (100, 9000, False)]
start, *_, end = clips(gap())
assert dragged(gap(), 0, True, 500) == [(0, 3500, True), (3500, 4000, False), (4000, 6000, False), end]
assert dragged(gap(), 0, True, 2000) == [(0, 5000, True), (5000, 6000, False), end]
assert dragged(gap(), 0, True, 5000) == [(0, 6000, True), end]  # stops at the next clip
assert dragged(gap(), 0, True, -1000) == [(0, 2000, True), (2000, 4000, False), (4000, 6000, False), end]
assert dragged(gap(), 3, False, -2500) == [start, (3000, 3500, False), (3500, 9000, True)]
assert dragged(gap(), 3, False, 1000) == [start, (3000, 4000, False), (4000, 7000, False), (7000, 9000, True)]
assert dragged(cut_at(9000, 3000), 0, True, 2000) == [(0, 3000, True), (3000, 9000, True)]  # no room
assert dragged(cut_at(9000, 3000), 1, False, 1000) == [(0, 3000, True), (3000, 4000, False), (4000, 9000, True)]

# Rearranged: C A B, from A 0-3000, B 3000-6000 and C 6000-9000.
order = cut_at(9000, 3000, 6000)
order.move(2, 0)
assert clips(order) == [(6000, 9000, True), (0, 3000, True), (3000, 6000, True)]
assert order.kept() == ((6000, 9000), (0, 6000))
assert [order.time(pos) for pos in (6000, 8999, 0, 5999, 9000)] == [0, 2999, 3000, 8999, 2999]
assert all(order.pos(order.time(pos)) == pos for pos in range(0, 9000, 50))
assert [order.next_clip(pos) for pos in (6000, 0, 3000)] == [0, 3000, 5999]
assert [order.previous_clip(pos) for pos in (6000, 0, 3500, 3000)] == [6000, 6000, 3000, 0]
assert order.previous_clip(100, 500) == 6000
assert order.play_on(8900, 8950) == 8950
assert order.play_on(8950, 9000) == 0  # C is over, on to A
assert order.play_on(2950, 3010) == 3010  # A runs straight into B
assert order.play_on(5950, 6020) is None  # B was the last one, although C follows it in the video
order.toggle(0)
assert order.play_on(8950, 9000) == order.play_on(100, 120) == 3000
order.trim(4000, False)
assert order.kept() == ((6000, 9000), (3000, 4000))
order = cut_at(9000, 3000, 6000)
order.move_edge(1, True, -1000)  # shortened B, then moved it to the front, away from its removed end
order.move(1, 0)
assert dragged(order, 0, True, 5000) == [(3000, 6000, True), (0, 3000, True), (6000, 9000, True)]

merged = cut_at(9000, 3000, 6000)
merged.merge(0, 3000)
assert clips(merged) == [(0, 6000, True), (6000, 9000, True)]
merged = cut_at(9000, 3000, 6000, removed=[3000])
merged.merge(0)
merged.merge(0, 3000)  # only one of them is kept, so there is nothing to merge
assert len(merged.clips) == 3
merged.merge(6000, 3000, 0)
both = [(0, 3000), (6000, 9000)]
assert clips(merged) == [(both, True), (3000, 6000, False)]
assert merged.at(0) is merged.at(7000)
merged.split(7000)
assert clips(merged)[:2] == [([(0, 3000), (6000, 7000)], True), (7000, 9000, True)]
merged.merge(0, 7000)
merged.toggle(100)
assert merged.kept() == ()
merged.toggle(100)
assert dragged(merged, 0, True, -4000) == [(0, 2000, True), ([(2000, 3000), (6000, 9000)], False), (3000, 6000, False)]
assert dragged(merged, 0, True, 1500) == [(0, 3500, True), (6000, 9000, False), (3500, 6000, False)]

hidden = cut_at(9000, 2000, 4000, 6000, 8000, removed=[2000, 6000])  # A x B y C
hidden.hide = True
assert [clip.ranges[0][0] for clip in hidden.visible()] == [0, 4000, 8000]
assert hidden.total() == 5000
assert [hidden.time(pos) for pos in (1000, 2500, 4000, 7000, 8500)] == [1000, 2000, 2000, 4000, 4500]
assert [hidden.pos(time) for time in (0, 1999, 2000, 4500, 9999)] == [0, 1999, 4000, 8500, 8999]
before = clips(hidden)
hidden.move(1, 1)
assert clips(hidden) == before  # dropped where it was, although something hidden is in between
hidden.move(2, 0)
assert [clip[0] for clip in clips(hidden)] == [8000, 0, 2000, 4000, 6000]
hidden.move(0, 2)
assert [clip[0] for clip in clips(hidden)] == [0, 2000, 4000, 8000, 6000]
hidden.split(5000)
assert hidden.play_on(4500, 4600) == 4600 and hidden.play_on(2500, 2600) == 4000
hidden.trim(5000, True)
assert hidden.kept() == ((5000, 6000), (8000, 9000))
hidden.toggle(5000, 8000)
assert hidden.total() == 9000 and hidden.time(8000) == 6000  # nothing kept, so everything shows

assert ruler_step(200)[0] == 1  # short clip: every second
assert ruler_step(40)[0] == 2
assert ruler_step(1000 / 3600)[0] == 300  # an hour in 1000 pixels
assert ruler_step(0.0001)[0] == 21600
assert [level(samples) for samples in ([0, 0], [5, -32768], [8192, -100])] == [0, 255, 128]
assert [label(s) for s in (0, 7, 65, 3605)] == ["0:00", "0:07", "1:05", "1:00:05"]

assert numbers("v1.10.0") > numbers("1.9.2") and numbers("beta") == ()


def release(tag="v99.0", name="SimpleEdit-Setup.exe", address=DOWNLOADS + "x.exe", digest="sha256:ab"):
    asset = {"name": name, "browser_download_url": address, "digest": digest}
    return json.dumps({"tag_name": tag, "assets": [asset]})


assert newer_release(release()) == ("99.0", DOWNLOADS + "x.exe", "ab")
for nothing in (release("v1.0.0"), release("nightly"), release(name="other.exe"), release(digest=None),
                release(address="https://example.com/x.exe"), "", "[]", "{}", '{"message": "rate limit"}'):
    assert newer_release(nothing) is None, nothing

body = "## New\r\n- Installs\r\n\r\n## Install or update\r\nRun it"
assert release_notes(json.dumps({"body": body})) == "## New\r\n- Installs"
assert release_notes('{"body": null}') == ""
for nothing in ("", "[]", '{"message": "Not Found"}'):
    assert release_notes(nothing) is None, nothing

with tempfile.TemporaryDirectory() as folder:
    settings.SETTINGS = Path(folder, "SimpleEdit", "settings.json")
    assert settings.load_keys() == settings.DEFAULT_KEYS
    shown = [name for column in settings.COLUMNS for names in column.values() for name in names]
    # Every setting has a place in the window.
    assert sorted(shown) == sorted(
        ["Theme", "Ambient mode", "Keep original dates and details", "Check for updates", *settings.DEFAULT_KEYS])
    assert settings.load_options() == settings.DEFAULT_OPTIONS
    settings.save(keybinds={**settings.DEFAULT_KEYS, "Split": "X", "Undo": ""}, theme="Light")
    settings.save(volume=30, muted=True)  # keeps the rest
    assert settings.load_options() == {**settings.DEFAULT_OPTIONS, "theme": "Light", "volume": 30, "muted": True}
    assert settings.load_keys() == {**settings.DEFAULT_KEYS, "Split": "X", "Undo": ""}
    settings.SETTINGS.write_text('{"keybinds": {"Split": "Ctrl+Right"}}')
    assert settings.load_keys() == {**settings.DEFAULT_KEYS, "Split": "Ctrl+Right", "Next clip": ""}
    assert settings.load_options() == settings.DEFAULT_OPTIONS  # saved before there were options
    for broken in ("", "[]", '{"keybinds": 3, "theme": "Pink"}', '{"theme": []}',
                   '{"keybinds": {"Split": 5, "Nope": "Q"}, "ambient": 1, "volume": "loud"}'):
        settings.SETTINGS.write_text(broken)
        assert settings.load_keys() == settings.DEFAULT_KEYS, broken
        assert settings.load_options() == settings.DEFAULT_OPTIONS, broken

    for tracks in (0, 2):
        source, output = Path(folder, f"in {tracks}.mkv"), Path(folder, f"out {tracks}.mp4")
        sound = [arg for i in range(tracks)
                 for arg in ("-f", "lavfi", "-i", f"sine=frequency={440 + 400 * i}:duration=10")]
        names = ["-metadata", "title=Holiday", "-metadata", "creation_time=2020-01-02T03:04:05Z"] * bool(tracks)
        maps = [arg for i in range(tracks + 1) for arg in ("-map", str(i))]
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=duration=10:size=321x241:rate=30", *sound, *maps, *names, source], check=True)
        picture = subprocess.check_output(["ffmpeg", *thumbnail_args(source, 5000, 72)])
        assert picture[:2] == b"BM" and int.from_bytes(picture[22:26], "little") == 72
        if tracks:
            sounds = [subprocess.check_output(["ffmpeg", *audio_args(source, track)]) for track in range(tracks)]
            assert all(abs(len(sound) - 10 * 8000 * 2) < 2000 for sound in sounds)
            assert sounds[0] != sounds[1]
        subprocess.run(["ffmpeg", *ffmpeg_args(source, cuts.kept(), tracks, output, bool(tracks))],
                       check=True, stdout=subprocess.DEVNULL)
        details = subprocess.check_output(["ffprobe", "-loglevel", "error", "-show_entries",
                                           "format_tags=title,creation_time", output], text=True)
        assert ("Holiday" in details and "2020-01-02" in details) == bool(tracks), details
        info = subprocess.check_output(["ffprobe", "-loglevel", "error", "-show_entries",
                                        "format=duration:stream=codec_type", "-of", "csv=p=0", output],
                                       text=True).split()
        assert info[:-1] == ["video"] + ["audio"] * tracks, info
        assert abs(float(info[-1]) - 5) < 0.1, info
print("ok")
