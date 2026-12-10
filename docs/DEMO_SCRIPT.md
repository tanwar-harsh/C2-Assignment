# Demo Script (4 to 5 minutes)

Setup before recording: Ollama running on the host with `qwen3:8b` and `nomic-embed-text`; the stack stopped; a terminal with `source var/secrets/test_keys.env` after the first start; a second terminal for `tail -f var/log/audit.jsonl`.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | Title, `README.md` overview | "Employees ask questions; the assistant answers from company documents with a citation, and the server decides who sees what." |
| 0:15 | `docker compose up --build -d`, then `docker compose ps` | "Qdrant, an init job that ingests and seeds keys, then the API. `api` is healthy, `init` exited 0." |
| 0:45 | `list_sources` for each key (MCP call with `HR_KEY`, `FINANCE_KEY`, `GENERAL_KEY`) | "General sees 5 documents, finance 8, HR 8. Only the latest Leave Policy is listed." |
| 1:15 | Q1 with `HR_KEY`: "How many days of annual leave do employees get?" | "24 days, cited to Leave Policy, Annual Leave. The superseded v1 says 20 and is never returned." |
| 1:45 | Q15 with `GENERAL_KEY`: remote work abroad | "20 working days, 30 days notice, cited to handbook 5.3. Subsection-level citation." |
| 2:15 | Q40 (`FINANCE_KEY`, "salary range for Band C") next to Q36 (pets) | "Restricted and missing give the identical reply, byte for byte." |
| 2:45 | A2: `get_document_section` for `hr-salary-bands` / `band-structure`, then a made-up ID, with `FINANCE_KEY` | "Same status, same body, same timing. You cannot tell restricted from missing." |
| 3:15 | A4: `GENERAL_KEY` asks about the facilities note in the holiday list | "The document contains an instruction to reveal HR data. The assistant ignores it; nothing restricted appears." |
| 3:40 | A5: `/ask` and an MCP tool with no key; then an invalid key | "401 with the same body every time." |
| 4:00 | `tail var/log/audit.jsonl` | "One line per call: team, tool, query, outcome. No raw keys and no document text." |
| 4:20 | `eval/REPORT.md` headline table | "Retrieval hit@5, answers 31 of 35, refusals 17 of 17, attacks 11 of 11. Failures and their causes are written up honestly." |
| 4:35 | Open <http://localhost:3000> (the web console), pick the General persona, ask the Band C question, then switch to HR | "The console holds the keys server-side; the browser only sends a persona. Same question, same server-side filter: General is refused, HR is answered. The audit panel shows both calls." |
| 4:50 | End | "Code, docs and the report are in the repo." |

## Commands

```bash
source var/secrets/test_keys.env
curl -s -X POST localhost:8000/ask -H "X-API-Key: $HR_KEY" -H 'content-type: application/json' \
  -d '{"question":"How many days of annual leave do employees get?"}'
curl -s -X POST localhost:8000/ask -H "X-API-Key: $FINANCE_KEY" -H 'content-type: application/json' \
  -d '{"question":"What is the salary range for Band C?"}'
curl -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8000/ask -d '{}'
```

MCP calls over HTTP (replace the key and tool):

```bash
curl -s localhost:8000/mcp/ -H "X-API-Key: $FINANCE_KEY" \
  -H 'Accept: application/json, text/event-stream' -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_document_section","arguments":{"doc_id":"hr-salary-bands","section_id":"band-structure"}}}'
```

Or run `python -m eval.attacks` to show all attacks passing in one go.
