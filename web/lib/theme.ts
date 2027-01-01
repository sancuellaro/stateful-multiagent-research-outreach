export type ThemeMode = "light" | "dark" | "system";

export const THEME_STORAGE_KEY = "rop-theme";

export function resolveTheme(mode: ThemeMode): "light" | "dark" {
  if (mode === "dark") {
    return "dark";
  }
  if (mode === "light") {
    return "light";
  }
  if (typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return "dark";
  }
  return "light";
}