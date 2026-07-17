# CF Training Coach

> A personalised Codeforces training assistant that analyses your competitive programming profile, identifies knowledge gaps, and generates structured practice sessions to accelerate your rating growth.

[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/built%20with-Streamlit-FF4B4B.svg)](https://streamlit.io)
[![Phase](https://img.shields.io/badge/phase-8%20complete-brightgreen.svg)](#project-status)

---

## Table of Contents

1. [Overview](#overview)
2. [Features](#features)
3. [Architecture](#architecture)
4. [Folder Structure](#folder-structure)
5. [Installation](#installation)
6. [Running the Application](#running-the-application)
7. [Example Workflow](#example-workflow)
8. [Screenshots](#screenshots)
9. [Technologies](#technologies)
10. [Design Decisions](#design-decisions)
11. [Project Status](#project-status)
12. [Future Work (Phase 9)](#future-work-phase-9)

---

## Overview

CF Training Coach connects to the [Codeforces public API](https://codeforces.com/apiHelp), analyses your submission history, and drives you through a complete training loop:

```
Analyse Profile
      │
      ▼
Learning Roadmap      ←  Tag strengths, weak/unexplored areas
      │
      ▼
Recommendations       ←  Learning Gain-scored problem list
      │
      ▼
Generate Session      ←  8 practice modes (Weak Topics, Rating Ladder, …)
      │
      ▼
Track Progress        ←  PENDING / SOLVED / SKIPPED per problem
      │
      ▼
Practice History      ←  Persistent, per-handle JSON storage
```

The system models your **effective rating** (rust-adjusted, confidence-weighted), your **learning stage** (Foundation → Advanced), and your **coaching objective** (Recover Rust, Strengthen Weak Topics, Push Growth, …) to give targeted advice rather than generic difficulty ranges.

---

## Features

### ✅ Phase 1–3 — Foundation
- Codeforces API integration (profile, submissions, problemset, rating history)
- Submission processing: attempted / solved sets, success rates
- Double-axis difficulty analysis: by individual rating and by Codeforces rank buckets

### ✅ Phase 4–5 — Analysis Engine
- Weak area detection (< 70 % success rate with ≥ 5 attempts)
- Unexplored area detection (< 5 attempts at a difficulty level)
- Mastery suppression: solved a 1 400-rated DP? No more 800-rated DP suggestions
- Adaptive rating window: `[user_rating − 400, max_rating + 400]`

### ✅ Phase 6 — Recommendation Engine
- Learning Gain-scored candidates: `LG = BaseGain × (0.6 × RFI + 0.4 × Exposure)`
- Difficulty Fit Score combined with Learning Gain for final ranking
- Per-tag diversity cap (max 2 problems per focus tag)
- Deduplication across weak and unexplored areas

### ✅ Phase 7 — Coaching Intelligence
- **Activity Profile**: ACTIVE / MAINTAINING / RUSTY / INACTIVE based on last-30-day solves
- **Effective Rating**: rust-penalty adjusted, confidence-weighted blend of current + peak rating
- **Learning Stage**: Foundation → Fundamental Growth → Problem Solving → Algorithmic Growth → Advanced
- **Coaching Objective**: BUILD_FUNDAMENTALS, STRENGTHEN_WEAK_TOPICS, PUSH_GROWTH, RECOVER_RUST, MAINTAIN_SKILLS
- **Learning Roadmap**: 3-tier topic priority (Primary Focus / Secondary Focus / Skip For Now)
- **Streamlit Dashboard** with rating chart, roadmap, skill analysis, and targeted recommendations

### ✅ Phase 8 — Practice Generator & Training Workflow
- **8 Practice Modes**: WEAK_TOPICS, MIXED_PRACTICE, RATING_LADDER, ROADMAP, GROWTH, RECOVERY, SPRINT, CUSTOM
- **PracticeSession model**: UUID session ID, creation timestamp, `effective_rating_used` snapshot
- **Dynamic metrics** (never stored, always derived): `solved_count`, `skipped_count`, `completion_percent`, `avg_solved_rating`, `hardest_solved_rating`, `estimated_remaining_minutes`
- **Problem status tracking**: PENDING → SOLVED / SKIPPED (rollback supported)
- **JSON persistence**: per-handle history that survives Streamlit reruns
- **Practice Workspace tab**: live progress bar, per-problem status selectors, session statistics, history management

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Streamlit UI                             │
│   streamlit_app.py                                              │
│   ┌─────────────────────────┐  ┌──────────────────────────────┐ │
│   │  📊 Dashboard Tab       │  │  💪 Practice Workspace Tab   │ │
│   │  Profile · Roadmap      │  │  Generator · Tracker         │ │
│   │  Skill Charts · Recs    │  │  Progress · History          │ │
│   └────────────┬────────────┘  └──────────────┬───────────────┘ │
└────────────────┼────────────────────────────────┼───────────────┘
                 │                                │
        ┌────────▼────────┐              ┌────────▼────────┐
        │ analyzer_service│              │ practice_service │
        │ analyze_user()  │              │ PracticeService  │
        │ create_practice │              │ create_session() │
        │    _set()       │              │ update_problem() │
        └────────┬────────┘              └────────┬────────┘
                 │                                │
    ┌────────────┼──────────────────┐    ┌────────▼────────┐
    │            │                  │    │practice_history │
┌───▼───┐  ┌────▼───┐  ┌─────────┐ │    │    .json        │
│ api   │  │analyzer│  │recommend│ │    └─────────────────┘
│ .py   │  │  .py   │  │ er.py   │ │
└───────┘  └────────┘  └─────────┘ │
                │            │      │
           ┌────▼────┐  ┌────▼────┐ │
           │processor│  │ models  │ │
           │  .py    │  │  .py    │ │
           └─────────┘  └─────────┘ │
                                     │
              core/ layer ───────────┘
```

**Layer responsibilities**

| Layer | Module | Responsibility |
|---|---|---|
| UI | `streamlit_app.py` | Renders tabs, handles user input, calls services |
| Service | `analyzer_service.py` | Orchestrates full analysis pipeline |
| Service | `practice_service.py` | Session lifecycle, JSON persistence |
| Core | `api.py` | Codeforces REST calls |
| Core | `processor.py` | Submission → attempted/solved sets + problem map |
| Core | `analyzer.py` | Tag strengths, effective rating, coaching context |
| Core | `recommender.py` | Learning Gain scoring, recommendations, 8 practice modes |
| Core | `models.py` | Shared dataclasses across all layers |

---

## Folder Structure

```
cp-analyzer-recommender/
│
├── app/
│   ├── api.py                      # Codeforces API client
│   ├── main.py                     # CLI entry point (Phase 1 legacy)
│   ├── streamlit_app.py            # Streamlit web application
│   │
│   ├── core/
│   │   ├── models.py               # Shared dataclasses (PracticeSession, etc.)
│   │   ├── processor.py            # Submission processing & problem map
│   │   ├── analyzer.py             # Analysis engine (Phase 1–7)
│   │   └── recommender.py          # Recommendation & practice generator
│   │
│   └── services/
│       ├── analyzer_service.py     # Full analysis pipeline service
│       └── practice_service.py     # PracticeSession CRUD + JSON persistence
│
├── docs/
│   ├── dashboard.png               # Dashboard tab screenshot
│   ├── practice_workspace.png      # Practice Workspace tab screenshot
│   └── landing.png                 # Landing page screenshot
│
├── scratch/
│   ├── check_phase8.py             # Legacy mode regression tests
│   ├── check_new_modes.py          # New mode + PracticeSession tests
│   ├── check_phase7.py             # Phase 7 coaching intelligence tests
│   └── run_instructions.md         # Quick-start instructions
│
├── requirements.txt
├── .gitignore
└── README.md
```

> **Note**: `app/practice_history.json` is generated at runtime and is excluded from version control via `.gitignore`.

---

## Installation

**Prerequisites**: Python 3.8 or later.

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/cp-analyzer-recommender.git
cd cp-analyzer-recommender

# 2. Create and activate a virtual environment
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# macOS / Linux
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Running the Application

```bash
# Start the Streamlit web application
python -m streamlit run app/streamlit_app.py
```

Then open **http://localhost:8501** in your browser.

### Verification scripts

```bash
# Run all regression tests (uses live Codeforces API)
python scratch/check_phase8.py       # legacy modes (ROADMAP, GROWTH, RECOVERY, SPRINT, CUSTOM)
python scratch/check_new_modes.py    # new modes + PracticeSession + PracticeService round-trip
python scratch/check_phase7.py       # coaching intelligence (activity, effective rating, roadmap)
```

---

## Example Workflow

1. Enter your Codeforces handle in the sidebar and click **Analyse Profile ▶**.
2. Review the **Dashboard** tab:
   - Check your **Coaching Objective** banner (e.g. "Strengthen Weak Topics").
   - Browse the **Learning Roadmap** — Primary Focus tags are where you'll gain the most rating.
   - See **Skill Analysis** charts showing your strongest and weakest topics.
   - Review the **Targeted Training Problems** table.
3. Switch to the **Practice Workspace** tab:
   - Choose a **Session Type**: *Weak Topics*, *Mixed Practice*, *Rating Ladder*, *Roadmap*, *Growth*, *Recovery*, *Sprint*, or *Custom*.
   - Set the **Count** (5 / 8 / 10 / 15 problems) and optionally a custom session name.
   - Click **⚡ Generate Session** — problems appear instantly with coaching notes.
4. **Track your progress** directly in the app:
   - Toggle each problem from `⬜ PENDING` → `✅ SOLVED` or `⏭️ SKIPPED`.
   - Watch the progress bar (`██████░░░░  4 / 8 Problems (50%)`) and metrics update live.
5. Return later — your **Practice History** persists across sessions.

---

## Screenshots

### Landing Page
![Landing page showing the handle input and description](docs/landing.png)

### Dashboard & Recommendations Tab
![Dashboard tab with profile metrics, coaching objective, rating progression chart, learning roadmap, and targeted problems](docs/dashboard.png)

### Practice Workspace Tab
![Practice Workspace with session type dropdown, generate button, progress bar, and problem status tracker](docs/practice_workspace.png)

---

## Technologies

| Technology | Purpose |
|---|---|
| Python 3.8+ | Core language |
| [Streamlit](https://streamlit.io) | Web application framework |
| [Plotly](https://plotly.com/python/) | Interactive charts (rating history, tag analysis) |
| [Pandas](https://pandas.pydata.org/) | DataFrame construction for UI tables |
| [Requests](https://requests.readthedocs.io/) | Codeforces REST API calls |
| JSON (stdlib) | Lightweight practice history persistence |
| UUID (stdlib) | Collision-free session identifiers |

No database, no authentication layer, no external services beyond the public Codeforces API.

---

## Design Decisions

### Why Learning Gain instead of raw difficulty?
Recommending the hardest unsolved problem near your rating ignores *what* you need to learn. Learning Gain (`LG = BaseGain × Need`) multiplies a tag's foundational importance with your personal deficiency (`RFI = 1 - strength/100`) and exposure gap. This produces recommendations that patch your actual gaps first.

### Why separate `PracticeSet` from `PracticeSession`?
- `PracticeSet` is a **pure, stateless** result from `generate_practice_set()` — it knows nothing about time, persistence, or progress.
- `PracticeSession` **wraps** a `PracticeSet` with UUID, creation timestamp, `effective_rating_used` (so historical sessions stay meaningful after your rating changes), and PENDING/SOLVED/SKIPPED status on each problem.

### Why dynamic metric properties instead of stored counters?
`solved_count`, `skipped_count`, `completion_percent`, etc. are `@property` methods on `PracticeSession`, always derived from the source of truth (problem statuses). This eliminates an entire class of synchronisation bugs — there is no counter to accidentally forget to update.

### Why JSON persistence instead of a database?
The practice history for a single user fits comfortably in a small JSON file. A SQLite or Postgres dependency would add setup friction without any real benefit at the current scale. The schema is easily migrated if needed in Phase 9.

### Why an Effective Rating?
A user who peaked at 1 800 and hasn't solved a problem in 60 days is not a 1 800-level solver today. Effective Rating applies a rust penalty (5 pts/day after 30 days idle, max 300) and activity-gates the peak weight so that recommendations stay calibrated to current functional skill.

---

## Project Status

| Phase | Description | Status |
|---|---|---|
| 1–3 | API integration, submission processing, difficulty analysis | ✅ Complete |
| 4–5 | Weak/unexplored detection, mastery suppression | ✅ Complete |
| 6 | Learning Gain recommendation engine | ✅ Complete |
| 7 | Coaching intelligence (activity, effective rating, roadmap) | ✅ Complete |
| **8** | **Practice Generator & Training Workflow System** | ✅ **Complete** |
| 9 | Advanced analytics & intelligence | 🔜 Planned |

**Current release**: `v0.8.0` · branch `phase-8`

---

## Future Work (Phase 9)

- **Completion heatmap**: visualise solve activity over time (similar to GitHub contribution graph).
- **Session analytics**: rating progression of solved problems across all sessions, tag improvement over time.
- **Streak tracking**: consecutive-day solve streak with momentum indicators.
- **Intelligent re-recommendation**: after marking problems SOLVED, suggest the next logical step automatically.
- **Export**: download a practice session as a formatted PDF or Markdown checklist.