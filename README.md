<img src="modules/assets/icon.svg" width="96" alt="">

# SimpleEdit for Android

A simple, fast video trimmer for your phone. Open or share a video to SimpleEdit, cut out what you don't want and export. No projects and no importing.

**[Download the APK](https://github.com/nikou-dev/SimpleEdit/releases/tag/android-v1.1.0)** · Looking for the [Windows version](https://github.com/nikou-dev/SimpleEdit/tree/main)?

![Splitting, deleting, rearranging, trimming and exporting a clip in SimpleEdit for Android](.github/demo.gif)

## Features

- Trim the start and end, split the clip, and delete or restore parts
- Drag the sides of a clip to make it shorter or longer, snapping to the playhead
- Hide the removed parts to focus on the rest
- Hold and drag clips to rearrange them, and merge several into one
- Timeline with video frames, a waveform and time markers that you can pinch to zoom
- Layouts for portrait and landscape
- Preview that skips the deleted parts, also in full screen
- Ambient mode: the space around the video glows in its colors
- Undo and redo
- Light and dark mode, following your phone by default
- Shows the frame being exported while it saves
- Exports to a new MP4, or replaces the original and moves the old one to the trash
- Can keep the recording date and location of the original, if you turn that on in the settings
- Asks first if you have unsaved changes

Opens the video formats that your phone can play.

## Install

You need Android 10 or later. Replacing the original needs Android 11.

1. Download `SimpleEdit-Android.apk` from the [release](https://github.com/nikou-dev/SimpleEdit/releases/tag/android-v1.1.0) and open it on your phone.
2. Allow installing from that app when Android asks.

The app is not from the Play Store, so Android may warn about it. It does not look for new versions by itself. To update, install the newer APK over the old one.

## Touch controls

| Touch                            | What it does                                           |
| -------------------------------- | ------------------------------------------------------ |
| Drag the timeline                | Move through the video                                 |
| Pinch the timeline               | Zoom                                                   |
| Tap a clip                       | Go there                                               |
| Drag a yellow side               | Make the clip shorter or longer                        |
| Hold a clip, then drag           | Put it somewhere else                                  |
| **Select**, then tap clips       | Pick several to delete, restore or merge               |
| **‹** and **›** next to the time | One frame back or forward, hold to go on               |

You can also share, open or edit a video in your gallery and choose SimpleEdit there.

## Different from the Windows version

- Exports use the video encoder of the phone instead of FFmpeg: H.264, aiming for at least the bitrate of the original. HDR becomes SDR.
- With several audio tracks, only one is played, shown and exported.
- No keybinds and no update check. The volume buttons of the phone set the volume.
- Ambient mode uses the frames of the timeline, so it changes in steps.

## Build it yourself

You need Node 22, JDK 17 and the Android SDK, which comes with [Android Studio](https://developer.android.com/studio). In the `mobile` folder:

```
npm ci
npm run apk        # android/app/build/outputs/apk/release/app-release.apk
npm run android    # or run it on a connected phone while developing
```

To run the tests:

```
npm run typecheck
npm test
python tests/compare.py    # checks that cutting works the same as in the Windows version
```

GitHub also builds an APK after every push that changes the app: **Actions > Android app > SimpleEdit-apk**.

For a new version, change `version` in `mobile/package.json` and `mobile/app.json`, raise `versionCode` in `mobile/app.json`, and describe the changes in `.github/android-release.md`. After the push to `android`, GitHub makes the release `android-v` + the version. It is never marked as the latest release, because the Windows version looks there for its updates.

The APK is signed with the debug key of the React Native template, which does not work for Google Play.

## Project layout

| Path                              | What it is                                                 |
| --------------------------------- | ---------------------------------------------------------- |
| `mobile/src/Main.tsx`             | The screen, for portrait and landscape                     |
| `mobile/src/Timeline.tsx`         | The timeline and its touches                               |
| `mobile/src/editor.ts`            | Playback and editing                                       |
| `mobile/src/cuts.ts`              | Cutting logic, the same as `modules/core/cuts.py`          |
| `mobile/modules/simpleedit-media` | Kotlin: export, frames, waveform and saving to the gallery |
| `mobile/tests`                    | Tests                                                      |
| `modules`, `simpleedit.py`        | The Windows version                                        |

## Credits

Built with [React Native](https://reactnative.dev/), [Expo](https://expo.dev/) and [Media3](https://developer.android.com/media/media3).
