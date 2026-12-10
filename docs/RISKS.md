# Risk Register

Likelihood and impact: `L` low · `M` medium · `H` high.

| ID | Risk | L | I | Mitigation | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| R-01 | A dependency (torch, onnxruntime) has no Python 3.15 wheel | M | M | Check wheels in the first plan task; FlashRank fallback for the reranker; pin 3.13 only as a last resort | Harsh | Closed. All dependencies install on 3.15 (host); Docker builds use CPU torch (D-015 reranker) |
| R-02 | Local 8B model answers with the wrong number or ignores the refusal rule | M | H | Grade step plus code-level citation verification; relevance threshold calibrated on the eval set | Harsh | Mitigated. Q7 (wrong tier), Q16, Q27 (dropped detail), Q33 (neighbouring citation) still fail at 31/35; refusal 17/17 after the pointer-passage fix (phrase-based code check plus prompt rule; a differently worded pointer relies on the prompt) (REPORT) |
| R-03 | Restricted vs missing distinguishable by timing | M | H | Identical code path and a fixed latency floor; A2 timing test | Harsh | Closed. A2 passes: identical status and body, median latency difference under 100 ms |
| R-04 | Restricted content leaks via logs, errors or `list_sources` | L | H | Single access choke point; audit logs only permitted `doc_id`s; sentinel-phrase grep test | Harsh | Closed. Audit check found no raw keys or sentinel phrases; A1-mcp and A4 leaked nothing |
| R-05 | Model download (about 5 GB) or Docker image size slows grader setup | M | M | Host Ollama by default; README lists `ollama pull` steps; slim base image | Harsh | Mitigated. Host Ollama, slim base; the image is large because of torch (see tracker log) |
| R-06 | Ollama in Docker on macOS is too slow (no GPU) | H | M | Host Ollama default; Compose profile only for Linux | Harsh | Mitigated |
| R-07 | Superseded Leave Policy v1 returned | L | H | `is_latest` filter in every query; Q1 test | Harsh | Closed. Q1 = 24 days; `list_sources` shows only Leave Policy v2.0 |
| R-08 | Deadline 2026-12-10 is tight | M | H | Milestones in tracker; core security path built and tested first | Harsh | Open |
| R-09 | Answer key accidentally indexed | L | H | Corpus path fixed to `data/corpus/`; ingest test asserts no `eval/` paths | Harsh | Closed. Loader reads `data/corpus` only; ingest test |
