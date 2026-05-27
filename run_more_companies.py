"""
run_more_companies.py — Phase F+ extension: run analyzer on additional AI companies
to push the agent-written memory count past 50.

Skips the evaluator step (no golden files for these; the goal is memory accumulation).
"""

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TRANSCRIPTS = [
    "transcripts/MSFT_Q3_FY26.txt",
    "transcripts/GOOGL_Q1_2026.txt",
    "transcripts/META_Q1_2026.txt",
    "transcripts/AMD_Q1_2026.txt",
    "transcripts/PLTR_Q1_2026.txt",
]


def count_learned() -> int:
    d = Path("memory/learned")
    return len(list(d.glob("*.md"))) if d.exists() else 0


def main() -> None:
    print(f"Starting learned-memory count: {count_learned()}")
    for i, transcript in enumerate(TRANSCRIPTS, 1):
        print(f"\n{'=' * 70}")
        print(f"RUN {i}/{len(TRANSCRIPTS)}: {transcript}")
        print(f"{'=' * 70}\n")
        subprocess.run([sys.executable, "analyzer.py", transcript], check=True)
        print(f"Learned memories so far: {count_learned()}")
    print(f"\n{'=' * 70}")
    print(f"FINAL learned-memory count: {count_learned()}")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
