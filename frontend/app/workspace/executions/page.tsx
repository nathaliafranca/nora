"use client";

import { Fragment, useEffect, useState } from "react";
import { ShieldAlert } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { Execution } from "@/lib/types";
import { Badge, EmptyState, PageHeader, Thinking } from "@/components/ui";

const ms = (v: number) => (v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`);

export default function ExecutionsPage() {
  const [rows, setRows] = useState<Execution[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    api.get<Execution[]>("/admin/executions").then(setRows).catch(() => setRows([]));
  }, []);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Logs de execução"
        description="Registro técnico de cada consulta: modelos, latência, tokens e trechos recuperados. Não guarda o texto das perguntas."
      />
      {rows === null ? (
        <Thinking label="Carregando" />
      ) : rows.length === 0 ? (
        <EmptyState title="Nenhuma execução ainda" description="Cada pergunta feita à NORA gera um registro aqui." />
      ) : (
        <div className="overflow-x-auto rounded-[var(--radius-card)] border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-3 font-medium">Quando</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Modelo</th>
                <th className="px-4 py-3 font-medium">Recuperação</th>
                <th className="px-4 py-3 font-medium">Geração</th>
                <th className="px-4 py-3 font-medium">Total</th>
                <th className="px-4 py-3 font-medium">Tokens</th>
                <th className="px-4 py-3 font-medium">Trechos</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <Fragment key={r.id}>
                  <tr className="cursor-pointer border-b border-line hover:bg-paper" onClick={() => setOpen(open === r.id ? null : r.id)}>
                    <td className="px-4 py-3 text-muted">{formatDate(r.created_at)}</td>
                    <td className="px-4 py-3">
                      <span className="flex items-center gap-1">
                        <Badge tone={r.status === "answered" ? "brand" : r.status === "error" ? "danger" : "warning"}>{r.status}</Badge>
                        {r.suspected_injection && (
                          <span title="Possível tentativa de prompt injection"><ShieldAlert className="h-4 w-4 text-danger" aria-label="Possível prompt injection" /></span>
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">{r.llm_model}</td>
                    <td className="px-4 py-3">{ms(r.retrieval_ms)}</td>
                    <td className="px-4 py-3">{ms(r.generation_ms)}</td>
                    <td className="px-4 py-3 font-medium">{ms(r.total_ms)}</td>
                    <td className="px-4 py-3 text-muted">{r.input_tokens ?? "—"} / {r.output_tokens ?? "—"}</td>
                    <td className="px-4 py-3 text-muted">{r.retrieved.length}</td>
                  </tr>
                  {open === r.id && (
                    <tr className="border-b border-line bg-paper">
                      <td colSpan={8} className="px-4 py-3 text-xs">
                        <p>Request: <span className="font-mono">{r.request_id}</span> · Embeddings: <span className="font-mono">{r.embedding_model}</span>
                          {r.estimated_cost_usd !== null && ` · Custo estimado: US$ ${r.estimated_cost_usd.toFixed(6)}`}</p>
                        {r.error && <p className="mt-1 text-danger">Erro: {r.error}</p>}
                        <ul className="mt-2 space-y-0.5 font-mono">
                          {r.retrieved.map((c) => (
                            <li key={c.chunk_id}>score {c.score.toFixed(3)} · chunk {c.chunk_id.slice(0, 8)} · doc {c.document_id.slice(0, 8)}</li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
