// Small, reusable building blocks of the NORA interface.
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { IndexingStatus, PublicationStatus } from "@/lib/types";

export function cn(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

export function Logo({ subtitle }: { subtitle?: string }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
        <circle cx="16" cy="16" r="15" fill="var(--color-brand)" />
        <path
          d="M9 22V11.5c0-.6.7-.9 1.1-.5l11.8 10.9c.4.4 1.1.1 1.1-.5V10"
          stroke="var(--color-paper)"
          strokeWidth="2.4"
          strokeLinecap="round"
          fill="none"
        />
        <circle cx="24.5" cy="7.5" r="3" fill="var(--color-accent)" />
      </svg>
      <div className="leading-tight">
        <span className="font-display text-xl font-semibold tracking-tight">nora</span>
        {subtitle && <span className="block text-xs text-muted">{subtitle}</span>}
      </div>
    </div>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "primary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const styles: Record<Variant, string> = {
    primary: "bg-brand text-white hover:bg-brand-strong",
    secondary: "bg-surface border border-line text-ink hover:border-brand",
    ghost: "text-muted hover:text-ink hover:bg-line/50",
    danger: "bg-surface border border-danger/40 text-danger hover:bg-danger-soft",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        styles[variant],
        className,
      )}
      {...props}
    />
  );
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-[var(--radius-card)] border border-line bg-surface p-5", className)}>
      {children}
    </div>
  );
}

type Tone = "neutral" | "brand" | "accent" | "danger" | "warning";

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  const tones: Record<Tone, string> = {
    neutral: "bg-line/60 text-muted",
    brand: "bg-brand-soft text-brand-strong",
    accent: "bg-accent-soft text-[#8a4a1c]",
    danger: "bg-danger-soft text-danger",
    warning: "bg-warning-soft text-warning",
  };
  return (
    <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium", tones[tone])}>
      {children}
    </span>
  );
}

const INDEXING: Record<IndexingStatus, [string, Tone]> = {
  pending: ["Pendente", "neutral"],
  processing: ["Processando", "warning"],
  indexed: ["Indexado", "brand"],
  error: ["Erro", "danger"],
};

const PUBLICATION: Record<PublicationStatus, [string, Tone]> = {
  draft: ["Rascunho", "neutral"],
  published: ["Publicado", "brand"],
  archived: ["Arquivado", "warning"],
};

export function IndexingBadge({ status }: { status: IndexingStatus }) {
  const [label, tone] = INDEXING[status];
  return <Badge tone={tone}>{label}</Badge>;
}

export function PublicationBadge({ status }: { status: PublicationStatus }) {
  const [label, tone] = PUBLICATION[status];
  return <Badge tone={tone}>{label}</Badge>;
}

export function Thinking({ label = "Consultando os documentos" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted" role="status" aria-live="polite">
      <span className="flex gap-1">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="nora-dot h-1.5 w-1.5 rounded-full bg-brand"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </span>
      {label}…
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-[var(--radius-card)] border border-dashed border-line bg-surface/60 px-6 py-12 text-center">
      <svg width="56" height="56" viewBox="0 0 56 56" aria-hidden="true" className="mb-4">
        <circle cx="28" cy="28" r="26" fill="var(--color-brand-soft)" />
        <circle cx="28" cy="28" r="12" fill="none" stroke="var(--color-brand)" strokeWidth="2" strokeDasharray="4 5" />
        <circle cx="40" cy="16" r="4" fill="var(--color-accent)" />
      </svg>
      <h3 className="font-display text-lg">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorNote({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {message}
    </p>
  );
}

export function PageHeader({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="font-display text-3xl tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}
