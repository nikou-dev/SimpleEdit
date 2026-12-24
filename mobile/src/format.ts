export const pad = (value: number, digits = 2) => String(value).padStart(digits, '0');

export function timecode(ms: number) {
  ms = Math.max(0, Math.floor(ms));
  return `${pad(Math.floor(ms / 60000))}:${pad(Math.floor(ms / 1000) % 60)}.${pad(ms % 1000, 3)}`;
}

export function label(seconds: number) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return hours ? `${hours}:${pad(minutes)}:${pad(seconds % 60)}` : `${minutes}:${pad(seconds % 60)}`;
}

const LABEL_GAP = 80;
// Seconds between labels, and into how many parts the dots divide that.
const STEPS = [[1, 4], [2, 4], [5, 5], [10, 5], [15, 3], [30, 3], [60, 4], [120, 4], [300, 5],
  [600, 5], [1800, 3], [3600, 4], [7200, 4], [21600, 6]] as const;

/** The closest label spacing that keeps the labels readable. */
export const rulerStep = (pixelsPerSecond: number) =>
  STEPS.find(([step]) => step * pixelsPerSecond >= LABEL_GAP) ?? STEPS[STEPS.length - 1];

const FORBIDDEN = /[\\/:*?"<>|\x00-\x1f]/;

/** The name to save as, without .mp4. A new clip that keeps the name of the original gets "_edit" added. */
export function targetName(typed: string, original: string, replace: boolean) {
  let name = typed.trim().replace(/\.mp4$/i, '').replace(/[. ]+$/, '');
  if (!replace && name.toLowerCase() === original.toLowerCase()) name += '_edit';
  return name && !FORBIDDEN.test(name) && !name.startsWith('.') ? name : null;
}
