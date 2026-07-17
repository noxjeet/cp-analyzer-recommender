"""
recommender.py – Learning Gain-driven recommendation & practice engine.

Scoring pipeline
───────────────
  1. Difficulty Fit Score  (S_fit):  how close the problem is to target difficulty
  2. Learning Gain Score   (S_gain): estimated educational yield for this tag+stage
  3. Final score = w_fit × S_fit + w_gain × S_gain

Key functions
─────────────
  select_candidate_problems() – shared filter+score pipeline used by both
                                 recommendations and practice generation.
  generate_recommendations()  – ranked, deduplicated recommendation list.
  generate_practice_set()     – full practice session builder (8 modes).
  _estimate_problem_duration() – per-problem time estimate by rating bracket.

Practice Modes
──────────────
  CUSTOM         – user-selected tags + rating range + count
  ROADMAP        – LearningRoadmap Primary Focus tags at effective rating
  GROWTH         – Growth Zone difficulty, Primary + Secondary tags
  RECOVERY       – Upper Strong Zone (Reff-200 to Reff-100), all tags
  SPRINT         – 4-problem contest simulation (A/B/C/D rating structure)
  WEAK_TOPICS    – problems from the user's identified weak tags
  MIXED_PRACTICE – balanced mix of weak, unexplored, and developing topics
  RATING_LADDER  – progressive difficulty ladder, one problem per rung of 100
"""
import math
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
    LearningRoadmap,
    PracticeProblem,
    PracticeSet,
)

# ── Constants ──────────────────────────────────────────────────────────────────
ADVANCED_TAG_RATING_GATE = 1800
MAX_PER_TAG  = 2
MAX_TOTAL    = 10

# Scoring weights
W_FIT  = 0.45
W_GAIN = 0.55

# Difficulty curve partition (Warmup / Core / Challenge)
WARMUP_FRAC    = 0.20
CORE_FRAC      = 0.60
CHALLENGE_FRAC = 0.20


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


# ── Duration estimation ────────────────────────────────────────────────────────

def _estimate_problem_duration(rating: int) -> int:
    """
    Estimate time (minutes) to solve a problem based on its rating bracket.

    800–1200  → 15 min
    1300–1500 → 25 min
    1600–1800 → 40 min
    1900+     → 60 min
    """
    if rating <= 1200:
        return 15
    elif rating <= 1500:
        return 25
    elif rating <= 1800:
        return 40
    else:
        return 60


# ── Shared Candidate Selection Pipeline ───────────────────────────────────────

def select_candidate_problems(
    problem_map: dict,
    solved_set: set,
    tag_strengths: Dict[str, Dict[int, "TagStrength"]],
    rating_bucket_stats: dict,
    stage_index: int,
    target_difficulty: int,
    filter_tags: Optional[List[str]] = None,
    difficulty_range: Optional[Tuple[int, int]] = None,
    user_rating: int = 0,
) -> List[dict]:
    """
    Core shared candidate pipeline used by both generate_recommendations and
    generate_practice_set.

    Filters out solved / invalid problems, computes S_fit and S_gain for every
    remaining candidate, and returns them as a list of score-dicts sorted by
    combined score descending.

    Each returned item:
      {
        "pid": str,
        "problem": dict,
        "s_fit": float,
        "s_gain": float,
        "score": float,
        "focus_tag": str,
        "learning_gain": float,
      }
    """
    target_bucket = (target_difficulty // 100) * 100

    # Derive effective difficulty window
    if difficulty_range:
        eff_min, eff_max = difficulty_range
    else:
        eff_min = max(800, target_difficulty - 200)
        eff_max = target_difficulty + 200

    candidates = []
    for pid, problem in problem_map.items():
        if pid in solved_set:
            continue
        rating = problem.get("rating")
        if rating is None:
            continue
        if rating < eff_min or rating > eff_max:
            continue
        tags = problem.get("tags", [])
        if filter_tags and not any(t in filter_tags for t in tags):
            continue
        # Block advanced tags for low-rated users
        if any(t in ADVANCED_TAGS for t in tags) and user_rating < ADVANCED_TAG_RATING_GATE:
            # Allow if explicitly requested in filter_tags
            if not filter_tags or not any(t in ADVANCED_TAGS for t in filter_tags):
                if all(t in ADVANCED_TAGS for t in tags):
                    continue

        s_fit = _difficulty_fit_score(rating, target_difficulty)
        lg, focus_tag = _problem_learning_gain(
            tags, stage_index, tag_strengths, rating_bucket_stats, target_bucket
        )
        s_gain = min(100.0, lg)
        score = W_FIT * s_fit + W_GAIN * s_gain

        candidates.append({
            "pid": pid,
            "problem": problem,
            "s_fit": round(s_fit, 2),
            "s_gain": round(s_gain, 2),
            "score": round(score, 2),
            "focus_tag": focus_tag,
            "learning_gain": round(lg, 1),
        })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return candidates


# ── Problem filter (legacy helper, still used by practice modes) ───────────────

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

    Now delegates candidate scoring to select_candidate_problems() to
    avoid duplicating filter/score logic with the practice generator.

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


# ── Practice Set Generator ─────────────────────────────────────────────────────

def _pick_one(
    candidates: List[dict],
    seen_pids: set,
    tag_counts: dict,
    max_per_tag: int,
) -> Optional[dict]:
    """
    Pick the highest-scored unseen candidate respecting per-tag cap.
    Returns None if no valid candidate exists.
    """
    for c in candidates:
        if c["pid"] in seen_pids:
            continue
        if tag_counts.get(c["focus_tag"], 0) >= max_per_tag:
            continue
        return c
    return None


def generate_practice_set(
    mode: str,
    problem_map: dict,
    solved_set: set,
    tag_strengths: Dict[str, Dict[int, TagStrength]],
    rating_bucket_stats: dict,
    effective_rating: int,
    stage: LearningStageProfile,
    roadmap: LearningRoadmap,
    user_rating: int,
    count: int = 10,
    custom_tags: Optional[List[str]] = None,
    custom_rating_range: Optional[Tuple[int, int]] = None,
    weak_areas: Optional[list] = None,
    unexplored_areas: Optional[list] = None,
) -> PracticeSet:
    """
    Build a complete practice session with difficulty curve and duration estimate.

    Modes:
      CUSTOM         – custom_tags + custom_rating_range + count
      ROADMAP        – Primary Focus tags at effective_rating
      GROWTH         – Growth Zone difficulty, Primary+Secondary tags
      RECOVERY       – Upper Strong Zone (Reff-200 to Reff-100), all eligible tags
      SPRINT         – 4-problem contest sim (A: Reff-200, B: Reff-100, C: Reff, D: Reff+100)
      WEAK_TOPICS    – problems from the user's identified weak tags
      MIXED_PRACTICE – balanced mix of weak, unexplored, and average topics
      RATING_LADDER  – progressive difficulty ladder in steps of 100

    Difficulty Curve (non-SPRINT, non-RATING_LADDER modes):
      20% Warmup  → target - 100
      60% Core    → target
      20% Challenge → target + 100
    """
    stage_index = stage.stage_index

    # ── Derive mode parameters ────────────────────────────────────────────────
    if mode == "CUSTOM":
        target = effective_rating
        filter_tags = custom_tags or None
        diff_range  = custom_rating_range
        coaching_goal = (
            f"Custom practice on {', '.join(t.title() for t in (custom_tags or []))} "
            f"at ratings {diff_range[0]}–{diff_range[1]}." if diff_range and custom_tags
            else "Custom practice session."
        )
        tags_targeted = custom_tags or []

    elif mode == "ROADMAP":
        target = effective_rating
        primary_tags = [tag for tag, _, _ in roadmap.primary_focus]
        filter_tags  = primary_tags if primary_tags else None
        diff_range   = (max(800, target - 100), target + 200)
        coaching_goal = (
            f"Roadmap-driven session targeting your Primary Focus topics: "
            f"{', '.join(t.title() for t in primary_tags[:3])}{'…' if len(primary_tags) > 3 else ''}."
        )
        tags_targeted = primary_tags

    elif mode == "GROWTH":
        target = stage.growth_zone_min
        all_roadmap_tags = (
            [tag for tag, _, _ in roadmap.primary_focus] +
            [tag for tag, _, _ in roadmap.secondary_focus]
        )
        filter_tags = all_roadmap_tags if all_roadmap_tags else None
        diff_range  = (stage.growth_zone_min, stage.growth_zone_max)
        coaching_goal = (
            f"Growth Zone practice at {stage.growth_zone_min}–{stage.growth_zone_max}. "
            f"Push your rating ceiling."
        )
        tags_targeted = all_roadmap_tags

    elif mode == "RECOVERY":
        # Upper Strong Zone: Reff-200 to Reff-100
        upper_strong_min = max(800, effective_rating - 200)
        upper_strong_max = max(800, effective_rating - 100)
        target     = upper_strong_max
        filter_tags = None  # all eligible topics
        diff_range  = (upper_strong_min, upper_strong_max)
        coaching_goal = (
            f"Recovery session targeting {upper_strong_min}–{upper_strong_max}. "
            f"Rebuild your rhythm with familiar-but-not-trivial problems."
        )
        tags_targeted = []

    elif mode == "WEAK_TOPICS":
        # Focus exclusively on tags the user is weak in
        _weak_src = weak_areas or []
        weak_tags = list(dict.fromkeys(tag for tag, _ in _weak_src))  # preserve order, deduplicate
        target     = effective_rating
        filter_tags = weak_tags if weak_tags else None
        diff_range  = (max(800, effective_rating - 200), effective_rating + 200)
        coaching_goal = (
            f"Weak Topics session – targeting your {len(weak_tags)} weakest tag(s): "
            f"{', '.join(t.title() for t in weak_tags[:4])}{'…' if len(weak_tags) > 4 else ''}."
            if weak_tags else "Weak Topics session – no weak areas detected; showing growth-zone problems."
        )
        tags_targeted = weak_tags

    elif mode == "MIXED_PRACTICE":
        # Balanced mix: ⅓ weak, ⅓ unexplored, ⅓ average topics
        _weak_src   = weak_areas or []
        _unexp_src  = unexplored_areas or []
        weak_tags   = list(dict.fromkeys(tag for tag, _ in _weak_src))
        unexp_tags  = list(dict.fromkeys(tag for tag, _ in _unexp_src))
        # "average" = tags in roadmap secondary focus that aren't already weak/unexplored
        sec_tags    = [t for t, _, _ in roadmap.secondary_focus]
        avg_tags    = [t for t in sec_tags if t not in weak_tags and t not in unexp_tags]
        # Build target pool: interleave up to ⅓ from each group, then fill remainder
        mixed_tags  = []
        cap = max(1, count // 3)
        for pool in (weak_tags, unexp_tags, avg_tags):
            mixed_tags.extend(pool[:cap])
        mixed_tags = list(dict.fromkeys(mixed_tags))  # deduplicate while preserving order
        target      = effective_rating
        filter_tags = mixed_tags if mixed_tags else None
        diff_range  = (max(800, effective_rating - 200), effective_rating + 200)
        coaching_goal = (
            f"Mixed Practice – balanced coverage of weak, unexplored, and developing topics "
            f"at ~{effective_rating}."
        )
        tags_targeted = mixed_tags

    elif mode == "RATING_LADDER":
        # Progressive difficulty: count steps of 100, centred near user's rating
        step = 100
        # Start below the user's rating so the session begins with a confidence-builder
        start_rating = (max(800, effective_rating - (count // 2) * step) // step) * step
        ladder_slots = [
            (f"Rung-{i+1}", min(start_rating + i * step, 3500))
            for i in range(count)
        ]
        coaching_goal = (
            f"Rating Ladder – climb from {ladder_slots[0][1]} to {ladder_slots[-1][1]} "
            f"in steps of {step}, one problem per rung."
        )
        tags_targeted = []

        # Ladder mode is handled separately (one problem per rung, no tier partitioning)
        seen_pids: set = set()
        problems: List[PracticeProblem] = []
        difficulty_ratings: List[int] = []

        for rung_label, rung_rating in ladder_slots:
            cands = select_candidate_problems(
                problem_map=problem_map,
                solved_set=solved_set,
                tag_strengths=tag_strengths,
                rating_bucket_stats=rating_bucket_stats,
                stage_index=stage_index,
                target_difficulty=rung_rating,
                filter_tags=None,
                difficulty_range=(max(800, rung_rating - 50), rung_rating + 50),
                user_rating=user_rating,
            )
            picked = _pick_one(cands, seen_pids, {}, 999)
            if picked is None:
                # Widen range if no exact match
                cands = select_candidate_problems(
                    problem_map=problem_map,
                    solved_set=solved_set,
                    tag_strengths=tag_strengths,
                    rating_bucket_stats=rating_bucket_stats,
                    stage_index=stage_index,
                    target_difficulty=rung_rating,
                    filter_tags=None,
                    difficulty_range=(max(800, rung_rating - 150), rung_rating + 150),
                    user_rating=user_rating,
                )
                picked = _pick_one(cands, seen_pids, {}, 999)

            if picked:
                seen_pids.add(picked["pid"])
                prob     = picked["problem"]
                rating   = prob.get("rating", rung_rating)
                contest  = prob.get("contestId", "")
                index    = prob.get("index", "")
                url      = (
                    f"https://codeforces.com/contest/{contest}/problem/{index}"
                    if contest and index else ""
                )
                duration = _estimate_problem_duration(rating)
                difficulty_ratings.append(rating)
                problems.append(PracticeProblem(
                    problem_id=picked["pid"],
                    name=prob.get("name", "Unknown"),
                    rating=rating,
                    tags=prob.get("tags", []),
                    url=url,
                    focus_tag=picked["focus_tag"],
                    tier=rung_label,
                    reason=f"{rung_label} – target rating ~{rung_rating} on the difficulty ladder.",
                    estimated_minutes=duration,
                ))

        total_duration = sum(p.estimated_minutes for p in problems)
        curve = " → ".join(str(r) for r in difficulty_ratings)
        return PracticeSet(
            mode="RATING_LADDER",
            target_difficulty=effective_rating,
            tags_targeted=[],
            coaching_goal=coaching_goal,
            problems=problems,
            difficulty_curve=curve,
            estimated_duration_minutes=total_duration,
        )

    elif mode == "SPRINT":
        # Always 4 problems: A/B/C/D difficulty slots
        slots = [
            ("Sprint-A", max(800, effective_rating - 200)),
            ("Sprint-B", max(800, effective_rating - 100)),
            ("Sprint-C", effective_rating),
            ("Sprint-D", effective_rating + 100),
        ]
        coaching_goal = (
            f"Contest simulation sprint – 4 problems from "
            f"{max(800, effective_rating - 200)} to {effective_rating + 100}."
        )
        tags_targeted = []
        problems: List[PracticeProblem] = []
        seen_pids: set = set()
        difficulty_ratings = []

        for tier_label, slot_rating in slots:
            cands = select_candidate_problems(
                problem_map=problem_map,
                solved_set=solved_set,
                tag_strengths=tag_strengths,
                rating_bucket_stats=rating_bucket_stats,
                stage_index=stage_index,
                target_difficulty=slot_rating,
                filter_tags=None,
                difficulty_range=(max(800, slot_rating - 50), slot_rating + 50),
                user_rating=user_rating,
            )
            picked = _pick_one(cands, seen_pids, {}, 999)
            if picked is None:
                # Widen range if no exact match
                cands = select_candidate_problems(
                    problem_map=problem_map,
                    solved_set=solved_set,
                    tag_strengths=tag_strengths,
                    rating_bucket_stats=rating_bucket_stats,
                    stage_index=stage_index,
                    target_difficulty=slot_rating,
                    filter_tags=None,
                    difficulty_range=(max(800, slot_rating - 150), slot_rating + 150),
                    user_rating=user_rating,
                )
                picked = _pick_one(cands, seen_pids, {}, 999)

            if picked:
                seen_pids.add(picked["pid"])
                prob    = picked["problem"]
                rating  = prob.get("rating", slot_rating)
                contest = prob.get("contestId", "")
                index   = prob.get("index", "")
                url     = (
                    f"https://codeforces.com/contest/{contest}/problem/{index}"
                    if contest and index else ""
                )
                duration = _estimate_problem_duration(rating)
                difficulty_ratings.append(rating)
                problems.append(PracticeProblem(
                    problem_id=picked["pid"],
                    name=prob.get("name", "Unknown"),
                    rating=rating,
                    tags=prob.get("tags", []),
                    url=url,
                    focus_tag=picked["focus_tag"],
                    tier=tier_label,
                    reason=f"Contest slot {tier_label[-1]} – target rating ~{slot_rating}",
                    estimated_minutes=duration,
                ))

        total_duration = sum(p.estimated_minutes for p in problems)
        curve = " → ".join(str(r) for r in difficulty_ratings)
        return PracticeSet(
            mode="SPRINT",
            target_difficulty=effective_rating,
            tags_targeted=[],
            coaching_goal=coaching_goal,
            problems=problems,
            difficulty_curve=curve,
            estimated_duration_minutes=total_duration,
        )

    else:
        raise ValueError(f"Unknown practice mode: {mode!r}")

    # ── Non-SPRINT: difficulty curve partitioning ─────────────────────────────
    n_warmup    = max(1, round(count * WARMUP_FRAC))
    n_challenge = max(1, round(count * CHALLENGE_FRAC))
    n_core      = max(1, count - n_warmup - n_challenge)

    tier_specs = [
        ("Warmup",    target - 100, n_warmup),
        ("Core",      target,       n_core),
        ("Challenge", target + 100, n_challenge),
    ]

    seen_pids: set = set()
    tag_counts: dict = {}
    MAX_PER_TAG_PRACTICE = max(2, count // max(1, len(tags_targeted)))

    problems = []
    difficulty_ratings = []

    for tier_label, tier_target, tier_count in tier_specs:
        t_range = (max(800, tier_target - 100), tier_target + 100)
        cands = select_candidate_problems(
            problem_map=problem_map,
            solved_set=solved_set,
            tag_strengths=tag_strengths,
            rating_bucket_stats=rating_bucket_stats,
            stage_index=stage_index,
            target_difficulty=tier_target,
            filter_tags=filter_tags,
            difficulty_range=t_range if diff_range is None else (
                max(diff_range[0], t_range[0]),
                min(diff_range[1], t_range[1]),
            ),
            user_rating=user_rating,
        )

        added = 0
        for c in cands:
            if added >= tier_count:
                break
            picked = _pick_one([c], seen_pids, tag_counts, MAX_PER_TAG_PRACTICE)
            if picked is None:
                continue
            seen_pids.add(picked["pid"])
            tag_counts[picked["focus_tag"]] = tag_counts.get(picked["focus_tag"], 0) + 1

            prob    = picked["problem"]
            rating  = prob.get("rating", tier_target)
            contest = prob.get("contestId", "")
            index   = prob.get("index", "")
            url     = (
                f"https://codeforces.com/contest/{contest}/problem/{index}"
                if contest and index else ""
            )
            duration = _estimate_problem_duration(rating)
            difficulty_ratings.append(rating)
            problems.append(PracticeProblem(
                problem_id=picked["pid"],
                name=prob.get("name", "Unknown"),
                rating=rating,
                tags=prob.get("tags", []),
                url=url,
                focus_tag=picked["focus_tag"],
                tier=tier_label,
                reason=_build_practice_reason(
                    picked["focus_tag"], tier_label, picked["learning_gain"], mode
                ),
                estimated_minutes=duration,
            ))
            added += 1

    # Sort by rating ascending (easier first)
    problems.sort(key=lambda p: p.rating)
    difficulty_ratings.sort()

    total_duration = sum(p.estimated_minutes for p in problems)
    curve = " → ".join(str(r) for r in difficulty_ratings)

    return PracticeSet(
        mode=mode,
        target_difficulty=target,
        tags_targeted=tags_targeted,
        coaching_goal=coaching_goal,
        problems=problems,
        difficulty_curve=curve,
        estimated_duration_minutes=total_duration,
    )


def _build_practice_reason(tag: str, tier: str, lg: float, mode: str) -> str:
    """
    Build a concise coaching reason for a practice problem.
    """
    if tier == "Warmup":
        return f"Warmup – build confidence on {tag.title()} before the core work. (LG {int(lg)})"
    elif tier == "Challenge":
        return f"Challenge – push your {tag.title()} ceiling. (LG {int(lg)})"
    else:
        if mode == "RECOVERY":
            return f"Recovery – familiar {tag.title()} problems to rebuild rhythm. (LG {int(lg)})"
        return f"Core work – strengthen {tag.title()} at your target rating. (LG {int(lg)})"