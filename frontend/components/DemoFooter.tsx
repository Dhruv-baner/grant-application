/** A quiet line at the foot of every page on the hosted demo, switched on by NEXT_PUBLIC_DEMO=true when the site is built. */
export function DemoFooter({ on = process.env.NEXT_PUBLIC_DEMO === "true" }: { on?: boolean }) {
  if (!on) return null;
  return (
    <footer className="border-t border-line">
      <p className="mx-auto max-w-7xl px-6 py-4 text-xs text-muted">Demo with sample data. Anyone with this link can see what is entered here, so please use made-up details only.</p>
    </footer>
  );
}
