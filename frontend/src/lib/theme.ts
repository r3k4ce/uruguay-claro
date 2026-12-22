export type ThemeMode = "light" | "dark";

const themeListeners = new Set<(mode: ThemeMode) => void>();

export function subscribeTheme(listener: (mode: ThemeMode) => void): () => void {
  themeListeners.add(listener);
  return () => {
    themeListeners.delete(listener);
  };
}

export function readInitialTheme(): ThemeMode {
  try {
    if (document.documentElement.getAttribute("data-theme") === "dark") {
      return "dark";
    }
    return window.localStorage.getItem("uc_theme") === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export function applyTheme(mode: ThemeMode): void {
  if (mode === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
  const meta = document.getElementById("meta-theme-color");
  if (meta) {
    meta.setAttribute("content", mode === "dark" ? "#0e1013" : "#faf9f6");
  }
  try {
    window.localStorage.setItem("uc_theme", mode);
  } catch {
    // Ignore storage quota/privacy restrictions.
  }
  for (const listener of themeListeners) {
    listener(mode);
  }
}

export function toggleThemeGlobal(): ThemeMode {
  const next: ThemeMode = readInitialTheme() === "dark" ? "light" : "dark";
  applyTheme(next);
  return next;
}
