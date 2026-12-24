import { type VideoPlayer, VideoView } from 'expo-video';
import { useEffect, useState } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import type { Editor } from './editor.ts';
import { useSignal } from './signal.ts';

/** The video, with a glow of its colors in the space around it. */
export function Stage({ editor, player, ambient }: { editor: Editor; player: VideoPlayer; ambient: boolean }) {
  useSignal(editor.changes);
  const [area, setArea] = useState({ width: 0, height: 0 });
  const { info } = editor;
  const fit = info ? Math.min(area.width / info.width, area.height / info.height) : 0;
  return (
    <View style={styles.stage} onLayout={(event) => setArea(event.nativeEvent.layout)}>
      {ambient && info && <Glow editor={editor} />}
      <VideoView
        player={player} nativeControls={false} contentFit="fill" useExoShutter={false}
        style={info ? { zIndex: 1, width: info.width * fit, height: info.height * fit } : styles.hidden}
      />
    </View>
  );
}

/** The timeline already has a frame from around here, so the glow is a blurred one of those. */
function Glow({ editor }: { editor: Editor }) {
  const [uri, setUri] = useState<string>();
  useEffect(() => {
    const update = () => setUri(editor.thumbnails.nearest(editor.pos));
    update();
    const stops = [editor.moves.listen(update), editor.thumbnails.loaded.listen(update)];
    return () => stops.forEach((stop) => stop());
  }, [editor]);
  if (!uri) return null;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      <Image source={{ uri }} blurRadius={12} fadeDuration={0} resizeMode="stretch" style={StyleSheet.absoluteFill} />
      <View style={[StyleSheet.absoluteFill, { backgroundColor: 'rgba(0,0,0,0.6)' }]} />
    </View>
  );
}

const styles = StyleSheet.create({
  stage: { flex: 1, overflow: 'hidden', backgroundColor: '#000', alignItems: 'center', justifyContent: 'center' },
  hidden: { width: 1, height: 1, opacity: 0 },
});
