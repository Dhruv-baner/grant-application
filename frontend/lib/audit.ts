import type { AuditEvent } from "./types";

export function auditLabel(e: AuditEvent): string {
  const d = e.detail as Record<string, unknown>;
  switch (e.action) {
    case "created": return "Enquiry created";
    case "draft_generated": return `Draft generated (version ${d.version}, ${d.source})`;
    case "draft_edited": return `Draft edited (version ${d.version})`;
    case "intake_updated": return `Intake updated, new draft (version ${d.version})`;
    case "exported": return `Exported as ${d.format === "pdf" ? "PDF" : "Word"} (version ${d.version}${d.review_notes ? ", review copy" : ""})`;
    case "ai_check": return `AI check of version ${d.version}: ${({ confirmed: "confirmed the rules", ai_override: "overrode the rules", rules_only: "could not be used, rules kept", gate: "not registered in Germany" } as Record<string, string>)[String(d.basis)] ?? d.basis}`;
    case "ai_rewrite": return `AI rewrite created version ${d.version}`;
    case "ai_translate": return `German version created by AI (version ${d.version})`;
    case "research_run": return `Company research run (${d.findings} findings, ${d.searches} searches)`;
    case "research_replay": return `Saved research example loaded (${d.findings} findings)`;
    case "research_decision": return `Research finding ${Number(d.finding) + 1} ${d.decision}`;
    case "low_eligibility_confirmed": return "Confirmed despite a low R&D check";
    case "status_changed": return d.reason ? `Reopened: ${d.reason}` : `Status changed to ${d.to}`;
    default: return e.action.replace(/_/g, " ");
  }
}
