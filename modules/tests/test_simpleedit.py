"""Run: python -m modules.tests.test_simpleedit (needs ffmpeg and ffprobe)"""
import subprocess
import tempfile
from pathlib import Path

from modules.core.cuts import Cuts
from modules.core.ffmpeg import ffmpeg_args, thumbnail_args
from modules.ui import settings
from modules.ui.timeline import label, ruler_step

cuts = Cuts(10000)
cuts.split(3000)
cuts.split(3000)  # splitting on an existing edge does nothing
cuts.split(6000)
assert len(cuts.pieces) == 3
assert cuts.kept() == [[0, 10000]]
cuts.toggle(3000)
assert cuts.kept() == [[0, 3000], [6000, 10000]]
cuts.trim(1000, before=True)
cuts.trim(9000, before=False)
assert cuts.kept() == [[1000, 3000], [6000, 9000]]
cuts.toggle(4000)
assert cuts.kept() == [[1000, 9000]]
cuts.toggle(4000)

history = Cuts(10000)
history.undo()  # nothing to undo yet
history.apply(history.split, 4000)
history.apply(history.split, 4000)  # changes nothing, so it is not an undo step
history.apply(history.toggle, 5000)
assert history.kept() == [[0, 4000]]
history.undo()
assert history.kept() == [[0, 10000]] and len(history.pieces) == 2
history.undo()
assert len(history.pieces) == 1
history.redo()
history.redo()
history.redo()  # nothing left to redo
assert history.kept() == [[0, 4000]]
history.undo()
history.apply(history.trim, 2000, True)  # a new edit drops the redo steps
history.redo()
assert history.kept() == [[2000, 10000]]

group = Cuts(9000)
group.split(3000)
group.split(6000)
group.toggle(3000)
group.toggle(0, 3000)  # one is already removed, so only the other changes
assert group.kept() == [[6000, 9000]]
group.toggle(0, 3000)  # both are removed, so both come back
assert group.kept() == [[0, 9000]]

clips = Cuts(10000)
for pos in (2000, 4000, 6000, 8000):
    clips.split(pos)
clips.toggle(0, 4000, 8000)  # kept: 2000-4000 and 6000-8000
assert [clips.previous_clip(pos) for pos in (9000, 7000, 6000, 5000, 3000, 2000, 500)] == [
    6000, 6000, 2000, 2000, 2000, 2000, 2000]
assert [clips.next_clip(pos) for pos in (0, 2000, 5000, 6000, 9000)] == [2000, 6000, 6000, 7999, 7999]
clips.toggle(2000, 6000)
assert clips.previous_clip(5000) == clips.next_clip(5000) == 5000  # nothing kept

assert ruler_step(200)[0] == 1  # short clip: every second
assert ruler_step(40)[0] == 2
assert ruler_step(1000 / 3600)[0] == 300  # an hour in 1000 pixels
assert ruler_step(0.0001)[0] == 21600
assert [label(s) for s in (0, 7, 65, 3605)] == ["0:00", "0:07", "1:05", "1:00:05"]

with tempfile.TemporaryDirectory() as folder:
    settings.SETTINGS = Path(folder, "SimpleEdit", "settings.json")
    assert settings.load_keys() == settings.DEFAULT_KEYS
    settings.save_keys({**settings.DEFAULT_KEYS, "Split": "X", "Undo": ""})
    assert settings.load_keys() == {**settings.DEFAULT_KEYS, "Split": "X", "Undo": ""}
    settings.SETTINGS.write_text('{"keybinds": {"Split": "Ctrl+Right"}}')
    assert settings.load_keys() == {**settings.DEFAULT_KEYS, "Split": "Ctrl+Right", "Next clip": ""}
    for broken in ("", "[]", '{"keybinds": 3}', '{"keybinds": {"Split": 5, "Nope": "Q"}}'):
        settings.SETTINGS.write_text(broken)
        assert settings.load_keys() == settings.DEFAULT_KEYS, broken

    for tracks in (0, 2):
        source, output = Path(folder, f"in {tracks}.mkv"), Path(folder, f"out {tracks}.mp4")
        sound = ["-f", "lavfi", "-i", "sine=duration=10"] * tracks
        maps = [arg for i in range(tracks + 1) for arg in ("-map", str(i))]
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=duration=10:size=321x241:rate=30", *sound, *maps, source], check=True)
        picture = subprocess.check_output(["ffmpeg", *thumbnail_args(source, 5000, 72)])
        assert picture[:2] == b"BM" and int.from_bytes(picture[22:26], "little") == 72
        subprocess.run(["ffmpeg", *ffmpeg_args(source, cuts.kept(), tracks, output)],
                       check=True, stdout=subprocess.DEVNULL)
        info = subprocess.check_output(["ffprobe", "-loglevel", "error", "-show_entries",
                                        "format=duration:stream=codec_type", "-of", "csv=p=0", output],
                                       text=True).split()
        assert info[:-1] == ["video"] + ["audio"] * tracks, info
        assert abs(float(info[-1]) - 5) < 0.1, info
print("ok")
