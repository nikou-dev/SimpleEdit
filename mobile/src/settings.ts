import { media } from './media.ts';

export const THEMES = ['System', 'Light', 'Dark'] as const;

export const DEFAULTS = {
  theme: 'System' as (typeof THEMES)[number],
  ambient: true,
  keepDetails: false,
  muted: false,
};

export type Settings = typeof DEFAULTS;

/** Anything missing or broken counts as the default. */
export function loadSettings(): Settings {
  let saved: Partial<Record<keyof Settings, unknown>> = {};
  try {
    saved = JSON.parse(media.readSettings() ?? '{}') ?? {};
  } catch {
    // the defaults then
  }
  const flag = (name: 'ambient' | 'keepDetails' | 'muted') =>
    (typeof saved[name] === 'boolean' ? saved[name] : DEFAULTS[name]);
  return {
    theme: THEMES.find((theme) => theme === saved.theme) ?? DEFAULTS.theme,
    ambient: flag('ambient'),
    keepDetails: flag('keepDetails'),
    muted: flag('muted'),
  };
}

export const saveSettings = (settings: Settings) => media.writeSettings(JSON.stringify(settings));
