"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./api";
import type { Role, User } from "./types";

/**
 * Loads the logged-in user. Redirects to /login when there is no session, and away from
 * areas the user's role cannot use. This is only UX: the backend checks every request.
 */
export function useSession(requiredRole?: Role) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    let active = true;
    api
      .get<User>("/auth/me")
      .then((me) => {
        if (!active) return;
        if (requiredRole === "admin" && me.role !== "admin") {
          router.replace("/assistant");
          return;
        }
        setUser(me);
      })
      .catch(() => router.replace("/login"));
    return () => {
      active = false;
    };
  }, [requiredRole, router]);

  return user;
}

export async function logout() {
  await api.post("/auth/logout");
  // Full reload on purpose: drops every piece of client state from the old session.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.href = "/login";
}

/** The logged-in user, provided by the area layouts (assistant/workspace) to their pages. */
export const UserContext = createContext<User | null>(null);

export function useUser(): User {
  const user = useContext(UserContext);
  if (!user) throw new Error("useUser must be used inside a layout that provides UserContext");
  return user;
}
