"use client";

import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { Badge as AstryxBadge, type BadgeVariant } from "@astryxdesign/core/Badge";
import { Banner } from "@astryxdesign/core/Banner";
import { Card } from "@astryxdesign/core/Card";
import { Center } from "@astryxdesign/core/Center";
import { Divider } from "@astryxdesign/core/Divider";
import { EmptyState as AstryxEmptyState } from "@astryxdesign/core/EmptyState";
import { Heading } from "@astryxdesign/core/Heading";
import { HStack } from "@astryxdesign/core/HStack";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";

export function Panel({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card padding={0} elevation="none" className={`overflow-hidden border border-hairline ${className}`}>
      {children}
    </Card>
  );
}

export function PanelHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: ReactNode;
}) {
  return (
    <div>
      <HStack
        justify="between"
        align="center"
        wrap="wrap"
        gap={3}
        paddingInline={5}
        paddingBlock={3}
      >
        <VStack gap={0}>
          <Heading level={4}>{title}</Heading>
          {subtitle && (
            <Text type="supporting" color="secondary">
              {subtitle}
            </Text>
          )}
        </VStack>
        {right}
      </HStack>
      <Divider />
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: ReactNode;
}) {
  return (
    <HStack
      as="header"
      justify="between"
      align="center"
      wrap="wrap"
      gap={4}
      className="mb-6"
    >
      <VStack gap={1}>
        <Heading level={1}>{title}</Heading>
        {subtitle && (
          <Text type="supporting" color="secondary">
            {subtitle}
          </Text>
        )}
      </VStack>
      {right}
    </HStack>
  );
}

export type Tone = "neutral" | "ok" | "warn" | "danger" | "signal";

const TONE_TO_ASTRYX_BADGE: Record<Tone, BadgeVariant> = {
  neutral: "neutral",
  ok: "success",
  warn: "warning",
  danger: "error",
  signal: "orange",
};

export function Badge({
  tone = "neutral",
  icon,
  children,
}: {
  tone?: Tone;
  icon?: ReactNode;
  children: ReactNode;
}) {
  return <AstryxBadge variant={TONE_TO_ASTRYX_BADGE[tone]} icon={icon} label={children} />;
}

export function Stat({
  label,
  value,
  suffix,
}: {
  label: string;
  value: string | number;
  suffix?: string;
}) {
  return (
    <Card padding={4} elevation="none" className="border border-hairline">
      <VStack gap={2}>
        <Text type="supporting" color="secondary">
          {label}
        </Text>
        <HStack align="end" gap={1}>
          <Text size="2xl" weight="semibold" hasTabularNumbers>
            {value}
          </Text>
          {suffix && (
            <Text type="supporting" color="secondary">
              {suffix}
            </Text>
          )}
        </HStack>
      </VStack>
    </Card>
  );
}

export function EmptyState({
  title,
  description,
  actions,
  children,
}: {
  title?: string;
  description?: string;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  const resolvedTitle = title ?? (typeof children === "string" ? children : "Nothing here yet");
  const resolvedDescription =
    description ?? (typeof children === "string" ? undefined : undefined);
  return (
    <div className="px-6 py-10">
      <AstryxEmptyState
        isCompact
        title={resolvedTitle}
        description={resolvedDescription}
        actions={actions}
      />
    </div>
  );
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <Center minHeight={160} padding={6}>
      <HStack gap={2} align="center">
        <Spinner size="sm" label={label} />
        <Text type="supporting" color="secondary">
          {label}
        </Text>
      </HStack>
    </Center>
  );
}

export function ErrorBanner({
  message,
  onDismiss,
}: {
  message: string | null;
  onDismiss?: () => void;
}) {
  if (!message) return null;
  return (
    <div className="mb-4">
      <Banner
        status="error"
        title={message}
        isDismissable={Boolean(onDismiss)}
        onDismiss={onDismiss}
        role="alert"
      />
    </div>
  );
}

export function NoticeBanner({
  message,
  description,
  onDismiss,
}: {
  message: string | null;
  description?: string;
  onDismiss?: () => void;
}) {
  if (!message) return null;
  return (
    <div className="mb-4">
      <Banner
        status="success"
        title={message}
        description={description}
        isDismissable={Boolean(onDismiss)}
        onDismiss={onDismiss}
      />
    </div>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <Text type="supporting" weight="medium" color="secondary" as="span" className="mb-1.5 block">
        {label}
      </Text>
      {children}
    </label>
  );
}

const baseControlClass =
  "h-9 rounded-element border border-hairline bg-surface px-3 text-[13px] text-ink outline-none transition-colors placeholder:text-secondary/70 focus-visible:border-strong focus-visible:ring-2 focus-visible:ring-accent/25";

export function Input({ className = "", ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`w-full ${baseControlClass} ${className}`}
    />
  );
}

export function Textarea({ className = "", ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={`w-full ${baseControlClass} h-auto resize-y py-2 ${className}`}
    />
  );
}

export function Select({ className = "", ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  const hasWidth = /\bw-/.test(className);
  return (
    <select
      {...props}
      className={`${hasWidth ? "" : "w-full"} ${baseControlClass} ${className}`}
    />
  );
}

export function Num({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <span className={`font-mono tabular-nums ${className}`}>{children}</span>;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatMoney(value: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatTime(iso: string | null): string {
  if (!iso) return "--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
