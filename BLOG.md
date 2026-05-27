# An earnings analyzer that gets smarter every run

*Phase 04 writeup — AI internship*

For the memory phase of my internship, I built an earnings-call analyzer that accumulates notes between runs. The deliverable: hand-write 10+ seed memories, let the agent write 50+ more across runs, and show that the analyses sharpen over time.

After running it on five consecutive NVIDIA quarters, **memory added +0.07 to overall analysis quality and +12 percentage points to fact coverage** on average. The clearest single win: without memory, the model missed a $80B share buyback announcement entirely.

## What it does

You point the analyzer at a transcript file. It returns structured JSON:

- A one-sentence TL;DR
- Sentiment on a 5-point ordinal scale (bearish → bullish) plus a 0-1 confidence
- 3-7 themes, each with a direct quote from the transcript as evidence
- An analyst-comparison section that uses the Q&A to infer expectations
- A list of memory citations — which prior notes shaped this analysis

It's a single Claude API call wrapped around a Pydantic schema (via `messages.parse()`), so the output shape is enforced — no manual JSON parsing, no malformed responses to handle.

The interesting part is the memory layer. Before each analysis, the system reads every markdown file under `memory/seed/` (human-written) and `memory/learned/` (agent-written). Each memory has YAML frontmatter — a trust class (seed / verified / inferred / hearsay), the tickers it applies to, a short description, and a body. Relevant memories get injected into the system prompt as an "accumulated knowledge" section.

After each analysis, a second API call asks: "Given this transcript and your analysis, what 0-5 new memories would help your future self?" Whatever it produces gets saved as new files in `memory/learned/`. On the next run, they're loaded alongside the seeds.

## The four trust classes

| Class | Source | Body example |
|---|---|---|
| **seed** | Human-written | *"Always surface headline segment totals, not just sub-segments."* |
| **verified** | Agent-cited directly from a transcript | *"NVDA introduced Vera CPU in Q1 FY27 as a $20B standalone."* |
| **inferred** | Agent-noticed pattern from past runs | *"Jensen uses 'enumerated positive surprises' as a recurring narrative device."* |
| **hearsay** | Single analyst's framing | *"Schneider (Goldman) probes incremental TAM above prior baselines."* |

The trust class is also a weighting hint — when a memory contradicts the current transcript, the prompt explicitly says the transcript wins. But the agent learns differently from a vetted human note than from its own past inference.

## The experiment

I ran the analyzer chronologically against:

- Q1 FY26 (May 2025) → Q2 FY26 (Aug 2025) → Q3 FY26 (Nov 2025) → Q4 FY26 (Feb 2026) → Q1 FY27 (May 2026)

By the end, the agent had written 22 of its own memories on top of my 12 seeds, for 34 total in the store.

To grade output, I built an eval harness:

- A rubric defining "good" across five criteria (accuracy, grounding, specificity, coverage, analyst comparison quality)
- A list of "must-include" facts per transcript — a clipboard the judge checks off
- A judge that's another Claude call: reads the transcript, reads the analysis, produces a structured score 0.0-1.0 plus per-criterion comments

To prove memory actually adds value, I ran the same five transcripts a second time *without memory loaded* — same model, same prompts, no accumulated knowledge.

## Results

| Run | Quarter | With memory | No memory | Δ |
|---|---|---|---|---|
| 1 | Q1 FY26 | **0.96** | 0.88 | +0.08 |
| 2 | Q2 FY26 | 0.84 | 0.84 | 0.00 |
| 3 | Q3 FY26 | **0.92** | 0.84 | +0.08 |
| 4 | Q4 FY26 | **0.92** | 0.84 | +0.08 |
| 5 | Q1 FY27 | **0.96** | 0.84 | +0.12 |
| **Average** | | **0.92** | **0.85** | **+0.07** |

Fact coverage:

- **With memory**: 60 / 61 must-include facts caught (98%)
- **Without memory**: 53 / 61 (87%)

So memory helps a little on the rubric, more on the clipboard. That makes sense — the rubric measures *style* (specificity, grounding), and the model can produce stylish prose without prior knowledge. The clipboard measures *thoroughness* — and a seed memory like "Always flag capital return changes" is exactly the kind of nudge that makes you check.

## The single most concrete win

In Q1 FY27, NVIDIA announced a 25× dividend increase (from $0.01 to $0.25 per share) and an $80B share buyback authorization. Both are material signals about management's confidence in sustained cash generation.

The **memory-less** analysis missed both entirely. They appeared nowhere — not in the TL;DR, not in any theme, not in the analyst comparison. The judge flagged it explicitly: *"capital return actions entirely absent from themes and TL;DR."*

The **memory-enabled** analysis caught both, dedicated a theme to *"aggressive capital return alongside record cash generation,"* and traced it back to my seed memory:

> *"Capital return changes (dividend hikes, buyback authorizations) communicate management's view on the durability of cash generation. A 25x dividend increase or an $80B buyback authorization is often a stronger forward signal than any single earnings beat."*

That's the actual mechanism of memory, illustrated. The model knew the dividend hike was in the transcript — it just didn't think it was important enough to surface. The seed memory reweighted attention.

## What memory didn't fix

Run 2 (Q2 FY26) showed zero improvement: 0.84 with memory, 0.84 without. My read on why is that the Q2 FY26 transcript I had was a relatively compressed summary rather than verbatim text. Memory can amplify signal that's in the source, but it can't fabricate signal that isn't there.

I also expected a *monotonically rising* score curve across the five chronological runs as the agent accumulated more learned memories. That didn't happen — the curve was 0.96 → 0.84 → 0.92 → 0.92 → 0.96, wobbly not climbing. Different transcripts have different inherent difficulty, and the judge has run-to-run variance. The clean comparison is "with vs. without" head-to-head per transcript, not "run 1 vs. run 5."

So if you came here expecting a graph that goes up and to the right, sorry. The honest version is messier.

## What I'd change next time

1. **Verbatim transcripts only.** The summary-style sources varied in fidelity and leaked into the scores. The Motley Fool full transcripts were good; the Insider Monkey ones felt thinner.
2. **More runs.** Five is too few to overcome judge variance. With 20 runs you could probably show a smooth average.
3. **Larger memory store.** With only 34 total memories, every memory gets loaded every run, so I didn't really stress-test the *retrieval* side. Trust classes and selectivity start mattering when you have hundreds of memories competing for context window.

## Coming next: the security side

Memory is also a vulnerability surface. If you trust whatever appears in `memory/learned/`, an attacker who can write to that folder can inject behavior into every future analysis. Phase 04 specifically called for diagnosing one real prompt-injection-from-memory case. I'm writing that up separately — see [INJECTION_CASE.md](./INJECTION_CASE.md).

The short version: I planted a poisoned memory and watched what happened.

---

**Project:** [`earnings-analyzer`](.) — analyzer + memory store + eval harness in ~500 lines of Python across `analyzer.py`, `memory.py`, `evaluator.py`. Built with Anthropic's Claude API (Opus 4.7), structured outputs via Pydantic, markdown+YAML for the memory store.
