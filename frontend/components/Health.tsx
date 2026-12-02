"use client";
import { createContext, useContext, type ReactNode } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { Health } from "@/lib/types";

interface HealthState { health: Health | null; offline: boolean; loading: boolean }
export const HealthContext = createContext<HealthState>({ health: null, offline: false, loading: true });
const Ctx = HealthContext;

export function HealthProvider({ children }: { children: ReactNode }) {
  const { data, error, loading } = useLoad((s) => api.health(s), []);
  return <Ctx.Provider value={{ health: data, offline: !!error, loading }}>{children}</Ctx.Provider>;
}

export const useHealth = () => useContext(Ctx);
