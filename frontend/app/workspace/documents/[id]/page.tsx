"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Archive, ArrowLeft, Eye, EyeOff, RefreshCw, Upload } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { DocumentContent, DocumentDetail } from "@/lib/types";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorNote,
  IndexingBadge,
  PublicationBadge,
  Thinking,
} from "@/components/ui";

const POLL_MS = 2000;

export default function DocumentAdminPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [article, setArticle] = useState("");
  const [preview, setPreview] = useState<DocumentContent | null>(null);

  const load = useCallback(() => {
    api.get<DocumentDetail>(`/documents/${id}`).then(setDoc).catch(() => setMissing(true));
  }, [id]);

  useEffect(load, [load]);

  // While a version is being processed, refresh its status every few seconds.
  const processing = doc?.versions.some((v) => v.indexing_status === "pending" || v.indexing_status === "processing");
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [processing, load]);

  // Articles: start the editor with the current text.
  useEffect(() => {
    if (doc?.kind === "article" && doc.active_version && !article) {
      api.get<DocumentContent>(`/documents/${id}/content`).then((c) => setArticle(c.text)).catch(() => {});
    }
  }, [doc, id, article]);

  async function run(action: () => Promise<DocumentDetail>) {
    setBusy(true);
    setError(null);
    try {
      setDoc(await action());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Algo deu errado.");
    } finally {
      setBusy(false);
    }
  }

  function upload(e: React.FormEvent) {
    e.preventDefault();
    const form = new FormData();
    if (doc?.kind === "article") form.append("content", article);
    else if (file) form.append("file", file);
    else return;
    run(() => api.post<DocumentDetail>(`/documents/${id}/versions`, form)).then(() => setFile(null));
  }

  if (missing) return <EmptyState title="Documento não encontrado" description="Ele pode ter sido removido." />;
  if (!doc) return <Thinking label="Carregando" />;

  return (
    <div className="mx-auto max-w-5xl">
      <Link href="/workspace/documents" className="mb-6 inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Base de conhecimento
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <PublicationBadge status={doc.publication_status} />
            <Badge>{doc.category.name}</Badge>
            <Badge>{doc.kind === "article" ? "Artigo" : "Arquivo"}</Badge>
            {doc.departments.length > 0 && <Badge tone="accent">Restrito: {doc.departments.map((d) => d.name).join(", ")}</Badge>}
          </div>
          <h1 className="mt-3 font-display text-3xl tracking-tight">{doc.title}</h1>
          {doc.description && <p className="mt-1 text-muted">{doc.description}</p>}
          <p className="mt-2 text-xs text-muted">
            Responsável: {doc.owner_name} · criado em {formatDate(doc.created_at)}
            {doc.published_at && ` · publicado em ${formatDate(doc.published_at)}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {doc.publication_status === "published" ? (
            <Button variant="secondary" disabled={busy} onClick={() => run(() => api.post(`/documents/${id}/unpublish`))}>
              <EyeOff className="h-4 w-4" aria-hidden /> Despublicar
            </Button>
          ) : (
            <Button disabled={busy || !doc.active_version} onClick={() => run(() => api.post(`/documents/${id}/publish`))}
              title={doc.active_version ? undefined : "Publique depois que uma versão for indexada"}>
              <Eye className="h-4 w-4" aria-hidden /> Publicar
            </Button>
          )}
          <Button variant="secondary" disabled={busy || !doc.versions.length || !!processing} onClick={() => run(() => api.post(`/documents/${id}/reindex`))}>
            <RefreshCw className="h-4 w-4" aria-hidden /> Reprocessar
          </Button>
          {doc.publication_status !== "archived" && (
            <Button variant="danger" disabled={busy} onClick={() => confirm("Arquivar este documento? Ele deixa de ser usado pela NORA.") && run(() => api.delete(`/documents/${id}`))}>
              <Archive className="h-4 w-4" aria-hidden /> Arquivar
            </Button>
          )}
        </div>
      </div>

      <div className="mt-4"><ErrorNote message={error} /></div>

      <div className="mt-6 grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <h2 className="font-medium">{doc.kind === "article" ? "Editar artigo" : "Nova versão"}</h2>
          <p className="mt-1 text-sm text-muted">
            A versão atual continua respondendo até a nova ser processada com sucesso. Se o
            processamento falhar, nada muda para os colaboradores.
          </p>
          <form onSubmit={upload} className="mt-4 space-y-3">
            {doc.kind === "article" ? (
              <>
                <label htmlFor="article" className="sr-only">Conteúdo do artigo (Markdown)</label>
                <textarea id="article" rows={12} value={article} onChange={(e) => setArticle(e.target.value)}
                  placeholder={"# Título\n\nEscreva em Markdown. Use ## para seções."}
                  className="w-full rounded-xl border border-line p-3 font-mono text-sm outline-none focus:border-brand" />
              </>
            ) : (
              <label className="flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed border-line bg-paper px-4 py-6 text-center text-sm hover:border-brand">
                <Upload className="h-5 w-5 text-muted" aria-hidden />
                {file ? <span className="font-medium">{file.name}</span> : <span>Escolha um arquivo PDF, DOCX, TXT ou MD (até 10 MB)</span>}
                <input type="file" accept=".pdf,.docx,.txt,.md" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
            )}
            <Button type="submit" disabled={busy || !!processing || (doc.kind === "article" ? !article.trim() : !file)} className="w-full">
              {processing ? "Processando versão…" : doc.kind === "article" ? "Salvar nova versão" : "Enviar e processar"}
            </Button>
          </form>
        </Card>

        <Card className="lg:col-span-3">
          <h2 className="font-medium">Histórico de versões</h2>
          {doc.versions.length === 0 ? (
            <p className="mt-3 text-sm text-muted">Ainda não há versões. Envie o primeiro arquivo.</p>
          ) : (
            <ol className="mt-3 space-y-2">
              {[...doc.versions].reverse().map((v) => (
                <li key={v.id} className="rounded-xl border border-line p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">v{v.version_number}</span>
                    <IndexingBadge status={v.indexing_status} />
                    {v.is_active && <Badge tone="brand">Em uso pela NORA</Badge>}
                    <span className="ml-auto text-xs text-muted">{formatDate(v.created_at)}</span>
                  </div>
                  <p className="mt-1 text-sm text-muted">
                    {v.original_filename}
                    {v.indexing_status === "indexed" && ` · ${v.chunk_count} trechos indexados`}
                  </p>
                  {v.error_message && <p className="mt-1 text-sm text-danger">{v.error_message}</p>}
                  {v.indexing_status === "indexed" && (
                    <button className="mt-1 text-sm text-brand hover:underline"
                      onClick={() => api.get<DocumentContent>(`/documents/${id}/content?version_id=${v.id}`).then(setPreview)}>
                      Visualizar texto
                    </button>
                  )}
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>

      {preview && (
        <Card className="mt-4">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">Texto extraído · v{preview.version_number}</h2>
            <Button variant="ghost" onClick={() => setPreview(null)}>Fechar</Button>
          </div>
          <pre className="mt-3 max-h-96 overflow-y-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{preview.text}</pre>
        </Card>
      )}
    </div>
  );
}
