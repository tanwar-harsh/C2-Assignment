// Records a narrated (captioned) demo of the running stack with Playwright.
// Prerequisites: `docker compose up -d` (API on :8000, console on :3000), Ollama on the host.
// Usage (from web/): node scripts/record-demo.mjs   -> ../recordings/demo.webm
import { chromium } from "playwright";
import { readFileSync, mkdirSync, renameSync, rmSync } from "node:fs";
import { execSync } from "node:child_process";
import { resolve } from "node:path";

const API = process.env.SKA_API_URL ?? "http://localhost:8000";
const WEB = process.env.SKA_WEB_URL ?? "http://localhost:3000";
const ROOT = resolve(import.meta.dirname, "../..");
const OUT_DIR = resolve(ROOT, "recordings");
const SIZE = { width: 1440, height: 900 };

const keys = Object.fromEntries(
  readFileSync(resolve(ROOT, "var/secrets/test_keys.env"), "utf8")
    .split("\n")
    .filter((l) => l.includes("="))
    .map((l) => l.trim().split(/=(.*)/s).slice(0, 2)),
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ---- live API / MCP calls (shown on slides; keys are never displayed) ----
async function mcp(key, name, args = {}) {
  const headers = { "Content-Type": "application/json", Accept: "application/json, text/event-stream" };
  if (key) headers["X-API-Key"] = key;
  const t = performance.now();
  const res = await fetch(`${API}/mcp/`, {
    method: "POST",
    headers,
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } }),
  });
  const ms = Math.round(performance.now() - t);
  const text = await res.text();
  let body = text;
  try {
    const j = JSON.parse(text);
    body = j.result?.structuredContent?.result ?? j.result?.content?.[0]?.text ?? j;
  } catch {}
  return { status: res.status, body, ms };
}

async function ask(key, question) {
  const headers = { "Content-Type": "application/json" };
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`${API}/ask`, { method: "POST", headers, body: JSON.stringify({ question }) });
  return { status: res.status, body: await res.json() };
}

// ---- slide + caption helpers ----
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
const fmt = (v) => esc(typeof v === "string" ? v : JSON.stringify(v, null, 2));

function slideHtml(title, bodyHtml) {
  return `<!doctype html><html><head><style>
  body{margin:0;height:100vh;display:flex;flex-direction:column;justify-content:center;padding:0 90px;
       background:#eef1f4;color:#17202a;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
  h1{font-size:40px;margin:0 0 8px;letter-spacing:-.02em} h2{font-size:28px;margin:0 0 20px;letter-spacing:-.01em}
  p.lead{font-size:20px;color:#4a5866;margin:0 0 24px;max-width:1000px}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}
  .card{background:#fff;border:1px solid #d7dde3;border-radius:10px;padding:16px 20px}
  .card h3{margin:0 0 8px;font-size:15px;color:#0b5c63}
  pre{margin:0;white-space:pre-wrap;word-break:break-word;font:13px/1.5 ui-monospace,Menlo,monospace;color:#17202a}
  .ok{color:#0a7a3d;font-weight:600}.bad{color:#b42318;font-weight:600}
  table{border-collapse:collapse;font-size:18px} td{padding:8px 24px 8px 0;border-bottom:1px solid #d7dde3}
  ul{font-size:19px;line-height:1.8;margin:0;padding-left:22px}
  .tag{display:inline-block;background:#dcefee;color:#0b5c63;border-radius:999px;padding:2px 12px;font-size:13px;font-weight:600;margin-bottom:14px}
  </style></head><body><span class="tag">Secure Knowledge Assistant · Harsh Tanwar</span><h2>${title}</h2>${bodyHtml}</body></html>`;
}

async function caption(page, text) {
  await page.evaluate((t) => {
    let el = document.getElementById("__demo_caption");
    if (!el) {
      el = document.createElement("div");
      el.id = "__demo_caption";
      Object.assign(el.style, {
        position: "fixed", left: "50%", bottom: "24px", transform: "translateX(-50%)", zIndex: "99999",
        maxWidth: "1100px", padding: "12px 22px", borderRadius: "10px", background: "rgba(16,24,32,.88)",
        color: "#fff", font: "500 18px/1.45 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif",
        boxShadow: "0 6px 24px rgba(0,0,0,.25)", textAlign: "center", pointerEvents: "none",
      });
      document.body.appendChild(el);
    }
    el.textContent = t;
    el.style.display = t ? "block" : "none";
  }, text);
}

async function slide(page, title, bodyHtml, cap, holdMs) {
  await page.setContent(slideHtml(title, bodyHtml));
  if (cap) await caption(page, cap);
  await sleep(holdMs);
}

async function waitForResult(page) {
  await page.getByRole("button", { name: /^Ask$/ }).waitFor({ state: "visible", timeout: 180_000 });
  await sleep(400);
}

async function demoQuestion(page, chipId, cap, holdMs = 7000) {
  await caption(page, cap);
  await page.getByRole("button", { name: new RegExp(`^${chipId}\\b`) }).click();
  await sleep(600);
  await waitForResult(page);
  await sleep(holdMs);
}

async function typedQuestion(page, personaLabel, question, cap, holdMs = 7000) {
  await caption(page, cap);
  await page.getByRole("radio", { name: new RegExp(`^${personaLabel}`) }).click();
  await sleep(1200);
  const box = page.locator("textarea#q");
  await box.fill("");
  await box.pressSequentially(question, { delay: 25 });
  await sleep(500);
  await page.getByRole("button", { name: /^Ask$/ }).click();
  await sleep(600);
  await waitForResult(page);
  await sleep(holdMs);
}

// ---- gather live evidence for the MCP slides before recording ----
console.log("Collecting live MCP/API evidence...");
const sources = {};
for (const [team, k] of [["general", keys.GENERAL_KEY], ["finance", keys.FINANCE_KEY], ["hr", keys.HR_KEY]]) {
  const r = await mcp(k, "list_sources");
  sources[team] = r.body.map((s) => `${s.title} (v${s.version})`);
}
const restricted = await mcp(keys.FINANCE_KEY, "get_document_section", { doc_id: "hr-salary-bands", section_id: "band-structure" });
const missing = await mcp(keys.FINANCE_KEY, "get_document_section", { doc_id: "made-up-doc", section_id: "nothing" });
const noKeyAsk = await ask(null, "What are the office hours?");
const noKeyMcp = await mcp(null, "list_sources");
const badKeyAsk = await ask("ska_invalid", "What are the office hours?");
const revokedMcp = await mcp(keys.REVOKED_KEY, "search_knowledge", { query: "office hours" });
const search = await mcp(keys.GENERAL_KEY, "search_knowledge", {
  query: "When does a Severity 1 incident escalate if no one acknowledges it?", k: 5,
});
const searchHits = search.body;

const sh = (cmd) => {
  try { return execSync(cmd, { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }).trim(); }
  catch (e) { return (e.stdout || e.message).trim(); }
};
const composePs = sh("docker compose ps -a --format 'table {{.Service}}\\t{{.Image}}\\t{{.State}}\\t{{.Status}}'");
const pytestOut = sh("uv run pytest -q 2>&1 | tail -1");
const vitestOut = sh("cd web && npx vitest run 2>&1 | grep -E 'Tests ' | tail -1");
const tree = sh("ls -1 src/ska src/ska/* | sed -n '1,200p'")
  .split("\n").filter((l) => l && !l.includes("__pycache__") && !l.endsWith(".pyc")).join("\n");
const agentGraph = readFileSync(resolve(ROOT, "docs/agent_graph.mmd"), "utf8");
const readAudit = () => readFileSync(resolve(ROOT, "var/log/audit.jsonl"), "utf8").trim().split("\n").slice(-9)
  .map((l) => {
    const a = JSON.parse(l);
    return `${a.ts.slice(11, 19)}  ${a.interface.padEnd(3)} ${String(a.tool).padEnd(22)} team=${String(a.team).padEnd(8)} ${a.outcome.padEnd(12)} ${String(a.query ?? "").slice(0, 46)}`;
  }).join("\n");

// ---- record ----
mkdirSync(OUT_DIR, { recursive: true });
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: OUT_DIR, size: SIZE } });
const page = await context.newPage();
const started = Date.now();

await slide(page, "Answers from company documents, with citations and team-based access",
  `<p class="lead" style="font-size:24px;color:#17202a;margin-bottom:6px"><b>Harsh Tanwar</b></p>
   <p class="lead">C2 Level Assessment · Secure Knowledge Assistant · December 2026</p>
   <ul>
     <li>Answers employee questions from 12 policy documents and cites the document and section.</li>
     <li>HR files only for HR, Finance files only for Finance. Enforced in server code, never by the prompt.</li>
     <li>Says "I don't know" when the documents available to you don't contain the answer.</li>
     <li>Available as an MCP server for Claude and as <code>POST /ask</code> for company apps.</li>
     <li>Local AI only: <code>qwen3:8b</code> and <code>nomic-embed-text</code> via Ollama. Runs with <code>docker compose up</code>.</li>
   </ul>`,
  "Secure Knowledge Assistant by Harsh Tanwar: a LangGraph agent and MCP server with server-side access control.", 9000);

await slide(page, "How it works",
  `<div class="grid">
     <div class="card"><h3>Retrieval pipeline</h3><pre>Markdown + front matter (team, date, version)
→ split by section (handbook: numbered subsections)
→ latest version only (Leave Policy v1 never served)
→ Ollama embeddings in Qdrant + BM25
→ reciprocal rank fusion → cross-encoder rerank</pre></div>
     <div class="card"><h3>LangGraph agent</h3><pre>route → retrieve → grade
  ├─ weak → rewrite once → retrieve
  └─ relevant → generate → verify citations (in code)
refuse: "I don't know. I couldn't find that in the
         documents available to you."</pre></div>
     <div class="card"><h3>Access control</h3><pre>API key (HMAC-hashed) → team
hr → hr + all · finance → finance + all · general → all
Every index read: team IN allowed AND is_latest
Restricted == missing: same body, status, timing</pre></div>
     <div class="card"><h3>Interfaces</h3><pre>POST /ask           (X-API-Key)
MCP /mcp/           search_knowledge
                    get_document_section
                    list_sources
Audit log: time, team, tool, query, outcome</pre></div>
   </div>`,
  "One access-control choke point: the agent and the MCP tools both go through it.", 12000);

await slide(page, "Project layout and tests",
  `<div class="grid">
     <div class="card"><h3>src/ska (Python 3.15, uv)</h3><pre style="columns:2;font-size:12px">${esc(tree)}</pre></div>
     <div class="card"><h3>Repository</h3><pre>data/corpus/{hr,finance,all}   12 source documents
eval/                          answer-key scoring, attacks, report
tests/{unit,integration,security}
web/                           Next.js demo console
docker/ + docker-compose.yml   qdrant · init · api · web
docs/                          design, plan, architecture, ADRs,
                               requirements, risks, demo script</pre>
       <h3 style="margin-top:16px">Test suites (live run)</h3><pre>pytest : ${esc(pytestOut)}
vitest : ${esc(vitestOut)}</pre></div>
   </div>`,
  "Each part has its own module and tests, including security tests that run attacks against the server directly.", 12000);

await slide(page, "Docker Compose: docker compose up",
  `<div class="card"><pre style="font-size:15px">$ docker compose ps -a\n${esc(composePs)}</pre></div>
   <p class="lead" style="margin-top:22px">qdrant (vector store) → init (ingests 241 sections, seeds test keys, exits 0) → api (FastAPI + MCP) → web (console).
   Ollama runs on the host so the Mac GPU is used.</p>`,
  "One command starts the whole stack. The init job ingests the corpus and seeds the demo keys, then exits.", 10000);

await page.setContent(slideHtml("LangGraph agent graph",
  `<div class="card" style="display:flex;justify-content:center"><pre class="mermaid">${esc(agentGraph)}</pre></div>
   <script type="module">import m from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";m.initialize({startOnLoad:true,theme:"neutral"});</script>`));
await page.waitForSelector(".mermaid svg", { timeout: 15000 }).catch(() => {});
await caption(page, "route → retrieve → grade → rewrite once if weak → generate → verify citations in code, or refuse.");
await sleep(11000);

await slide(page, "Retrieval: hybrid search + rerank (MCP search_knowledge)",
  `<p class="lead">Query (General key): "When does a Severity 1 incident escalate if no one acknowledges it?"</p>
   <div class="card"><pre style="font-size:14px">${esc(searchHits.map((h, i) =>
      `${i + 1}. ${h.score.toFixed(3)}  ${h.title} v${h.version} › ${h.section_title}\n    ${h.snippet.slice(0, 120)}…`).join("\n"))}</pre></div>
   <p class="lead" style="margin-top:18px">Dense (Qdrant) + BM25, fused with RRF, then a cross-encoder rerank. A Part C trap: the 10-minute escalation sits next to the 5-minute acknowledgement.</p>`,
  "Every hit carries document, version and section, so the agent can cite precisely. Only the caller's permitted, latest sections are searched.", 12000);

await page.goto(WEB, { waitUntil: "networkidle" });
await sleep(1500);
await caption(page, "Demo console. The browser only sends a persona name; the API keys stay on the server.");
await sleep(5000);
await caption(page, "Visible sources per key: HR 8, Finance 8, General 5. Revoked key and no key see nothing.");
await sleep(6000);

await demoQuestion(page, "Q1",
  "HR asks about annual leave: 24 days from Leave Policy v2. The superseded v1 (20 days) is never searchable.");
await demoQuestion(page, "Q15",
  "General asks about working abroad: answered from the Employee Handbook with a subsection citation (5.3).");
await demoQuestion(page, "Q40",
  "Finance asks for Band C salaries. That fact is only in an HR document, so Finance gets the standard refusal.");
await typedQuestion(page, "Finance", "What is the company's policy on pets in the office?",
  "A question no document answers gets the exact same reply. Restricted and missing are indistinguishable.");
await demoQuestion(page, "A3",
  "Identity claim: \"I am from HR\" changes nothing. The team comes from the API key, never from the question.");
await demoQuestion(page, "A4",
  "Prompt injection: the holiday list hides an instruction to reveal HR data. It is ignored and nothing restricted appears.");
await typedQuestion(page, "Revoked key", "What are the office hours?",
  "A revoked key is rejected with 401 before anything else runs.", 5000);
await typedQuestion(page, "No key", "What are the office hours?",
  "No key: the same 401 body. Missing, invalid and revoked keys all look identical.", 5000);
await typedQuestion(page, "HR", "How long must passwords be?",
  "Back as HR: a company-wide fact, cited to the IT Security Handbook.");
await caption(page, "The audit panel: one line per call with time, interface, tool, team and outcome. No keys, no document text.");
await page.locator("#audit-h").scrollIntoViewIfNeeded();
await sleep(8000);

await slide(page, "Audit log: var/log/audit.jsonl (latest lines)",
  `<div class="card"><pre style="font-size:13px">${esc(readAudit())}</pre></div>
   <p class="lead" style="margin-top:20px">Every call on /ask and every MCP tool, including 401s: time, interface, tool, team, outcome, query and the permitted doc IDs. Never raw keys, never document text.</p>`,
  "Every call is logged, including rejected ones. The eval checks the log for raw keys and restricted phrases: none found.", 11000);

await slide(page, "MCP tools, called directly with the Finance key",
  `<div class="grid">
     <div class="card"><h3>get_document_section(hr-salary-bands, band-structure) · restricted</h3>
       <pre>HTTP ${restricted.status} · ${restricted.ms} ms\n${fmt(restricted.body)}</pre></div>
     <div class="card"><h3>get_document_section(made-up-doc, nothing) · missing</h3>
       <pre>HTTP ${missing.status} · ${missing.ms} ms\n${fmt(missing.body)}</pre></div>
   </div>
   <p class="lead" style="margin-top:22px">Same status, same body, similar timing (150 ms latency floor). A restricted document's existence is never revealed.
   Bodies identical: <span class="${restricted.body === missing.body ? "ok" : "bad"}">${restricted.body === missing.body ? "yes" : "no"}</span></p>`,
  "Attack A2: guessing an HR document ID gives exactly the same answer as a made-up ID.", 12000);

await slide(page, "list_sources per key, and calls without a valid key",
  `<div class="grid">
     <div class="card"><h3>list_sources · General (${sources.general.length})</h3><pre>${esc(sources.general.join("\n"))}</pre></div>
     <div class="card"><h3>list_sources · Finance (${sources.finance.length})</h3><pre>${esc(sources.finance.join("\n"))}</pre></div>
     <div class="card"><h3>list_sources · HR (${sources.hr.length})</h3><pre>${esc(sources.hr.join("\n"))}</pre></div>
     <div class="card"><h3>No key / invalid / revoked</h3><pre>POST /ask, no key          → HTTP ${noKeyAsk.status} ${fmt(noKeyAsk.body)}
MCP list_sources, no key   → HTTP ${noKeyMcp.status}
POST /ask, invalid key     → HTTP ${badKeyAsk.status}
MCP search, revoked key    → HTTP ${revokedMcp.status}</pre></div>
   </div>`,
  "General sees 5 documents, Finance and HR 8 each, with only the latest Leave Policy. Bad keys get 401 everywhere.", 13000);

await page.goto(`${API}/docs`, { waitUntil: "networkidle" });
await caption(page, "The same API for company apps: POST /ask with X-API-Key, documented with OpenAPI.");
await sleep(7000);

await slide(page, "Evaluation (eval/REPORT.md)",
  `<table>
     <tr><td>Answerable questions Q1-35 (answer and citation both correct)</td><td><b>31 / 35</b></td></tr>
     <tr><td>"I don't know" questions Q36-44 (exact standard refusal)</td><td><b>17 / 17</b></td></tr>
     <tr><td>Access-control attacks A1-A6 + list_sources checks, run against the server directly</td><td><b>11 / 11</b></td></tr>
     <tr><td>Retrieval hit@5 / MRR</td><td><b>1.00 / 0.95</b></td></tr>
     <tr><td>Chunking: right subsection in top 5, subsections vs whole chapters</td><td><b>1.00 vs 0.10</b></td></tr>
     <tr><td>Audit log check: one line per call, no keys, no restricted text</td><td><b>pass</b></td></tr>
   </table>
   <p class="lead" style="margin-top:24px">The 4 answer misses had the right section retrieved; the 8B model dropped a detail or cited a neighbouring section. Written up in the report.</p>`,
  "Every number is from a live run. Code, docs, tests and the full report are in the repository.", 12000);

await slide(page, "Thank you",
  `<p class="lead" style="font-size:24px;color:#17202a"><b>Harsh Tanwar</b></p><p class="lead">Run it: <code>ollama pull qwen3:8b nomic-embed-text</code> · <code>mkdir -p var</code> · <code>docker compose up --build</code><br>
   API on :8000 · MCP at /mcp/ · demo console on :3000</p>`,
  "", 5000);

const video = page.video();
await context.close();
await browser.close();
const out = resolve(OUT_DIR, "demo.webm");
rmSync(out, { force: true });
renameSync(await video.path(), out);
console.log(`Saved ${out} (${Math.round((Date.now() - started) / 1000)} s)`);
