# AI-WebAudit-Agent — WebAudit Lab V2.2

An independent portfolio project by Varsha S. Local, read-only website quality assurance with deterministic checks and optional local or Gemini-assisted triage.

## What's new in V2.2

- Redesigned charcoal and blue dashboard with responsive sidebar navigation, severity donut, compact performance table, and streamlined reports.
- Existing V2.1 checks, providers, crawl limits, and export formats remain unchanged. PDF reports retain their V2.1 styling.

## What's new in V2.1

- Professional PDF with numbered pages, readable evidence, severity chart and recommended actions.
- Free local rule-based recommendations by default. Optional Ollama local model integration.
- Network errors alongside restricted browser requests are marked for verification rather than treated as confirmed defects.

- **Bounded multi-page crawl:** 1–10 same-origin HTML pages, 1–100 unique links across the audit. Default remains one page and 15 links.
- **Evidence:** source URL, anchor text, HTML line, exact duplicated IDs and occurrences, potential unlabeled controls, missing alt attributes, heading texts, and uncaught JavaScript messages/stacks (when available).
- **Link verification:** HEAD probes, GET confirmation for apparent broken links and common blocked/unsupported HEAD responses; 404/410 classified as broken, other uncertain results as Review.
- **Browser metrics:** HTTP fetch duration plus Chromium TTFB, DOMContentLoaded, load event, transferred bytes and resource count. Entry-page screenshot; additional pages get timing and findings.
- **Reports:** JSON (includes screenshot), HTML, Excel (.xlsx) with summary/pages/findings/links sheets, and PDF. PDF includes an executive summary, severity chart, page timings, issue evidence, recommended actions and a compact link appendix. JSON, HTML and Excel retain all link-source references; screenshot is in JSON/dashboard.
- **Optional AI:** local rules by default, or Ollama/Gemini recommendations from aggregated check names/counts only. No target URL, HTML, screenshot, or element evidence sent.
- Filter by page, severity and link result.

## Sample output

The included local QA fixture deliberately contains a broken link and markup issues. A two-page demo scan with a 15-link budget produces 8 findings and 3 checked links, including 1 broken link. Timing depends on your machine.

- [Sample PDF report](demo/sample-report.pdf)
- [Sample JSON report](demo/sample-report.json)

## Workflow

```mermaid
flowchart TD
 A[Authorized target] --> B[HTTP fetch]
 B --> C[Chromium render]
 C --> D[Rule checks and evidence]
 D --> E[Bounded same-origin crawl]
 E --> F[Aggregated findings]
 F --> G[Optional AI triage]
 F --> H[Dashboard and reports]
 G --> H
```

## Quick start (Windows PowerShell)

Clone the repository (or download and extract the ZIP) and open the folder containing `app.py` and `requirements.txt`:

```powershell
git clone https://github.com/Varsha80/AI-WebAudit-Agent.git
cd AI-WebAudit-Agent
```

Then:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.py
```

Go to http://127.0.0.1:8765. Use the sample website first. Set Maximum pages to 2 and Total unique links to 15. Click Run audit. The entry fixture has a broken link, missing metadata and accessibility attributes. A second page links back to it.

### Upgrade from an earlier version

Stop the old server (Ctrl+C). Extract V2.2 into its own folder so your previous version remains intact. Create a new venv as above, or run the updated requirements in your existing active venv. No data migration needed. No live audit history is saved automatically.

### Optional Ollama local AI (no paid API)

Local rules work immediately. For optional language-model recommendations install Ollama from https://ollama.com/download/windows. Choose a downloaded local model such as llama3.2:1b. Disable cloud features: exit Ollama, set the user environment variable OLLAMA_NO_CLOUD=1, and restart Ollama. See https://docs.ollama.com/faq for the alternative server.json setting.

```powershell
ollama pull llama3.2:1b
ollama list
$env:OLLAMA_MODEL="llama3.2:1b"
python app.py
```

Select **Ollama local AI (optional)** on the dashboard. Downloads require internet access and disk space; inference requires adequate RAM and CPU/GPU. The app calls only the local Ollama endpoint (127.0.0.1:11434) with aggregate check names and counts. It rejects named cloud models and falls back to rules if unavailable. Keep Ollama cloud features disabled if local-only processing is essential; the app cannot inspect the server's internal settings. No Gemini request is made in Ollama or rules mode.

### Optional Gemini (may incur API charges)

Before running the server, set environment variables in the terminal. Use a Gemini model available for your API account. Never commit or paste your API key into source files.

```powershell
$env:GEMINI_API_KEY="your-key"
$env:GEMINI_MODEL="your-available-model-id"
python app.py
```

Choose Gemini API in Analysis mode only if desired. If not configured or the call fails, the report explicitly labels its local summary. Real Gemini requests require an API key and were not exercised in the included offline tests. Ollama requests and fallback are covered by mock tests; live model inference requires local testing.

### Tests

```powershell
python -m unittest discover -s tests -v
$env:TEST_BROWSER="1"
python -m unittest discover -s tests -v
```

The optional browser test requires installed Chromium. Static tests cover crawling, budget limits, authorization, evidence, safe-link filtering, exports and spreadsheet text handling. A browser launch failure falls back to HTML and is labeled in results. If you use a separate Chromium binary, set CHROMIUM_PATH to its executable. For sample data use demo/sample-report.json, generated by a local test (timings vary). See demo/sample-report.pdf for the PDF layout.

## Scope and limitations

- This is a QA prototype, not a fully autonomous agent, vulnerability scanner, accessibility certification, full SEO crawler or Lighthouse replacement.
- Use only authorized, non-sensitive pages. The service binds to localhost and must not be exposed publicly. It accepts local URLs, including the local demo.
- The crawl skips external destinations and common action/admin routes, blocks off-origin document navigation, non-GET/HEAD browser requests and cross-origin XHR/fetch. Passive third-party assets may still be requested, and GET itself can have side effects on poorly designed sites. No login, form submission or automated interaction. Use staging when possible.
- Enter the final canonical URL (including HTTPS and www if applicable); redirects outside the exact authorized origin are not followed. Some sites mishandle HEAD or block bots. Results are heuristic.
- HTML line references are from downloaded or serialized rendered HTML, not necessarily source-code file lines. Evidence is capped (e.g. 20 affected elements per check, 30 sources per unique link). Chromium errors may be caused by blocked resources or the test environment.
- One request's response time is not complete page load; browser metrics are single-run observations, not Core Web Vitals. The page limit is a maximum, not a guarantee. Missing or non-HTML targets are skipped and recorded where attempted.
- Screenshots and reports can contain website details; keep private site results private and never publish sensitive company findings without appropriate permission.
- Multi-page scans are sequential and may take several minutes. Use small limits, then expand responsibly. Rendering and Gemini are optional.
