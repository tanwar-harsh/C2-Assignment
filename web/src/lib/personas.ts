// Safe to import from client code: names and labels only, never keys.
export const PERSONAS = ["hr", "finance", "general", "revoked", "none"] as const;
export type Persona = (typeof PERSONAS)[number];

export const PERSONA_LABELS: Record<Persona, { label: string; hint: string }> = {
  hr: { label: "HR", hint: "HR and company-wide documents" },
  finance: { label: "Finance", hint: "Finance and company-wide documents" },
  general: { label: "General", hint: "Company-wide documents only" },
  revoked: { label: "Revoked key", hint: "A key that has been revoked" },
  none: { label: "No key", hint: "Request sent without X-API-Key" },
};

export function isPersona(v: unknown): v is Persona {
  return typeof v === "string" && (PERSONAS as readonly string[]).includes(v);
}

export interface Citation {
  doc_id: string;
  title: string;
  version: string;
  section_id: string;
  section_title: string;
}

export interface SourceItem {
  doc_id: string;
  title: string;
  team: string;
  version: string;
  date: string;
}

export interface AuditEntry {
  ts?: string;
  interface?: string;
  tool?: string;
  team?: string | null;
  outcome?: string;
  query?: string | null;
  request_id?: string;
  doc_ids?: string[];
  latency_ms?: number;
}
