"""
models.py – Lightweight dataclasses shared across the core/ and services/ layers.

These define the data contracts between:
  analyzer.py  → classifier output
  recommender.py → recommendation output
  analyzer_service.py → top-level response dict

The streamlit UI receives plain dicts (via asdict()) so st.dataframe stays compatible.
"""
from dataclasses import dataclass, field
from typing import Union


@dataclass
class UserProfile:
    handle: str
    rating: int
    max_rating: int
    rank: str
    max_rank: str
    first_name: str = ""
    last_name: str = ""

    @property
    def display_name(self) -> str:
        name = f"{self.first_name} {self.last_name}".strip()
        return name if name else self.handle


@dataclass
class SubmissionStats:
    attempted_count: int
    solved_count: int
    failed_attempts: int
    successful_attempts: int
    success_rate: float   # percentage, 0.0 – 100.0


@dataclass
class TagStats:
    """Per-(tag, bucket) classification result."""
    tag: str
    bucket: Union[int, tuple]   # int for rating-bucket, tuple for rank-bucket
    attempts: int
    solved: int
    success_rate: float          # 0.0 – 1.0
    area_type: str               # "weak" | "unexplored"


@dataclass
class Recommendation:
    problem_id: str
    name: str
    rating: int
    tags: list
    url: str
    reason: str      # human-readable evidence string
    tag_focus: str   # the primary tag this rec targets (for diversity cap)
    priority: int    # lower = more important; used for display sort
