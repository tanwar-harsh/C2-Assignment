import "server-only";
import { readFile } from "node:fs/promises";
import type { AuditEntry, Persona, SourceItem } from "./personas";

const KEY_VARS: Record<Exclude<Persona, "none">, string> = {
  hr: "HR_KEY",
  finance: "FINANCE_KEY",
  general: "GENERAL_KEY",
  revoked: "REVOKED_KEY",
};

export const apiUrl = () => (process.env.SKA_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const keysPath = () => process.env.SKA_TEST_KEYS_PATH ?? "../var/secrets/test_keys.env";
const auditPath = () => process.env.SKA_AUDIT_LOG_PATH ?? "../var/log/audit.jsonl";

export function parseEnvFile(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq < 1) continue;
    let val = line.slice(eq + 1).trim();
    if (/^(["']).*\1$/.test(val)) val = val.slice(1, -1);
    out[line.slice(0, eq).trim().replace(/^export\s+/, "")] = val;
  }
  return out;
}

/** Returns the persona's key, or undefined for "none" / missing entry. Server-side only. */
export async function keyFor(persona: Persona): Promise<string | undefined> {
  if (persona === "none") return undefined;
  const env = parseEnvFile(await readFile(/*turbopackIgnore: true*/ keysPath(), "utf8"));
  return env[KEY_VARS[persona]];
}

async function authHeaders(persona: Persona, extra: Record<string, string> = {}) {
  const headers: Record<string, string> = { ...extra };
  const key = await keyFor(persona);
  if (key) headers["X-API-Key"] = key;
  return headers;
}

function upstreamDown(err: unknown): Response {
  void err; // never echo internals
  return Response.json(
    { error: "unavailable", message: "The assistant API could not be reached." },
    { status: 502 },
  );
}

async function relay(res: Response): Promise<Response> {
  const text = await res.text();
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    body = { error: "bad_gateway", message: "Unexpected response from the API." };
  }
  return Response.json(body, { status: res.status });
}

export async function proxyAsk(persona: Persona, question: string): Promise<Response> {
  try {
    const res = await fetch(`${apiUrl()}/ask`, {
      method: "POST",
      headers: await authHeaders(persona, { "Content-Type": "application/json" }),
      body: JSON.stringify({ question }),
      cache: "no-store",
    });
    return await relay(res);
  } catch (err) {
    return upstreamDown(err);
  }
}

export async function proxySources(persona: Persona): Promise<Response> {
  try {
    const res = await fetch(`${apiUrl()}/mcp/`, {
      method: "POST",
      headers: await authHeaders(persona, {
        Accept: "application/json, text/event-stream",
        "Content-Type": "application/json",
      }),
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "tools/call",
        params: { name: "list_sources", arguments: {} },
      }),
      cache: "no-store",
    });
    if (res.status !== 200) return await relay(res);
    const text = await res.text();
    const rpc = parseRpc(text);
    const result = rpc?.result;
    if (!result || result.isError) {
      return Response.json(
        { error: "tool_error", message: "list_sources failed." },
        { status: 502 },
      );
    }
    let payload: unknown = result.structuredContent;
    if (payload == null) payload = JSON.parse(result.content?.[0]?.text ?? "[]");
    if (payload && typeof payload === "object" && !Array.isArray(payload) && "result" in payload) {
      payload = (payload as { result: unknown }).result;
    }
    return Response.json(payload as SourceItem[]);
  } catch (err) {
    return upstreamDown(err);
  }
}

type RpcResult = {
  result?: {
    isError?: boolean;
    structuredContent?: unknown;
    content?: { text?: string }[];
  };
};

/** Parses a JSON body or an SSE stream ("data: {...}") carrying one JSON-RPC response. */
export function parseRpc(text: string): RpcResult | null {
  const trimmed = text.trim();
  try {
    return JSON.parse(trimmed);
  } catch {
    /* fall through to SSE */
  }
  for (const line of trimmed.split(/\r?\n/)) {
    if (line.startsWith("data:")) {
      try {
        return JSON.parse(line.slice(5).trim());
      } catch {
        /* keep looking */
      }
    }
  }
  return null;
}

const AUDIT_FIELDS = [
  "ts", "request_id", "interface", "tool", "query", "outcome", "team", "doc_ids", "latency_ms",
] as const;

/** Parses JSONL, skipping malformed lines; keeps only already-logged, non-secret fields. */
export function parseAudit(text: string, limit: number): AuditEntry[] {
  const entries: AuditEntry[] = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    try {
      const obj = JSON.parse(line);
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) continue;
      const entry: Record<string, unknown> = {};
      for (const f of AUDIT_FIELDS) if (f in obj) entry[f] = obj[f];
      entries.push(entry as AuditEntry);
    } catch {
      /* skip malformed */
    }
  }
  return entries.slice(-limit).reverse();
}

export async function readAudit(limit: number): Promise<AuditEntry[]> {
  try {
    return parseAudit(await readFile(/*turbopackIgnore: true*/ auditPath(), "utf8"), limit);
  } catch {
    return [];
  }
}

export async function proxyHealth(): Promise<Response> {
  try {
    const res = await fetch(`${apiUrl()}/health`, { cache: "no-store" });
    return await relay(res);
  } catch (err) {
    return upstreamDown(err);
  }
}
