"""
models.py – Lightweight dataclasses shared across the core/ and services/ layers.

These define the data contracts between:
  analyzer.py  → classifier output
  recommender.py → recommendation output
  analyzer_service.py → top-level response dict

Phase 7 additions:
  ActivityProfile      – recent activity state (ACTIVE / MAINTAINING / RUSTY / INACTIVE)
  EffectiveRatingProfile – functional skill rating (rust-adjusted, confidence-weighted)
  LearningStageProfile – learning stage + growth zones
  LearningObjectiveProfile – coaching objective derived from stage + activity
  TagStrength          – continuous strength score (0-100) per (tag, bucket)
  LearningRoadmap      – 3-tier topic priority roadmap

The streamlit UI receives plain dicts (via asdict()) so st.dataframe stays compatible.
"""
from dataclasses import dataclass, field
from typing import Union, Optional, List, Tuple


# ── Existing models ────────────────────────────────────────────────────────────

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
    reason: str        # human-readable coaching explanation
    tag_focus: str     # the primary tag this rec targets (for diversity cap)
    score: float       # combined recommendation score (higher = better)
    learning_gain: float  # estimated educational value (0-100)


# ── Phase 7 models ─────────────────────────────────────────────────────────────

@dataclass
class ActivityProfile:
    """
    Captures the user's recent practice behaviour over the past 30 days.

    activity_state:
      ACTIVE      – actively grinding (≥15 solves, seen ≤7 days ago)
      MAINTAINING – light consistent practice (5–14 solves, ≤14 days)
      RUSTY       – infrequent or recent drop-off (1–4 solves or 15–30 days)
      INACTIVE    – no activity or not seen in >30 days
    """
    recent_solves_count: int            # unique problems solved in last 30 days
    days_since_last_active: int         # days since most recent submission
    activity_state: str                 # "ACTIVE" | "MAINTAINING" | "RUSTY" | "INACTIVE"
    recent_avg_solved_rating: Optional[float]  # avg rating of last 30 solved problems
    recent_max_solved_rating: Optional[int]    # highest rating solved in last 30 days


@dataclass
class EffectiveRatingProfile:
    """
    Functional skill rating: current rating adjusted for peak confidence,
    recent performance, and rust penalty.

    peak_weight = 0.25 × activity_factor so an inactive user's peak rating
    contributes less to their effective rating.
    """
    current_rating: int
    peak_rating: int
    recent_avg_rating: Optional[float]
    activity_factor: float   # 0.0 – 1.0
    rust_penalty: int        # subtracted from raw weighted average
    peak_weight: float       # how much peak contributes
    effective_rating: int    # the final clamped result


@dataclass
class LearningStageProfile:
    """
    Maps the user's effective rating to a named learning stage with associated zones.

    Stage boundaries match Codeforces skill inflection points:
      Foundation         < 1000
      Fundamental Growth 1000–1399
      Problem Solving    1400–1799
      Algorithmic Growth 1800–2199
      Advanced           ≥ 2200

    Zones are computed from effective_rating:
      Strong Zone  [Reff-300, Reff-100]   – where the user is comfortable
      Growth Zone  [Reff,     Reff+200]   – target zone for most recommendations
      Stretch Zone [Reff+300, Reff+500]   – aspirational, used sparingly
    """
    stage_name: str          # one of the 5 stage names above
    stage_index: int         # 0..4 (Foundation=0, Advanced=4)
    growth_zone_min: int
    growth_zone_max: int
    strong_zone_min: int
    strong_zone_max: int
    stretch_zone_min: int
    stretch_zone_max: int


@dataclass
class LearningObjectiveProfile:
    """
    The coaching objective derived from stage + activity + weakness profile.

    objective_type options:
      BUILD_FUNDAMENTALS    – beginner, focus on foundation tags
      STRENGTHEN_WEAK_TOPICS – has ≥3 weak tags, patch gaps first
      PUSH_GROWTH           – active + few weak tags, push ceiling
      RECOVER_RUST          – inactive/rusty, rebuild with comfortable problems
      MAINTAIN_SKILLS       – broad maintenance at current level
    """
    objective_type: str
    description: str         # one-line human-readable coaching message
    target_difficulty: int   # centre of the recommended difficulty window


@dataclass
class TagStrength:
    """
    Continuous strength score in [0, 100] for a (tag, difficulty bucket) pair.

    Strength uses three signals:
      - local solves × success rate at this bucket
      - weighted transfer from higher difficulty solves (harder solves count more)
    is_mastered is True when strength_score ≥ 80.
    """
    tag: str
    bucket: int              # rating bucket (e.g. 1200, 1400, …)
    solves: int
    attempts: int
    success_rate: float
    strength_score: float    # 0.0 – 100.0
    is_mastered: bool        # strength_score >= 80


@dataclass
class LearningRoadmap:
    """
    3-tier topic priority roadmap generated from tag strengths + learning stage.

    Each entry is (tag, coaching_reason, learning_gain_score).
    primary_focus   – high Learning Gain, low strength → coach hard here
    secondary_focus – moderate LG, partially explored
    avoid_for_now   – mastered or blocked by stage gate
    """
    primary_focus: List[Tuple[str, str, float]] = field(default_factory=list)
    secondary_focus: List[Tuple[str, str, float]] = field(default_factory=list)
    avoid_for_now: List[Tuple[str, str, float]] = field(default_factory=list)


# ── Phase 8 models ─────────────────────────────────────────────────────────────

@dataclass
class PracticeProblem:
    """
    A single problem in a generated practice session.

    tier:
      "Warmup"    – below target difficulty, confidence builder
      "Core"      – at target difficulty, main work
      "Challenge" – above target difficulty, stretch goal
      "Sprint-A/B/C/D" – Mixed Sprint mode explicit slots
    status: reserved for Phase 9 tracking. Always "PENDING" in Phase 8.
    """
    problem_id: str
    name: str
    rating: int
    tags: List[str]
    url: str
    focus_tag: str
    tier: str              # "Warmup" | "Core" | "Challenge" | "Sprint-A" | "Sprint-B" | "Sprint-C" | "Sprint-D"
    reason: str            # Contextual coaching explanation
    estimated_minutes: int  # Per-problem time estimate
    status: str = "PENDING"  # Phase 9 placeholder


@dataclass
class PracticeSet:
    """
    A complete generated practice session.

    mode:
      CUSTOM    – user-specified tags + rating range
      ROADMAP   – driven by Primary Focus tags from LearningRoadmap
      GROWTH    – problems in the Growth Zone
      RECOVERY  – problems in the Upper Strong Zone (rebuilds confidence)
      SPRINT    – 4-problem contest simulation (A/B/C/D difficulty structure)

    difficulty_curve: human-readable summary, e.g. "1500 → 1600 → 1700"
    estimated_duration_minutes: sum of per-problem estimates
    coaching_goal: one-line narrative explaining the purpose of this session
    """
    mode: str
    target_difficulty: int
    tags_targeted: List[str]
    coaching_goal: str
    problems: List[PracticeProblem]
    difficulty_curve: str
    estimated_duration_minutes: int
