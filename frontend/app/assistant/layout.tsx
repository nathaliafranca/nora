"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { BookOpen, LayoutDashboard, LogOut, Menu, MessageSquarePlus, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import { UserContext, logout, useSession } from "@/lib/session";
import type { Conversation } from "@/lib/types";
import { CONVERSATIONS_CHANGED } from "@/components/Chat";
import { Logo, Thinking, cn } from "@/components/ui";

function AssistantShell({ children }: { children: React.ReactNode }) {
  const user = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);

  const load = useCallback(() => {
    api.get<Conversation[]>("/conversations").then(setConversations).catch(() => {});
  }, []);

  useEffect(() => {
    if (!user) return;
    load();
    window.addEventListener(CONVERSATIONS_CHANGED, load);
    return () => window.removeEventListener(CONVERSATIONS_CHANGED, load);
  }, [user, load]);

  async function remove(id: string) {
    if (!confirm("Excluir esta conversa? Essa ação não pode ser desfeita.")) return;
    await api.delete(`/conversations/${id}`);
    load();
    if (pathname.includes(id)) router.push("/assistant");
  }

  if (!user) {
    return (
      <main className="grid min-h-screen place-items-center">
        <Thinking label="Carregando" />
      </main>
    );
  }

  const nav = (
    <nav className="flex h-full flex-col gap-1 p-4" aria-label="Assistente">
      <div className="mb-6 px-2">
        <Logo subtitle="Assistant" />
      </div>
      <Link
        href="/assistant"
        onClick={() => setMenuOpen(false)}
        className="mb-2 flex items-center gap-2 rounded-xl bg-brand px-3 py-2.5 text-sm font-medium text-white hover:bg-brand-strong"
      >
        <MessageSquarePlus className="h-4 w-4" aria-hidden /> Nova conversa
      </Link>
      <Link
        href="/assistant/knowledge"
        onClick={() => setMenuOpen(false)}
        className={cn(
          "flex items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-line/50",
          pathname.startsWith("/assistant/knowledge") && "bg-line/60 font-medium",
        )}
      >
        <BookOpen className="h-4 w-4" aria-hidden /> Central de informações
      </Link>
      {user.role === "admin" && (
        <Link href="/workspace" className="flex items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-line/50">
          <LayoutDashboard className="h-4 w-4" aria-hidden /> Workspace do RH
        </Link>
      )}

      <p className="mt-6 px-3 text-xs font-medium uppercase tracking-wide text-muted">Histórico</p>
      <ul className="mt-1 flex-1 space-y-0.5 overflow-y-auto">
        {conversations.length === 0 && (
          <li className="px-3 py-2 text-sm text-muted">Suas conversas aparecem aqui.</li>
        )}
        {conversations.map((c) => (
          <li key={c.id} className="group flex items-center">
            <Link
              href={`/assistant/c/${c.id}`}
              onClick={() => setMenuOpen(false)}
              className={cn(
                "flex-1 truncate rounded-xl px-3 py-2 text-sm hover:bg-line/50",
                pathname === `/assistant/c/${c.id}` && "bg-line/60 font-medium",
              )}
            >
              {c.title}
            </Link>
            <button
              onClick={() => remove(c.id)}
              aria-label={`Excluir conversa: ${c.title}`}
              className="rounded-lg p-1.5 text-muted opacity-0 hover:text-danger focus:opacity-100 group-hover:opacity-100"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </li>
        ))}
      </ul>

      <div className="mt-4 border-t border-line pt-4">
        <p className="px-3 text-sm font-medium">{user.name}</p>
        <p className="px-3 text-xs text-muted">{user.department?.name ?? user.email}</p>
        <button
          onClick={logout}
          className="mt-2 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-muted hover:bg-line/50 hover:text-ink"
        >
          <LogOut className="h-4 w-4" aria-hidden /> Sair
        </button>
      </div>
    </nav>
  );

  return (
    <div className="flex h-screen">
      <aside className="hidden w-72 shrink-0 border-r border-line bg-surface/70 md:block">{nav}</aside>
      {menuOpen && (
        <div className="fixed inset-0 z-40 bg-ink/30 md:hidden" onClick={() => setMenuOpen(false)}>
          <aside className="h-full w-72 bg-surface" onClick={(e) => e.stopPropagation()}>
            {nav}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-line px-4 py-3 md:hidden">
          <Logo />
          <button onClick={() => setMenuOpen((o) => !o)} aria-label="Abrir menu" className="rounded-lg p-2">
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </header>
        <main className="min-h-0 flex-1">
          <UserContext value={user}>{children}</UserContext>
        </main>
      </div>
    </div>
  );
}

// URL hooks (usePathname/useParams) only have values at request time, so the whole area
// renders inside Suspense: Next.js prerenders the loading state and streams the rest.
export default function AssistantLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <main className="grid min-h-screen place-items-center">
          <Thinking label="Carregando" />
        </main>
      }
    >
      <AssistantShell>{children}</AssistantShell>
    </Suspense>
  );
}
