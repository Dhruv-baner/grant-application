"use client";
import { useEffect, useState } from "react";

/** True after the first client render. Used so date-dependent defaults never cause a hydration mismatch. */
export function useMounted(): boolean {
  const [m, setM] = useState(false);
  useEffect(() => setM(true), []);
  return m;
}
