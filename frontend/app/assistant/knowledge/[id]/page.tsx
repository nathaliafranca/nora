"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Download } from "lucide-react";
import { api, formatDate } from "@/lib/api";
import type { DocumentContent, DocumentDetail } from "@/lib/types";
import { Badge, EmptyState, Thinking } from "@/components/ui";

export default function DocumentPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [content, setContent] = useState<DocumentContent | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    Promise.all([
      api.get<DocumentDetail>(`/documents/${id}`),
      api.get<DocumentContent>(`/documents/${id}/content`),
    ])
      .then(([d, c]) => {
        setDoc(d);
        setContent(c);
      })
      .catch(() => setMissing(true));
  }, [id]);

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <Link href="/assistant/knowledge" className="mb-6 inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Central de informações
      </Link>
      {missing ? (
        <EmptyState
          title="Documento indisponível"
          description="Ele não existe, não está publicado ou não está disponível para o seu perfil."
        />
      ) : !doc || !content ? (
        <Thinking label="Carregando documento" />
      ) : (
        <article>
          <Badge tone="brand">{doc.category.name}</Badge>
          <h1 className="mt-3 font-display text-4xl tracking-tight">{doc.title}</h1>
          <p className="mt-2 text-sm text-muted">
            Versão {content.version_number} · atualizado em {formatDate(doc.updated_at)}
          </p>
          <a
            href={`/api/v1/documents/${doc.id}/file`}
            className="mt-4 inline-flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2 text-sm hover:border-brand"
          >
            <Download className="h-4 w-4" aria-hidden /> Baixar arquivo original
          </a>
          <div className="mt-8 whitespace-pre-wrap rounded-[var(--radius-card)] border border-line bg-surface p-6 leading-relaxed">
            {content.text}
          </div>
        </article>
      )}
    </div>
  );
}
