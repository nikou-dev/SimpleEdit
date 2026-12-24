import { useSyncExternalStore } from 'react';

/** Tells listeners that something changed. */
export class Signal {
  private listeners = new Set<() => void>();
  private version = 0;

  emit = () => {
    this.version++;
    this.listeners.forEach((listener) => listener());
  };

  listen = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  current = () => this.version;
}

/** Renders again after every change. */
export const useSignal = (signal: Signal) => useSyncExternalStore(signal.listen, signal.current);
