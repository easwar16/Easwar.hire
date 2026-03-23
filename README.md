# Job Pipeline

Automated job hunting pipeline that scrapes jobs from multiple boards, tailors your resume for each one, generates personalised outreach messages, and sends everything to your Telegram.

**What it does per job:**
1. Scrapes from LinkedIn, RemoteOK, WeWorkRemotely, and Wellfound (concurrently)
2. Filters out internships, trainee roles, and irrelevant positions
3. Tailors your resume and generates a cover letter PDF (via Groq LLM)
4. Finds the hiring manager / founder contact info
5. Writes a personalised LinkedIn DM and cold email
6. Sends everything to your Telegram with copy-ready messages
7. Tracks all jobs in SQLite with a web dashboard

## Quick Start

```bash
# 1. Clone
git clone https://github.com/yourname/job-pipeline.git
cd job-pipeline

# 2. Set up Python environment
python3 -m venv venv
source venv/bin/activate        # macOS/Linux
# venv\Scripts\activate.bat     # Windows cmd
# .\venv\Scripts\Activate.ps1   # Windows PowerShell

# 3. Install dependencies
pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium

# 4. Configure
cp config.example.yaml config.yaml
# Edit config.yaml with your details (see Configuration below)

# 5. Personalise your profile
# Edit the _CANDIDATE dict in tailor/tailor.py and outreach/writer.py
# (see Personalisation below)

# 6. Save LinkedIn session (recommended)
python scraper/save_session.py

# 7. Run
python -c 'from scheduler import run_pipeline; run_pipeline()'
```

## Prerequisites

| Requirement | Why | How to get |
|---|---|---|
| Python 3.9+ | Runtime | [python.org](https://python.org) |
| Groq API key | Resume tailoring + outreach LLM | Free at [console.groq.com](https://console.groq.com) |
| Telegram bot | Job notifications | Create via [@BotFather](https://t.me/BotFather) |
| WeasyPrint libs | PDF rendering | macOS: `brew install pango cairo gdk-pixbuf libffi` |

**Optional:**
- Hunter.io API key — 25 free email lookups/month at [hunter.io](https://hunter.io)

## Configuration

Copy the example config and fill in your details:

```bash
cp config.example.yaml config.yaml
```

```yaml
linkedin:
  email: your.email@example.com
  password: your-linkedin-password
  job_titles:
    - Software Developer
    - Frontend Developer
  locations:
    - Remote
    - Your City, Country

resume_path: ~/Documents/my_resume.pdf

telegram:
  bot_token: 'from @BotFather'
  chat_id: 'from @userinfobot'

groq:
  api_key: 'from console.groq.com'
  model: 'llama-3.3-70b-versatile'

outreach:
  hunter_api_key: ''  # optional
```

**Do not commit `config.yaml`** — it's in `.gitignore` for a reason.

## Personalisation

You need to update your profile in **two files** so the LLM and templates know who you are:

### `tailor/tailor.py` — the `_CANDIDATE` dict (~line 136)

```python
_CANDIDATE = {
    "name": "Your Name",
    "email": "you@example.com",
    "phone": "1234567890",
    "linkedin": "linkedin.com/in/yourprofile",
    "location": "Your City, Country | Open to Remote",
    "years_exp": "3",
    "skills": [
        "React", "Node.js", "Python",  # your actual skills
    ],
    "experience_bullets": [
        "Built X using Y, resulting in Z",  # your actual experience
    ],
}
```

### `outreach/writer.py` — the `_CANDIDATE` dict (~line 9)

```python
_CANDIDATE = {
    "name": "YourFirstName",
    "full_name": "Your Full Name",
    "phone": "1234567890",
    "email": "you@example.com",
    "linkedin": "linkedin.com/in/yourprofile",
    "years_exp": "3",
    "skills": [
        "React", "Node.js", "Python",  # your actual skills
    ],
    "highlight": (
        "shipped a production app that did X, "
        "achieving Y metric"
    ),
}
```

## How to Run

### One-time run

```bash
source venv/bin/activate
python -c 'from scheduler import run_pipeline; run_pipeline()'
```

### Daily scheduler (runs at 09:00)

```bash
python scheduler.py
```

### Dashboard

```bash
python dashboard.py
# Open http://localhost:5000
```

The dashboard shows all tracked jobs with status, source, outreach info, and copy buttons for DMs and emails.

## LinkedIn Session

LinkedIn blocks headless logins with CAPTCHAs. Save a manual session once:

```bash
python scraper/save_session.py
```

This opens a real browser — log in manually, then press Enter. Cookies are saved to `linkedin_cookies.json` and reused automatically.

## How It Works

```
ThreadPoolExecutor (4 workers)
  ├── LinkedIn     (Playwright, browser-based)
  ├── RemoteOK     (JSON API, ~2 sec)
  ├── WeWorkRemotely (RSS feeds, ~3 sec)
  └── Wellfound    (HTML scraping, ~5 sec)
         ↓
  Filter (skip interns/trainees)
         ↓
  For each new job:
    ├── Tailor resume + cover letter → PDF
    ├── Find contact (LinkedIn, Twitter, Hunter.io, email guess)
    ├── Generate LinkedIn DM + cold email (Groq LLM)
    ├── Send to Telegram with all details
    └── Track in SQLite
```

## Project Structure

```
├── config.example.yaml    # Template — copy to config.yaml
├── config.yaml            # Your secrets (gitignored)
├── requirements.txt       # Python dependencies
├── scheduler.py           # Daily orchestrator
├── dashboard.py           # Flask web dashboard (port 5000)
├── llm.py                 # Shared Groq LLM client
├── scraper/
│   ├── __init__.py        # Title filter (skip interns etc.)
│   ├── scraper.py         # Concurrent orchestrator
│   ├── linkedin.py        # Playwright LinkedIn scraper
│   ├── remoteok.py        # RemoteOK JSON API
│   ├── weworkremotely.py  # WWR RSS feeds
│   ├── wellfound.py       # Wellfound HTML scraper
│   ├── save_session.py    # One-time LinkedIn login
│   └── user_agents.py     # Browser user-agent rotation
├── tailor/
│   └── tailor.py          # Resume + cover letter → PDF
├── outreach/
│   ├── finder.py          # Contact discovery
│   ├── writer.py          # DM + email generation
│   └── outreach.py        # Wires finder + writer
├── notify/
│   └── telegram.py        # Telegram notifications
├── tracker/
│   ├── db.py              # SQLite operations
│   └── jobs.db            # Database (auto-created)
└── resumes/
    └── generated/         # Tailored PDFs per job
```

## Customisation

### Add/remove excluded job titles

Edit the `_EXCLUDE_PATTERNS` regex in `scraper/__init__.py`:

```python
_EXCLUDE_PATTERNS = re.compile(
    r"\b(intern|internship|trainee|apprentice|...)\b",
    re.IGNORECASE,
)
```

### Change the LLM model

Edit `config.yaml`:

```yaml
groq:
  model: 'llama-3.3-70b-versatile'  # or mixtral-8x7b-32768, gemma2-9b-it
```

### Skip outreach

The outreach step is non-fatal — if it fails, the pipeline continues with resume + notification. To disable it entirely, comment out the `run_outreach` call in `scheduler.py`.

## Troubleshooting

| Issue | Fix |
|---|---|
| WeasyPrint / PDF errors | Install OS libs: `brew install pango cairo gdk-pixbuf libffi` (macOS) |
| LinkedIn CAPTCHA | Run `python scraper/save_session.py` to save cookies manually |
| Groq rate limit | Free tier: 30 req/min — wait a minute or reduce job count |
| `urllib3 NotOpenSSLWarning` | Harmless on macOS with LibreSSL — ignore it |
| Wellfound 403 | Their site blocks some requests — other scrapers still work |
| `No module found` | Make sure venv is activated: `source venv/bin/activate` |

## License

MIT
