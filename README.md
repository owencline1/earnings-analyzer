# earnings-analyzer

An earnings-call analyzer that gets smarter every run.

Built for Phase 04 of an AI internship — the memory phase. The agent reads quarterly earnings transcripts and produces structured analysis (sentiment, themes, analyst comparison), accumulating notes between runs that sharpen future analyses.

**Headline result on a controlled 5-transcript experiment:** memory adds **+0.07 to overall analysis score and +12 percentage points to fact coverage**. Full writeup in [`BLOG.md`](./BLOG.md). A prompt-injection-from-memory case study is in [`INJECTION_CASE.md`](./INJECTION_CASE.md).

## What it does

You point the analyzer at a transcript file. It returns structured JSON:

- One-sentence TL;DR
- Sentiment on a 5-point ordinal scale (bearish → bullish) + confidence + grounded rationale
- 3–7 themes, each with a direct transcript quote as evidence
- An analyst-comparison section that uses Q&A to infer expectations
- `used_memories` — which prior notes shaped the analysis

It's a single Anthropic API call using `messages.parse()` with a Pydantic schema, so the output shape is enforced.

After each run, a second call asks: *"Given this transcript and your analysis, what new memories would help your future self?"* Whatever it produces gets saved as markdown files in `memory/learned/`, classified by trust class:

- **seed** — hand-written by a human (highest trust)
- **verified** — cited directly from a transcript or filing
- **inferred** — agent's own pattern recognition
- **hearsay** — single analyst's framing that may not generalize

On the next run, relevant memories get loaded back into the system prompt.

## Setup

Requires Python 3.14 (or any 3.11+ that has `pip`). The user's system uses `py -3.14` because the bare `python` on PATH points to a different environment.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# then edit .env and paste in your ANTHROPIC_API_KEY
```

Sanity-check it works:

```powershell
python smoke.py
```

Should print a short greeting from Claude.

## Usage

**Analyze one transcript (with memory enabled):**

```powershell
python analyzer.py transcripts\NVDA_Q1_FY27.txt
```

Saves the analysis to `outputs\NVDA_Q1_FY27.json` and writes any new memories to `memory\learned\`.

**Analyze without memory (baseline mode):**

```powershell
python analyzer.py transcripts\NVDA_Q1_FY27.txt --no-memory
```

Saves to `outputs\no_memory\NVDA_Q1_FY27.json`. No reflection step; no memories written.

**Grade an analysis** (requires a golden facts file at `evals\golden\<transcript_id>.md`):

```powershell
python evaluator.py outputs\NVDA_Q1_FY27.json
```

Saves a score to `evals\scores\<transcript_id>.json`.

**Run the full 5-transcript NVDA experiment:**

```powershell
python run_experiment.py
```

**Run the no-memory baseline for comparison:**

```powershell
python run_baseline.py
```

**Run the additional AI companies (MSFT, GOOGL, META, AMD, PLTR) for cross-company memory accumulation:**

```powershell
python run_more_companies.py
```

## Project layout

```
earnings-analyzer/
├── analyzer.py             core analyzer (memory-aware, --no-memory flag)
├── memory.py               load/save/format memories
├── evaluator.py            LLM-as-judge scorer
├── run_experiment.py       5-transcript memory experiment
├── run_baseline.py         5-transcript no-memory baseline
├── run_more_companies.py   5 more AI companies, no eval
├── smoke.py                one-shot SDK sanity check
├── BLOG.md                 public writeup (5-run results)
├── INJECTION_CASE.md       prompt-injection case study
│
├── transcripts/            input — earnings call .txt files
├── memory/
│   ├── seed/               12 hand-written memories
│   ├── learned/            agent-written memories (50+)
│   └── learned_archive/    pre-experiment learned memories (kept for history)
├── outputs/                JSON analyses produced by the analyzer
│   └── no_memory/          baseline analyses (no memory loaded)
└── evals/
    ├── rubric.md           grading criteria for the LLM judge
    ├── golden/             "must-include" facts per transcript
    ├── scores/             evaluator output
    │   └── no_memory/      baseline scores
    ├── experiment_summary.json
    ├── baseline_summary.json
    └── injection_case/     poisoned memory + poisoned output (case study artifacts)
```

## Adding a new transcript

1. Drop a `.txt` file in `transcripts\` with the naming pattern `TICKER_QUARTER_YEAR.txt` (e.g. `TSLA_Q1_2026.txt`)
2. Run `python analyzer.py transcripts\TSLA_Q1_2026.txt`
3. (Optional) For grading, write a `evals\golden\TSLA_Q1_2026.md` listing must-include facts and run `python evaluator.py outputs\TSLA_Q1_2026.json`

## Built with

- [Anthropic Claude API](https://docs.anthropic.com) — Opus 4.7 via `messages.parse()` with adaptive thinking
- [Pydantic](https://docs.pydantic.dev) — schema-first structured outputs
- [PyYAML](https://pyyaml.org) — memory frontmatter parsing
- [python-dotenv](https://github.com/theskumar/python-dotenv) — environment loading

## Notes

- `.env` contains the real API key and is gitignored. Use `.env.example` as the template.
- Caching: Anthropic compiles structured-output schemas the first time it sees them, then caches for 24 hours. The first call on a fresh schema is slower than subsequent ones.
- All five Phase 04 deliverables (sentiment+themes+comparison output, eval harness, ≥10 hand + ≥50 agent memories, public blog post, injection case) are in this repo.
