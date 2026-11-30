import type { Config } from "tailwindcss";

const config: Config = {
  corePlugins: {
    preflight: false,
  },
  content: [
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Unified Astryx token cascade (adapts automatically to light/dark mode)
        canvas: "var(--color-background-body)",
        rail: "var(--color-background-card)",
        surface: "var(--color-background-surface)",
        subtle: "var(--color-background-muted)",
        hover: "var(--color-background-gray)",
        hairline: "var(--color-border)",
        strong: "var(--color-border-emphasized)",
        ink: "var(--color-text-primary)",
        secondary: "var(--color-text-secondary)",
        quiet: "var(--color-text-secondary)",
        disabled: "var(--color-text-disabled)",
        accent: "var(--color-accent)",
        "on-accent": "var(--color-on-accent)",
        "accent-muted": "var(--color-accent-muted)",
        signal: "var(--color-text-orange)",
        "signal-hover": "var(--color-border-orange)",
        "signal-soft": "var(--color-background-orange)",
        "signal-border": "var(--color-border-orange)",
        ok: "var(--color-text-success)",
        "ok-bg": "var(--color-success-muted)",
        "ok-border": "var(--color-border-success)",
        warn: "var(--color-text-warning)",
        "warn-bg": "var(--color-warning-muted)",
        "warn-border": "var(--color-border-warning)",
        danger: "var(--color-text-error)",
        "danger-bg": "var(--color-error-muted)",
        "danger-border": "var(--color-border-error)",
      },
      fontFamily: {
        sans: ["var(--font-family-body)"],
        mono: ["var(--font-family-code)"],
      },
      boxShadow: {
        card: "var(--shadow-low)",
        elevated: "var(--shadow-med)",
        modal: "var(--shadow-high)",
      },
      borderRadius: {
        inner: "var(--radius-inner)",
        element: "var(--radius-element)",
        card: "var(--radius-container)",
      },
    },
  },
  plugins: [],
};

export default config;
