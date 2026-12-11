"use client";

// One NORA answer: text with [n] markers, its sources, HR contact and feedback.
import Link from "next/link";
import { useState } from "react";
import { FileText, LifeBuoy, ThumbsDown, ThumbsUp } from "lucide-react";
import { api } from "@/lib/api";
import type { AnswerStatus, Citation, Rating } from "@/lib/types";
import { cn } from "./ui";

function withMarkers(text: string) {
  // Turn "[1]" into a small superscript badge; everything else stays plain text.
  return text.split(/(\[\d{1,3}\])/g).map((part, i) =>
    /^\[\d{1,3}\]$/.test(part) ? (
      <sup key={i} className="mx-0.5 rounded bg-brand-soft px-1 text-[10px] font-semibold text-brand-strong">
        {part.slice(1, -1)}
      </sup>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

export function Answer({
  messageId,
  content,
  status,
  citations,
  hrContact,
  initialRating,
}: {
  messageId: string;
  content: string;
  status: AnswerStatus | null;
  citations: Citation[];
  hrContact: string | null;
  initialRating: Rating | null;
}) {
  const [rating, setRating] = useState<Rating | null>(initialRating);
  const [open, setOpen] = useState<number | null>(null);

  async function rate(value: Rating) {
    setRating(value);
    try {
      await api.post(`/messages/${messageId}/feedback`, { rating: value });
    } catch {
      setRating(initialRating);
    }
  }

  return (
    <div className="space-y-3">
      <div
        className={cn(
          "whitespace-pre-wrap leading-relaxed",
          status !== "answered" && "text-ink/80",
        )}
      >
        {withMarkers(content)}
      </div>

      {citations.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Fontes</p>
          {citations.map((c) => (
            <div key={c.label} className="rounded-xl border border-line bg-paper">
              <button
                onClick={() => setOpen(open === c.label ? null : c.label)}
                aria-expanded={open === c.label}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm"
              >
                <span className="rounded bg-brand-soft px-1.5 text-xs font-semibold text-brand-strong">{c.label}</span>
                <FileText className="h-4 w-4 text-muted" aria-hidden />
                <span className="font-medium">{c.document_title}</span>
                <span className="text-muted">
                  · versão {c.version_number}
                  {c.page ? ` · página ${c.page}` : c.section ? ` · ${c.section}` : ""}
                </span>
              </button>
              {open === c.label && (
                <div className="border-t border-line px-3 py-2 text-sm text-muted">
                  <p className="italic">“{c.excerpt}”</p>
                  <Link
                    href={`/assistant/knowledge/${c.document_id}`}
                    className="mt-2 inline-block text-brand underline-offset-2 hover:underline"
                  >
                    Abrir documento
                  </Link>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {hrContact && (
        <div className="flex gap-2 rounded-xl bg-accent-soft px-3 py-2 text-sm">
          <LifeBuoy className="mt-0.5 h-4 w-4 shrink-0 text-[#8a4a1c]" aria-hidden />
          <p>{hrContact}</p>
        </div>
      )}

      <div className="flex items-center gap-1 text-muted">
        <span className="mr-1 text-xs">Esta resposta ajudou?</span>
        <button
          onClick={() => rate("up")}
          aria-label="Resposta útil"
          aria-pressed={rating === "up"}
          className={cn("rounded-lg p-1.5 hover:bg-line/60", rating === "up" && "bg-brand-soft text-brand")}
        >
          <ThumbsUp className="h-4 w-4" />
        </button>
        <button
          onClick={() => rate("down")}
          aria-label="Resposta não útil"
          aria-pressed={rating === "down"}
          className={cn("rounded-lg p-1.5 hover:bg-line/60", rating === "down" && "bg-danger-soft text-danger")}
        >
          <ThumbsDown className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
