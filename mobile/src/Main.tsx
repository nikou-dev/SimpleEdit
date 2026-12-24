import * as DocumentPicker from 'expo-document-picker';
import { NavigationBar } from 'expo-navigation-bar';
import { StatusBar } from 'expo-status-bar';
import { useVideoPlayer } from 'expo-video';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Alert, AppState, BackHandler, PixelRatio, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { IconButton, PlayButton, TextButton, Tool } from './controls.tsx';
import type { Clip, Range } from './cuts.ts';
import { Editor } from './editor.ts';
import { ExportProgress } from './ExportProgress.tsx';
import { type Choice, ExportSheet } from './ExportSheet.tsx';
import { timecode } from './format.ts';
import { FullScreenBar } from './FullScreenBar.tsx';
import { media } from './media.ts';
import type { Settings } from './settings.ts';
import { SettingsSheet } from './SettingsSheet.tsx';
import { useSignal } from './signal.ts';
import { Stage } from './Stage.tsx';
import { useTheme } from './theme.ts';
import { LANDSCAPE, PORTRAIT, Timeline } from './Timeline.tsx';

type Asking = { before?: string; goOn?: () => void };
type Exporting = { ranges: Range[]; saving: boolean };

const messageOf = (problem: unknown) => (problem instanceof Error ? problem.message : String(problem));

export function Main({ settings, onSettings }: { settings: Settings; onSettings: (changes: Partial<Settings>) => void }) {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const screen = useWindowDimensions();
  const landscape = screen.width > screen.height;
  const player = useVideoPlayer(null, (created) => { created.timeUpdateEventInterval = 0.033; });
  const [editor] = useState(() => new Editor(player));
  useSignal(editor.changes);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [exporting, setExporting] = useState<Exporting | null>(null);
  const waiting = useRef<string | null>(null); // a video that was opened during an export

  useEffect(() => { player.muted = settings.muted; }, [player, settings.muted]);

  const open = async (uri: string) => {
    try {
      await editor.open(uri, PixelRatio.getPixelSizeForLayoutSize(PORTRAIT.track));
    } catch (problem) {
      Alert.alert('SimpleEdit', `Can't open this video:\n${messageOf(problem)}`);
    }
  };

  /** Go on with something that closes the video, after asking about unsaved changes. */
  const leaveVideo = (before: string, goOn: () => void) => {
    editor.pause();
    if (editor.unsaved) setAsking({ before, goOn });
    else goOn();
  };

  const openOther = (uri: string) => {
    if (exporting) waiting.current = uri;
    else leaveVideo('opening another video', () => void open(uri));
  };

  const choose = () => leaveVideo('opening another video', async () => {
    const result = await DocumentPicker.getDocumentAsync({ type: 'video/*', copyToCacheDirectory: false });
    if (!result.canceled) await open(result.assets[0].uri);
  });

  const back = () => {
    if (editor.fullScreen) editor.setFullScreen(false);
    else if (editor.selecting) editor.setSelecting(false);
    else if (editor.unsaved) leaveVideo('closing SimpleEdit', () => BackHandler.exitApp());
    else return false;
    return true;
  };

  // The listeners below stay, but have to call the latest version of these.
  const latest = useRef({ openOther, back });
  latest.current = { openOther, back };
  useEffect(() => {
    const first = media.takeOpened();
    if (first) void open(first);
    const listeners = [
      media.addListener('onOpened', ({ uri }) => latest.current.openOther(uri)),
      media.addListener('onWaveform', ({ uri, levels }) => { if (uri === editor.uri) editor.waveform.add(levels); }),
      BackHandler.addEventListener('hardwareBackPress', () => latest.current.back()),
      AppState.addEventListener('change', (state) => { if (state === 'background') editor.pause(); }),
      player.addListener('timeUpdate', ({ currentTime }) => editor.report(Math.round(currentTime * 1000))),
      player.addListener('playToEnd', () => editor.ended()),
      player.addListener('statusChange', ({ status, error }) => {
        if (status === 'error') {
          editor.pause();
          Alert.alert('SimpleEdit', `Can't play this video:\n${error?.message ?? 'unknown error'}`);
        }
      }),
      player.addListener('playingChange', ({ isPlaying }) => {
        // Headphones that get unplugged or a phone call also pause it. Jumping only does for a moment.
        if (!isPlaying && editor.playing) {
          setTimeout(() => { if (editor.playing && !player.playing && player.status === 'readyToPlay') editor.pause(); }, 600);
        }
      }),
    ];
    return () => listeners.forEach((listener) => listener.remove());
  }, []);

  const startExport = async ({ name, replace }: Choice, { goOn }: Asking) => {
    const { cuts, info } = editor;
    if (!cuts || !info) return;
    const ranges = cuts.kept();
    const clips: Clip[] = [...cuts.clips];
    setAsking(null);
    editor.pause();
    setExporting({ ranges, saving: false });
    try {
      const file = await media.export(ranges, settings.keepDetails);
      if (!file) return;
      setExporting({ ranges, saving: true });
      const original = info.name.replace(/\.[^.]+$/, '');
      const fallback = name.toLowerCase() === original.toLowerCase() ? `${name}_edit` : name;
      const saved = await media.save(file, replace ? fallback : name, replace ? name : null);
      editor.markSaved(clips);
      if (goOn) {
        goOn();
      } else {
        if (saved.replaced) await open(saved.uri);
        const place = saved.folder ? ` in ${saved.folder}` : '';
        const kept = replace && !saved.replaced ? '\n\nThe original was not replaced, so this is a new video next to it.' : '';
        Alert.alert('SimpleEdit', `Saved ${saved.name}${place}.${kept}`);
      }
    } catch (problem) {
      Alert.alert('SimpleEdit', `Export failed:\n${messageOf(problem)}`);
    } finally {
      setExporting(null);
      const next = waiting.current;
      waiting.current = null;
      if (next) latest.current.openOther(next);
    }
  };

  const { cuts, info, fullScreen, selecting } = editor;
  const off = !cuts;
  // Phones that are this low when turned have room for only one row of tools.
  const low = landscape && screen.height - insets.top - insets.bottom < 356;
  const kept = cuts?.keptIndexes(editor.targets()) ?? [];

  const header = (
    <View style={styles.header} key="header">
      <IconButton icon="open" name="Open video" onPress={choose} />
      <Text numberOfLines={1} style={[styles.name, { color: theme.faint }]}>{info?.name ?? 'SimpleEdit'}</Text>
      <IconButton icon="settings" name="Settings" onPress={() => { editor.pause(); setSettingsOpen(true); }} />
      <TextButton text="Export" icon="export" disabled={off} onPress={() => { editor.pause(); setAsking({}); }} />
    </View>
  );
  const transport = (
    <View style={styles.transport}>
      <View style={styles.side}>
        <IconButton icon="undo" name="Undo" disabled={!cuts?.undos.length} onPress={editor.undo} />
        <IconButton icon="redo" name="Redo" disabled={!cuts?.redos.length} onPress={editor.redo} />
      </View>
      <IconButton icon="step-back" name="Previous clip" disabled={off} onPress={editor.previousClip} />
      <PlayButton playing={editor.playing} disabled={off} onPress={editor.playPause} />
      <IconButton icon="step-forward" name="Next clip" disabled={off} onPress={editor.nextClip} />
      <View style={[styles.side, styles.end]}>
        <IconButton icon={settings.muted ? 'muted' : 'volume'} name={settings.muted ? 'Unmute' : 'Mute'} disabled={off}
          onPress={() => onSettings({ muted: !settings.muted })} />
        <IconButton icon="full-screen" name="Full screen" disabled={off} onPress={() => editor.setFullScreen(true)} />
      </View>
    </View>
  );
  const tools = [
    <Tool small={low} key="split" icon="split" name="Split" disabled={off} onPress={editor.split} />,
    <Tool small={low} key="start" icon="trim-start" name="Trim start" disabled={off} onPress={editor.trimStart} />,
    <Tool small={low} key="end" icon="trim-end" name="Trim end" disabled={off} onPress={editor.trimEnd} />,
    <Tool small={low} key="delete" icon={kept.length || off ? 'delete' : 'restore'} name={kept.length || off ? 'Delete' : 'Restore'}
      disabled={off} onPress={editor.toggle} />,
    <Tool small={low} key="hide" icon={cuts?.hide ? 'show-removed' : 'hide-removed'} name={cuts?.hide ? 'Show cut' : 'Hide cut'}
      disabled={off} on={cuts?.hide} onPress={editor.toggleHidden} />,
    <Tool small={low} key="select" icon="select" name="Select" disabled={off || cuts.clips.length < 2} on={selecting}
      onPress={() => editor.setSelecting(!selecting)} />,
    <Tool small={low} key="merge" icon="merge" name="Merge" disabled={kept.length < 2} onPress={editor.merge} />,
  ];

  const empty = (
    <View style={[StyleSheet.absoluteFill, styles.empty, { backgroundColor: theme.back }]}>
      {editor.loading ? <ActivityIndicator size="large" color={theme.accent} /> : (
        <>
          <Text style={[styles.welcome, { color: theme.icon }]}>Cut a video</Text>
          <Text style={[styles.tips, { color: theme.faint }]}>
            Drag the timeline to move through the video and pinch it to zoom. Hold a clip to put it somewhere else.
          </Text>
          <TextButton text="Open video" icon="open" main onPress={choose} />
        </>
      )}
    </View>
  );

  const inner = screen.width - insets.left - insets.right;
  const padding = fullScreen ? undefined : {
    paddingTop: insets.top, paddingBottom: insets.bottom, paddingLeft: insets.left, paddingRight: insets.right,
  };
  // The video keeps its place in this tree when the phone is turned, so it goes on playing.
  return (
    <View style={[styles.main, { backgroundColor: fullScreen ? '#000' : theme.back }, padding]}>
      <StatusBar hidden={fullScreen} style={theme.light ? 'dark' : 'light'} />
      <NavigationBar hidden={fullScreen} style={theme.light ? 'dark' : 'light'} />
      {!landscape && !fullScreen && header}
      <View key="top" style={[styles.top, landscape && styles.row]}>
        <View style={styles.main}>
          <Stage editor={editor} player={player} ambient={settings.ambient} />
          {off && empty}
          {fullScreen && cuts && <FullScreenBar editor={editor} />}
        </View>
        {!fullScreen && (
          <View style={landscape && [styles.panel, { width: Math.max(316, Math.min(inner * 0.44, 420)) }]}>
            {landscape && header}
            <Times editor={editor} />
            {transport}
            {landscape && low && <View style={styles.tools}>{tools}</View>}
            {landscape && !low && <View style={styles.tools}>{tools.slice(0, 4)}</View>}
            {landscape && !low && <View style={styles.tools}>{tools.slice(4)}</View>}
          </View>
        )}
      </View>
      {!fullScreen && <Timeline key="timeline" editor={editor} width={inner} sizes={landscape ? LANDSCAPE : PORTRAIT} />}
      {!landscape && !fullScreen && <View key="tools" style={[styles.tools, styles.below]}>{tools}</View>}

      {settingsOpen && <SettingsSheet settings={settings} onChange={onSettings} onClose={() => setSettingsOpen(false)} />}
      {asking && info && cuts && (
        <ExportSheet
          info={info} before={asking.before} canSave={cuts.kept().length > 0}
          onExport={(choice) => void startExport(choice, asking)}
          onDiscard={() => { setAsking(null); asking.goOn?.(); }}
          onClose={() => setAsking(null)}
        />
      )}
      {exporting && info && (
        <ExportProgress info={info} ranges={exporting.ranges} saving={exporting.saving} onCancel={() => void media.cancelExport()} />
      )}
    </View>
  );
}

/** Where the playhead is, how long it all is, and how long the exported video will be. */
function Times({ editor }: { editor: Editor }) {
  useSignal(editor.moves);
  useSignal(editor.changes);
  const theme = useTheme();
  const { cuts } = editor;
  const total = cuts?.total() ?? 0;
  const result = cuts ? editor.resultLength() : 0;
  const back = () => editor.step(-editor.frameMs());
  const forward = () => editor.step(editor.frameMs());
  return (
    <View style={styles.times}>
      <IconButton icon="frame-back" name="Back one frame" disabled={!cuts} onPress={back} onHold={back} color={theme.faint} />
      <View style={styles.numbers}>
        <Text style={[styles.time, { color: theme.icon }]}>{timecode(cuts?.time(editor.pos) ?? 0)} / {timecode(total)}</Text>
        {/* Otherwise the total already says it. */}
        {result !== total && <Text style={[styles.time, { color: theme.faint }]}>Result {timecode(result)}</Text>}
      </View>
      <IconButton icon="frame-forward" name="Forward one frame" disabled={!cuts} onPress={forward} onHold={forward} color={theme.faint} />
    </View>
  );
}

const styles = StyleSheet.create({
  main: { flex: 1 },
  top: { flex: 1 },
  row: { flexDirection: 'row' },
  panel: { justifyContent: 'space-evenly', paddingHorizontal: 4 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 6, paddingVertical: 4 },
  name: { flex: 1, fontSize: 14 },
  times: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', height: 40 },
  numbers: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', columnGap: 12 },
  time: { fontSize: 13, fontVariant: ['tabular-nums'] },
  transport: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 6 },
  side: { flex: 1, flexDirection: 'row' },
  end: { justifyContent: 'flex-end' },
  tools: { flexDirection: 'row' },
  below: { paddingHorizontal: 4, paddingVertical: 6 },
  empty: { alignItems: 'center', justifyContent: 'center', gap: 14, padding: 24 },
  welcome: { fontSize: 22, fontWeight: '700' },
  tips: { fontSize: 14, lineHeight: 20, textAlign: 'center', maxWidth: 340, marginBottom: 6 },
});
