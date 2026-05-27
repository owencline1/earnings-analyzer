"""
run_baseline.py — Phase F baseline pass.

Runs the analyzer in --no-memory mode on all 5 transcripts and evaluates each.
Produces evals/baseline_summary.json for side-by-side comparison with the
memory-enabled experiment_summary.json from Phase E.
"""

import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TRANSCRIPTS = [
    "transcripts/NVDA_Q1_FY26.txt",
    "transcripts/NVDA_Q2_FY26.txt",
    "transcripts/NVDA_Q3_FY26.txt",
    "transcripts/NVDA_Q4_FY26.txt",
    "transcripts/NVDA_Q1_FY27.txt",
]


def main() -> None:
    results = []
    for i, transcript in enumerate(TRANSCRIPTS, 1):
        print(f"\n{'=' * 70}")
        print(f"BASELINE RUN {i}/{len(TRANSCRIPTS)}: {transcript}")
        print(f"{'=' * 70}\n")

        subprocess.run(
            [sys.executable, "analyzer.py", transcript, "--no-memory"], check=True
        )

        transcript_id = Path(transcript).stem
        output_path = f"outputs/no_memory/{transcript_id}.json"
        subprocess.run([sys.executable, "evaluator.py", output_path], check=True)

        score_path = Path(f"evals/scores/no_memory/{transcript_id}.json")
        score_data = json.loads(score_path.read_text(encoding="utf-8"))
        results.append(
            {
                "run": i,
                "transcript": transcript_id,
                "overall_score": score_data["overall_score"],
                "fact_coverage": (
                    f"{sum(1 for f in score_data['fact_checks'] if f['covered'])}"
                    f"/{len(score_data['fact_checks'])}"
                ),
            }
        )

    print(f"\n\n{'=' * 70}")
    print("BASELINE (NO MEMORY) SUMMARY")
    print(f"{'=' * 70}")
    print(f"{'Run':<4}{'Transcript':<22}{'Score':<8}{'Facts':<10}")
    for r in results:
        print(
            f"{r['run']:<4}{r['transcript']:<22}{r['overall_score']:<8.2f}"
            f"{r['fact_coverage']:<10}"
        )

    summary_path = Path("evals/baseline_summary.json")
    summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSummary saved to {summary_path}")


if __name__ == "__main__":
    main()
