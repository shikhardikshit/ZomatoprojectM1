# Deployment Plan: Vercel

How to put the app on Vercel as a **private demo**, and what has to be settled before it can be public. This expands task 7.5 of [implementation-plan.md](implementation-plan.md). Case IDs such as E7.09 refer to [edge-case.md](edge-case.md).

Checked against Vercel's documentation on 20 December 2026. Nothing has been deployed yet.

## 1. Summary

**It can run on Vercel without a rewrite.** Streamlit needs a WebSocket, and Vercel's Python functions now [support them](https://vercel.com/docs/functions/websockets) on all plans. Streamlit 1.68 can run as a standard ASGI app (`st.App`), which is what [Vercel's Python runtime](https://vercel.com/docs/functions/runtimes/python) loads. Vercel has no Streamlit guide or preset, so expect some trial and error on the first build.

| Decision | Choice | Why |
|---|---|---|
| How it runs | `st.App` in a new `server.py` | No change to the page or the search code |
| How it is uploaded | From GitHub, on each push to `main` | `restaurants.parquet` is in the repository since 20 December 2026. The raw CSV is not |
| Who can open it | Only people you allow | The dataset lists no licence (E7.09) |
| Plan | Hobby (free) | Enough for a demo. It allows [personal, non-commercial use only](https://vercel.com/docs/plans/hobby) |
| Region | Mumbai (`bom1`) | Closest to Bangalore. The default is in the US |

### What has been tested

These ran on this computer, not on Vercel.

| Check | Result |
|---|---|
| App served through `st.App` and uvicorn | Page loads, WebSocket connects, searches work |
| Only the files in section 4 step 4, in a separate folder | App loads its data (32 files, 1.24 MB, with no `.env` or raw data) |
| Server replaced while a visitor has results open | Results stay on screen, the browser reconnects, the next search works |
| Request with a `vercel.app` host name | Accepted if the host name is passed on. Other sites are refused |
| Memory after a few searches | 193 MB, against a limit of 2 GB |
| Size of the packages on Linux | About 424 MB, against a limit of 500 MB |

**Only a real deployment can show** whether Vercel's build finds `server.py`, whether it passes the host name on, and how long a cold start takes.

## 2. Limits to accept

| Limit | Effect | What to do |
|---|---|---|
| A connection [closes after 300 seconds](https://vercel.com/docs/functions/limitations) on Hobby | The browser reconnects by itself. A search running at that moment may have to be repeated | Accept for a demo. Pro allows 800 seconds |
| An open tab counts as use, even when idle | 360 GB-hours a month at 2 GB is about **180 hours with at least one tab open**. Over the limit, the feature can be paused for up to 30 days | Close the tab after a demo, and check **Usage** weekly |
| Several copies of the app may run | Each has its own result cache | Accept. Some repeat searches will call Groq again |
| The 10-search limit is per browser session | Reloading the page resets it, as it does now | Add a firewall rule (step 9). It cannot cap total use |
| All visitors share one Groq quota | Heavy use leads to the rule-based fallback | Accept. The fallback works without Groq |
| Logs are kept for 1 hour | Problems must be looked up quickly | Accept for a demo |

If the app will be open for hours a day or needs steady public access, use a host that runs a normal long-lived server. Streamlit Community Cloud and Render are options. Vercel charges for the connection Streamlit keeps open.

## 3. Before you start

- [ ] **Licence (E7.09).** Keep the app private until you have confirmed you may publish the data.
- [ ] **Vercel account** on the Hobby plan.
- [ ] **Node.js**, which the Vercel CLI needs on Windows. It is not installed on this computer.
- [ ] **A separate Groq key** for the deployment, so you can revoke it without breaking local use.
- [ ] **Data file** present at `data/processed/restaurants.parquet`.
- [ ] **Tests pass:**

```powershell
.venv\Scripts\python -m pytest -q
```

## 4. Prepare the project

**Done and tested locally on 20 December 2026.** The steps are kept for reference. Continue with section 5.

**Step 1. Add `server.py`** in the project root. Running locally with `streamlit run app/streamlit_app.py` stays the same.

```python
"""ASGI entrypoint for Vercel. Local development still uses `streamlit run`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))  # Use this copy, so settings find data/ beside it

import streamlit as st

app = st.App(ROOT / "app" / "streamlit_app.py")
```

The `sys.path` line matters. `config.py` finds `data/` relative to its own location, so an installed copy of the package would look in the wrong folder.

**Step 2. Update `pyproject.toml`.**

- Change `requires-python` to `">=3.12"`.
- Change `"streamlit"` to `"streamlit==1.68.0"`. `st.App` and the rules in `app/styles.css` depend on the version.
- Add the entrypoint:

```toml
[tool.vercel]
entrypoint = "server:app"
```

Also create `.python-version` containing `3.12`.

Then lock the other versions, so that Vercel installs the same ones each time:

```powershell
.venv\Scripts\python -m pip install uv
```

```powershell
.venv\Scripts\python -m uv lock
```

**Step 3. Add `vercel.json`, and the server settings.**

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "regions": ["bom1"]
}
```

Add this to the end of `app/.streamlit/config.toml`. With `headless` on, `streamlit run` no longer opens a browser window by itself on your computer.

```toml
[server]
headless = true

[browser]
gatherUsageStats = false
```

**Step 4. Add `.vercelignore`.** It blocks everything, then allows only what the app needs. This keeps `.env` and the 574 MB raw CSV off Vercel.

```text
# Ignore everything, then allow only what the app needs at runtime
/*
!/server.py
!/pyproject.toml
!/uv.lock
!/.python-version
!/vercel.json
!/app
!/src
!/data
/data/*
!/data/processed
/data/processed/*
!/data/processed/restaurants.parquet
__pycache__
*.egg-info
```

**Step 5. Check it locally.** Run the tests, then start the app the way Vercel will. Search once at http://localhost:8600.

```powershell
.venv\Scripts\python -m uvicorn server:app --port 8600
```

`uv.lock` holds the package versions that were tested here, and `.vercel/` is now ignored by git. Commit the new files. None of them contains a secret or the data.

## 5. Deploy

Protection and the key come **before** the first upload, because the first deployment of a new project can go straight to its production address.

**Step 6. Install the CLI, sign in and create the project.** `vercel link` creates the project without deploying it. Skip this step and steps 10 and 11 if the project was imported from GitHub, where each push to `main` deploys to production.

```powershell
npm install -g vercel
```

```powershell
vercel login
```

```powershell
vercel link
```

**Step 7. Restrict access.** In the Vercel dashboard, open the project, then **Settings → Deployment Protection**. Turn on **Vercel Authentication** for **All Deployments**. "Standard Protection" is not enough, because it [leaves the production address open](https://vercel.com/docs/deployment-protection).

**Step 8. Add the settings** under **Environment Variables**, for both Production and Preview:

| Name | Value | Type |
|---|---|---|
| `GROQ_API_KEY` | The new key, entered by you | Secret |
| `VERCEL_ANALYZE_BUILD_OUTPUT` | `1` (lists package sizes in the build log) | Config |

Streamlit's own settings go in `config.toml` (step 3). `STREAMLIT_*` variables have no effect when the app runs through `st.App`.

Other settings of this project, such as `SESSION_REQUEST_LIMIT`, can be added the same way. The names are in `.env.example`.

**Step 9. Add a rate limit** under **Firewall**. Hobby allows [one rate limiting rule](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting). Suggested start: path `/_stcore/stream`, 20 requests per 10 minutes per IP address. This limits new connections, not searches.

**Step 10. Deploy a preview** and open the address it prints.

```powershell
vercel deploy
```

**Step 11. Run the checks in section 6**, then release:

```powershell
vercel deploy --prod
```

**Step 12. Share it.** Hobby allows [one shareable link](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection/sharable-links) and one outside user per account. Anyone with the link can open the app, so revoke it after the demo.

## 6. Checks on the deployed app

- [ ] A private browser window, signed out of Vercel, **cannot** open the app. Check the production address too, after step 11.
- [ ] The source files listed for the deployment include no `.env` and no `data/raw`.
- [ ] The page opens with the dark theme, and the area list is filled.
- [ ] A search with a note returns AI explanations, not the "unavailable" message.
- [ ] The same search again is quicker. A slower result can mean a different copy answered.
- [ ] A note with "severe nut allergy" shows the allergy warning.
- [ ] After more than 5 minutes with results open, they are still there and a new search works.
- [ ] The page works on a phone.
- [ ] The logs show one line per search, with no notes and no key.
- [ ] Record the cold start time and the function size.

## 7. If something goes wrong

| Symptom | Likely cause | Fix |
|---|---|---|
| Build says no entrypoint was found | The `[tool.vercel]` setting is missing, or a different framework was detected | Check step 2, and set the Framework Preset to **Other** |
| Build says the function is too large | More than 500 MB | Move `huggingface_hub` to an optional dependency, since only ingestion uses it. This saves about 15 MB. Otherwise turn on [large functions](https://vercel.com/docs/functions/limitations#large-functions-beta) (beta) |
| Page stays on its loading screen | The WebSocket was refused. A 403 on `/_stcore/stream` means the host name did not match | Add `corsAllowedOrigins = ["https://<your address>"]` under `[server]` in `config.toml`, then redeploy. Do not turn off Streamlit's origin or XSRF protection |
| "The restaurant data is not ready" | The Parquet file was not uploaded | Check that `git ls-files data` lists it, or that it exists locally for a CLI deployment, and check `.vercelignore` |
| Always "unavailable right now" | Missing or wrong key, or the Groq limit was reached | Read `reason` in the log line. Redeploy after changing a variable |
| A new release is broken | | Use **Instant Rollback** in the dashboard |

## 8. Updating and removing it

- **Code:** run the tests, then push to `main`. Push to another branch first if you want a preview.
- **Data:** run `python -m recommender.ingestion.pipeline` on your computer, then commit and push `restaurants.parquet`. Never run it on Vercel.
- **Key:** replace it in Vercel, redeploy, then revoke the old key in the Groq console.
- **Removal:** delete the Vercel project, then revoke its Groq key.

## 9. Before making it public

- [ ] The right to publish the dataset is confirmed. If it isn't, use data you have the right to publish.
- [ ] The Phase 6 targets are met. The baseline missed three: valid restaurant IDs, explanations that use only supplied facts, and notes being addressed.
- [ ] A Groq spend limit is set, if the account is on a paid plan.
- [ ] The use is non-commercial, or the account is on Pro.
- [ ] The expected open-tab hours fit the plan (section 2), or another host is chosen.

## 10. Effort

About half a day: an hour for section 4, an hour for section 5, and the rest for checks and first-build problems.
