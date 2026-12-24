// The same logic as modules/core/cuts.py. Change both together: tests/compare.py checks that they agree.

export const SHORTEST = 100; // ms that stay when a clip is dragged shorter

/** A part of the video, as [start, end] in milliseconds. */
export type Range = readonly [number, number];

/** Parts of the video played one after another. There are several after merging clips from different places. */
export type Clip = { readonly ranges: readonly Range[]; readonly keep: boolean };

const makeClip = (ranges: readonly Range[], keep = true): Clip => ({ ranges, keep });

export const lengthOf = (clip: Clip) => clip.ranges.reduce((sum, [start, end]) => sum + end - start, 0);

export function sameClip(a: Clip, b: Clip) {
  return a === b || (a.keep === b.keep && a.ranges.length === b.ranges.length
    && a.ranges.every(([start, end], i) => start === b.ranges[i][0] && end === b.ranges[i][1]));
}

export const sameClips = (a: readonly Clip[], b: readonly Clip[]) =>
  a.length === b.length && a.every((clip, i) => sameClip(clip, b[i]));

/** The same ranges, with those that continue each other in one piece. */
export function joined(ranges: readonly Range[]): Range[] {
  const result: Range[] = [];
  for (const [start, end] of ranges) {
    const last = result[result.length - 1];
    if (last && last[1] === start) result[result.length - 1] = [last[0], end];
    else result.push([start, end]);
  }
  return result;
}

/** The first part with this length, and the rest. */
export function cut(ranges: readonly Range[], length: number): [Range[], Range[]] {
  const first: Range[] = [];
  const rest: Range[] = [];
  for (const [start, end] of ranges) {
    const middle = Math.max(start, Math.min(start + length, end));
    length -= middle - start;
    if (start < middle) first.push([start, middle]);
    if (middle < end) rest.push([middle, end]);
  }
  return [first, rest];
}

const has = (clip: Clip, pos: number) => clip.ranges.some(([start, end]) => start <= pos && pos < end);
const lastOf = <T>(list: readonly T[]) => list[list.length - 1];

/**
 * The clips in timeline order. Together they always hold every moment of the video exactly once,
 * so a position in the video (pos) also tells the clip. A "time" is a place on the timeline,
 * which leaves out the removed clips when they are hidden.
 */
export class Cuts {
  duration: number;
  hide = false;
  clips: Clip[];
  undos: Clip[][] = [];
  redos: Clip[][] = [];

  constructor(duration: number) {
    this.duration = duration;
    this.clips = [makeClip([[0, duration]])];
  }

  /** Run an edit so that it can be undone. */
  apply(change: () => void) {
    const before = [...this.clips];
    change();
    if (!sameClips(this.clips, before)) {
      this.undos.push(before);
      this.redos = [];
    }
  }

  undo() {
    const clips = this.undos.pop();
    if (clips) {
      this.redos.push(this.clips);
      this.clips = clips;
    }
  }

  redo() {
    const clips = this.redos.pop();
    if (clips) {
      this.undos.push(this.clips);
      this.clips = clips;
    }
  }

  /** The clips on the timeline. With nothing kept there would be none, so then hiding has no effect. */
  visible(): Clip[] {
    if (!this.hide) return this.clips;
    const kept = this.clips.filter((clip) => clip.keep);
    return kept.length ? kept : this.clips;
  }

  total() {
    return this.visible().reduce((sum, clip) => sum + lengthOf(clip), 0);
  }

  /** Every visible clip with its start and end time. */
  spans(): { start: number; end: number; clip: Clip }[] {
    let time = 0;
    return this.visible().map((clip) => {
      const start = time;
      time += lengthOf(clip);
      return { start, end: time, clip };
    });
  }

  /** For a position in a hidden clip, this is where the next visible one starts. */
  time(pos: number) {
    const index = this.index(pos);
    const visible = new Set(this.visible());
    let time = 0;
    for (const clip of this.clips.slice(0, index)) if (visible.has(clip)) time += lengthOf(clip);
    if (visible.has(this.clips[index])) time += this.offset(pos);
    return Math.min(time, this.total() - 1);
  }

  pos(time: number) {
    time = Math.max(0, Math.min(time, this.total() - 1));
    for (const clip of this.visible()) {
      for (const [start, end] of clip.ranges) {
        if (time < end - start) return start + time;
        time -= end - start;
      }
    }
    return 0;
  }

  /** How far into its clip a position is. */
  offset(pos: number) {
    pos = this.inside(pos);
    let offset = 0;
    for (const [start, end] of this.at(pos).ranges) {
      if (start <= pos && pos < end) return offset + pos - start;
      offset += end - start;
    }
    return offset;
  }

  index(pos: number) {
    pos = this.inside(pos);
    return this.clips.findIndex((clip) => has(clip, pos));
  }

  at(pos: number) {
    return this.clips[this.index(pos)];
  }

  split(pos: number) {
    const i = this.index(pos);
    const { ranges, keep } = this.clips[i];
    const parts = cut(ranges, this.offset(pos)).filter((part) => part.length);
    this.clips.splice(i, 1, ...parts.map((part) => makeClip(part, keep)));
  }

  keptIndexes(positions: number[]) {
    const indexes = new Set(positions.map((pos) => this.index(pos)).filter((i) => this.clips[i].keep));
    return [...indexes].sort((a, b) => a - b);
  }

  /** Remove the clips at these positions, or restore them if all are already removed. */
  toggle(...positions: number[]) {
    const keep = !this.keptIndexes(positions).length;
    for (const pos of positions) {
      const i = this.index(pos);
      this.clips[i] = makeClip(this.clips[i].ranges, keep);
    }
  }

  /** Remove everything before (or after) pos on the timeline. */
  trim(pos: number, before: boolean) {
    this.split(pos);
    const index = this.index(pos);
    this.clips = this.clips.map((clip, i) => ((before ? i < index : i >= index) ? makeClip(clip.ranges, false) : clip));
  }

  /** Both count only the visible clips. */
  move(index: number, to: number) {
    const others = [...this.visible()];
    const [clip] = others.splice(index, 1);
    if (index === to) return;
    this.clips.splice(this.clips.indexOf(clip), 1);
    this.clips.splice(to ? this.clips.indexOf(others[to - 1]) + 1 : this.clips.indexOf(others[0]), 0, clip);
  }

  /** Join the kept clips at these positions into one, where the first of them is. */
  merge(...positions: number[]) {
    const indexes = this.keptIndexes(positions);
    if (indexes.length < 2) return;
    this.clips[indexes[0]] = makeClip(joined(indexes.flatMap((i) => this.clips[i].ranges)));
    for (const i of indexes.slice(1).reverse()) this.clips.splice(i, 1);
  }

  /**
   * Move one side of a kept clip by this many ms. It can grow for as long as the video that
   * continues there is removed, wherever that is on the timeline. Returns where the side ends up.
   */
  moveEdge(index: number, right: boolean, by: number): number {
    if (!right) {
      // Moving a left side is moving a right side in a mirror.
      this.mirror();
      const end = this.moveEdge(this.clips.length - 1 - index, true, -by);
      this.mirror();
      return -end;
    }
    const clips = this.clips;
    if (by < 0) {
      const length = lengthOf(clips[index]);
      const [ranges, removed] = cut(clips[index].ranges, Math.max(Math.min(SHORTEST, length), length + by));
      clips[index] = makeClip(ranges);
      const following = clips[index + 1];
      if (removed.length && following && !following.keep && following.ranges[0][0] === lastOf(removed)[1]) {
        clips[index + 1] = makeClip(joined([...removed, ...following.ranges]), false);
      } else if (removed.length) {
        clips.splice(index + 1, 0, makeClip(removed, false));
      }
      return lastOf(ranges)[1];
    }
    const { ranges } = clips[index];
    const start = lastOf(ranges)[0];
    let end = lastOf(ranges)[1];
    while (by > 0) {
      const i = clips.findIndex((clip) => !clip.keep && clip.ranges.some((part) => part[0] === end));
      if (i < 0) break;
      const stop = clips[i].ranges.find((part) => part[0] === end)![1];
      const taken = Math.min(by, stop - end);
      const rest = clips[i].ranges.map((part): Range => (part[0] === end ? [end + taken, stop] : part));
      clips[i] = makeClip(rest.filter((part) => part[0] < part[1]), false);
      end += taken;
      by -= taken;
    }
    clips[index] = makeClip([...ranges.slice(0, -1), [start, end]]);
    this.clips = clips.filter((clip) => clip.ranges.length);
    return end;
  }

  private mirror() {
    this.clips = [...this.clips].reverse().map((clip) =>
      makeClip([...clip.ranges].reverse().map(([start, end]): Range => [-end, -start]), clip.keep));
  }

  /** The closest start of a kept clip before pos, or the very first one. */
  previousClip(pos: number, margin = 0) {
    const time = this.time(pos) - margin;
    const starts = this.spans().filter(({ clip }) => clip.keep).map(({ start }) => start);
    if (!starts.length) return pos;
    return this.pos(lastOf(starts.filter((start) => start < time)) ?? starts[0]);
  }

  /** The next start of a kept clip, or the end of the last one. */
  nextClip(pos: number) {
    const time = this.time(pos);
    const next = this.spans().find(({ start, clip }) => clip.keep && start > time);
    if (next) return this.pos(next.start);
    const ranges = this.kept();
    return ranges.length ? lastOf(ranges)[1] - 1 : pos;
  }

  /**
   * Where playback that went from last to pos should be: still pos, or the start of the next
   * kept part when it ran out of the one it was in. Null when that was the last one.
   */
  playOn(last: number, pos: number): number | null {
    const ranges = this.kept();
    const i = ranges.findIndex(([start, end]) => start <= last && last < end);
    if (i >= 0) return pos < ranges[i][1] ? pos : ranges[i + 1]?.[0] ?? null;
    return this.clips.slice(this.index(last)).find((clip) => clip.keep)?.ranges[0][0] ?? null;
  }

  /** Ranges to play and export, in order. */
  kept(): Range[] {
    return joined(this.clips.filter((clip) => clip.keep).flatMap((clip) => clip.ranges));
  }

  private inside(pos: number) {
    return Math.max(0, Math.min(pos, this.duration - 1));
  }
}
