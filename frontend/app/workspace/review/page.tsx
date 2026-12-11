"use client";

import { useCallback, useEffect, useState } from "react";
import { ThumbsDown } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { ReviewClassification, ReviewEntry } from "@/lib/types";
import { Badge, Button, Card, EmptyState, PageHeader, Thinking, cn } from "@/components/ui";

const CLASSIFICATIONS: Record<ReviewClassification, string> = {
  missing_info: "Informação inexistente",
  outdated_info: "Informação desatualizada",
  wrong_answer: "Resposta incorreta",
  retrieval_problem: "Problema de recuperação de contexto",
  incomplete_answer: "Resposta incompleta",
  interpretation_problem: "Problema de interpretação",
  technical_failure: "Falha técnica",
};

const STATUS_LABEL = { answered: "Respondida", abstained: "Sem resposta", error: "Erro" } as const;

export default function ReviewPage() {
  const [tab, setTab] = useState<"open" | "resolved">("open");
  const [entries, setEntries] = useState<ReviewEntry[] | null>(null);

  const load = useCallback(() => {
    api.get<ReviewEntry[]>(`/admin/review?review_status=${tab}`).then(setEntries).catch(() => setEntries([]));
  }, [tab]);

  useEffect(load, [load]);

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader
        title="Curadoria de IA"
        description="Perguntas sem resposta, com erro ou avaliadas negativamente. Quem perguntou não é identificado."
      />
      <div className="mb-4 flex gap-2" role="tablist">
        {(["open", "resolved"] as const).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => {
              setEntries(null);
              setTab(t);
            }}
            className={cn("rounded-full px-4 py-1.5 text-sm", tab === t ? "bg-ink text-paper" : "border border-line bg-surface")}
          >
            {t === "open" ? "Em aberto" : "Resolvidas"}
          </button>
        ))}
      </div>
      {entries === null ? (
        <Thinking label="Carregando" />
      ) : entries.length === 0 ? (
        <EmptyState
          title={tab === "open" ? "Nada pendente" : "Nenhuma ocorrência resolvida"}
          description="Quando a NORA não souber responder ou receber uma avaliação negativa, a pergunta aparece aqui."
        />
      ) : (
        <ul className="space-y-3">
          {entries.map((e) => (
            <ReviewCard key={e.message_id} entry={e} onSaved={load} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ReviewCard({ entry, onSaved }: { entry: ReviewEntry; onSaved: () => void }) {
  const [classification, setClassification] = useState<ReviewClassification | "">(entry.classification ?? "");
  const [notes, setNotes] = useState(entry.curator_notes ?? "");
  const [saving, setSaving] = useState(false);

  async function save(resolve: boolean) {
    setSaving(true);
    await api.patch(`/admin/review/${entry.message_id}`, {
      classification: classification || null,
      curator_notes: notes,
      status: resolve ? "resolved" : entry.review_status,
    });
    setSaving(false);
    onSaved();
  }

  return (
    <li>
      <Card>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge tone={entry.status === "answered" ? "brand" : entry.status === "error" ? "danger" : "warning"}>
            {STATUS_LABEL[entry.status]}
          </Badge>
          {entry.rating === "down" && (
            <Badge tone="danger">
              <ThumbsDown className="mr-1 h-3 w-3" aria-hidden /> Avaliação negativa
            </Badge>
          )}
          <span className="ml-auto text-muted">{formatDate(entry.created_at)}</span>
        </div>
        <p className="mt-3 font-medium">“{entry.question}”</p>
        <p className="mt-2 whitespace-pre-wrap text-sm text-muted">{entry.answer}</p>
        {entry.feedback_comment && (
          <p className="mt-2 rounded-lg bg-paper px-3 py-2 text-sm">Comentário: {entry.feedback_comment}</p>
        )}
        {entry.citations.length > 0 && (
          <p className="mt-2 text-xs text-muted">
            Fontes usadas: {entry.citations.map((c) => `${c.document_title} (v${c.version_number})`).join(" · ")}
          </p>
        )}
        <div className="mt-4 grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
          <label className="sr-only" htmlFor={`c-${entry.message_id}`}>Classificação</label>
          <select
            id={`c-${entry.message_id}`}
            value={classification}
            onChange={(e) => setClassification(e.target.value as ReviewClassification | "")}
            className="rounded-xl border border-line bg-surface px-3 py-2 text-sm"
          >
            <option value="">Classificar problema…</option>
            {Object.entries(CLASSIFICATIONS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <label className="sr-only" htmlFor={`n-${entry.message_id}`}>Observações</label>
          <input
            id={`n-${entry.message_id}`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Observação do curador (ex.: criar FAQ sobre auxílio-creche)"
            className="rounded-xl border border-line px-3 py-2 text-sm outline-none focus:border-brand"
          />
          <div className="flex gap-2">
            <Button variant="secondary" disabled={saving} onClick={() => save(false)}>Salvar</Button>
            {entry.review_status === "open" && (
              <Button disabled={saving} onClick={() => save(true)}>Resolver</Button>
            )}
          </div>
        </div>
      </Card>
    </li>
  );
}
