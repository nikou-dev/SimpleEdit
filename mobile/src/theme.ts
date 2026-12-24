import { createContext, useContext } from 'react';

// The colors of modules/ui/theme.py.
const COLORS = { // dark, light
  back: ['#1e1e1e', '#f0f0f3'],
  icon: ['#e4e4ec', '#2c2c36'],
  accent: ['#ffd54a', '#eba400'], // what is selected or switched on
  dim: ['#6c6c78', '#a4a4b0'],
  faint: ['#8a8a96', '#666672'],
  pressed: ['#454552', '#c6c6d0'],
  button: ['#2a2a33', '#e2e2e9'],
  card: ['#28282f', '#ffffff'],
  cardEdge: ['#36363f', '#dfdfe6'],
  field: ['#1b1b20', '#f1f1f5'],
  play: ['#ffffff', '#2c2c36'],
  playIcon: ['#17171d', '#ffffff'],
  ruler: ['#b4b4c0', '#50505c'],
  clip: ['#3d7eff', '#3d7eff'],
  removed: ['#3a3a3a', '#d6d6dc'],
  removedEdge: ['#555555', '#b2b2bc'],
  removedText: ['#cccccc', '#50505c'],
  removedCover: ['rgba(30,30,30,0.84)', 'rgba(236,236,240,0.84)'],
  wave: ['#4fd1b5', '#128a72'],
  waveBack: ['#14302f', '#d5eee8'],
  playhead: ['#ffffff', '#1e1e26'],
  playheadEdge: ['rgba(0,0,0,0.63)', 'rgba(255,255,255,0.63)'],
} as const;

export type Theme = { light: boolean } & Record<keyof typeof COLORS, string>;

const make = (light: boolean) => ({
  light,
  ...Object.fromEntries(Object.entries(COLORS).map(([name, pair]) => [name, pair[light ? 1 : 0]])),
}) as Theme;

export const DARK = make(false);
export const LIGHT = make(true);

export const ThemeContext = createContext<Theme>(DARK);
export const useTheme = () => useContext(ThemeContext);
