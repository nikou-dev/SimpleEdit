<img src="modules/assets/icon.svg" width="96" alt="">

# SimpleEdit

A simple, fast video trimmer for Windows. Right-click a video, choose **Edit in SimpleEdit**, cut out what you don't want and export. No projects and no importing.

![Splitting, removing, rearranging, trimming and exporting a clip in SimpleEdit](.github/demo.gif)

## Features

- Trim the start and end, split the clip, and delete or restore parts
- Drag the sides of a clip to make it shorter or longer, snapping to the playhead
- Hide the removed parts to focus on the rest
- Drag clips to rearrange them, and merge several into one
- Timeline with video frames, a waveform for every audio track, time markers, a right-click menu and multi-select (Ctrl+click)
- Preview that skips the deleted parts, plays every audio track and has its own volume
- Full screen preview of the finished cut, with playback controls
- Ambient mode: the space around the video glows in its colors
- Undo and redo
- Light and dark mode, following Windows by default
- Keybinds you can change in the settings
- Shows the frame being exported while it saves
- Exports to a new MP4, or overwrites the original and keeps the old one in the Recycle Bin
- Can keep the dates and details of the original video, if you turn that on in the settings
- Tells you when there is a new version, and downloads it for you (can be turned off in the settings)
- One window: opening another clip replaces the current one, and asks first if you have unsaved changes

Opens MP4, MKV, MOV, AVI, WebM, M4V and WMV.

## Install

Run `SimpleEdit-Setup.exe`. It needs no admin rights, and Python and FFmpeg are included.

- **Windows 11 with Developer Mode on:** the entry is in the main right-click menu.
- **Otherwise:** it is under "Show more options". Turn on Developer Mode in Windows Settings and run the installer again to move it.

The installer is not signed, so Windows may warn about it the first time.

To uninstall, use Windows Settings > Apps. This also removes your saved settings.

There is also a [version for Android](mobile/README.md).

## Default keys

| Key                      | Action                                                             |
| ------------------------ | ------------------------------------------------------------------ |
| Space                    | Play / pause                                                       |
| I / O                    | Trim everything before / after the playhead                        |
| S                        | Split at the playhead                                              |
| Delete                   | Delete the selected clips, or restore them if they are all deleted |
| H                        | Hide or show the removed clips                                     |
| Ctrl+Z / Ctrl+Y          | Undo / redo                                                        |
| Left / Right             | One frame back / forward                                           |
| Shift+Left / Shift+Right | One second back / forward                                          |
| Ctrl+Left / Ctrl+Right   | Previous / next clip                                               |
| F                        | Full screen preview; Esc also leaves it                            |
| Ctrl+S                   | Export                                                             |
| Ctrl+,                   | Settings                                                           |

Settings, volume and window size are saved in `%LOCALAPPDATA%\SimpleEdit\settings.json`.

## Run from source

You need Windows 10 or 11, [Python 3.11](https://www.python.org/downloads/) and [FFmpeg](https://www.gyan.dev/ffmpeg/builds/) on PATH. In PowerShell, in this folder:

```powershell
python -m pip install PySide6
python simpleedit.py video.mp4
```

To add or remove the right-click entry for this copy:

```powershell
python simpleedit.py --register
python simpleedit.py --unregister
```

The entry points to this folder, so register again if you move it.

To run the tests (they also need `ffprobe`, which comes with FFmpeg):

```powershell
python -m modules.tests.test_simpleedit
```

## Build the installer

1. Install Python 3.11 and FFmpeg as above. Use a _static_ FFmpeg build, such as "full" or "essentials" from gyan.dev, because only `ffmpeg.exe` is copied into the installer.
2. Install [NSIS 3](https://nsis.sourceforge.io/Download).
3. Create a separate Python environment for the build (only needed once):

   ```powershell
   python -m venv dist\venv
   dist\venv\Scripts\python -m pip install -r modules\installer\requirements.txt
   ```

4. Build:

   ```powershell
   dist\venv\Scripts\python modules\installer\build.py
   ```

This takes a few minutes and creates:

- `dist\SimpleEdit-Setup.exe`, the installer
- `dist\SimpleEdit\`, the program without an installer

For a new version, change `VERSION` in `modules/core/version.py` first. Installed copies find the update when the GitHub release has a tag like `v1.4.0` and the file `SimpleEdit-Setup.exe`. After updating, SimpleEdit shows the text of that release once, up to the heading that starts with "Install".

### Rebuild the menu component

The compiled `SimpleEditMenu.dll` is included, so this is only needed after changing `SimpleEditMenu.cpp`. It takes the Visual Studio Build Tools with "Desktop development with C++".

1. Run `python simpleedit.py --unregister`, because Windows may be using the DLL.
2. Open "x64 Native Tools Command Prompt for VS", go to `modules\windows_menu` and run:

   ```bat
   cl /LD /O2 /MT /EHsc /W4 /DUNICODE SimpleEditMenu.cpp
   ```

3. Run `python simpleedit.py --register`.

## Project layout

| Path                   | What it is                             |
| ---------------------- | -------------------------------------- |
| `simpleedit.py`        | Starts the app                         |
| `modules/ui`           | Window, toolbar, timeline and settings |
| `modules/core`         | Cutting logic and FFmpeg commands      |
| `modules/windows_menu` | The right-click entry                  |
| `modules/installer`    | Build script and installer             |
| `modules/assets`       | Icons                                  |
| `modules/tests`        | Tests                                  |
| `mobile`               | The Android version                    |

## Credits

Built with Python, [PySide6](https://doc.qt.io/qtforpython-6/) (Qt), [FFmpeg](https://ffmpeg.org/) and NSIS. The installer includes FFmpeg as a separate program under the GNU GPL version 3; its license is in [ffmpeg-license.txt](modules/installer/ffmpeg-license.txt).
