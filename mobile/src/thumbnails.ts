import { media } from './media.ts';
import { Signal } from './signal.ts';

/** Loads frames of the video one at a time in the background. */
export class Thumbnails {
  readonly loaded = new Signal();
  private times: number[] = []; // sorted, with the picture for each in the same place
  private pictures: string[] = [];
  private tried = new Set<number>();
  private queue: number[] = [];
  private busy = false;
  private video = 0; // to ignore pictures of the one before
  private height = 0;

  reset(height: number) {
    this.video++;
    this.height = height;
    this.times = [];
    this.pictures = [];
    this.tried.clear();
    this.queue = [];
    this.loaded.emit();
  }

  /** Replaces what was still waiting to load. */
  load(times: number[]) {
    this.queue = times.filter((time) => !this.tried.has(time));
    void this.next();
  }

  private async next() {
    if (this.busy) return;
    this.busy = true;
    while (this.queue.length) {
      const time = this.queue.shift()!;
      const video = this.video;
      this.tried.add(time);
      const picture = await media.frame(time, this.height).catch(() => null);
      if (picture && video === this.video) {
        const place = this.placeOf(time);
        this.times.splice(place, 0, time);
        this.pictures.splice(place, 0, picture);
        this.loaded.emit();
      }
    }
    this.busy = false;
  }

  /** The first place with a time that is not before this one. */
  private placeOf(time: number) {
    let low = 0;
    let high = this.times.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (this.times[middle] < time) low = middle + 1;
      else high = middle;
    }
    return low;
  }

  nearest(time: number): string | undefined {
    const place = this.placeOf(time);
    const after = this.times[place];
    const before = this.times[place - 1];
    return this.pictures[after === undefined || time - before < after - time ? place - 1 : place];
  }
}
