import { type ComponentRef, type ReactNode, useRef, useState } from 'react';
import { KeyboardAvoidingView, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SvgXml } from 'react-native-svg';

import { ICONS, type IconName } from './icons.ts';
import { useTheme } from './theme.ts';

export function Icon({ name, size = 22, color }: { name: IconName; size?: number; color?: string }) {
  const theme = useTheme();
  const paint = color ?? (name === 'show-removed' ? theme.accent : name === 'play' || name === 'pause' ? theme.playIcon : theme.icon);
  const xml = `<svg viewBox="0 0 24 24" fill="none" stroke="${paint}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[name].replaceAll('ICON', paint)}</svg>`;
  return <SvgXml xml={xml} width={size} height={size} />;
}

type ButtonProps = { icon: IconName; name: string; onPress: () => void; disabled?: boolean };

/** An icon to tap, 44 pixels wide like Android asks for. */
export function IconButton({ icon, name, onPress, disabled, onHold, color }: ButtonProps & { onHold?: () => void; color?: string }) {
  const theme = useTheme();
  const repeat = useRef<ReturnType<typeof setInterval> | null>(null);
  const stop = () => {
    if (repeat.current) clearInterval(repeat.current);
    repeat.current = null;
  };
  return (
    <Pressable
      accessibilityRole="button" accessibilityLabel={name} disabled={disabled} onPress={onPress}
      onLongPress={onHold && (() => { stop(); repeat.current = setInterval(onHold, 120); })} onPressOut={stop}
      style={({ pressed }) => [styles.icon, pressed && { backgroundColor: theme.pressed }, disabled && styles.disabled]}
    >
      <Icon name={icon} color={color} />
    </Pressable>
  );
}

/** An icon with its name below, or without it on low screens. */
export function Tool({ icon, name, onPress, disabled, on, small }: ButtonProps & { on?: boolean; small?: boolean }) {
  const theme = useTheme();
  return (
    <Pressable
      accessibilityRole="button" accessibilityLabel={name} accessibilityState={{ disabled, selected: on }}
      disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.tool, small && styles.small, pressed && { backgroundColor: theme.pressed }, disabled && styles.disabled]}
    >
      <Icon name={icon} size={21} color={on ? theme.accent : undefined} />
      {!small && <Text numberOfLines={1} maxFontSizeMultiplier={1.15} style={[styles.toolName, { color: on ? theme.accent : theme.faint }]}>{name}</Text>}
    </Pressable>
  );
}

export function PlayButton({ playing, onPress, disabled }: { playing: boolean; onPress: () => void; disabled?: boolean }) {
  const theme = useTheme();
  return (
    <Pressable
      accessibilityRole="button" accessibilityLabel={playing ? 'Pause' : 'Play'} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.play, { backgroundColor: disabled ? theme.dim : theme.play, opacity: pressed ? 0.8 : 1 }]}
    >
      <Icon name={playing ? 'pause' : 'play'} size={24} />
    </Pressable>
  );
}

export function TextButton({ text, onPress, main, disabled, icon }: {
  text: string; onPress: () => void; main?: boolean; disabled?: boolean; icon?: IconName;
}) {
  const theme = useTheme();
  const color = main ? theme.playIcon : theme.icon;
  return (
    <Pressable
      accessibilityRole="button" disabled={disabled} onPress={onPress}
      style={({ pressed }) => [styles.button, { backgroundColor: main ? theme.play : theme.button, borderColor: main ? theme.play : theme.pressed }, pressed && { opacity: 0.75 }, disabled && styles.disabled]}
    >
      {icon && <Icon name={icon} size={18} color={color} />}
      <Text style={[styles.buttonText, { color }]}>{text}</Text>
    </Pressable>
  );
}

export function Slider({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const theme = useTheme();
  const [width, setWidth] = useState(1);
  const box = useRef<ComponentRef<typeof View>>(null);
  const pageX = useRef(0);
  const measure = () => box.current?.measureInWindow((x) => { pageX.current = x ?? 0; });
  const move = (x: number) => onChange(Math.max(0, Math.min((x - pageX.current) / width, 1)));
  return (
    <View
      ref={box} accessibilityRole="adjustable" accessibilityLabel="Progress" style={styles.slider}
      onLayout={(event) => { setWidth(event.nativeEvent.layout.width || 1); measure(); }}
      onStartShouldSetResponder={() => true} onResponderTerminationRequest={() => false}
      onResponderGrant={(event) => move(event.nativeEvent.pageX)} onResponderMove={(event) => move(event.nativeEvent.pageX)}
    >
      <View pointerEvents="none" style={[styles.groove, { backgroundColor: theme.pressed }]}>
        <View style={[styles.groove, { width: `${value * 100}%`, backgroundColor: theme.icon }]} />
      </View>
      <View pointerEvents="none" style={[styles.knob, { left: value * width - 7, backgroundColor: theme.icon }]} />
    </View>
  );
}

export function Title({ text }: { text: string }) {
  const theme = useTheme();
  return <Text accessibilityRole="header" style={[styles.title, { color: theme.icon }]}>{text}</Text>;
}

/** A window over the editor that also fits on a low landscape screen with the keyboard open. */
export function Sheet({ title, onClose, children, wide }: { title?: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const theme = useTheme();
  return (
    <Modal transparent statusBarTranslucent navigationBarTranslucent animationType="fade" onRequestClose={onClose}
      supportedOrientations={['portrait', 'landscape']}>
      <KeyboardAvoidingView behavior="padding" style={styles.backdrop}>
        <Pressable accessibilityLabel="Close" style={StyleSheet.absoluteFill} onPress={onClose} />
        <View style={[styles.sheet, wide && styles.wide, { backgroundColor: theme.card, borderColor: theme.cardEdge }]}>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.sheetContent}>
            {title && <Title text={title} />}
            {children}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  icon: { width: 44, height: 44, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  disabled: { opacity: 0.35 },
  tool: { flex: 1, minWidth: 44, height: 52, borderRadius: 10, alignItems: 'center', justifyContent: 'center', gap: 4 },
  small: { minWidth: 40, height: 44 },
  toolName: { fontSize: 11 },
  play: { width: 48, height: 48, borderRadius: 24, marginHorizontal: 6, alignItems: 'center', justifyContent: 'center' },
  button: {
    minHeight: 44, paddingHorizontal: 16, borderRadius: 10, borderWidth: 1, flexDirection: 'row', gap: 8,
    alignItems: 'center', justifyContent: 'center',
  },
  buttonText: { fontSize: 15, fontWeight: '600' },
  slider: { height: 36, justifyContent: 'center' },
  groove: { height: 4, borderRadius: 2 },
  knob: { position: 'absolute', width: 14, height: 14, borderRadius: 7 },
  backdrop: { flex: 1, padding: 20, backgroundColor: 'rgba(0,0,0,0.6)', alignItems: 'center', justifyContent: 'center' },
  sheet: { width: '100%', maxWidth: 440, maxHeight: '100%', borderRadius: 16, borderWidth: 1, overflow: 'hidden' },
  wide: { width: 'auto', maxWidth: '100%' }, // as wide as what is in it
  sheetContent: { padding: 20, gap: 12 },
  title: { fontSize: 18, fontWeight: '700' },
});
