// "What needs my attention?" - unread notifications + pending approvals,
// shared by the top-bar bell and the sidebar badge. Polls every 10 s.
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { NotificationItem } from "../api/types";

interface Attention {
  unread: number;
  pendingApprovals: number;
  items: NotificationItem[];
  refresh: () => void;
  markAllRead: () => void;
}

const Ctx = createContext<Attention | null>(null);

export function AttentionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState({ unread: 0, pendingApprovals: 0, items: [] as NotificationItem[] });

  const refresh = useCallback(() => {
    api.notifications()
      .then((n) => setState({ unread: n.unread, pendingApprovals: n.pending_approvals, items: n.items }))
      .catch(() => { /* server unreachable - keep the last known state */ });
  }, []);

  // Poll every 10 s, but only while the tab is visible; refresh at once when you come back.
  useEffect(() => {
    refresh();
    const t = setInterval(() => document.visibilityState === "visible" && refresh(), 10_000);
    const onVisible = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", onVisible); };
  }, [refresh]);

  const markAllRead = () => {
    api.readAllNotifications().then(refresh).catch(() => undefined);
  };

  return <Ctx.Provider value={{ ...state, refresh, markAllRead }}>{children}</Ctx.Provider>;
}

export function useAttention() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAttention must be used inside <AttentionProvider>");
  return ctx;
}
