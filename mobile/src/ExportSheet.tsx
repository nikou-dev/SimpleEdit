import { useState } from 'react';
import { StyleSheet, Text, TextInput } from 'react-native';

import { Sheet, TextButton } from './controls.tsx';
import type { VideoInfo } from './media.ts';
import { targetName } from './format.ts';
import { useTheme } from './theme.ts';

export type Choice = { name: string; replace: boolean };

type Props = {
  info: VideoInfo;
  before?: string; // what the unsaved changes are in the way of
  canSave: boolean; // false when everything is removed
  onExport: (choice: Choice) => void;
  onDiscard: () => void;
  onClose: () => void;
};

/**
 * Asks for the name, and whether to make a new video or replace the original. When the video is about
 * to be closed, it is also the question about unsaved changes.
 */
export function ExportSheet({ info, before, canSave, onExport, onDiscard, onClose }: Props) {
  const theme = useTheme();
  const original = info.name.replace(/\.[^.]+$/, '');
  const [typed, setTyped] = useState(original);
  const [wrong, setWrong] = useState(false);
  const choose = (replace: boolean) => {
    const name = targetName(typed, original, replace);
    setWrong(!name);
    if (name) onExport({ name, replace });
  };
  let hint = `Replacing saves the new video in place of ${info.name} and moves the original to the trash.`;
  if (!info.canReplace) hint = 'This video can only be exported as a new one, because it is not in the gallery of this phone.';
  if (!canSave) hint = 'Everything is removed, so there is nothing to export.';
  const text = { color: theme.icon };
  return (
    <Sheet title={before ? 'Unsaved changes' : 'Export'} onClose={onClose}>
      {before && <Text style={[styles.text, text]}>Save the changes to {info.name} before {before}?</Text>}
      <TextInput
        accessibilityLabel="Name" value={typed} onChangeText={setTyped} selectTextOnFocus autoCorrect={false}
        placeholder="Name" placeholderTextColor={theme.dim}
        style={[styles.name, text, { backgroundColor: theme.field, borderColor: wrong ? theme.accent : theme.cardEdge }]}
      />
      {wrong && <Text style={[styles.hint, text]}>{'Type a name without any of these: \\ / : * ? " < > |'}</Text>}
      <Text style={[styles.hint, { color: theme.faint }]}>{hint}</Text>
      {canSave && info.audioTracks > 1 && (
        <Text style={[styles.hint, text]}>This video has {info.audioTracks} audio tracks. Only one of them is exported.</Text>
      )}
      <TextButton text="Export as new video" icon="export" main disabled={!canSave} onPress={() => choose(false)} />
      <TextButton text="Replace original" disabled={!canSave || !info.canReplace} onPress={() => choose(true)} />
      {before && <TextButton text="Continue without saving" onPress={onDiscard} />}
      <TextButton text="Cancel" onPress={onClose} />
    </Sheet>
  );
}

const styles = StyleSheet.create({
  name: { fontSize: 16, minHeight: 46, paddingHorizontal: 12, borderWidth: 1, borderRadius: 10 },
  text: { fontSize: 15, lineHeight: 21 },
  hint: { fontSize: 13, lineHeight: 18 },
});
