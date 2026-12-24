import { Pressable, StyleSheet, Switch, Text, View } from 'react-native';

import { version } from '../package.json';
import { Sheet, TextButton } from './controls.tsx';
import { type Settings, THEMES } from './settings.ts';
import { useTheme } from './theme.ts';

type Props = { settings: Settings; onChange: (changes: Partial<Settings>) => void; onClose: () => void };

export function SettingsSheet({ settings, onChange, onClose }: Props) {
  const theme = useTheme();
  const option = (name: 'ambient' | 'keepDetails', title: string, hint: string) => (
    <View style={styles.row}>
      <View style={styles.words}>
        <Text style={[styles.name, { color: theme.icon }]}>{title}</Text>
        <Text style={[styles.hint, { color: theme.faint }]}>{hint}</Text>
      </View>
      <Switch accessibilityLabel={title} value={settings[name]} onValueChange={(on) => onChange({ [name]: on })}
        thumbColor={settings[name] ? theme.accent : theme.faint} trackColor={{ true: theme.pressed, false: theme.pressed }} />
    </View>
  );
  return (
    <Sheet title="Settings" onClose={onClose}>
      <Text style={[styles.name, { color: theme.icon }]}>Theme</Text>
      <View style={[styles.themes, { backgroundColor: theme.field }]}>
        {THEMES.map((name) => (
          <Pressable key={name} accessibilityRole="radio" accessibilityState={{ checked: settings.theme === name }}
            onPress={() => onChange({ theme: name })}
            style={[styles.theme, settings.theme === name && { backgroundColor: theme.pressed }]}>
            <Text style={{ color: theme.icon, fontWeight: settings.theme === name ? '600' : '400' }}>{name}</Text>
          </Pressable>
        ))}
      </View>
      {option('ambient', 'Ambient mode', 'Fills the space around the video with a soft glow of its colors.')}
      {option('keepDetails', 'Keep original date and location', 'Exported videos get the recording date and place of the original.')}
      <TextButton text="Done" main onPress={onClose} />
      <Text style={[styles.hint, styles.version, { color: theme.faint }]}>SimpleEdit {version}</Text>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  words: { flex: 1, gap: 2 },
  name: { fontSize: 15 },
  hint: { fontSize: 13, lineHeight: 18 },
  version: { textAlign: 'center' },
  themes: { flexDirection: 'row', padding: 4, borderRadius: 10 },
  theme: { flex: 1, height: 40, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
});
