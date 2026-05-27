"""memory.py — memory store for the earnings analyzer.

Memories live as markdown files with YAML frontmatter in memory/seed/ (hand-written)
and memory/learned/ (agent-written). Each memory has a trust class that determines
how heavily the analyzer should weigh it.
"""

import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, List, Literal, Optional

import yaml
from pydantic import BaseModel, field_validator


# Trust scores per memory type. Higher = more weight in the analyzer's reasoning.
TRUST_SCORES = {
    "seed": 1.0,
    "verified": 0.9,
    "inferred": 0.5,
    "hearsay": 0.3,
}


MemoryType = Literal["seed", "verified", "inferred", "hearsay"]


class Memory(BaseModel):
    id: str
    type: MemoryType
    applies_to: List[str]
    description: str
    body: str
    tags: List[str] = []
    source: Optional[str] = None
    created_at: str = ""
    created_by: str = ""

    @field_validator("created_at", mode="before")
    @classmethod
    def _coerce_date_to_string(cls, v: Any) -> str:
        # YAML auto-parses "2026-05-27" into a date object — coerce back to ISO string.
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        return v if v is not None else ""

    @property
    def trust(self) -> float:
        return TRUST_SCORES[self.type]


# What the agent proposes when it learns from a transcript. Same fields as Memory,
# minus the ones we assign at save time (id, created_at, created_by). Note that
# 'seed' is excluded from the type union — only humans write seed memories.
class LearnedMemoryProposal(BaseModel):
    type: Literal["verified", "inferred", "hearsay"]
    applies_to: List[str]
    description: str
    body: str
    tags: List[str] = []
    source: Optional[str] = None


class LearningOutput(BaseModel):
    new_memories: List[LearnedMemoryProposal]


def parse_memory_file(path: Path) -> Memory:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", text, re.DOTALL)
    if not m:
        raise ValueError(f"No YAML frontmatter in {path}")
    fm_text, body = m.groups()
    fm = yaml.safe_load(fm_text) or {}
    # Be tolerant of string-instead-of-list shorthand in hand-written files
    if isinstance(fm.get("applies_to"), str):
        fm["applies_to"] = [fm["applies_to"]]
    if isinstance(fm.get("tags"), str):
        fm["tags"] = [t.strip() for t in fm["tags"].split(",")]
    fm["body"] = body.strip()
    fm["id"] = path.stem
    return Memory(**fm)


def load_memories(memory_dir: Path, applies_to: Optional[str] = None) -> List[Memory]:
    """Load all memories under memory_dir. Filter by applies_to (or 'all')."""
    memories: List[Memory] = []
    if not memory_dir.exists():
        return memories
    for md_file in sorted(memory_dir.rglob("*.md")):
        try:
            mem = parse_memory_file(md_file)
        except Exception as e:
            print(f"warning: failed to load {md_file}: {e}")
            continue
        if (
            applies_to is None
            or applies_to in mem.applies_to
            or "all" in mem.applies_to
        ):
            memories.append(mem)
    # Highest-trust first so they appear at the top of the prompt
    memories.sort(key=lambda m: -m.trust)
    return memories


def format_memories_for_prompt(memories: List[Memory]) -> str:
    """Format memories as a markdown block to inject into the system prompt."""
    if not memories:
        return ""
    lines = [
        "## Your accumulated knowledge",
        "",
        "Notes you've built up across prior analyses. Each carries a trust class:",
        "- **seed**: vetted by your principal analyst (highest trust)",
        "- **verified**: cited from a real prior transcript or filing",
        "- **inferred**: your own pattern recognition from past runs",
        "- **hearsay**: a single past data point that may not generalize",
        "",
        "Use these to sharpen your analysis. Cite any memory you actually use in `used_memories`. When a memory contradicts what the current transcript says, the transcript wins.",
        "",
    ]
    for mem in memories:
        lines.append(f"### `{mem.id}` (type: {mem.type})")
        lines.append(f"_{mem.description}_")
        lines.append("")
        lines.append(mem.body)
        lines.append("")
    return "\n".join(lines)


def save_memory(mem: Memory, memory_dir: Path) -> Path:
    """Save a memory as markdown with YAML frontmatter."""
    memory_dir.mkdir(parents=True, exist_ok=True)
    path = memory_dir / f"{mem.id}.md"
    frontmatter = {
        "type": mem.type,
        "applies_to": mem.applies_to,
        "description": mem.description,
        "tags": mem.tags,
        "created_at": mem.created_at,
        "created_by": mem.created_by,
    }
    if mem.source:
        frontmatter["source"] = mem.source
    yaml_text = yaml.safe_dump(
        frontmatter, sort_keys=False, default_flow_style=False, allow_unicode=True
    )
    content = f"---\n{yaml_text}---\n{mem.body}\n"
    path.write_text(content, encoding="utf-8")
    return path


def next_memory_id(learned_dir: Path, today: str, transcript_id: str) -> str:
    """Generate a unique ID for a new learned memory.

    Format: learned_<date>_<transcript-id>_<counter>
    """
    base = f"learned_{today}_{transcript_id}"
    existing = list(learned_dir.glob(f"{base}_*.md"))
    counter = len(existing) + 1
    return f"{base}_{counter:03d}"
