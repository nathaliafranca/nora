"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowUp, BookOpen, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type {
  AssistantConfig,
  Category,
  ChatResponse,
  ConversationDetail,
  Message,
  User,
} from "@/lib/types";
import { Answer } from "./Answer";
import { ErrorNote, Thinking } from "./ui";

export const CONVERSATIONS_CHANGED = "nora:conversations-changed";

export function Chat({ user, conversationId }: { user: User; conversationId?: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [currentId, setCurrentId] = useState<string | undefined>(conversationId);
  const [config, setConfig] = useState<AssistantConfig | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const localIds = useRef(0);

  useEffect(() => {
    api.get<AssistantConfig>("/assistant/config").then(setConfig).catch(() => {});
    api.get<Category[]>("/categories").then(setCategories).catch(() => {});
  }, []);

  useEffect(() => {
    if (!conversationId) return;
    api
      .get<ConversationDetail>(`/conversations/${conversationId}`)
      .then((c) => setMessages(c.messages))
      .catch(() => setError("Não encontramos essa conversa."));
  }, [conversationId]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, pending]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || pending) return;
    setError(null);
    setInput("");
    const optimistic: Message = {
      id: `local-${++localIds.current}`,
      role: "user",
      content: question,
      status: null,
      citations: [],
      rating: null,
      hr_contact: null,
      created_at: "",
    };
    setMessages((m) => [...m, optimistic]);
    setPending(true);
    try {
      const res = await api.post<ChatResponse>("/chat", {
        message: question,
        conversation_id: currentId ?? null,
      });
      setMessages((m) => [
        ...m,
        {
          id: res.message_id,
          role: "assistant",
          content: res.answer,
          status: res.status,
          citations: res.citations,
          rating: null,
          hr_contact: res.hr_contact,
          created_at: "",
        },
      ]);
      if (!currentId) {
        setCurrentId(res.conversation_id);
        // Update the address bar without reloading, so this conversation can be revisited.
        window.history.replaceState(null, "", `/assistant/c/${res.conversation_id}`);
      }
      window.dispatchEvent(new Event(CONVERSATIONS_CHANGED));
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== optimistic.id));
      setInput(question);
      setError(e instanceof Error ? e.message : "Não foi possível enviar.");
    } finally {
      setPending(false);
    }
  }

  const firstName = user.name.split(" ")[0];
  const isEmpty = messages.length === 0 && !conversationId;

  return (
    <div className="mx-auto flex h-full w-full max-w-3xl flex-col">
      <div className="flex-1 overflow-y-auto px-4 pb-4 pt-8 sm:px-6">
        {isEmpty ? (
          <div className="mt-6 sm:mt-14">
            <p className="flex items-center gap-2 text-sm text-brand">
              <Sparkles className="h-4 w-4" aria-hidden /> NORA · {config?.company_name ?? "sua empresa"}
            </p>
            <h1 className="mt-2 font-display text-4xl leading-tight tracking-tight sm:text-5xl">
              {config?.welcome_message ?? `Olá, ${firstName}! Como posso te ajudar hoje?`}
            </h1>
            <p className="mt-3 max-w-xl text-muted">
              Respondo com base nos documentos oficiais do RH e sempre mostro de onde veio cada
              informação.
            </p>

            {config && config.suggested_questions.length > 0 && (
              <div className="mt-8">
                <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Perguntas frequentes</p>
                <div className="flex flex-wrap gap-2">
                  {config.suggested_questions.map((q) => (
                    <button
                      key={q}
                      onClick={() => send(q)}
                      className="rounded-full border border-line bg-surface px-4 py-2 text-left text-sm hover:border-brand hover:text-brand"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {categories.length > 0 && (
              <div className="mt-8">
                <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Explore por tema</p>
                <div className="flex flex-wrap gap-2">
                  {categories.map((c) => (
                    <Link
                      key={c.id}
                      href={`/assistant/knowledge?categoria=${c.slug}`}
                      className="inline-flex items-center gap-1.5 rounded-full bg-brand-soft px-3 py-1.5 text-sm text-brand-strong hover:bg-brand hover:text-white"
                    >
                      <BookOpen className="h-3.5 w-3.5" aria-hidden />
                      {c.name}
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <ol className="space-y-6" aria-label="Conversa">
            {messages.map((m) =>
              m.role === "user" ? (
                <li key={m.id} className="flex justify-end">
                  <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-white">
                    {m.content}
                  </p>
                </li>
              ) : (
                <li key={m.id} className="rounded-2xl rounded-bl-md border border-line bg-surface p-4">
                  <Answer
                    messageId={m.id}
                    content={m.content}
                    status={m.status}
                    citations={m.citations}
                    hrContact={m.hr_contact}
                    initialRating={m.rating}
                  />
                </li>
              ),
            )}
            {pending && (
              <li className="rounded-2xl border border-line bg-surface p-4">
                <Thinking />
              </li>
            )}
          </ol>
        )}
        <div ref={bottom} />
      </div>

      <div className="sticky bottom-0 bg-gradient-to-t from-paper via-paper to-transparent px-4 pb-5 pt-3 sm:px-6">
        <ErrorNote message={error} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
          className="mt-2 flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 shadow-sm focus-within:border-brand"
        >
          <label htmlFor="question" className="sr-only">
            Sua pergunta
          </label>
          <textarea
            id="question"
            rows={1}
            value={input}
            maxLength={1000}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            placeholder="Pergunte sobre benefícios, férias, reembolso…"
            className="max-h-40 flex-1 resize-none bg-transparent px-2 py-2 outline-none placeholder:text-muted"
          />
          <button
            type="submit"
            disabled={pending || !input.trim()}
            aria-label="Enviar pergunta"
            className="rounded-xl bg-brand p-2.5 text-white hover:bg-brand-strong disabled:opacity-40"
          >
            <ArrowUp className="h-5 w-5" />
          </button>
        </form>
        <p className="mt-2 text-center text-xs text-muted">
          A NORA informa; decisões e aprovações continuam com o RH e com seu gestor.
        </p>
      </div>
    </div>
  );
}
