import type { EligibilityResult } from "./types";

export interface ParsedError {
  message: string;
  messages: string[];
  code?: string;
  eligibility?: EligibilityResult;
}

const FIELD_NAMES: Record<string, string> = {
  company_name: "Company name", company_description: "Company description", employees: "Employees",
  annual_revenue: "Annual revenue", registered_in_germany: "Registered in Germany", project_title: "Project title",
  problem: "Problem", uncertainty: "Technical uncertainty", novelty: "What is new", approach: "Approach",
  project_start_year: "Project start year", team_headcount: "People on the project",
  time_share_percent: "Time share", years: "Claim years", year: "Year", personnel: "Personnel costs",
  contractors: "Contractor costs", depreciation: "Depreciation",
};

export function friendlyField(loc: unknown[]): string {
  const parts = loc.filter((p) => p !== "body" && p !== "intake" && p !== "company");
  return parts.map((p, i) => {
    if (typeof p === "number") return `row ${p + 1}`;
    const name = FIELD_NAMES[String(p)] ?? String(p).replace(/_/g, " ");
    return i === 0 ? name : name.toLowerCase();
  }).join(", ");
}

function cleanMsg(msg: string): string {
  return msg
    .replace(/^Value error, /, "")
    .replace(/^Field required$/, "This is required")
    .replace(/^Input should be greater than or equal to (\d+)$/, "Must be $1 or more")
    .replace(/^Input should be greater than (\d+)$/, "Must be more than $1")
    .replace(/^Input should be less than or equal to (\d+)$/, "Must be $1 or less")
    .replace(/^String should have at most (\d+) characters$/, "Too long, at most $1 characters")
    .replace(/^Extra inputs are not permitted$/, "Not a known field");
}

/** Turns whatever the backend sent as `detail` into messages a person can read. */
export function parseDetail(detail: unknown): ParsedError {
  if (typeof detail === "string") return { message: detail, messages: [detail] };
  if (Array.isArray(detail)) {
    const messages = detail.map((d) => {
      const item = d as { loc?: unknown[]; msg?: string };
      const where = item.loc ? friendlyField(item.loc) : "";
      const msg = cleanMsg(item.msg ?? "Invalid value");
      return where ? `${where}: ${msg}` : msg;
    });
    return { message: messages[0] ?? "The input is not valid.", messages };
  }
  if (detail && typeof detail === "object") {
    const d = detail as { code?: string; message?: string; eligibility?: EligibilityResult; reasons?: string[] };
    const message = d.message ?? "Something went wrong.";
    return { message, messages: [message, ...(d.reasons ?? [])], code: d.code, eligibility: d.eligibility };
  }
  return { message: "Something went wrong.", messages: ["Something went wrong."] };
}
