import { useState } from 'react';
import { useColorScheme } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { Main } from './src/Main.tsx';
import { loadSettings, saveSettings, type Settings } from './src/settings.ts';
import { DARK, LIGHT, ThemeContext } from './src/theme.ts';

export default function App() {
  const system = useColorScheme();
  const [settings, setSettings] = useState(loadSettings);
  const change = (changes: Partial<Settings>) => {
    const next = { ...settings, ...changes };
    setSettings(next);
    saveSettings(next);
  };
  const light = settings.theme === 'System' ? system === 'light' : settings.theme === 'Light';
  return (
    <ThemeContext value={light ? LIGHT : DARK}>
      <SafeAreaProvider>
        <Main settings={settings} onSettings={change} />
      </SafeAreaProvider>
    </ThemeContext>
  );
}
