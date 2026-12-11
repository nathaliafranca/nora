"use client";

import { useParams } from "next/navigation";
import { Chat } from "@/components/Chat";
import { useUser } from "@/lib/session";

export default function ConversationPage() {
  const { id } = useParams<{ id: string }>();
  // key: a different conversation starts a fresh Chat state.
  return <Chat key={id} user={useUser()} conversationId={id} />;
}
