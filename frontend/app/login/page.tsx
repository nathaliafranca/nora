"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { Button, ErrorNote, Logo } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setPending(true);
    setError(null);
    try {
      const user = await api.post<User>("/auth/login", { email, password });
      router.replace(user.role === "admin" ? "/workspace" : "/assistant");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível entrar.");
      setPending(false);
    }
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-brand p-12 text-paper lg:flex">
        <div className="[&_span]:text-paper">
          <Logo />
        </div>
        <div>
          <p className="font-display text-5xl leading-tight">Making work more human.</p>
          <p className="mt-4 max-w-md text-paper/80">
            Respostas sobre benefícios, férias, políticas e procedimentos, sempre com a fonte
            oficial ao lado.
          </p>
        </div>
        <p className="text-sm text-paper/60">
          Network of Organizational Resources &amp; Assistance
        </p>
      </section>

      <section className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div>
            <h1 className="font-display text-3xl tracking-tight">Entrar</h1>
            <p className="mt-1 text-sm text-muted">Use seu e-mail corporativo.</p>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="email" className="text-sm font-medium">
              E-mail
            </label>
            <input
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-line bg-surface px-3 py-2.5 outline-none focus:border-brand"
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="password" className="text-sm font-medium">
              Senha
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-line bg-surface px-3 py-2.5 outline-none focus:border-brand"
            />
          </div>
          <ErrorNote message={error} />
          <Button type="submit" disabled={pending} className="w-full py-2.5">
            {pending ? "Entrando…" : "Entrar"}
          </Button>
          <p className="text-center text-xs text-muted">
            Ambiente de demonstração com empresa e dados fictícios.
          </p>
        </form>
      </section>
    </main>
  );
}
