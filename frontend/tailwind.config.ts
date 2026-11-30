import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#111318",
        rail: "#0D0F13",
        surface: "#181B21",
        subtle: "#14171C",
        hover: "#20242C",
        hairline: "#2A2F39",
        strong: "#3A414E",
        ink: "#F2F1EE",
        secondary: "#A8ADB8",
        quiet: "#6F7684",
        signal: "#F05A28",
        "signal-hover": "#D94A1C",
        "signal-soft": "#2E1A12",
        "signal-border": "#7A3A1F",
        ok: "#34D399",
        "ok-bg": "#0F2E22",
        "ok-border": "#1E5A41",
        warn: "#FBBF24",
        "warn-bg": "#2E2308",
        "warn-border": "#6B4E12",
        danger: "#FB7185",
        "danger-bg": "#2E1418",
        "danger-border": "#6E2530",
        // Back-compat aliases resolve inside the dark palette.
        "surface-base": "#111318",
        "surface-panel": "#181B21",
        "surface-raised": "#14171C",
        structural: "#2A2F39",
        amber: "#F05A28",
        "amber-soft": "#D94A1C",
        "amber-dim": "#FBBF24",
        live: "#34D399",
        muted: "#6F7684",
      },
      fontFamily: {
        sans: ["Inter", "Geist", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Geist Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(0, 0, 0, 0.24)",
      },
      borderRadius: {
        card: "10px",
      },
    },
  },
  plugins: [],
};

export default config;
