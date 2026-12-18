# Deploying ShipCheck (GitHub + Streamlit Community Cloud)

## 1. Push to GitHub
```bash
cd shipcheck
git init -b main
git add .
git commit -m "ShipCheck MVP"
# create an EMPTY repo on github.com (no README), then:
git remote add origin https://github.com/<your-username>/shipcheck.git
git push -u origin main
```
Check that `.env`, `storage/*.db` and `.streamlit/secrets.toml` are not committed (they are in `.gitignore`).

## 2. Deploy on Streamlit Community Cloud
1. Go to https://share.streamlit.io and sign in with GitHub.
2. **Create app** → pick your repo, branch `main`, main file path `app.py`.
3. Open **Advanced settings**: choose Python 3.12. Paste secrets only if you need them (see below).
4. Click **Deploy**. The first build installs `requirements.txt` (Python) and `packages.txt` (system Chromium).

`packages.txt` installs Chromium, and the app automatically uses it. `vendor/axe.min.js` is committed, so the accessibility audit works without Node.

## 3. Hosted services (Advanced settings -> Secrets)
All optional; each one fills a gap on Community Cloud.
```toml
SHIPCHECK_ALLOW_PRIVATE = "0"        # must stay 0 on a public deployment

# AI explanations (Groq). Free key at https://console.groq.com/keys
GROQ_API_KEY = "gsk_..."
# GROQ_MODEL = "llama-3.1-8b-instant"   # optional; e.g. llama-3.3-70b-versatile for higher quality
MAX_AI_ISSUES = "10"                 # Groq is fast, so you can explain more issues per scan

# Performance via Google PageSpeed Insights. Free key from Google Cloud (PageSpeed Insights API)
PAGESPEED_API_KEY = "..."

# Persistent reports + screenshots (Supabase)
SUPABASE_URL = "https://<project-ref>.supabase.co"
SUPABASE_KEY = "<service_role key>"
```
Top-level secrets are exposed to the app as environment variables, which is how `config.py` reads them.

### Supabase setup (5 minutes)
1. Create a project at https://supabase.com.
2. SQL Editor -> New query -> paste `database/supabase_schema.sql` -> **Run**. This creates the `scans` table (RLS on, no public policies) and a public `screenshots` bucket.
3. Project Settings -> API: copy the **Project URL** and the **service_role** key into the secrets above. The service_role key bypasses RLS: keep it only in Streamlit secrets, never in GitHub or browser code.
4. Run a scan; the sidebar should show "Storage: Supabase". If a save fails, the report is still shown with a warning.

Screenshots live in a public bucket, so anyone with an exact image URL can open it (URLs contain a random scan id).

### How the services are chosen
- **Performance engine** (selectable in the UI): Auto = local Lighthouse if Node exists, else PageSpeed Insights for public URLs, else skipped. PageSpeed Insights cannot test localhost/private URLs. Without a key it works at a low shared quota and may return 429, so set `PAGESPEED_API_KEY`.
- **AI provider** (`LLM_PROVIDER=auto`): Groq if `GROQ_API_KEY` is set, else local Ollama, else deterministic fallback text. Groq has no embeddings endpoint, so RAG uses keyword retrieval with Groq (Ollama + ChromaDB is used only when Ollama is the provider). Findings sent to Groq are the issue title, description and short evidence; credential findings are sent with no evidence values.

## What works on Community Cloud
| Feature | On Cloud |
|---|---|
| URL validation, SSRF blocking | Works |
| Mobile/desktop screenshots, overflow, console errors | Works (system Chromium) |
| Links, images, SEO, HTML, security headers, credential scan | Works |
| axe-core accessibility | Works (vendored `axe.min.js`) |
| Performance | Works through PageSpeed Insights (public URLs). Local Lighthouse needs Node, which is unavailable. |
| AI explanations | Works with Groq. Without a key, fallback text is used. |
| Report history | Persistent with Supabase. Without it, local SQLite is lost on restart. |

## Scanning localhost demo sites
The demo site (`demo/serve.py`) can only be scanned when you run ShipCheck locally with `SHIPCHECK_ALLOW_PRIVATE=1`. For a cloud demo, deploy the `demo/sample_website/broken` folder to any static host (GitHub Pages, Netlify) and scan that URL; GitHub Pages sets no security headers, so expect header findings.

## Public-deployment cautions
- Anyone with the link can make your app fetch arbitrary public URLs. Add a password gate (`st.secrets`) or keep the app private (Community Cloud lets you restrict viewers by email).
- Application-level DNS checks cannot fully stop DNS rebinding; for a serious public service run the scanner in an isolated container with restricted egress.
- Community Cloud has limited RAM (about 1 GB). If a scan crashes the app, scan only mobile (reduce `viewports`) or lighter pages.
