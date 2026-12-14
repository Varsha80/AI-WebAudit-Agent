# AI-WebAudit-Agent — WebAudit Lab V3.1

An independent portfolio project by Varsha S. Local, read-only website quality assurance with deterministic checks and optional local or Gemini-assisted triage.

## What's new in V3.1

- **Reliable local AI responses:** requests a bounded structured JSON schema via Ollama's local generate API (up to six highest-priority observed check types). Concise advice, a 960-token output budget and 240-second request timeout replace the previous 400-token budget.
- **Validation and fallback:** incomplete generation, malformed JSON, missing/invalid content, unavailable services, or unknown check names cannot become raw AI report text. Missing suggestions are filled by explicitly labeled rule-based recommendations; all observed check types retain coverage. No automatic repeat model calls.
- **Priority:** derived from measured audit severity (High → Medium → Low), then check count and name; models cannot override severity.
- **Reporting:** dedicated Analysis section, model name, request duration and completion/fallback status; readable prioritized verification tables in PDF, Excel and HTML. JSON carries the same structured fields. Earlier saved invalid JSON is displayed as local rules without modifying the stored record.
- Default Ollama model is now the lightweight `qwen2.5:1.5b` (override with `OLLAMA_MODEL`). No new packages or paid API required.
- All V3.0 functionality retained. Actual model quality, CPU inference speed and compatibility still depend on the local model/runtime. Advisory recommendations require human review.

## What's new in V3.0

- **Viewport checks:** optional fresh Chromium contexts at 1280×800, 768×1024 and 390×844 CSS pixels. Collect bounded JPEG screenshots, document/viewport width, page-level horizontal overflow and visible images that complete without intrinsic width. These are heuristic desktop/tablet/mobile *viewport* probes, not physical device or full responsive verification.
- **Evidence-backed QA cases:** stable check fingerprints and unique issue IDs, expected/observed results, reproduction steps, recommendations and manual verification guidance. Generated from rules; optional LLM recommendations are advisory and separate.
- **Local history:** opt in to SQLite storage of the latest 20 completed reports (including screenshots). Open, delete, or compare an older saved scan of the same exact target. No automatic server-side history saving without opt-in. Delete removes the saved report, but later comparisons may retain derived issue references. Local database and reports are gitignored; do not save sensitive results.
- **Conservative regression:** automatic comparison against the latest saved scan for that exact target, and manual earlier-baseline selection. Recurring, newly observed, no longer observed, and not rechecked are distinct. A missing issue is not marked fixed solely because it was not rediscovered; missing coverage or failed link verification is explicitly shown.
- **QA workflow and exports:** measured viewport completion, test cases, regression summaries, JSON/HTML/Excel/PDF, separate CSV of QA cases. CLI produces uniquely named report directories for agent integration. No paid API is needed.
- **Optional AI:** local Ollama (downloaded model, cloud features disabled) or optional Gemini can generate a structured summary and verification suggestions tied to known check names. The deterministic evidence and tickets are unchanged. No raw page/URL sent to the model.
- Responsive sample route: `/demo/layout`. See [START_HERE.md](START_HERE.md) for manual regression and viewport walkthroughs.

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
- **Browser metrics:** HTTP fetch duration plus Chromium TTFB, DOMContentLoaded, load event, transferred bytes and resource count. Without responsive checks, entry-page screenshot; with responsive checks, bounded screenshots per audited page and viewport when available.
- **Reports:** JSON (includes screenshot), HTML, Excel (.xlsx) with summary/pages/findings/links sheets, and PDF. PDF includes an executive summary, severity chart, page timings, issue evidence, recommended actions and a compact link appendix. V3.0 adds viewport checks, regression and QA test cases. JSON, HTML and Excel retain all link-source references; screenshot is in JSON/dashboard.
- **Optional AI:** local rules by default, or Ollama/Gemini recommendations from aggregated check names/severity/counts only. No target URL, HTML, screenshot, or element evidence sent.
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

Stop the old server (Ctrl+C). Extract V3.1 into its own folder so your previous version remains intact. Create a new venv as above, or run the updated requirements in your existing active venv. No V2.2 migration needed. V3.1 history is optional and stored locally in data/audits.sqlite3. To retain V3.0 history, stop both apps and copy the data folder into the V3.1 folder (or retain your existing WEBAUDIT_DB path). Previous history is not automatically imported.

### Optional Ollama local AI (no paid API)

Local rules work immediately. For optional language-model recommendations install Ollama from https://ollama.com/download/windows. Choose a downloaded local model such as qwen2.5:1.5b. Disable cloud features: exit Ollama, set the user environment variable OLLAMA_NO_CLOUD=1, and restart Ollama. See https://docs.ollama.com/faq for the alternative server.json setting.

```powershell
ollama pull qwen2.5:1.5b
ollama list
$env:OLLAMA_MODEL="qwen2.5:1.5b"
python app.py
```

Select **Ollama local AI (optional)** on the dashboard. Downloads require internet access and disk space; inference requires adequate RAM and CPU/GPU. The app calls only the local Ollama endpoint (127.0.0.1:11434) with aggregate check names, severity and counts. It rejects named cloud models and falls back to rules if unavailable. Keep Ollama cloud features disabled if local-only processing is essential; the app cannot inspect the server's internal settings. No Gemini request is made in Ollama or rules mode.

### Optional Gemini (may incur API charges)

Before running the server, set environment variables in the terminal. Use a Gemini model available for your API account. Never commit or paste your API key into source files.

```powershell
$env:GEMINI_API_KEY="your-key"
$env:GEMINI_MODEL="your-available-model-id"
python app.py
```

Choose Gemini API in Analysis mode only if desired. If not configured or the call fails, the report explicitly labels its local summary. Real Gemini requests require an API key and were not exercised in the included offline tests. Ollama requests and fallback are covered by mock tests; live model inference requires local testing.

### Headless CLI
```powershell
python cli.py http://127.0.0.1:8765/demo/layout --authorized --responsive --pages 1 --links 15 --output reports
```
Run the app first for the local demo. For static audit use `--static` instead of `--responsive`; use `--save-history` only for non-sensitive authorized pages. CLI output directory contains JSON, HTML, Excel and PDF. Set `WEBAUDIT_DB` to a different local path if desired. This is a foundation for packaging as an agent skill; marketplace approval and compatibility have not been tested.

## Tests

```powershell
python -m unittest discover -s tests -v
$env:TEST_BROWSER="1"
python -m unittest discover -s tests -v
```

The two optional browser tests require installed Chromium. V3.0 also tests observed regression changes with a mutable local fixture, history APIs, opt-in storage, structured advice filtering, coverage gaps, mocked unavailable Chromium, viewport rule calculations and new exports. Static tests cover crawling, budget limits, authorization, evidence, safe-link filtering, exports and spreadsheet text handling. A browser launch failure falls back to HTML and is labeled in results. If you use a separate Chromium binary, set CHROMIUM_PATH to its executable. For sample data use demo/sample-report.json, generated by a local test (timings vary). See demo/sample-report.pdf for the PDF layout.

## Scope and limitations

- This is a local QA workbench with a deterministic audit pipeline and optional AI triage, not a fully autonomous agent, vulnerability scanner, accessibility certification, full SEO crawler or Lighthouse replacement.
- Use only authorized, non-sensitive pages. The service binds to localhost and must not be exposed publicly. It accepts local URLs, including the local demo.
- The crawl skips external destinations and common action/admin routes, blocks off-origin document navigation, non-GET/HEAD browser requests and cross-origin XHR/fetch. Passive third-party assets may still be requested, and GET itself can have side effects on poorly designed sites. No login, form submission or automated interaction. Use staging when possible.
- Enter the final canonical URL (including HTTPS and www if applicable); redirects outside the exact authorized origin are not followed. Some sites mishandle HEAD or block bots. Results are heuristic.
- HTML line references are from downloaded or serialized rendered HTML, not necessarily source-code file lines. Evidence is capped (e.g. 20 affected elements per check, 30 sources per unique link). Chromium errors may be caused by blocked resources or the test environment.
- One request's response time is not complete page load; browser metrics are single-run observations, not Core Web Vitals. The page limit is a maximum, not a guarantee. Missing or non-HTML targets are skipped and recorded where attempted.
- Screenshots and reports can contain website details; keep private site results private and never publish sensitive company findings without appropriate permission.
- Multi-page scans are sequential and may take several minutes, especially with three viewports (up to 30 browser navigations for 10 pages). Browser screenshot capture is capped at 160 KB per image, with limitations reported. Browser redirects and GET behavior are not a security boundary; use authorized staging sites and avoid sensitive or authenticated URLs. Desktop, tablet and mobile viewports are not full device emulations. Regression comparisons summarize check-level observations rather than proving a fix or matching every individual element.  Use small limits, then expand responsibly. Rendering and Gemini are optional.
