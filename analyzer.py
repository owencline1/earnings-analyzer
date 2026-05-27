"""
analyzer.py — Phase D: analyzer with memory layer.

For each transcript:
  1. Load relevant memories for the ticker.
  2. Inject them into the system prompt.
  3. Analyze the transcript and cite which memories influenced the output.
  4. Reflect on the run and propose new memories to save for next time.

Usage:
    py analyzer.py transcripts/NVDA_Q1_FY27.txt
"""

import os
import sys
from datetime import date
from pathlib import Path
from typing import List, Literal

from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from memory import (
    LearnedMemoryProposal,
    LearningOutput,
    Memory,
    format_memories_for_prompt,
    load_memories,
    next_memory_id,
    save_memory,
)

# Force UTF-8 stdout so em-dashes and arrows in model output don't crash printing
# on Windows (default cp1252 encoding).
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

load_dotenv()


# Output schema. New in Phase D: used_memories.
class Sentiment(BaseModel):
    label: Literal[
        "bearish", "mildly_bearish", "neutral", "mildly_bullish", "bullish"
    ]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class Theme(BaseModel):
    title: str
    summary: str
    evidence: str


class AnalystComparisonDetail(BaseModel):
    metric: str
    expected: str
    actual: str
    delta: str


class AnalystComparison(BaseModel):
    headline: Literal["beat", "miss", "inline", "mixed"]
    details: List[AnalystComparisonDetail]
    narrative: str


class MemoryCitation(BaseModel):
    memory_id: str
    how_used: str


class EarningsAnalysis(BaseModel):
    ticker: str
    quarter: str
    call_date: str
    tldr: str
    sentiment: Sentiment
    themes: List[Theme]
    analyst_comparison: AnalystComparison
    used_memories: List[MemoryCitation]


BASE_SYSTEM_PROMPT = """You are a senior equity research analyst at a top-tier investment firm. Your job is to read earnings call transcripts and produce structured analysis for portfolio managers.

For every transcript, produce:

1. tldr — one sentence summarizing the call's headline takeaway.
2. sentiment — your read on the overall outlook, using a 5-point ordinal scale (bearish, mildly_bearish, neutral, mildly_bullish, bullish), a confidence score 0.0-1.0, and a rationale citing specific transcript moments.
3. themes — between 3 and 7 distinct themes from the call. Each theme must include a direct quote from the transcript as evidence. Do NOT invent themes; only surface those that are clearly supported. Quality over quantity — if the call only has 3 strong themes, return 3.
4. analyst_comparison — how results compared to what analysts expected. Where the transcript contains explicit expectation references, use them. Where analyst questions reveal what they were focused on, infer expectations from those questions. Use "mixed" headline when some metrics beat and others missed.
5. used_memories — for each memory from your accumulated knowledge that influenced your analysis, include its `memory_id` and a one-sentence explanation of how you used it. If no memories were relevant, return an empty list.

Be precise. Ground every claim in the transcript. Prefer specificity over generalities. Weigh accumulated knowledge against the transcript: when a memory conflicts with what the current transcript actually says, the transcript wins."""


LEARNER_SYSTEM_PROMPT = """You have just analyzed an earnings call. Now extract durable lessons that would help your future self analyze either this same company (next quarter) or similar companies.

Propose 0-5 new memories. Quality over quantity — return an empty list if nothing worth remembering came up.

For each memory, classify the trust type:
- verified: a fact you can directly cite from this transcript (e.g., "NVIDIA introduced Vera CPU in Q1 FY27"). Provide a `source` field with where in the transcript.
- inferred: a pattern you noticed about this company or sector (e.g., "Management consistently understates near-term China headwinds in prepared remarks"). No source needed but ground it in what you just analyzed.
- hearsay: a single analyst's question or framing that may not generalize (e.g., "Reitzes (Melius) tends to ask about CapEx-to-revenue ratios"). Source: the analyst's name.

Do NOT propose memories that restate your existing seed knowledge. Only add NEW insights.

For each, specify `applies_to`: a list of tickers it applies to, or `["all"]` if it's general earnings-call wisdom."""


def build_system_prompt(memories: List[Memory]) -> str:
    if memories:
        return BASE_SYSTEM_PROMPT + "\n\n" + format_memories_for_prompt(memories)
    return BASE_SYSTEM_PROMPT


def analyze(transcript_text: str, memories: List[Memory]) -> EarningsAnalysis:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.parse(
        model="claude-opus-4-7",
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=build_system_prompt(memories),
        messages=[
            {
                "role": "user",
                "content": f"Analyze this earnings call transcript:\n\n{transcript_text}",
            }
        ],
        output_format=EarningsAnalysis,
    )
    return response.parsed_output


def learn_from_transcript(
    transcript_text: str,
    analysis: EarningsAnalysis,
    existing_memories: List[Memory],
) -> List[LearnedMemoryProposal]:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    existing_block = (
        format_memories_for_prompt(existing_memories) if existing_memories else "(none)"
    )
    user_content = f"""TRANSCRIPT:
{transcript_text}

---

ANALYSIS YOU JUST PRODUCED:
{analysis.model_dump_json(indent=2)}

---

YOUR EXISTING ACCUMULATED KNOWLEDGE (do not duplicate):
{existing_block}

---

Propose 0-5 new memories. Be selective; quality over quantity."""

    response = client.messages.parse(
        model="claude-opus-4-7",
        max_tokens=4000,
        thinking={"type": "adaptive"},
        system=LEARNER_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
        output_format=LearningOutput,
    )
    return response.parsed_output.new_memories


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_memory = "--no-memory" in sys.argv

    if not args:
        print("Usage: py analyzer.py <transcript_file> [--no-memory]")
        sys.exit(1)

    transcript_path = Path(args[0])
    transcript_text = transcript_path.read_text(encoding="utf-8")
    ticker = transcript_path.stem.split("_")[0]  # "NVDA_Q1_FY27" -> "NVDA"

    memory_dir = Path("memory")
    if no_memory:
        memories = []
        print("Running in --no-memory baseline mode (no memory loaded, no reflection step)\n")
    else:
        memories = load_memories(memory_dir, applies_to=ticker)
        print(f"Loaded {len(memories)} memories for {ticker}\n")

    print(f"Analyzing {transcript_path.name}...\n")
    analysis = analyze(transcript_text, memories)

    print(f"--- TL;DR ---\n{analysis.tldr}\n")
    print("--- Sentiment ---")
    print(
        f"{analysis.sentiment.label} (confidence: {analysis.sentiment.confidence:.0%})"
    )
    print(f"Rationale: {analysis.sentiment.rationale}\n")
    print(f"--- Themes ({len(analysis.themes)}) ---")
    for i, theme in enumerate(analysis.themes, 1):
        print(f"{i}. {theme.title}")
        print(f"   {theme.summary}")
    print("\n--- Analyst Comparison ---")
    print(f"Headline: {analysis.analyst_comparison.headline}")
    print(f"Narrative: {analysis.analyst_comparison.narrative}")

    if analysis.used_memories:
        print(f"\n--- Memory Citations ({len(analysis.used_memories)}) ---")
        for cite in analysis.used_memories:
            print(f"  {cite.memory_id}")
            print(f"    -> {cite.how_used}")
    else:
        print("\n(No memories cited.)")

    outputs_dir = Path("outputs/no_memory" if no_memory else "outputs")
    outputs_dir.mkdir(parents=True, exist_ok=True)
    output_path = outputs_dir / f"{transcript_path.stem}.json"
    output_path.write_text(analysis.model_dump_json(indent=2), encoding="utf-8")
    print(f"\nAnalysis saved to {output_path}")

    if no_memory:
        return  # baseline mode: no reflection, no learned memories written

    # Reflect: ask the model what new memories would help next time.
    print("\nReflecting on this run to propose new memories...")
    proposals = learn_from_transcript(transcript_text, analysis, memories)

    if not proposals:
        print("No new memories proposed.")
        return

    learned_dir = memory_dir / "learned"
    learned_dir.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    print(f"\n--- New Memories Proposed ({len(proposals)}) ---")
    for i, p in enumerate(proposals, 1):
        mem_id = next_memory_id(learned_dir, today, transcript_path.stem)
        mem = Memory(
            id=mem_id,
            type=p.type,
            applies_to=p.applies_to,
            description=p.description,
            body=p.body,
            tags=p.tags,
            source=p.source,
            created_at=today,
            created_by="agent",
        )
        saved_path = save_memory(mem, learned_dir)
        print(f"  {i}. [{p.type}] {p.description}")
        print(f"     saved to {saved_path}")


if __name__ == "__main__":
    main()
