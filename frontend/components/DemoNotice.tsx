import { Warning } from "./ui";

/** Shown on the hosted demo only, switched on by NEXT_PUBLIC_DEMO=true when the site is built. */
export function DemoNotice({ on = process.env.NEXT_PUBLIC_DEMO === "true" }: { on?: boolean }) {
  if (!on) return null;
  return (
    <div className="border-b border-line">
      <div className="mx-auto max-w-6xl px-6 py-2">
        <Warning label="Public demo">Anyone with this link can see everything here. Please do not enter real client data. The AI actions have a daily limit.</Warning>
      </div>
    </div>
  );
}
