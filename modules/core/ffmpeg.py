import os
import sys
from pathlib import Path

AUDIO_RATE = 8000  # samples per second for the waveform


def find_ffmpeg():
    """The one installed with the app, or else from PATH. shutil.which would try the video's folder first."""
    for folder in (Path(sys.executable).parent, *os.get_exec_path()):
        if Path(folder, "ffmpeg.exe").is_file():
            return str(Path(folder, "ffmpeg.exe"))


def ffmpeg_args(source, ranges, audio_tracks, output, keep_details=False):
    args = ["-y", "-nostdin", "-loglevel", "error", "-progress", "pipe:1"]
    for start, end in ranges:
        args += ["-ss", str(start / 1000), "-t", str((end - start) / 1000), "-i", str(source)]
    inputs = "".join(f"[{i}:v:0]" + "".join(f"[{i}:a:{a}]" for a in range(audio_tracks))
                     for i in range(len(ranges)))
    audio_labels = [f"[a{a}]" for a in range(audio_tracks)]
    # H.264 needs even dimensions, so pad odd ones by a pixel.
    graph = (f"{inputs}concat=n={len(ranges)}:v=1:a={audio_tracks}[joined]{''.join(audio_labels)};"
             "[joined]pad=ceil(iw/2)*2:ceil(ih/2)*2[v]")
    args += ["-filter_complex", graph]
    for label in ["[v]", *audio_labels]:
        args += ["-map", label]
    if keep_details:  # the title, recording date and so on
        args += ["-map_metadata", "0", "-map_metadata:s:v:0", "0:s:v:0"]
        for a in range(audio_tracks):
            args += [f"-map_metadata:s:a:{a}", f"0:s:a:{a}"]
    return args + ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output)]


def thumbnail_args(source, time, height):
    """One frame, as a picture on stdout."""
    return ["-nostdin", "-loglevel", "error", "-ss", str(time / 1000), "-i", str(source), "-map", "0:v:0",
            "-frames:v", "1", "-vf", f"scale=-2:{height}", "-c:v", "bmp", "-f", "image2pipe", "pipe:1"]


def audio_args(source, track):
    """One audio track as 16-bit samples on stdout, with silence where it starts late or has gaps."""
    return ["-nostdin", "-loglevel", "error", "-i", str(source), "-map", f"0:a:{track}", "-ac", "1",
            "-af", f"aresample={AUDIO_RATE}:async=1:first_pts=0", "-f", "s16le", "pipe:1"]
