# SimpleEdit for Android

The phone version of SimpleEdit, made with React Native (Expo). Needs Android 10 or later; replacing the original needs Android 11.

Open a video in the app, or choose SimpleEdit when you share, open or edit a video in your gallery.

| Touch                               | What it does                                          |
| ----------------------------------- | ----------------------------------------------------- |
| Drag the timeline                   | Move through the video                                |
| Pinch the timeline                  | Zoom                                                  |
| Tap a clip                          | Go there                                              |
| Drag a yellow side                  | Make the clip shorter or longer, snaps to the playhead |
| Hold a clip, then drag              | Put it somewhere else                                 |
| **Select**, then tap clips          | Delete, restore or merge several                      |
| **‹** and **›** next to the time    | One frame back or forward, hold to go on              |

## Get the APK

GitHub builds it after every change in this folder: open **Actions > Android app**, pick the latest run and download **SimpleEdit-apk**. Unzip it and open the APK on the phone. Android asks to allow installing from that app the first time.

It is signed with the debug key of the React Native template, which is fine for your own phone but not for Google Play.

To build it yourself you need Node 22, JDK 17 and the Android SDK (it comes with Android Studio):

```
npm ci
npm run apk        # android/app/build/outputs/apk/release/app-release.apk
npm run android    # or run it on a connected phone while developing
```

## Different from the PC version

- Exports use the video encoder of the phone (Media3 Transformer) instead of FFmpeg: H.264, at least the bitrate of the original. HDR becomes SDR.
- With several audio tracks, only one is played, shown and exported.
- No keybinds and no update check. The volume buttons of the phone set the volume.
- Ambient mode uses the frames of the timeline, so it changes in steps.

## Layout

| Path                        | What it is                                                  |
| --------------------------- | ----------------------------------------------------------- |
| `src/cuts.ts`               | Cutting logic, the same as `modules/core/cuts.py`            |
| `src/editor.ts`             | Playback and editing, like `modules/ui/editor.py`            |
| `src/Timeline.tsx`          | The timeline and its touches                                |
| `src/Main.tsx`              | The screen, for portrait and landscape                      |
| `modules/simpleedit-media`  | Kotlin: export, frames, waveform and saving to the gallery  |

After changing the cutting logic, run `npm test` here and `python mobile/tests/compare.py` in the main folder. The second one checks that both versions agree.
