"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import { Activity, FileText, Gauge, LogOut, MessageCircle, SearchCheck } from "lucide-react";
import { UserContext, logout, useSession } from "@/lib/session";
import { Logo, Thinking, cn } from "@/components/ui";

const NAV = [
  { href: "/workspace", label: "Visão geral", icon: Gauge, exact: true },
  { href: "/workspace/documents", label: "Base de conhecimento", icon: FileText },
  { href: "/workspace/review", label: "Curadoria de IA", icon: SearchCheck },
  { href: "/workspace/executions", label: "Logs de execução", icon: Activity },
];

function WorkspaceShell({ children }: { children: React.ReactNode }) {
  const user = useSession("admin");
  const pathname = usePathname();

  if (!user) {
    return (
      <main className="grid min-h-screen place-items-center">
        <Thinking label="Carregando" />
      </main>
    );
  }

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="border-b border-line bg-surface md:sticky md:top-0 md:h-screen md:w-64 md:shrink-0 md:border-b-0 md:border-r">
        <nav className="flex h-full flex-col p-4" aria-label="Workspace">
          <div className="mb-6 px-2">
            <Logo subtitle="Workspace · RH" />
          </div>
          <ul className="flex gap-1 overflow-x-auto md:flex-col">
            {NAV.map(({ href, label, icon: Icon, exact }) => {
              const active = exact ? pathname === href : pathname.startsWith(href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    className={cn(
                      "flex items-center gap-2 whitespace-nowrap rounded-xl px-3 py-2 text-sm hover:bg-line/50",
                      active && "bg-brand-soft font-medium text-brand-strong",
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden /> {label}
                  </Link>
                </li>
              );
            })}
            <li>
              <Link
                href="/assistant"
                className="flex items-center gap-2 whitespace-nowrap rounded-xl px-3 py-2 text-sm hover:bg-line/50"
              >
                <MessageCircle className="h-4 w-4" aria-hidden /> Abrir o Assistant
              </Link>
            </li>
          </ul>
          <div className="mt-auto hidden border-t border-line pt-4 md:block">
            <p className="px-3 text-sm font-medium">{user.name}</p>
            <p className="px-3 text-xs text-muted">{user.job_title ?? "RH"}</p>
            <button
              onClick={logout}
              className="mt-2 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm text-muted hover:bg-line/50 hover:text-ink"
            >
              <LogOut className="h-4 w-4" aria-hidden /> Sair
            </button>
          </div>
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-8 sm:px-8">
        <UserContext value={user}>{children}</UserContext>
      </main>
    </div>
  );
}

// URL hooks (usePathname/useParams) only have values at request time, so the whole area
// renders inside Suspense: Next.js prerenders the loading state and streams the rest.
export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense
      fallback={
        <main className="grid min-h-screen place-items-center">
          <Thinking label="Carregando" />
        </main>
      }
    >
      <WorkspaceShell>{children}</WorkspaceShell>
    </Suspense>
  );
}
