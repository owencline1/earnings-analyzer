"""
run_experiment.py — Phase E: 5-run improvement experiment.

Runs analyzer + evaluator on 5 NVDA transcripts in chronological order. Memory
accumulates between runs. At the end, prints a summary table showing the score
curve and how the memory store grew.

Usage:
    py run_experiment.py
"""

import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Chronological order — memory should be cleanest if we start at the oldest
# transcript so the agent learns forward through time.
TRANSCRIPTS = [
    "transcripts/NVDA_Q1_FY26.txt",
    "transcripts/NVDA_Q2_FY26.txt",
    "transcripts/NVDA_Q3_FY26.txt",
    "transcripts/NVDA_Q4_FY26.txt",
    "transcripts/NVDA_Q1_FY27.txt",
]

VENV_PY = sys.executable  # the python running this script — already in venv


def count_memories() -> tuple[int, int]:
    seed = (
        len(list(Path("memory/seed").glob("*.md")))
        if Path("memory/seed").exists()
        else 0
    )
    learned = (
        len(list(Path("memory/learned").glob("*.md")))
        if Path("memory/learned").exists()
        else 0
    )
    return seed, learned


def main() -> None:
    results = []
    for i, transcript in enumerate(TRANSCRIPTS, 1):
        seed_before, learned_before = count_memories()
        print(f"\n{'=' * 70}")
        print(
            f"RUN {i}/{len(TRANSCRIPTS)}: {transcript}   "
            f"(memory state: {seed_before} seed + {learned_before} learned)"
        )
        print(f"{'=' * 70}\n")

        subprocess.run([VENV_PY, "analyzer.py", transcript], check=True)

        transcript_id = Path(transcript).stem
        output_path = f"outputs/{transcript_id}.json"
        subprocess.run([VENV_PY, "evaluator.py", output_path], check=True)

        score_path = Path(f"evals/scores/{transcript_id}.json")
        score_data = json.loads(score_path.read_text(encoding="utf-8"))

        seed_after, learned_after = count_memories()
        results.append(
            {
                "run": i,
                "transcript": transcript_id,
                "overall_score": score_data["overall_score"],
                "fact_coverage": (
                    f"{sum(1 for f in score_data['fact_checks'] if f['covered'])}"
                    f"/{len(score_data['fact_checks'])}"
                ),
                "memories_before": seed_before + learned_before,
                "memories_after": seed_after + learned_after,
                "memories_added": learned_after - learned_before,
            }
        )

    print(f"\n\n{'=' * 70}")
    print("EXPERIMENT SUMMARY")
    print(f"{'=' * 70}")
    header = (
        f"{'Run':<4}{'Transcript':<22}{'Score':<8}{'Facts':<10}"
        f"{'Mem (before/after)':<22}{'Added':<6}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['run']:<4}{r['transcript']:<22}{r['overall_score']:<8.2f}"
            f"{r['fact_coverage']:<10}"
            f"{r['memories_before']}/{r['memories_after']:<18}"
            f"{r['memories_added']:<6}"
        )

    summary_path = Path("evals/experiment_summary.json")
    summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSummary saved to {summary_path}")


if __name__ == "__main__":
    main()
