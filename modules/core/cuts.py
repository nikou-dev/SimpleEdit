from dataclasses import dataclass, replace

SHORTEST = 100  # ms that stay when a clip is dragged shorter


@dataclass(frozen=True)
class Clip:
    """Parts of the video played one after another. There are several after merging clips from different places."""
    ranges: tuple  # of (start, end) in the video, in milliseconds
    keep: bool = True

    def length(self):
        return sum(end - start for start, end in self.ranges)


def joined(ranges):
    """The same ranges, with those that continue each other in one piece."""
    result = []
    for start, end in ranges:
        if result and result[-1][1] == start:
            start = result.pop()[0]
        result.append((start, end))
    return tuple(result)


def cut(ranges, length):
    """The first part with this length, and the rest."""
    first, rest = [], []
    for start, end in ranges:
        middle = max(start, min(start + length, end))
        length -= middle - start
        if start < middle:
            first.append((start, middle))
        if middle < end:
            rest.append((middle, end))
    return tuple(first), tuple(rest)


class Cuts:
    """The clips in timeline order. Together they always hold every moment of the video exactly once,
    so a position in the video (pos) also tells the clip. A "time" is a place on the timeline."""

    def __init__(self, duration):
        self.duration = duration
        self.clips = [Clip(((0, duration),))]
        self.undos = []
        self.redos = []

    def apply(self, change, *args):
        """Run an edit so that it can be undone."""
        before = self.clips[:]
        change(*args)
        if self.clips != before:
            self.undos.append(before)
            self.redos.clear()

    def undo(self):
        if self.undos:
            self.redos.append(self.clips)
            self.clips = self.undos.pop()

    def redo(self):
        if self.redos:
            self.undos.append(self.clips)
            self.clips = self.redos.pop()

    def spans(self):
        """Every clip with its start and end time."""
        time = 0
        for clip in self.clips:
            yield time, time + clip.length(), clip
            time += clip.length()

    def time(self, pos):
        pos = max(0, min(pos, self.duration - 1))
        time = 0
        for start, end in (part for clip in self.clips for part in clip.ranges):
            if start <= pos < end:
                return time + pos - start
            time += end - start

    def pos(self, time):
        time = max(0, min(time, self.duration - 1))
        for start, end in (part for clip in self.clips for part in clip.ranges):
            if time < end - start:
                return start + time
            time -= end - start

    def index(self, pos):
        time = self.time(pos)
        return next(i for i, (_, end, _) in enumerate(self.spans()) if time < end)

    def at(self, pos):
        return self.clips[self.index(pos)]

    def split(self, pos):
        i = self.index(pos)
        start = list(self.spans())[i][0]
        parts = cut(self.clips[i].ranges, self.time(pos) - start)
        self.clips[i:i + 1] = [replace(self.clips[i], ranges=part) for part in parts if part]

    def kept_indexes(self, positions):
        return sorted({i for i in map(self.index, positions) if self.clips[i].keep})

    def toggle(self, *positions):
        """Remove the clips at these positions, or restore them if all are already removed."""
        keep = not self.kept_indexes(positions)
        for i in map(self.index, positions):
            self.clips[i] = replace(self.clips[i], keep=keep)

    def trim(self, pos, before):
        """Remove everything before (or after) pos on the timeline."""
        self.split(pos)
        time = self.time(pos)
        self.clips = [replace(clip, keep=False) if (start < time if before else start >= time) else clip
                      for start, _, clip in self.spans()]

    def move(self, index, to):
        self.clips.insert(to, self.clips.pop(index))

    def merge(self, *positions):
        """Join the kept clips at these positions into one, where the first of them is."""
        indexes = self.kept_indexes(positions)
        if len(indexes) < 2:
            return
        self.clips[indexes[0]] = Clip(joined(part for i in indexes for part in self.clips[i].ranges))
        for i in reversed(indexes[1:]):
            del self.clips[i]

    def move_edge(self, index, right, by):
        """Move one side of a kept clip by this many ms. It can grow for as long as the video that
        continues there is removed, wherever that is on the timeline. Returns where the side ends up."""
        if not right:
            # Moving a left side is moving a right side in a mirror.
            self.mirror()
            end = self.move_edge(len(self.clips) - 1 - index, True, -by)
            self.mirror()
            return -end
        clips, ranges = self.clips, self.clips[index].ranges
        if by < 0:
            length = clips[index].length()
            ranges, removed = cut(ranges, max(min(SHORTEST, length), length + by))
            clips[index] = Clip(ranges)
            following = clips[index + 1] if index + 1 < len(clips) else None
            if removed and following and not following.keep and following.ranges[0][0] == removed[-1][1]:
                clips[index + 1] = Clip(joined(removed + following.ranges), False)
            elif removed:
                clips.insert(index + 1, Clip(removed, False))
            return ranges[-1][1]
        start, end = ranges[-1]
        while by > 0:
            i = next((i for i, clip in enumerate(clips)
                      if not clip.keep and any(part[0] == end for part in clip.ranges)), None)
            if i is None:
                break
            stop = next(part[1] for part in clips[i].ranges if part[0] == end)
            taken = min(by, stop - end)
            rest = ((end + taken, stop) if part[0] == end else part for part in clips[i].ranges)
            clips[i] = Clip(tuple(part for part in rest if part[0] < part[1]), False)
            end += taken
            by -= taken
        clips[index] = Clip((*ranges[:-1], (start, end)))
        self.clips = [clip for clip in clips if clip.ranges]
        return end

    def mirror(self):
        self.clips = [replace(clip, ranges=tuple((-end, -start) for start, end in reversed(clip.ranges)))
                      for clip in reversed(self.clips)]

    def previous_clip(self, pos, margin=0):
        """The closest start of a kept clip before pos, or the very first one."""
        time = self.time(pos) - margin
        starts = [start for start, _, clip in self.spans() if clip.keep]
        return self.pos(max((start for start in starts if start < time), default=starts[0])) if starts else pos

    def next_clip(self, pos):
        """The next start of a kept clip, or the end of the last one."""
        time = self.time(pos)
        ranges = self.kept()
        return next((self.pos(start) for start, _, clip in self.spans() if clip.keep and start > time),
                    ranges[-1][1] - 1 if ranges else pos)

    def play_on(self, last, pos):
        """Where playback that went from last to pos should be: still pos, or the start of the next
        kept part when it ran out of the one it was in. None when that was the last one."""
        ranges = self.kept()
        for i, (start, end) in enumerate(ranges):
            if start <= last < end:
                return pos if pos < end else ranges[i + 1][0] if i + 1 < len(ranges) else None
        time = self.time(last)
        return next((start for start, _ in ranges if self.time(start) > time), None)

    def kept(self):
        """Ranges to play and export, in order."""
        return joined(part for clip in self.clips if clip.keep for part in clip.ranges)
