import { NativeModule, requireNativeModule } from 'expo';

import type { Range } from './cuts.ts';

export type VideoInfo = {
  name: string;
  duration: number; // ms
  width: number;
  height: number;
  frameRate: number;
  audioTracks: number;
  canReplace: boolean; // whether the original can go to the trash
};

export type Saved = { uri: string; name: string; folder: string | null; replaced: boolean };

type Events = {
  onOpened(event: { uri: string }): void;
  onWaveform(event: { uri: string; levels: string }): void;
  onExportProgress(event: { progress: number }): void;
};

/** See modules/simpleedit-media for the Android side. */
declare class MediaModule extends NativeModule<Events> {
  takeOpened(): string | null;
  open(uri: string): Promise<VideoInfo>;
  close(): Promise<void>;
  frame(time: number, height: number): Promise<string | null>;
  readWaveform(): void;
  export(ranges: readonly Range[], keepDetails: boolean): Promise<string | null>;
  cancelExport(): Promise<void>;
  save(path: string, name: string, replaceAs: string | null): Promise<Saved>;
  readSettings(): string | null;
  writeSettings(settings: string): void;
}

export const media = requireNativeModule<MediaModule>('SimpleEditMedia');
