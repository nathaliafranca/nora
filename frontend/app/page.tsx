"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { Thinking } from "@/components/ui";

// Entry point: HR goes to the Workspace, everyone else to the Assistant.
export default function Home() {
  const router = useRouter();
  useEffect(() => {
    api
      .get<User>("/auth/me")
      .then((me) => router.replace(me.role === "admin" ? "/workspace" : "/assistant"))
      .catch(() => router.replace("/login"));
  }, [router]);
  return (
    <main className="grid min-h-screen place-items-center">
      <Thinking label="Carregando" />
    </main>
  );
}
