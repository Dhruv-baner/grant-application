/** A random id this browser keeps for itself. It is not a login. It only decides whose unsaved demo copies show in the queue. */
const KEY = "margin:browser-id";
const VALID = /^[A-Za-z0-9_-]{16,40}$/;
let remembered: string | null = null;

function fresh(): string {
  const bytes = new Uint8Array(12);
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c?.getRandomValues) c.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  return "b" + Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function browserId(): string {
  try {
    const stored = globalThis.localStorage?.getItem(KEY);
    if (stored && VALID.test(stored)) return (remembered = stored);
    const id = remembered && VALID.test(remembered) ? remembered : fresh();
    globalThis.localStorage?.setItem(KEY, id);
    return (remembered = id);
  } catch {
    return (remembered = remembered && VALID.test(remembered) ? remembered : fresh());       // storage blocked: keep one id for this visit
  }
}

export const _forget = () => { remembered = null; };
