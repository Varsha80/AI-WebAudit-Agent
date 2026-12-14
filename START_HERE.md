# WebAudit Lab V3.1 — your first run

This is a separate upgrade of your V3.0 project. No paid service is required.

## 1. Run on Windows

Extract this ZIP into a new folder. Open PowerShell in the directory containing `app.py`.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.py
```

If activation is blocked, you can use the venv Python directly:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m playwright install chromium
.\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8765. Stop any old server first using Ctrl+C.

## 2. Verify responsive testing

- Click **Responsive sample**.
- Maximum pages: **1**; unique links: **15**.
- Analysis mode: **Local rules (free, no API)**.
- Chromium and desktop/tablet/mobile checks: checked.
- Check **Save audit locally & compare** for this non-sensitive local fixture.
- Run audit. Open **Viewports** and switch between Desktop, Tablet, Mobile.
- Expected: the intentionally fixed-width panel should trigger horizontal overflow at tablet and mobile widths; the missing image should trigger failed-image review. Desktop should have no horizontal overflow for this fixture.
- Expand a QA defect ticket. It contains expected/observed results and reproduction/retest steps.

If Chromium isn't installed or cannot launch, the browser probes show Not checked rather than a false pass. Static HTML/links still work.

## 3. Verify repeat scans and regression

- Run the same sample again with history enabled.
- Regression should show recurring findings.
- To manually test a correction on the local fixture only: stop the server, open `demo/layout.html`, replace `width:920px` with `width:100%;max-width:920px`, save and restart. Scan the same URL with history enabled.
- The previously observed tablet/mobile horizontal overflow should move to No longer observed when viewport measurements succeed. The still-missing image should remain recurring.
- In Audit history, open prior reports or select an earlier baseline on the current report. Deleting a stored scan removes its saved report, though subsequent comparisons may retain derived issue references.

## 4. Optional local AI (no paid API)

If you already have Ollama and qwen2.5:1.5b installed, keep the local Ollama service running and start the V3.1 app with:
```powershell
$env:OLLAMA_MODEL="qwen2.5:1.5b"
python app.py
```
Otherwise follow README's Ollama instructions. Select Ollama local AI only after you have a downloaded local model and disabled cloud features. Model advice is based on aggregate check names, severity and counts; it does not receive raw site content. The deterministic tickets still work without Ollama. Select **AI analysis** in the sidebar after a scan. Check model name, request time, status and the individual AI/Rule-based labels. Export PDF to check the prioritized verification table. If the model response is incomplete or invalid, the app shows a labeled rules fallback, never raw JSON.

## 5. Headless automation (future marketplace foundation)

With the dashboard running in one terminal, use another active venv terminal:

```powershell
python cli.py http://127.0.0.1:8765/demo/layout --authorized --responsive --pages 1 --links 15 --output reports
```

It creates a uniquely named directory with JSON, HTML, Excel and PDF. The CLI is a starting point for an agent skill, not an Agensi submission yet.
