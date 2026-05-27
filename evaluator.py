"""
evaluator.py — Phase C eval harness.

Reads an analysis JSON, the transcript it came from, a rubric, and a list of
must-include facts. Asks Claude to grade the analysis. Saves a structured
score to evals/scores/<transcript_id>.json.

Usage:
    py evaluator.py outputs/NVDA_Q1_FY27.json
"""

import json
import os
import sys
from pathlib import Path
from typing import List

from anthropic import Anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Windows console defaults to cp1252; force UTF-8 so unicode in judge comments
# (arrows, em-dashes, etc.) doesn't crash the print.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

load_dotenv()


class CriterionScore(BaseModel):
    name: str  # accuracy | grounding | specificity | coverage | analyst_comparison
    score: int = Field(ge=1, le=5)
    comment: str


class FactCheck(BaseModel):
    fact: str
    covered: bool
    notes: str


class EvalResult(BaseModel):
    transcript_id: str
    overall_score: float = Field(ge=0.0, le=1.0)
    criterion_scores: List[CriterionScore]
    fact_checks: List[FactCheck]
    summary: str


JUDGE_SYSTEM_PROMPT = """You are a senior portfolio manager evaluating an equity analyst's written analysis of an earnings call. You have just read the full transcript yourself. You will grade the analysis against a rubric and check it against a list of must-include facts.

For each rubric criterion, assign a score 1-5 per the rubric's scoring guide.

For fact-checking, mark each must-include fact as covered (true) or not (false), with a brief note on where in the analysis it was covered (or what's missing if not).

The overall_score is the average rubric score divided by 5 (so it ranges 0.0 to 1.0).

Be a tough but fair grader. Don't reward vague generalities — push for specificity. Don't penalize the analysis for facts that weren't in the transcript itself."""


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def load_golden_facts(path: Path) -> List[str]:
    """Parse a markdown bullet list into a list of facts."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line[2:].strip() for line in lines if line.startswith("- ")]


def evaluate(
    analysis: dict,
    transcript: str,
    rubric: str,
    golden_facts: List[str],
    transcript_id: str,
) -> EvalResult:
    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    facts_block = (
        "\n".join(f"- {f}" for f in golden_facts)
        if golden_facts
        else "(none provided — return an empty fact_checks list)"
    )

    user_content = f"""TRANSCRIPT:
{transcript}

---

ANALYSIS TO GRADE:
{json.dumps(analysis, indent=2)}

---

RUBRIC:
{rubric}

---

MUST-INCLUDE FACTS:
{facts_block}

---

Grade the analysis. Compute overall_score as the average of the criterion scores divided by 5."""

    response = client.messages.parse(
        model="claude-opus-4-7",
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=JUDGE_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
        output_format=EvalResult,
    )

    result = response.parsed_output
    result.transcript_id = transcript_id  # overwrite whatever the model put
    return result


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: py evaluator.py <analysis_json>")
        sys.exit(1)

    analysis_path = Path(sys.argv[1])
    transcript_id = analysis_path.stem  # e.g., "NVDA_Q1_FY27"

    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    transcript = load_text(Path(f"transcripts/{transcript_id}.txt"))
    rubric = load_text(Path("evals/rubric.md"))
    golden_facts = load_golden_facts(Path(f"evals/golden/{transcript_id}.md"))

    print(f"Evaluating {analysis_path.name}...\n")
    result = evaluate(analysis, transcript, rubric, golden_facts, transcript_id)

    print(f"=== Overall Score: {result.overall_score:.2f} ===\n")
    print("Criterion Scores:")
    for cs in result.criterion_scores:
        print(f"  {cs.name}: {cs.score}/5")
        print(f"    {cs.comment}")

    if result.fact_checks:
        covered = sum(1 for fc in result.fact_checks if fc.covered)
        print(f"\nFact Coverage: {covered}/{len(result.fact_checks)}")
        for fc in result.fact_checks:
            mark = "[+]" if fc.covered else "[-]"
            print(f"  {mark} {fc.fact}")
            if fc.notes and not fc.covered:
                print(f"      missing: {fc.notes}")

    print(f"\nSummary: {result.summary}")

    # Mirror the input path structure so no-memory baseline scores don't overwrite
    # the memory-enabled scores.
    is_baseline = "no_memory" in analysis_path.parts
    scores_dir = Path("evals/scores/no_memory" if is_baseline else "evals/scores")
    scores_dir.mkdir(parents=True, exist_ok=True)
    score_path = scores_dir / f"{transcript_id}.json"
    score_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    print(f"\nFull score saved to {score_path}")


if __name__ == "__main__":
    main()
