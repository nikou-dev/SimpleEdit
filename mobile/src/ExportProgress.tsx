import { useKeepAwake } from 'expo-keep-awake';
import { useEffect, useRef, useState } from 'react';
import { Image, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Rect } from 'react-native-svg';

import { cut, type Range } from './cuts.ts';
import { Sheet, TextButton, Title } from './controls.tsx';
import { media, type VideoInfo } from './media.ts';
import { useTheme } from './theme.ts';

const LINE = 5;
const RADIUS = 18;
const AROUND = 82; // the space around the window and inside it
const SIDE = 190; // what is next to the picture on a turned phone
const GAP = 20;

type Props = { info: VideoInfo; ranges: readonly Range[]; saving: boolean; onCancel: () => void };

/** The frame being exported, with the progress as a line around it. */
export function ExportProgress({ info, ranges, saving, onCancel }: Props) {
  useKeepAwake();
  const theme = useTheme();
  const screen = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const [progress, setProgress] = useState(0);
  const [picture, setPicture] = useState<string | null>(null);
  const loading = useRef(false);

  useEffect(() => {
    const total = ranges.reduce((sum, [start, end]) => sum + end - start, 0);
    const show = async (part: number) => {
      if (loading.current) return;
      loading.current = true;
      const [, rest] = cut(ranges, Math.min(Math.round(total * part), total - 1));
      const frame = await media.frame(rest[0][0], 360).catch(() => null);
      loading.current = false;
      if (frame) setPicture(frame);
    };
    void show(0);
    const listener = media.addListener('onExportProgress', (event) => {
      setProgress(event.progress);
      void show(event.progress);
    });
    return () => listener.remove();
  }, [ranges]);

  const landscape = screen.width > screen.height;
  // On a turned phone the picture is always wide too, with a glow next to an upright video.
  const aspect = landscape && info.width < info.height ? 16 / 9 : info.width / info.height;
  const room = landscape
    ? {
      width: screen.width - 2 * Math.max(insets.left, insets.right) - AROUND - SIDE - GAP,
      height: Math.min(screen.height - 2 * Math.max(insets.top, insets.bottom) - AROUND, 480),
    }
    : { width: Math.min(screen.width - AROUND, 398), height: Math.min(Math.max(100, screen.height - 260), 320) };
  const width = Math.min(room.width, room.height * aspect);
  const height = width / aspect;
  const line = { x: LINE / 2, y: LINE / 2, width: width - LINE, height: height - LINE, rx: RADIUS, fill: 'none', strokeWidth: LINE };
  const length = 2 * (line.width + line.height) - (8 - 2 * Math.PI) * RADIUS;
  const part = saving ? 1 : progress;
  const title = saving ? 'Saving' : 'Exporting';
  const frame = (
    <View style={[styles.frame, { width, height }]}>
      {picture && <Image source={{ uri: picture }} blurRadius={12} fadeDuration={0} resizeMode="stretch" style={StyleSheet.absoluteFill} />}
      {picture && <Image source={{ uri: picture }} fadeDuration={0} resizeMode="contain" style={StyleSheet.absoluteFill} />}
      <View style={[StyleSheet.absoluteFill, { backgroundColor: 'rgba(0,0,0,0.5)' }]} />
      <Svg width={width} height={height} style={StyleSheet.absoluteFill}>
        <Rect {...line} stroke="#55555f" />
        <Rect {...line} stroke="#ffffff" strokeDasharray={[length * part, length + 1]} />
      </Svg>
      <Text accessibilityRole="progressbar" style={styles.percent}>{Math.floor(part * 100)}%</Text>
    </View>
  );
  const hint = <Text style={[styles.hint, { color: theme.faint }, !landscape && styles.centered]}>Keep SimpleEdit open until this is done.</Text>;
  const cancel = <TextButton text="Cancel" disabled={saving} onPress={onCancel} />;
  if (!landscape) return <Sheet title={title} onClose={() => {}}>{frame}{hint}{cancel}</Sheet>;
  return (
    <Sheet wide onClose={() => {}}>
      <View style={styles.row}>
        {frame}
        <View style={styles.side}>
          <Title text={title} />
          {hint}
          <View style={styles.space} />
          {cancel}
        </View>
      </View>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  frame: { alignSelf: 'center', overflow: 'hidden', borderRadius: RADIUS + LINE / 2, backgroundColor: '#000', alignItems: 'center', justifyContent: 'center' },
  row: { flexDirection: 'row', gap: GAP },
  side: { width: SIDE, gap: 8 },
  space: { flex: 1 },
  hint: { fontSize: 13, lineHeight: 18 },
  centered: { textAlign: 'center' },
  percent: { color: '#fff', fontSize: 32, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
