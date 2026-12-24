// Made from modules/assets/icons. ICON stands for the color.
export const ICONS = {
  'delete': '<path d="M4 7H20M9 7V4H15V7M6 7L7 20H17L18 7"/><path d="M10 11V16M14 11V16"/>',
  'exit-full-screen': '<path d="M9 4V9H4M20 9H15V4M15 20V15H20M4 15H9V20"/>',
  'export': '<path d="M12 15V4M8 8L12 4L16 8M4 14V20H20V14"/>',
  'full-screen': '<path d="M4 9V4H9M15 4H20V9M20 15V20H15M9 20H4V15"/>',
  'hide-removed': '<path d="M2.5 12C5 7.5 8.3 5.5 12 5.5S19 7.5 21.5 12C19 16.5 15.7 18.5 12 18.5S5 16.5 2.5 12Z"/><circle cx="12" cy="12" r="3"/>',
  'muted': '<path d="M4 9.5V14.5H7.5L12 18.5V5.5L7.5 9.5Z" fill="ICON"/><path d="M15.8 9.5L20.8 14.5M20.8 9.5L15.8 14.5"/>',
  'pause': '<path d="M8.5 6V18M15.5 6V18" stroke-width="4"/>',
  'play': '<path d="M8 5V19L19 12Z" fill="ICON"/>',
  'redo': '<path d="M15 5L20 10L15 15M20 10H10A5 5 0 0 0 10 20H13"/>',
  'restore': '<path d="M4 7H20M9 7V4H15V7M6 7L7 20H17L18 7"/><path d="M12 17V11M9.5 13L12 10.5L14.5 13"/>',
  'settings': '<circle cx="12" cy="12" r="6.5"/><circle cx="12" cy="12" r="2.3"/><path d="M19.0 12.0L21.5 12.0M16.9 16.9L18.7 18.7M12.0 19.0L12.0 21.5M7.1 16.9L5.3 18.7M5.0 12.0L2.5 12.0M7.1 7.1L5.3 5.3M12.0 5.0L12.0 2.5M16.9 7.1L18.7 5.3" stroke-width="2.8"/>',
  'show-removed': '<path d="M9.6 5.8C10.4 5.6 11.2 5.5 12 5.5C15.7 5.5 19 7.5 21.5 12C20.8 13.3 20 14.4 19.1 15.3M16 17.6C14.7 18.2 13.4 18.5 12 18.5C8.3 18.5 5 16.5 2.5 12C3.8 9.7 5.3 8 7 7"/><path d="M9.9 9.9A3 3 0 0 0 14.1 14.1M4 4L20 20"/>',
  'split': '<path d="M12 2V22M8 6H4V18H8M16 6H20V18H16"/>',
  'step-back': '<path d="M6 6V18"/><path d="M18 6V18L10 12Z" fill="ICON"/>',
  'step-forward': '<path d="M18 6V18"/><path d="M6 6V18L14 12Z" fill="ICON"/>',
  'trim-end': '<path d="M14 3V21"/><path d="M10 7H4V17H10Z" fill="ICON"/><path d="M18 7H21M18 17H21" opacity=".5"/>',
  'trim-start': '<path d="M10 3V21"/><path d="M14 7H20V17H14Z" fill="ICON"/><path d="M6 7H3M6 17H3" opacity=".5"/>',
  'undo': '<path d="M9 5L4 10L9 15M4 10H14A5 5 0 0 1 14 20H11"/>',
  'volume': '<path d="M4 9.5V14.5H7.5L12 18.5V5.5L7.5 9.5Z" fill="ICON"/><path d="M15.5 9A4.2 4.2 0 0 1 15.5 15M18 6.3A8 8 0 0 1 18 17.7"/>',
  'open': '<path d="M3.5 18.5V6A1.5 1.5 0 0 1 5 4.5H9.5L12 7H19A1.5 1.5 0 0 1 20.5 8.5V18A1.5 1.5 0 0 1 19 19.5H5A1.5 1.5 0 0 1 3.5 18Z"/>',
  'merge': '<path d="M3 7H8V17H3M21 7H16V17H21M8 12H16"/><path d="M13.5 9.5L16 12L13.5 14.5M10.5 9.5L8 12L10.5 14.5" opacity=".5"/>',
  'select': '<path d="M4 6L5.5 7.5L8.5 4.5M4 13L5.5 14.5L8.5 11.5M4 20L5.5 21.5L8.5 18.5M12 6H20M12 13H20M12 20H20"/>',
  'frame-back': '<path d="M14.5 6L8.5 12L14.5 18"/>',
  'frame-forward': '<path d="M9.5 6L15.5 12L9.5 18"/>',
} as const;

export type IconName = keyof typeof ICONS;
