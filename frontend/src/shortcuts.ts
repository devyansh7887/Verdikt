import { useSyncExternalStore } from "react";

const key = "verdikt.singleKeys";
function initialValue() {
  try {
    return localStorage.getItem(key) !== "off";
  } catch {
    return true;
  }
}
let enabled = initialValue();
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
export function useSingleKeys() {
  return useSyncExternalStore(subscribe, () => enabled);
}
export function setSingleKeys(value: boolean) {
  enabled = value;
  listeners.forEach((listener) => listener());
  try {
    localStorage.setItem(key, enabled ? "on" : "off");
    return true;
  } catch {
    return false;
  }
}
