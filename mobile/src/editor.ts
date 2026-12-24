import type { VideoPlayer } from 'expo-video';

import { type Clip, Cuts, type Range, sameClip, sameClips } from './cuts.ts';
import { media, type VideoInfo } from './media.ts';
import { Signal } from './signal.ts';
import { Thumbnails } from './thumbnails.ts';
import { Waveform } from './waveform.ts';

const SEEK_EVERY = 100; // ms between jumps while scrubbing, so that the player gets to show some frames
const SETTLE = 700; // ms that a jump may take until the player reports the new position

/** The open video, its cuts and its playback. The phone version of modules/ui/editor.py. */
export class Editor {
  /** Anything but the position changed. */
  readonly changes = new Signal();
  /** The position changed. This happens many times per second. */
  readonly moves = new Signal();
  readonly thumbnails = new Thumbnails();
  readonly waveform = new Waveform();

  uri: string | null = null;
  info: VideoInfo | null = null;
  cuts: Cuts | null = null;
  loading = false;
  playing = false;
  fullScreen = false;
  selecting = false; // whether a tap picks clips
  selected = new Set<number>(); // start positions of the picked clips
  pos = 0;

  private saved: Clip[] = []; // what is not lost when another video is opened
  private last = 0; // the latest position, to notice when playback runs out of a clip
  private jump: { to: number; until: number } | null = null;
  private seeking: ReturnType<typeof setTimeout> | null = null;
  private seekedAt = 0;
  private hiddenBefore = false;
  private shownClip: Clip | null = null;
  private readonly player: VideoPlayer;

  constructor(player: VideoPlayer) {
    this.player = player;
  }

  async open(uri: string, pictureHeight: number) {
    this.pause();
    this.loading = true;
    this.uri = uri;
    this.info = null;
    this.cuts = null;
    this.pos = this.last = 0;
    this.jump = null;
    this.fullScreen = false;
    this.selecting = false;
    this.selected.clear();
    this.thumbnails.reset(pictureHeight);
    this.waveform.reset();
    this.changes.emit();
    try {
      const info = await media.open(uri);
      if (this.uri !== uri) return;
      await this.player.replaceAsync({ uri });
      if (this.uri !== uri) return;
      this.info = info;
      this.cuts = new Cuts(Math.round(info.duration));
      this.saved = [...this.cuts.clips];
      this.thumbnails.load([0]);
      if (info.audioTracks) media.readWaveform();
    } catch (problem) {
      if (this.uri === uri) this.uri = null;
      throw problem;
    } finally {
      if (this.uri === uri || this.uri === null) this.loading = false;
      this.changes.emit();
      this.moves.emit();
    }
  }

  get unsaved() {
    return !!this.cuts && !sameClips(this.cuts.clips, this.saved);
  }

  markSaved(clips: Clip[]) {
    this.saved = clips;
  }

  /** Positions of the picked clips, or else of the one under the playhead. */
  targets() {
    return this.selected.size ? [...this.selected].sort((a, b) => a - b) : [this.pos];
  }

  // Playback

  /** The player reports where it is. */
  report(pos: number) {
    if (!this.playing || !this.cuts) return;
    if (this.jump) {
      // Until the jump is done, the reports are still about the place before it.
      if (Date.now() < this.jump.until && (pos < this.jump.to - 100 || pos > this.jump.to + 400)) return;
      this.jump = null;
    }
    const following = this.cuts.playOn(this.last, pos);
    if (following === null) {
      this.pause();
      this.go(this.end()); // back from the overshoot
    } else if (following !== pos) {
      this.go(following);
    } else {
      this.moved(pos);
    }
  }

  /** The video file is over, but after rearranging that may not be the last clip. */
  ended() {
    if (!this.cuts || !this.playing) return;
    const { duration } = this.cuts;
    // When report() already went on to the next clip, only playing has to resume.
    const atEnd = this.cuts.kept().some(([start, end]) => start <= this.last && this.last < end && end === duration);
    const following = atEnd ? this.cuts.playOn(this.last, duration) : this.last;
    if (following === null) {
      this.pause();
      this.go(this.end());
    } else {
      this.go(following);
      this.player.play();
    }
  }

  playPause = () => {
    if (!this.cuts) return;
    if (this.playing) {
      this.pause();
      return;
    }
    const kept = this.cuts.kept();
    if (!kept.length) return;
    if (this.cuts.time(this.pos) >= this.cuts.time(this.end())) this.go(kept[0][0]);
    this.flushSeek();
    this.last = this.pos;
    this.playing = true;
    this.player.play();
    this.changes.emit();
  };

  pause = () => {
    if (!this.playing) return;
    this.playing = false;
    this.player.pause();
    this.changes.emit();
  };

  /** The last moment that is kept, or where the player is if nothing is. */
  private end() {
    const kept = this.cuts!.kept();
    return kept.length ? kept[kept.length - 1][1] - 1 : this.pos;
  }

  go(pos: number) {
    this.last = pos;
    this.jump = { to: pos, until: Date.now() + SETTLE };
    this.seek(pos);
    this.moved(pos);
  }

  /** Shows another frame, but leaves the playhead where it is. */
  peek(pos: number) {
    this.seek(pos);
  }

  private seek(pos: number) {
    if (this.seeking) clearTimeout(this.seeking);
    this.seeking = null;
    const wait = this.playing ? 0 : this.seekedAt + SEEK_EVERY - Date.now();
    if (wait > 0) {
      this.seeking = setTimeout(() => this.seekNow(pos), wait);
    } else {
      this.seekNow(pos);
    }
  }

  private seekNow(pos: number) {
    this.seeking = null;
    this.seekedAt = Date.now();
    // The middle of the millisecond, because rounding down could show the frame before.
    this.player.currentTime = (pos + 0.5) / 1000;
  }

  private flushSeek() {
    if (!this.seeking) return;
    clearTimeout(this.seeking);
    this.seekNow(this.pos);
  }

  private moved(pos: number) {
    this.pos = this.last = pos;
    const clip = this.cuts!.at(pos);
    if (clip !== this.shownClip) {
      this.shownClip = clip;
      this.changes.emit(); // Delete may have to become Restore
    }
    this.moves.emit();
  }

  frameMs() {
    return Math.round(1000 / (this.info?.frameRate || 30));
  }

  step(ms: number) {
    if (!this.cuts) return;
    this.pause();
    this.go(this.cuts.pos(this.cuts.time(this.pos) + ms));
  }

  previousClip = () => {
    // While playing, a second press shortly after the first still reaches the clip before.
    if (this.cuts) this.go(this.cuts.previousClip(this.pos, this.playing ? 500 : 0));
  };

  nextClip = () => {
    if (this.cuts) this.go(this.cuts.nextClip(this.pos));
  };

  setFullScreen = (on: boolean) => {
    if (!this.cuts || on === this.fullScreen) return;
    this.fullScreen = on;
    if (on) {
      this.hiddenBefore = this.cuts.hide;
      this.cuts.hide = true; // this makes times count only what is kept
    } else {
      this.cuts.hide = this.hiddenBefore;
    }
    this.changed();
  };

  // Editing

  edit(change: (cuts: Cuts) => void) {
    if (!this.cuts) return;
    const { cuts } = this;
    cuts.apply(() => change(cuts));
    this.changed();
  }

  private changed() {
    const cuts = this.cuts!;
    this.selected.clear();
    this.selecting = false;
    this.last = this.pos;
    const visible = cuts.pos(cuts.time(this.pos));
    if (!sameClip(cuts.at(this.pos), cuts.at(visible))) this.go(visible); // its clip was just hidden
    this.changes.emit();
    this.moves.emit();
  }

  split = () => this.edit((cuts) => cuts.split(this.pos));
  trimStart = () => this.edit((cuts) => cuts.trim(this.pos, true));
  trimEnd = () => this.edit((cuts) => cuts.trim(this.pos, false));
  toggle = () => this.edit((cuts) => cuts.toggle(...this.targets()));
  merge = () => this.edit((cuts) => cuts.merge(...this.targets()));

  toggleHidden = () => {
    if (!this.cuts) return;
    this.cuts.hide = !this.cuts.hide;
    this.changed();
  };

  undo = () => {
    this.cuts?.undo();
    if (this.cuts) this.changed();
  };

  redo = () => {
    this.cuts?.redo();
    if (this.cuts) this.changed();
  };

  setSelecting = (on: boolean) => {
    if (!this.cuts) return;
    this.selecting = on;
    // The clip under the playhead already looks picked, so it is part of the selection.
    this.selected = new Set(on ? [this.startOf(this.pos)] : []);
    this.changes.emit();
  };

  pick(pos: number) {
    const start = this.startOf(pos);
    if (!this.selected.has(start)) this.selected.add(start);
    else if (this.selected.size > 1) this.selected.delete(start);
    this.changes.emit();
  }

  private startOf(pos: number) {
    return this.cuts!.at(pos).ranges[0][0];
  }

  /** How long the exported video will be. */
  resultLength() {
    return this.cuts!.kept().reduce((sum, [start, end]: Range) => sum + end - start, 0);
  }
}
