"use client";

import { Chat } from "@/components/Chat";
import { useUser } from "@/lib/session";

export default function AssistantHome() {
  return <Chat user={useUser()} />;
}
