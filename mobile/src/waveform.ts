import { Signal } from './signal.ts';

const STEP = 10; // ms that share one level

/** How loud the sound is over time, from 0 to 255. */
export class Waveform {
  readonly loaded = new Signal();
  private levels = new Uint8Array(1 << 14);
  private count = 0;

  reset() {
    this.count = 0;
    this.loaded.emit();
  }

  add(base64: string) {
    const piece = atob(base64);
    if (this.count + piece.length > this.levels.length) {
      const larger = new Uint8Array(2 * (this.count + piece.length));
      larger.set(this.levels.subarray(0, this.count));
      this.levels = larger;
    }
    for (let i = 0; i < piece.length; i++) this.levels[this.count++] = piece.charCodeAt(i);
    this.loaded.emit();
  }

  /** The highest level between two positions in the video. */
  loudest(start: number, end: number) {
    const first = Math.floor(start / STEP);
    const last = Math.min(Math.max(Math.floor(end / STEP), first + 1), this.count);
    let highest = 0;
    for (let i = first; i < last; i++) if (this.levels[i] > highest) highest = this.levels[i];
    return highest;
  }
}
