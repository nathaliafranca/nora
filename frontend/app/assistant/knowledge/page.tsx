"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { Category, DocumentSummary } from "@/lib/types";
import { Badge, EmptyState, PageHeader, Thinking, cn } from "@/components/ui";

const RECENT_DAYS = 30;

function KnowledgeCenter() {
  const params = useSearchParams();
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [category, setCategory] = useState<string | null>(params.get("categoria"));
  const [query, setQuery] = useState("");
  const [loadedAt, setLoadedAt] = useState(0); // "now", captured when the data arrives

  useEffect(() => {
    api
      .get<DocumentSummary[]>("/documents")
      .then((docs) => {
        setDocuments(docs);
        setLoadedAt(Date.now());
      })
      .catch(() => setDocuments([]));
    api.get<Category[]>("/categories").then(setCategories).catch(() => {});
  }, []);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (documents ?? []).filter(
      (d) =>
        (!category || d.category.slug === category) &&
        (!q || d.title.toLowerCase().includes(q) || d.description?.toLowerCase().includes(q)),
    );
  }, [documents, category, query]);

  const isRecent = (d: DocumentSummary) =>
    loadedAt - new Date(d.updated_at).getTime() < RECENT_DAYS * 24 * 3600 * 1000;

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <PageHeader
        title="Central de informações"
        description="Políticas e artigos publicados pelo RH que você pode consultar."
      />
      <div className="mb-4 flex items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-brand">
        <Search className="h-4 w-4 text-muted" aria-hidden />
        <label htmlFor="search" className="sr-only">Buscar documentos</label>
        <input
          id="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Buscar por título ou descrição"
          className="w-full bg-transparent py-2.5 outline-none"
        />
      </div>
      <div className="mb-6 flex flex-wrap gap-2">
        <button
          onClick={() => setCategory(null)}
          className={cn("rounded-full px-3 py-1.5 text-sm", !category ? "bg-ink text-paper" : "bg-surface border border-line")}
        >
          Todos
        </button>
        {categories.map((c) => (
          <button
            key={c.id}
            onClick={() => setCategory(c.slug)}
            className={cn(
              "rounded-full px-3 py-1.5 text-sm",
              category === c.slug ? "bg-ink text-paper" : "bg-surface border border-line",
            )}
          >
            {c.name}
          </button>
        ))}
      </div>

      {documents === null ? (
        <Thinking label="Carregando documentos" />
      ) : visible.length === 0 ? (
        <EmptyState
          title="Nada por aqui ainda"
          description="Não há documentos publicados neste tema. Pergunte à NORA ou fale com o RH."
        />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {visible.map((d) => (
            <li key={d.id}>
              <Link
                href={`/assistant/knowledge/${d.id}`}
                className="block h-full rounded-[var(--radius-card)] border border-line bg-surface p-5 transition-colors hover:border-brand"
              >
                <div className="flex items-center gap-2">
                  <Badge tone="brand">{d.category.name}</Badge>
                  {isRecent(d) && <Badge tone="accent">Atualizado recentemente</Badge>}
                </div>
                <h2 className="mt-3 font-display text-lg leading-snug">{d.title}</h2>
                {d.description && <p className="mt-1 text-sm text-muted">{d.description}</p>}
                <p className="mt-3 text-xs text-muted">
                  Versão {d.active_version?.version_number} · atualizado em {formatDate(d.updated_at)}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function KnowledgePage() {
  // useSearchParams needs a Suspense boundary (the URL is only known at request time).
  return (
    <Suspense fallback={<div className="p-8"><Thinking label="Carregando" /></div>}>
      <KnowledgeCenter />
    </Suspense>
  );
}
