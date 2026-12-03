import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError, setUnauthorizedHandler, token } from "./api";
import type { User } from "./types";

interface AuthState { user: User | null; org: string; ready: boolean; login: (e: string, p: string) => Promise<void>; logout: () => void; canWrite: boolean }
const AuthCtx = createContext<AuthState>(null as never);
const USER_KEY = "terrascope.user";
const cache = {
  get: (): { user: User; org: string } | null => { try { return JSON.parse(localStorage.getItem(USER_KEY) ?? "null"); } catch { return null; } },
  set: (v: { user: User; org: string } | null) => { try { if (v) localStorage.setItem(USER_KEY, JSON.stringify(v)); else localStorage.removeItem(USER_KEY); } catch { /* sin almacenamiento */ } },
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState("");
  const [ready, setReady] = useState(false);
  const logout = useCallback(() => { token.clear(); cache.set(null); setUser(null); }, []);
  useEffect(() => {
    setUnauthorizedHandler(() => { cache.set(null); setUser(null); });
    if (!token.get()) { setReady(true); return; }
    api.get<{ user: User; organization: string }>("/auth/me")
      .then((r) => { setUser(r.user); setOrg(r.organization); cache.set({ user: r.user, org: r.organization }); })
      .catch((e: ApiError) => {
        // Sin conexión se mantiene la sesión guardada para poder capturar en campo.
        const c = cache.get();
        if (e.status === 0 && c) { setUser(c.user); setOrg(c.org); } else { token.clear(); cache.set(null); }
      })
      .finally(() => setReady(true));
  }, []);
  const login = async (email: string, password: string) => {
    const r = await api.post<{ token: string; user: User; organization: string }>("/auth/login", { email, password });
    token.set(r.token); setUser(r.user); setOrg(r.organization); cache.set({ user: r.user, org: r.organization });
  };
  return <AuthCtx.Provider value={{ user, org, ready, login, logout, canWrite: !!user && user.role !== "observador" }}>{children}</AuthCtx.Provider>;
}
export const useAuth = () => useContext(AuthCtx);

/** Ventana temporal global que filtran series, alertas y comparaciones. */
interface TimeState { from: string; to: string; setRange: (f: string, t: string) => void; inRange: (iso: string) => boolean }
const TimeCtx = createContext<TimeState>(null as never);
export function TimeProvider({ children }: { children: ReactNode }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const inRange = (iso: string) => {
    const d = iso.slice(0, 10);
    return (!from || d >= from) && (!to || d <= to);
  };
  return <TimeCtx.Provider value={{ from, to, setRange: (f, t) => { setFrom(f); setTo(t); }, inRange }}>{children}</TimeCtx.Provider>;
}
export const useTime = () => useContext(TimeCtx);

/** Contador para forzar recargas tras mutaciones (p. ej., alertas nuevas). */
const RefreshCtx = createContext<{ tick: number; bump: () => void }>({ tick: 0, bump: () => {} });
export function RefreshProvider({ children }: { children: ReactNode }) {
  const [tick, setTick] = useState(0);
  return <RefreshCtx.Provider value={{ tick, bump: () => setTick((t) => t + 1) }}>{children}</RefreshCtx.Provider>;
}
export const useRefresh = () => useContext(RefreshCtx);
