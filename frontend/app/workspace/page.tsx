"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import type { Metrics } from "@/lib/types";
import { Card, EmptyState, PageHeader, Thinking } from "@/components/ui";

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card>
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-display text-3xl tracking-tight">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </Card>
  );
}

const pct = (n: number | null) => (n === null ? "—" : `${Math.round(n * 100)}%`);

export default function Overview() {
  const [m, setM] = useState<Metrics | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api.get<Metrics>("/admin/metrics").then(setM).catch(() => setFailed(true));
  }, []);

  if (failed) return <EmptyState title="Não foi possível carregar" description="Tente recarregar a página." />;
  if (!m) return <Thinking label="Calculando indicadores" />;

  const groundedRate = m.total_questions ? m.answered / m.total_questions : null;

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Visão geral"
        description="Indicadores calculados a partir do uso real da NORA. Dados agregados, sem identificar pessoas."
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Consultas" value={String(m.total_questions)} hint={`${m.active_users_30d} pessoas ativas em 30 dias`} />
        <Stat label="Respondidas com fonte" value={pct(groundedRate)} hint={`${m.answered} respostas fundamentadas`} />
        <Stat label="Sem informação suficiente" value={String(m.abstained)} hint="Possíveis lacunas na base" />
        <Stat
          label="Satisfação"
          value={pct(m.satisfaction_rate)}
          hint={m.feedback_count ? `${m.feedback_count} avaliações` : "Ainda sem avaliações"}
        />
        <Stat label="Colaboradores" value={String(m.total_employees)} />
        <Stat label="Documentos publicados" value={String(m.documents_published)} />
        <Stat
          label="Documentos com erro"
          value={String(m.documents_with_errors)}
          hint={m.documents_with_errors ? "Veja na base de conhecimento" : "Tudo processado"}
        />
        <Stat
          label="Tempo de resposta"
          value={m.avg_latency_ms === null ? "—" : `${(m.avg_latency_ms / 1000).toFixed(1)} s`}
          hint={m.p95_latency_ms === null ? undefined : `p95: ${(m.p95_latency_ms / 1000).toFixed(1)} s`}
        />
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="font-medium">Consultas por dia (30 dias)</h2>
          {m.questions_per_day.length === 0 ? (
            <p className="mt-6 text-sm text-muted">Ainda não há consultas.</p>
          ) : (
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m.questions_per_day.map((d) => ({ ...d, label: d.day.slice(5) }))}>
                  <CartesianGrid vertical={false} stroke="var(--color-line)" />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} width={28} />
                  <Tooltip cursor={{ fill: "var(--color-brand-soft)" }} />
                  <Bar dataKey="count" name="Consultas" fill="var(--color-brand)" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
        <Card>
          <h2 className="font-medium">Temas mais consultados</h2>
          <Ranking items={m.top_categories} empty="Aparece quando houver respostas com fonte." />
          <h2 className="mt-6 font-medium">Documentos mais usados</h2>
          <Ranking items={m.top_documents} empty="—" />
          <Link href="/workspace/review" className="mt-6 inline-block text-sm text-brand hover:underline">
            Ver perguntas que precisam de atenção →
          </Link>
        </Card>
      </div>
    </div>
  );
}

function Ranking({ items, empty }: { items: { name: string; count: number }[]; empty: string }) {
  if (items.length === 0) return <p className="mt-2 text-sm text-muted">{empty}</p>;
  const max = Math.max(...items.map((i) => i.count));
  return (
    <ul className="mt-3 space-y-2">
      {items.map((i) => (
        <li key={i.name}>
          <div className="flex justify-between text-sm">
            <span className="truncate">{i.name}</span>
            <span className="text-muted">{i.count}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-line">
            <div className="h-1.5 rounded-full bg-brand" style={{ width: `${(i.count / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
