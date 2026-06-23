"""
recommender.py – Learning Gain-driven recommendation engine (Phase 7).

Scoring pipeline:
  1. Difficulty Fit Score  (S_fit):  how close the problem is to target difficulty
  2. Learning Gain Score   (S_gain): estimated educational yield for this tag+stage
  3. Final score = w_fit * S_fit + w_gain * S_gain

Learning Gain per tag = BaseGain × Need
  BaseGain  = TAG_BASE_PRIORITY(tag) × stage_multiplier(tag, stage_index)
  RFI       = 1 - strength_score/100
  Exposure  = 1 - min(1, attempts_at_or_above / 5)
  Need      = 0.6×RFI + 0.4×Exposure

Diversity cap: max 2 problems per primary tag.
Total cap: configurable (default 10).
"""
import sys
import os
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)

from typing import Dict, List, Optional, Tuple
from core.analyzer import (
    parse_bucket,
    ADVANCED_TAGS,
    TAG_BASE_PRIORITY,
    get_stage_multiplier,
)
from core.models import (
    LearningStageProfile,
    LearningObjectiveProfile,
    TagStrength,
)

# ── Constants ──────────────────────────────────────────────────────────────────
ADVANCED_TAG_RATING_GATE = 1800
MAX_PER_TAG  = 2
MAX_TOTAL    = 10

# Scoring weights
W_FIT  = 0.45
W_GAIN = 0.55


# ── Learning Gain computation ──────────────────────────────────────────────────

def compute_learning_gain(
    tag: str,
    stage_index: int,
    tag_strengths: Dict[str, Dict[int, TagStrength]],
    tag_bucket_stats: dict,
    target_bucket: int,
) -> float:
    """
    Estimate the educational yield of practising this tag for a user at stage_index.

    LG = BaseGain × Need
      BaseGain  = TAG_BASE_PRIORITY(tag) × stage_multiplier(tag, stage_index)
      RFI       = 1 - strength_score/100
      Exposure  = 1 - min(1, attempts_at_or_above_target / 5)
      Need      = 0.6*RFI + 0.4*Exposure
    """
    mult = get_stage_multiplier(tag, stage_index)
    base_priority = TAG_BASE_PRIORITY.get(tag, 5)
    base_gain = base_priority * mult

    # Strength at or near target bucket
    buckets = tag_strengths.get(tag, {})
    best_bucket = (
        min(buckets.keys(), key=lambda b: abs(b - target_bucket))
        if buckets else None
    )
    strength = buckets[best_bucket].strength_score if best_bucket is not None else 0.0

    # Attempts at or above the target bucket
    attempts_above = sum(
        s.get("attempts", 0)
        for b, s in tag_bucket_stats.get(tag, {}).items()
        if isinstance(b, int) and b >= target_bucket
    )
    exposure_factor = 1.0 - min(1.0, attempts_above / 5.0)
    rfi = 1.0 - (strength / 100.0)
    need = 0.6 * rfi + 0.4 * exposure_factor

    return round(base_gain * need, 1)


# ── Scoring helpers ────────────────────────────────────────────────────────────

def _difficulty_fit_score(problem_rating: int, target_difficulty: int) -> float:
    """
    0–100 score based on how close the problem's rating is to the target.
    Penalty: 1 point per 4 rating points of distance, capped at 100.
    """
    return max(0.0, 100.0 - abs(problem_rating - target_difficulty) / 4.0)


def _problem_learning_gain(
    problem_tags: list,
    stage_index: int,
    tag_strengths: Dict[str, Dict[int, TagStrength]],
    tag_bucket_stats: dict,
    target_bucket: int,
) -> Tuple[float, str]:
    """
    Return (best_learning_gain, focus_tag) across all tags on the problem.
    focus_tag is the tag with the highest gain — used for the reason string
    and the diversity cap.
    """
    best_gain = 0.0
    best_tag  = problem_tags[0] if problem_tags else "__none__"
    for tag in problem_tags:
        lg = compute_learning_gain(tag, stage_index, tag_strengths, tag_bucket_stats, target_bucket)
        if lg > best_gain:
            best_gain = lg
            best_tag  = tag
    return best_gain, best_tag


# ── Coaching reason strings ────────────────────────────────────────────────────

def _build_coaching_reason(
    tag: str,
    area_type: str,
    attempts: int,
    solved: int,
    success_rate: float,
    learning_gain: float,
    objective_type: str,
) -> str:
    """
    Produce a narrative, context-aware coaching explanation.
    """
    gain_label = f"LG {int(learning_gain)}"

    if objective_type == "RECOVER_RUST":
        return f"Rust recovery – familiar ground to rebuild your rhythm ({gain_label})"

    if area_type == "weak":
        pct = int(success_rate * 100)
        return (
            f"Weak {tag.title()} – {solved}/{attempts} solved ({pct}% rate). "
            f"Patch this gap for direct rating gains. ({gain_label})"
        )
    else:  # unexplored
        if attempts == 0:
            return (
                f"Expanding Exposure – {tag.title()} never attempted at this level. "
                f"Broaden your toolkit. ({gain_label})"
            )
        return (
            f"Underexplored {tag.title()} – only {attempts} attempt(s). "
            f"Build exposure here. ({gain_label})"
        )


# ── Problem filter ─────────────────────────────────────────────────────────────

def filter_problems(
    problem_map: dict,
    solved_set: set,
    tag: Optional[str] = None,
    min_rating: Optional[int] = None,
    max_rating: Optional[int] = None,
    filter_tags: Optional[List[str]] = None,
) -> list:
    """
    Return unsolved problems matching constraints, sorted by rating ascending.

    filter_tags: if provided, only include problems that have at least one tag in this list.
    """
    candidates = []
    for pid, problem in problem_map.items():
        if pid in solved_set:
            continue
        rating = problem["rating"]
        if rating is None:
            continue
        if tag and tag not in problem["tags"]:
            continue
        if filter_tags and not any(t in filter_tags for t in problem["tags"]):
            continue
        if min_rating and rating < min_rating:
            continue
        if max_rating and rating > max_rating:
            continue
        candidates.append((pid, problem))

    candidates.sort(key=lambda x: x[1].get("rating", 0))
    return candidates


# ── Core recommendation generator ─────────────────────────────────────────────

def generate_recommendations(
    weak_areas: list,
    unexplored_areas: list,
    rating_bucket_stats: dict,
    problem_map: dict,
    solved_set: set,
    user_rating: int,
    stage: Optional[LearningStageProfile] = None,
    objective: Optional[LearningObjectiveProfile] = None,
    tag_strengths: Optional[Dict[str, Dict[int, TagStrength]]] = None,
    filter_tags: Optional[List[str]] = None,
    difficulty_range: Optional[Tuple[int, int]] = None,
    limit: int = MAX_TOTAL,
) -> list:
    """
    Generate the final ranked, diverse, deduplicated recommendation list.

    Phase 7 changes vs Phase 6:
      - Scoring: S_fit + S_gain (Learning Gain-driven) replaces area_rank heuristic.
      - target_difficulty comes from LearningObjectiveProfile when available.
      - Coaching explanations instead of bare stat strings.
      - filter_tags + difficulty_range for Phase 8 practice set generation.

    Returns list of (pid, problem, reason).
    """
    # Determine target difficulty and stage context
    target_difficulty = user_rating
    stage_index       = 2  # default: Problem Solving Growth
    objective_type    = "MAINTAIN_SKILLS"

    if objective is not None:
        target_difficulty = objective.target_difficulty
        objective_type    = objective.objective_type
    if stage is not None:
        stage_index = stage.stage_index

    target_bucket = (target_difficulty // 100) * 100
    ts = tag_strengths or {}

    # Apply optional overrides (for practice set mode)
    if difficulty_range:
        floor_override, ceil_override = difficulty_range
    else:
        # Widen window ±200 around target difficulty
        floor_override = max(800, target_difficulty - 200)
        ceil_override  = target_difficulty + 200

    raw: list = []  # (pid, problem, reason, score, learning_gain, tag_focus)

    all_areas = [("weak", tag, bucket) for tag, bucket in weak_areas] + \
                [("unexplored", tag, bucket) for tag, bucket in unexplored_areas]

    seen_pids: set = set()

    for area_type, tag, bucket in all_areas:
        # Block advanced tags for low-rated users
        if tag in ADVANCED_TAGS and user_rating < ADVANCED_TAG_RATING_GATE:
            continue

        low, high = parse_bucket(bucket)

        # Difficulty window from bucket (±100 for point buckets)
        if low == high:
            b_min = max(800, low - 100)
            b_max = high
        else:
            b_min = low
            b_max = high

        # Intersect with override window
        eff_min = max(b_min, floor_override)
        eff_max = min(b_max, ceil_override)
        if eff_min > eff_max:
            continue

        candidates = filter_problems(
            problem_map, solved_set,
            tag=tag,
            min_rating=eff_min,
            max_rating=eff_max,
            filter_tags=filter_tags,
        )
        if not candidates:
            continue

        # Retrieve stats for reason string
        bucket_stats = rating_bucket_stats.get(tag, {}).get(bucket, {})
        attempts     = bucket_stats.get("attempts", 0)
        solved_count = bucket_stats.get("solved", 0)
        success_rate = bucket_stats.get("success_rate", 0.0)

        # Compute learning gain for this tag
        lg = compute_learning_gain(tag, stage_index, ts, rating_bucket_stats, target_bucket)

        reason = _build_coaching_reason(
            tag, area_type, attempts, solved_count, success_rate, lg, objective_type
        )

        for pid, problem in candidates[:MAX_PER_TAG]:
            if pid in seen_pids:
                continue
            seen_pids.add(pid)

            prob_rating = problem.get("rating", target_difficulty)
            s_fit  = _difficulty_fit_score(prob_rating, target_difficulty)
            # Use the problem's own tags for overall gain (pick the best tag)
            prob_lg, focus_tag = _problem_learning_gain(
                problem.get("tags", [tag]),
                stage_index, ts, rating_bucket_stats, target_bucket
            )
            s_gain = min(100.0, prob_lg)

            score = W_FIT * s_fit + W_GAIN * s_gain
            raw.append((pid, problem, reason, round(score, 2), round(lg, 1), focus_tag))

    # Sort by score descending
    raw.sort(key=lambda x: x[3], reverse=True)

    # Diversity cap: max MAX_PER_TAG per focus_tag
    tag_counts: dict = {}
    diverse: list = []
    for pid, problem, reason, score, lg, focus_tag in raw:
        count = tag_counts.get(focus_tag, 0)
        if count < MAX_PER_TAG:
            tag_counts[focus_tag] = count + 1
            diverse.append((pid, problem, reason))
        if len(diverse) >= limit:
            break

    return diverse[:limit]