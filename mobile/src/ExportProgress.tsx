import { useKeepAwake } from 'expo-keep-awake';
import { useEffect, useRef, useState } from 'react';
import { Image, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import Svg, { Rect } from 'react-native-svg';

import { cut, type Range } from './cuts.ts';
import { Sheet, TextButton } from './controls.tsx';
import { media, type VideoInfo } from './media.ts';
import { useTheme } from './theme.ts';

const LINE = 5;
const RADIUS = 18;

type Props = { info: VideoInfo; ranges: readonly Range[]; saving: boolean; onCancel: () => void };

/** The frame being exported, with the progress as a line around it. */
export function ExportProgress({ info, ranges, saving, onCancel }: Props) {
  useKeepAwake();
  const theme = useTheme();
  const screen = useWindowDimensions();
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

  const fit = Math.min(Math.min(screen.width - 82, 398) / info.width, Math.max(100, screen.height - 260) / info.height, 320 / info.height);
  const width = info.width * fit;
  const height = info.height * fit;
  const line = { x: LINE / 2, y: LINE / 2, width: width - LINE, height: height - LINE, rx: RADIUS, fill: 'none', strokeWidth: LINE };
  const length = 2 * (line.width + line.height) - (8 - 2 * Math.PI) * RADIUS;
  const part = saving ? 1 : progress;
  return (
    <Sheet title={saving ? 'Saving' : 'Exporting'} onClose={() => {}}>
      <View style={[styles.frame, { width, height }]}>
        {picture && <Image source={{ uri: picture }} fadeDuration={0} style={StyleSheet.absoluteFill} />}
        <View style={[StyleSheet.absoluteFill, { backgroundColor: 'rgba(0,0,0,0.5)' }]} />
        <Svg width={width} height={height} style={StyleSheet.absoluteFill}>
          <Rect {...line} stroke="#55555f" />
          <Rect {...line} stroke="#ffffff" strokeDasharray={[length * part, length + 1]} />
        </Svg>
        <Text accessibilityRole="progressbar" style={styles.percent}>{Math.floor(part * 100)}%</Text>
      </View>
      <Text style={{ color: theme.faint, fontSize: 13, textAlign: 'center' }}>Keep SimpleEdit open until this is done.</Text>
      <TextButton text="Cancel" disabled={saving} onPress={onCancel} />
    </Sheet>
  );
}

const styles = StyleSheet.create({
  frame: { alignSelf: 'center', overflow: 'hidden', borderRadius: RADIUS + LINE / 2, backgroundColor: '#000', alignItems: 'center', justifyContent: 'center' },
  percent: { color: '#fff', fontSize: 32, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
