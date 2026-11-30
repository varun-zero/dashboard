"use client";

import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-card border border-hairline bg-surface shadow-card ${className}`}>
      {children}
    </section>
  );
}

export function PanelHeader({ title, right }: { title: string; right?: ReactNode }) {
  return (
    <div className="flex h-12 items-center justify-between gap-3 border-b border-hairline px-5">
      <h2 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{title}</h2>
      {right}
    </div>
  );
}

export function PageHeader({ title, right }: { title: string; right?: ReactNode }) {
  return (
    <header className="mb-6 flex h-9 items-center justify-between gap-4">
      <h1 className="text-[28px] font-semibold leading-none tracking-[-0.025em] text-ink">{title}</h1>
      {right}
    </header>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md";
};

export function Button({ variant = "secondary", size = "md", className = "", ...props }: ButtonProps) {
  const variants: Record<string, string> = {
    primary: "bg-signal text-white hover:bg-signal-hover font-medium border border-signal",
    secondary: "bg-surface border border-hairline text-ink hover:bg-hover font-medium",
    danger: "bg-transparent border border-transparent text-danger hover:bg-danger-bg font-medium",
    ghost: "bg-transparent border border-transparent text-secondary hover:bg-hover hover:text-ink",
  };
  const sizes: Record<string, string> = {
    sm: "h-7 px-2.5 text-[11px]",
    md: "h-9 px-3.5 text-[12px]",
  };
  return (
    <button
      {...props}
      className={`inline-flex shrink-0 items-center justify-center gap-1.5 rounded-[8px] transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${variants[variant]} ${sizes[size]} ${className}`}
    />
  );
}

export function Badge({ tone = "neutral", children }: { tone?: "neutral" | "ok" | "warn" | "danger" | "signal"; children: ReactNode }) {
  const tones: Record<string, string> = {
    neutral: "border-hairline bg-subtle text-secondary",
    ok: "border-ok-border bg-ok-bg text-ok",
    warn: "border-warn-border bg-warn-bg text-warn",
    danger: "border-danger-border bg-danger-bg text-danger",
    signal: "border-signal-border bg-signal-soft text-signal",
  };
  return (
    <span className={`inline-flex h-[22px] shrink-0 items-center gap-1 rounded-full border px-2 font-mono text-[10px] uppercase tracking-[0.06em] ${tones[tone]}`}>
      {children}
    </span>
  );
}

export function Stat({ label, value, suffix }: { label: string; value: string | number; suffix?: string }) {
  return (
    <div className="rounded-card border border-hairline bg-surface px-4 py-3.5 shadow-card">
      <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{label}</div>
      <div className="mt-2 font-mono text-[26px] font-semibold leading-none tracking-[-0.02em] text-ink">
        {value}
        {suffix && <span className="ml-1 text-[11px] font-normal text-quiet">{suffix}</span>}
      </div>
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-[160px] items-center justify-center px-6 py-12 text-center text-[13px] text-quiet">
      {children}
    </div>
  );
}

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex min-h-[160px] items-center justify-center font-mono text-[11px] uppercase tracking-[0.06em] text-quiet">
      {label}
    </div>
  );
}

export function ErrorBanner({ message, onDismiss }: { message: string | null; onDismiss?: () => void }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-center justify-between gap-3 rounded-[8px] border border-danger-border bg-danger-bg px-3 py-2 font-mono text-[11px] text-danger">
      <span>{message}</span>
      {onDismiss && <button onClick={onDismiss} className="text-danger/70 hover:text-danger">[x]</button>}
    </div>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.06em] text-secondary">{label}</span>
      {children}
    </label>
  );
}

const controlClass =
  "h-9 w-full rounded-[8px] border border-hairline bg-surface px-2.5 font-mono text-[12px] text-ink outline-none transition-colors placeholder:text-quiet focus:border-strong";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${controlClass} ${props.className || ""}`} />;
}

export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${controlClass} h-auto resize-y py-2 ${props.className || ""}`} />;
}

export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${controlClass} ${props.className || ""}`} />;
}

export function Num({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`font-mono tabular-nums ${className}`}>{children}</span>;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatMoney(value: number): string {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 }).format(value);
}

export function formatTime(iso: string | null): string {
  if (!iso) return "--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
