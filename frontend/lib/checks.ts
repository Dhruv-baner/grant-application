"use client";
import { useCallback, useEffect, useState } from "react";

/** The ticks on the "before you send" list. They live in this browser, not in the database. */
export function useChecks(enquiryId: number) {
  const key = `grant:checks:${enquiryId}`;
  const [done, setDone] = useState<string[]>([]);
  useEffect(() => {
    try { setDone(JSON.parse(localStorage.getItem(key) ?? "[]")); } catch { setDone([]); }
  }, [key]);
  const toggle = useCallback((text: string) => {
    setDone((now) => {
      const next = now.includes(text) ? now.filter((t) => t !== text) : [...now, text];
      try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* the ticks just will not persist */ }
      return next;
    });
  }, [key]);
  return { done, toggle };
}
