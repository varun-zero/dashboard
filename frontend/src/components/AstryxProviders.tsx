"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import Link from "next/link";
import { AppShell } from "@astryxdesign/core/AppShell";
import { LinkProvider } from "@astryxdesign/core/Link";
import { Theme } from "@astryxdesign/core/theme";
import { neutralTheme } from "@astryxdesign/theme-neutral/built";
import Sidebar from "@/components/Sidebar";
import Topbar from "@/components/Topbar";

export type ColorMode = "dark" | "light";

interface ThemeModeContextValue {
  mode: ColorMode;
  setMode: (mode: ColorMode) => void;
  toggleMode: () => void;
}

const ThemeModeContext = createContext<ThemeModeContextValue>({
  mode: "dark",
  setMode: () => undefined,
  toggleMode: () => undefined,
});

export function useThemeMode() {
  return useContext(ThemeModeContext);
}

const STORAGE_KEY = "ytcc-astryx-mode";

export function AstryxProviders({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<ColorMode>("dark");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") {
        setModeState(saved);
      }
    } catch {
      // Ignore storage access errors in restricted iframes.
    }
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-astryx-theme", "neutral");
    document.documentElement.setAttribute("data-theme", mode);
    try {
      window.localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      // Ignore storage access errors in restricted iframes.
    }
  }, [mode]);

  const value = useMemo<ThemeModeContextValue>(
    () => ({
      mode,
      setMode: setModeState,
      toggleMode: () => setModeState((prev) => (prev === "dark" ? "light" : "dark")),
    }),
    [mode]
  );

  return (
    <ThemeModeContext.Provider value={value}>
      <Theme theme={neutralTheme} mode={mode}>
        <LinkProvider component={Link}>
          <AppShell
            variant="wash"
            height="fill"
            sideNav={<Sidebar />}
            topNav={<Topbar />}
            contentPadding={6}
          >
            <div className="mx-auto w-full max-w-[1360px]">{children}</div>
          </AppShell>
        </LinkProvider>
      </Theme>
    </ThemeModeContext.Provider>
  );
}
