import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

import { POST as askPost } from "../app/api/ask/route";
import { GET as sourcesGet } from "../app/api/sources/route";
import { GET as auditGet } from "../app/api/audit/route";
import { keyFor, parseAudit, parseEnvFile } from "./server";

const KEYS = { HR_KEY: "hr-secret-AAA", FINANCE_KEY: "fin-secret-BBB", GENERAL_KEY: "gen-secret-CCC", REVOKED_KEY: "rev-secret-DDD" };
const ALL = Object.values(KEYS);

let dir: string;
const fetchMock = vi.fn();

beforeEach(async () => {
  dir = await mkdtemp(path.join(tmpdir(), "ska-web-"));
  const keysFile = path.join(dir, "keys.env");
  await writeFile(keysFile, Object.entries(KEYS).map(([k, v]) => `${k}=${v}`).join("\n") + "\n");
  process.env.SKA_TEST_KEYS_PATH = keysFile;
  process.env.SKA_API_URL = "http://api.test";
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const ask = (persona: string, question = "q") =>
  askPost(new Request("http://x/api/ask", { method: "POST", body: JSON.stringify({ persona, question }) }));

describe("persona to key mapping", () => {
  it("reads keys from the env file", async () => {
    expect(await keyFor("hr")).toBe(KEYS.HR_KEY);
    expect(await keyFor("finance")).toBe(KEYS.FINANCE_KEY);
    expect(await keyFor("general")).toBe(KEYS.GENERAL_KEY);
    expect(await keyFor("revoked")).toBe(KEYS.REVOKED_KEY);
    expect(await keyFor("none")).toBeUndefined();
  });
  it("parses comments and quotes", () => {
    expect(parseEnvFile('# c\nA="x y"\nexport B=2\n')).toEqual({ A: "x y", B: "2" });
  });
});

describe("POST /api/ask", () => {
  it("sends the persona key upstream", async () => {
    fetchMock.mockResolvedValue(Response.json({ answer: "24 days", refused: false }));
    await ask("hr");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://api.test/ask");
    expect(init.headers["X-API-Key"]).toBe(KEYS.HR_KEY);
  });
  it("sends no X-API-Key for none", async () => {
    fetchMock.mockResolvedValue(Response.json({ error: "unauthorized" }, { status: 401 }));
    const res = await ask("none");
    expect(fetchMock.mock.calls[0][1].headers).not.toHaveProperty("X-API-Key");
    expect(res.status).toBe(401);
  });
  it("passes upstream status and body unchanged", async () => {
    fetchMock.mockResolvedValue(Response.json({ detail: "bad" }, { status: 422 }));
    const res = await ask("finance", " ");
    expect(res.status).toBe(422);
    expect(await res.json()).toEqual({ detail: "bad" });
  });
  it("rejects unknown personas", async () => {
    expect((await ask("admin")).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("never leaks a raw key in responses", async () => {
    fetchMock.mockResolvedValue(Response.json({ answer: "ok", refused: false }));
    for (const p of ["hr", "finance", "general", "revoked", "none"]) {
      const text = await (await ask(p)).text();
      for (const k of ALL) expect(text).not.toContain(k);
    }
    fetchMock.mockRejectedValue(new Error(`connect failed with ${KEYS.HR_KEY}`));
    const text = await (await ask("hr")).text();
    for (const k of ALL) expect(text).not.toContain(k);
  });
});

describe("GET /api/sources", () => {
  it("unwraps list_sources over MCP", async () => {
    const items = [{ doc_id: "d", title: "T", team: "hr", version: "1", date: "2026" }];
    fetchMock.mockResolvedValue(
      new Response(`event: message\ndata: ${JSON.stringify({ jsonrpc: "2.0", id: 1, result: { structuredContent: { result: items } } })}\n\n`),
    );
    const res = await sourcesGet(new Request("http://x/api/sources?persona=hr"));
    expect(await res.json()).toEqual(items);
    const init = fetchMock.mock.calls[0][1];
    expect(init.headers["X-API-Key"]).toBe(KEYS.HR_KEY);
    expect(init.headers.Accept).toContain("text/event-stream");
  });
  it("returns upstream error status", async () => {
    fetchMock.mockResolvedValue(Response.json({ error: "unauthorized" }, { status: 401 }));
    const res = await sourcesGet(new Request("http://x/api/sources?persona=none"));
    expect(res.status).toBe(401);
    expect(fetchMock.mock.calls[0][1].headers).not.toHaveProperty("X-API-Key");
  });
});

describe("audit", () => {
  it("skips malformed lines, newest first, whitelists fields", () => {
    const text = [
      JSON.stringify({ ts: "1", tool: "a", key_id: "secretish" }),
      "{not json",
      "",
      JSON.stringify({ ts: "2", tool: "b" }),
    ].join("\n");
    const out = parseAudit(text, 20);
    expect(out.map((e) => e.ts)).toEqual(["2", "1"]);
    expect(JSON.stringify(out)).not.toContain("key_id");
  });
  it("respects limit and tolerates a missing file", async () => {
    process.env.SKA_AUDIT_LOG_PATH = path.join(dir, "missing.jsonl");
    const res = await auditGet(new Request("http://x/api/audit?limit=5"));
    expect(await res.json()).toEqual([]);
    expect(parseAudit('{"ts":"1"}\n{"ts":"2"}\n{"ts":"3"}', 2).map((e) => e.ts)).toEqual(["3", "2"]);
  });
});
