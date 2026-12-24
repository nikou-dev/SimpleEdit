import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { IconButton, PlayButton, Slider } from './controls.tsx';
import type { Editor } from './editor.ts';
import { label } from './format.ts';
import { useSignal } from './signal.ts';
import { useTheme } from './theme.ts';

const HIDE_AFTER = 2500; // ms without a touch

/** The controls over the full screen preview. They hide while the video plays, until a tap. */
export function FullScreenBar({ editor }: { editor: Editor }) {
  useSignal(editor.changes);
  useSignal(editor.moves);
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const [shown, setShown] = useState(true);
  const [touches, setTouches] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (!editor.playing || !shown) return;
    timer.current = setTimeout(() => setShown(false), HIDE_AFTER);
    return () => clearTimeout(timer.current!);
  }, [editor.playing, shown, touches]);

  const cuts = editor.cuts!;
  const total = cuts.total();
  const time = cuts.time(editor.pos);
  const visible = shown || !editor.playing;
  return (
    <View style={StyleSheet.absoluteFill}>
      <Pressable accessibilityLabel={visible ? 'Hide controls' : 'Show controls'} style={StyleSheet.absoluteFill}
        onPress={() => setShown(!visible)} />
      {visible && (
        <View
          onTouchStart={() => setTouches((count) => count + 1)}
          style={[styles.panel, {
            backgroundColor: theme.card, borderColor: theme.cardEdge, bottom: 16 + insets.bottom,
            left: 16 + insets.left, right: 16 + insets.right,
          }]}
        >
          <Slider value={total > 1 ? time / (total - 1) : 0} onChange={(value) => editor.go(cuts.pos(Math.round(value * (total - 1))))} />
          <View style={styles.row}>
            <Text style={[styles.time, { color: theme.icon }]}>{label(Math.floor(time / 1000))} / {label(Math.floor(total / 1000))}</Text>
            <IconButton icon="step-back" name="Previous clip" onPress={editor.previousClip} />
            <PlayButton playing={editor.playing} onPress={editor.playPause} />
            <IconButton icon="step-forward" name="Next clip" onPress={editor.nextClip} />
            <View style={styles.end}>
              <IconButton icon="exit-full-screen" name="Leave full screen" onPress={() => editor.setFullScreen(false)} />
            </View>
          </View>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  panel: { position: 'absolute', maxWidth: 640, marginHorizontal: 'auto', paddingHorizontal: 16, paddingTop: 4, paddingBottom: 8, borderRadius: 14, borderWidth: 1 },
  row: { flexDirection: 'row', alignItems: 'center' },
  time: { flex: 1, fontSize: 13, fontVariant: ['tabular-nums'] },
  end: { flex: 1, alignItems: 'flex-end' },
});
