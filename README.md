# Foundry

A cold-email tool for startups in India. You add your background, Foundry ranks the founders you have something in common with, shows each person's profile, drafts a short email that only states true things, lets you review it and send a test to yourself, and tracks what happens next.

**Live demo:** https://foundry-dun-nine.vercel.app (free hosting: the first request after a pause can take about a minute while the API wakes up; your data is private to your browser and deleted after two days).

Built for the Proofr full-stack intern assignment. It never emails a real founder, needs no API keys, and costs nothing to run.

## Run it

You need Python 3.12+ and Node 20.19+.

```sh
# terminal 1: the API
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m spacy download en_core_web_sm        # optional, helps read CVs
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# terminal 2: the app
npm ci
npm run dev                                    # http://127.0.0.1:3000
```

Then: **Background** (upload a CV, or paste text, or use the sample) → **People** → click a row → **Write email** → **Send test to myself** → **Outreach**.

Run the tests (they use made-up people only):

```sh
for t in tests/test_*.py; do python "$t"; done
```

## What it does

| Step | What you get |
| --- | --- |
| 1. Add your background | Reads a CV into schools, roles, projects, skills and interests, shows where each came from, and lets you correct it. Only what you confirm can appear in an email. |
| 2. Find the right people | 338 founders ranked for you. Each row shows the reasons and the sentence from their own bio that backs each one. |
| 3. Person profile | Their background in their own words, schools, past employers, ventures, and how sure we are that they are real. |
| 4. Review and send | A short email built from what you share, a live check that flags any name or number not backed by a source, and a test send to your own inbox. |
| 5. Track outreach | A board with Not sent, Contacted, Responded and Closed. Follow-ups are flagged after five days. |

## The database

`api/startups.json` holds 176 startups and 338 founders, rebuilt by scripts from public sources:

| Script | Source | Adds |
| --- | --- | --- |
| `scripts/build_db.py` | YC public directory (open dataset plus each company's public page) | Indian companies, founder names, titles, bios, public profile links |
| `scripts/add_wikipedia.py` | Wikipedia's list of unicorn startups (CC BY-SA) | Non-YC Indian companies and their websites |
| `scripts/add_wikipedia_people.py` | Founders' own Wikipedia articles | A first-sentence bio, only when the name and company match |
| `scripts/enrich_from_sites.py` | Each company's own team and about pages | Bios for empty profiles, and a link to a page naming the founder |

The scripts respect robots.txt, make one request every 1.2 seconds or slower, identify themselves, and cache pages in `.cache/`. No founder emails are stored.

## How it works

- **Ranking** (`api/matching.py`, `api/people.py`): company fit plus what you share with the person. Same school scores highest, then same past employer, then topics in their own bio. Every reason carries the sentence it came from, and a reason with no sentence is dropped.
- **Emails** (`api/emailgen.py`): built from your confirmed profile and their public record. The opening uses the strongest shared fact. A fact check flags anything not found in those sources, including your own edits. An optional local model can rewrite for tone, and its output is rejected if it adds anything new.
- **Verification** (`api/verify.py`): a founder is Confirmed with two independent public sources (or when you confirm them yourself), and Listed with one. LinkedIn links are shown but not counted.
- **Email finding** (`api/emailfind.py`, `api/evidence.py`): domain and mail-server check, addresses the company publishes, the company's naming pattern, ranked guesses, and public signals. Each result is labelled published, likely or guess. The mailbox probe needs outbound port 25 and reports "blocked" where it is closed instead of pretending.

## Hosting it

The API and the app deploy separately (no API keys needed).

1. **API** on Render: New → Blueprint → pick this repo. `render.yaml` sets everything, including `FOUNDRY_SESSIONS=1`, which gives each browser its own private data (a random id kept in the browser, deleted after two days) so visitors never see each other's CV or tracker.
2. **App** on Vercel: import the repo and set the environment variable `API_URL` to the Render URL (for example `https://foundry-api.onrender.com`), then redeploy. Next reads it at build time.

On Render's free plan the API sleeps when idle, so the first request after a pause takes about a minute, and data resets if it restarts. In hosted mode "Find email" reads fewer pages and skips the mailbox check, because hosts block port 25. Test sends are saved as a local preview and are never delivered.

## Sending

Test sends go to your own inbox only, fixed on the server. Without SMTP settings, the message is saved to `.data/outbox/` and shown in the in-app test inbox. To deliver for real to yourself, set `TEST_INBOX` and `SMTP_HOST`, and optionally `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER` and `SMTP_PASSWORD`. Never commit these.

## Limits

- Most founder emails are guesses until the mailbox probe can run from a network with port 25 open.
- 84 of 338 founders have no public bio, and the ranking says so.
- CV reading handles clean text PDFs only: no OCR, no two-column layouts.
- Ranking weights are judgement calls, not tuned on real replies.
- One local user, no login. Hosting it for others would need per-user data separation.

## Data and credits

YC company data from the public directory and the yc-oss dataset. Wikipedia text is used under CC BY-SA and always links to its source. Everything else is generated by the scripts above from public pages.
