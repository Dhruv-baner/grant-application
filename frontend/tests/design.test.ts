/* The look is a rule set, so it is checked like one. If any of these fail, a tell of generated design has come back. */
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import config from "../tailwind.config";

const ROOT = path.resolve(__dirname, "..");
const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((f) => {
    const p = path.join(dir, f);
    return statSync(p).isDirectory() ? (f === "node_modules" || f === ".next" ? [] : walk(p)) : [p];
  });
const SRC = ["app", "components", "lib"].flatMap((d) => walk(path.join(ROOT, d))).filter((p) => /\.(tsx?|css)$/.test(p));
const CODE = SRC.filter((p) => /\.tsx?$/.test(p));
const text = (p: string) => readFileSync(p, "utf8");
const rel = (p: string) => path.relative(ROOT, p);
const offenders = (files: string[], re: RegExp) => files.filter((p) => re.test(text(p))).map(rel);

describe("nothing that reads as generated", () => {
  it("has no italics anywhere", () => expect(offenders(SRC, /\bitalic\b|font-style|<i>|<em>/)).toEqual([]));
  it("has no em dashes, en dashes or middle dots in any text", () => expect(offenders(SRC, /[\u2013\u2014\u00b7]/)).toEqual([]));
  it("has no shadows, gradients or blur", () => expect(offenders(SRC, /shadow|gradient|blur|backdrop/)).toEqual([]));
  it("has no emoji", () => expect(offenders(SRC, /\p{Extended_Pictographic}/u)).toEqual([]));
  it("has no animation or decorative transitions", () => expect(offenders(CODE, /\banimate-|\btransition\b|\bduration-/)).toEqual([]));
  it("has no all-caps labels or letter spacing", () => expect(offenders(CODE, /\buppercase\b|\btracking-/)).toEqual([]));
  it("has no arrows appended to links or buttons", () => expect(offenders(CODE, /[\u2192\u2190\u279c]|&rarr;/)).toEqual([]));
});

describe("shape", () => {
  it("is square except for two pixels on controls", () => {
    expect(offenders(SRC, /\brounded(?!-sm\b)(-[a-z0-9]+)?\b/)).toEqual([]);
    expect(config.theme?.borderRadius).toEqual({ none: "0", DEFAULT: "0", sm: "2px" });
  });
  it("has no side borders drawn as accents", () => expect(offenders(CODE, /\bborder-[lrx]\b|\bborder-[lr]-/)).toEqual([]));
  it("has no tinted backgrounds, so no coloured banners", () => {
    const allowed = /\bbg-(white|accent|transparent)\b/;
    const bad = CODE.filter((p) => (text(p).match(/\bbg-[a-z\-\[\]#0-9\/]+/g) ?? []).some((c) => !allowed.test(c)));
    expect(bad.map(rel)).toEqual([]);
  });
  it("has no pills or circles", () => expect(offenders(SRC, /rounded-full|rounded-\[/)).toEqual([]));
});

describe("colour", () => {
  const hex = (s: string) => new Set((s.match(/#[0-9a-fA-F]{6}\b/g) ?? []).map((h) => h.toUpperCase()));
  it("uses at most eight colours in total", () => {
    const all = new Set<string>();
    for (const f of ["tailwind.config.ts", "app/globals.css"]) hex(text(path.join(ROOT, f))).forEach((h) => all.add(h));
    expect(all.size).toBeLessThanOrEqual(8);
  });
  it("keeps every colour in the config and the stylesheet, never in a component", () => {
    expect(offenders(CODE, /#[0-9a-fA-F]{6}\b|\brgb\(|\bhsl\(/)).toEqual([]);
    expect(Object.keys(config.theme!.colors as object).sort()).toEqual(["accent", "bad", "caution", "ink", "line", "mark", "muted", "transparent", "white"].sort());
  });
  it("has exactly one accent and no other brand colour classes", () => {
    expect(offenders(CODE, /\b(text|bg|border|ring|accent)-(blue|indigo|violet|purple|pink|rose|red|orange|amber|yellow|green|emerald|teal|cyan|sky|slate|gray|zinc|neutral|stone)/)).toEqual([]);
  });
});

describe("type", () => {
  it("has six sizes, the largest only for the credit figure, and three weights", () => {
    expect(Object.keys(config.theme!.fontSize as object)).toEqual(["xs", "sm", "base", "lg", "xl", "hero"]);
    expect(Object.keys(config.theme!.fontWeight as object)).toEqual(["normal", "medium", "semibold"]);
    expect(offenders(CODE, /\btext-(2xl|3xl|4xl|5xl|6xl|7xl|8xl|9xl)\b|\btext-\[|\bfont-(bold|light|thin|extrabold|black|extralight)\b/)).toEqual([]);
    const withHero = CODE.filter((p) => /\btext-hero\b/.test(text(p))).map(rel).sort();
    expect(withHero).toEqual(["components/CreditHero.tsx", "components/Pipeline.tsx"]);
  });
  it("uses two families: a serif for headings, the draft and the big figure, and a sans for everything you click", () => {
    expect(text(path.join(ROOT, "app/layout.tsx")).match(/@fontsource[^"]*/g)).toEqual([
      "@fontsource/ibm-plex-sans/400.css", "@fontsource/ibm-plex-sans/500.css", "@fontsource/ibm-plex-sans/600.css",
      "@fontsource/newsreader/400.css", "@fontsource/newsreader/500.css", "@fontsource/newsreader/600.css"]);
    expect(Object.keys((config.theme!.extend as { fontFamily: object }).fontFamily)).toEqual(["sans", "serif"]);
    expect(offenders(CODE, /\bfont-mono\b|font-family/)).toEqual([]);
  });
  it("keeps the serif off controls, labels and tables", () => {
    const serifOnControls = CODE.filter((p) => /<(button|input|select|textarea|th)\b[^>]*font-serif/.test(text(p))).map(rel);
    expect(serifOnControls).toEqual([]);
  });
});

describe("the accent is for money and links", () => {
  it("appears as text colour only in files that show an amount or a link", () => {
    const allowed = ["components/CreditHero.tsx", "components/Pipeline.tsx", "components/WhatIf.tsx", "components/QueueList.tsx",
                     "components/ResearchPanel.tsx", "components/SchemesPanel.tsx"];
    const using = CODE.filter((p) => /\btext-accent\b/.test(text(p))).map(rel);
    expect(using.filter((f) => !allowed.includes(f))).toEqual([]);
  });
  it("is never the colour of a status word", () => {
    expect(offenders(CODE, /(RATING|VERDICT|STATUS|BASIS)[A-Z_]*\s*[:=][^;]*text-accent/)).toEqual([]);
  });
});

describe("spacing", () => {
  it("uses only 4, 8, 16, 24, 40 and 64 pixels", () => {
    const re = /(?<![\w-])-?(?:p|px|py|pt|pb|pl|pr|m|mx|my|mt|mb|ml|mr|gap|gap-x|gap-y|space-x|space-y)-(\d+(?:\.\d+)?)(?![\w.])/g;
    const allowed = new Set(["0", "1", "2", "4", "6", "10", "16"]);
    const bad: string[] = [];
    for (const p of CODE) for (const m of text(p).matchAll(re)) if (!allowed.has(m[1])) bad.push(`${rel(p)}: ${m[0]}`);
    expect(bad).toEqual([]);
  });
});

describe("how things are said", () => {
  it("has no marketing words or exclamation marks in anything shown", () => {
    expect(offenders(CODE, /Supercharge|seamless|magic|AI-powered|Let['\u2019]s |[a-z]!(?=["'`<])/i)).toEqual([]);
  });
  it("has no sparkle or chat styling for the AI", () => expect(offenders(CODE, /sparkle|wand|chat-bubble|lucide/i)).toEqual([]));
});
