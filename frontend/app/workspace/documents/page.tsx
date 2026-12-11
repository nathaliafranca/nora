"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Lock, Plus, Search } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { Category, Department, DocumentDetail, DocumentSummary, PublicationStatus } from "@/lib/types";
import {
  Button,
  Card,
  EmptyState,
  ErrorNote,
  IndexingBadge,
  PageHeader,
  PublicationBadge,
  Thinking,
} from "@/components/ui";

export default function DocumentsPage() {
  const router = useRouter();
  const [docs, setDocs] = useState<DocumentSummary[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<PublicationStatus | "">("");
  const [categoryId, setCategoryId] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    api.get<DocumentSummary[]>("/documents").then(setDocs).catch(() => setDocs([]));
    api.get<Category[]>("/categories").then(setCategories).catch(() => {});
    api.get<Department[]>("/departments").then(setDepartments).catch(() => {});
  }, []);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (docs ?? []).filter(
      (d) =>
        (!status || d.publication_status === status) &&
        (!categoryId || d.category.id === categoryId) &&
        (!q || d.title.toLowerCase().includes(q)),
    );
  }, [docs, query, status, categoryId]);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Base de conhecimento"
        description="Somente conteúdos publicados e indexados são usados pela NORA."
        action={
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Novo conteúdo
          </Button>
        }
      />

      {creating && (
        <NewDocument
          categories={categories}
          departments={departments}
          onCancel={() => setCreating(false)}
          onCreated={(id) => router.push(`/workspace/documents/${id}`)}
        />
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="flex min-w-60 flex-1 items-center gap-2 rounded-xl border border-line bg-surface px-3 focus-within:border-brand">
          <Search className="h-4 w-4 text-muted" aria-hidden />
          <label htmlFor="q" className="sr-only">Buscar</label>
          <input id="q" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Buscar por título" className="w-full bg-transparent py-2 outline-none" />
        </div>
        <label className="sr-only" htmlFor="status">Status</label>
        <select id="status" value={status} onChange={(e) => setStatus(e.target.value as PublicationStatus | "")} className="rounded-xl border border-line bg-surface px-3 py-2 text-sm">
          <option value="">Todos os status</option>
          <option value="published">Publicado</option>
          <option value="draft">Rascunho</option>
          <option value="archived">Arquivado</option>
        </select>
        <label className="sr-only" htmlFor="cat">Categoria</label>
        <select id="cat" value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="rounded-xl border border-line bg-surface px-3 py-2 text-sm">
          <option value="">Todas as categorias</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
      </div>

      {docs === null ? (
        <Thinking label="Carregando documentos" />
      ) : visible.length === 0 ? (
        <EmptyState
          title="Nenhum conteúdo encontrado"
          description="Crie um documento ou artigo para a NORA começar a responder sobre ele."
        />
      ) : (
        <div className="overflow-x-auto rounded-[var(--radius-card)] border border-line bg-surface">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-3 font-medium">Título</th>
                <th className="px-4 py-3 font-medium">Categoria</th>
                <th className="px-4 py-3 font-medium">Publicação</th>
                <th className="px-4 py-3 font-medium">Indexação</th>
                <th className="px-4 py-3 font-medium">Versão ativa</th>
                <th className="px-4 py-3 font-medium">Atualizado</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((d) => (
                <tr key={d.id} className="border-b border-line last:border-0 hover:bg-paper">
                  <td className="px-4 py-3">
                    <Link href={`/workspace/documents/${d.id}`} className="font-medium hover:text-brand">
                      {d.title}
                    </Link>
                    {d.departments.length > 0 && (
                      <span className="ml-2 inline-flex items-center gap-1 text-xs text-muted">
                        <Lock className="h-3 w-3" aria-hidden /> {d.departments.map((x) => x.name).join(", ")}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-muted">{d.category.name}</td>
                  <td className="px-4 py-3"><PublicationBadge status={d.publication_status} /></td>
                  <td className="px-4 py-3">
                    {d.latest_version ? <IndexingBadge status={d.latest_version.indexing_status} /> : <span className="text-muted">Sem arquivo</span>}
                  </td>
                  <td className="px-4 py-3 text-muted">{d.active_version ? `v${d.active_version.version_number}` : "—"}</td>
                  <td className="px-4 py-3 text-muted">{formatDate(d.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function NewDocument({
  categories,
  departments,
  onCancel,
  onCreated,
}: {
  categories: Category[];
  departments: Department[];
  onCancel: () => void;
  onCreated: (id: string) => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [kind, setKind] = useState<"file" | "article">("file");
  const [restricted, setRestricted] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const doc = await api.post<DocumentDetail>("/documents", {
        title,
        description: description || null,
        category_id: categoryId,
        kind,
        department_ids: restricted,
      });
      onCreated(doc.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível criar.");
      setPending(false);
    }
  }

  return (
    <Card className="mb-6">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label htmlFor="title" className="text-sm font-medium">Título</label>
          <input id="title" required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} className="mt-1 w-full rounded-xl border border-line px-3 py-2 outline-none focus:border-brand" />
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="desc" className="text-sm font-medium">Descrição (opcional)</label>
          <input id="desc" value={description} onChange={(e) => setDescription(e.target.value)} className="mt-1 w-full rounded-xl border border-line px-3 py-2 outline-none focus:border-brand" />
        </div>
        <div>
          <label htmlFor="category" className="text-sm font-medium">Categoria</label>
          <select id="category" required value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className="mt-1 w-full rounded-xl border border-line bg-surface px-3 py-2">
            <option value="" disabled>Escolha…</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </div>
        <fieldset>
          <legend className="text-sm font-medium">Tipo</legend>
          <div className="mt-2 flex gap-4 text-sm">
            <label className="flex items-center gap-2"><input type="radio" checked={kind === "file"} onChange={() => setKind("file")} /> Arquivo (PDF, DOCX, TXT, MD)</label>
            <label className="flex items-center gap-2"><input type="radio" checked={kind === "article"} onChange={() => setKind("article")} /> Artigo / FAQ</label>
          </div>
        </fieldset>
        <fieldset className="sm:col-span-2">
          <legend className="text-sm font-medium">Quem pode consultar</legend>
          <p className="text-xs text-muted">Sem seleção = todos os colaboradores.</p>
          <div className="mt-2 flex flex-wrap gap-3 text-sm">
            {departments.map((d) => (
              <label key={d.id} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={restricted.includes(d.id)}
                  onChange={(e) => setRestricted((r) => (e.target.checked ? [...r, d.id] : r.filter((x) => x !== d.id)))}
                />
                {d.name}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="sm:col-span-2"><ErrorNote message={error} /></div>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={pending}>{pending ? "Criando…" : "Criar e adicionar conteúdo"}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>Cancelar</Button>
        </div>
      </form>
    </Card>
  );
}
