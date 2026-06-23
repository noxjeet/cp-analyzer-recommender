"""
analyzer.py – Core analysis engine for CP Training Coach (Phase 7).

Responsibilities:
  1. Tag tier classification (Foundation / Core / Advanced) with per-stage multipliers.
  2. Weighted Tag Strength model (local strength + higher-difficulty transfer).
  3. Activity Profile builder from raw submission list.
  4. Effective Rating calculator (rust-adjusted, confidence-weighted peak).
  5. Learning Stage + Growth Zones derivation.
  6. Learning Objective derivation (coaching intent).
  7. Tag-difficulty classification: weak | unexplored (backed by TagStrength).
"""
import time
from collections import defaultdict
from typing import Dict, Optional

from core.models import (
    ActivityProfile,
    EffectiveRatingProfile,
    LearningStageProfile,
    LearningObjectiveProfile,
    TagStrength,
    LearningRoadmap,
)

# ── Centralized bucket configurations ─────────────────────────────────────────
# Codeforces rank buckets: name, low_rating, high_rating
RANK_BUCKETS = [
    ("Newbie",                   800,  1100),
    ("Pupil",                   1200,  1300),
    ("Specialist",              1400,  1500),
    ("Expert",                  1600,  1800),
    ("Candidate Master",        1900,  2000),
    ("Master",                  2100,  2200),
    ("International Master",    2300,  2300),
    ("Grandmaster",             2400,  2500),
    ("International Grandmaster", 2600, 2900),
    ("Legendary Grandmaster",   3000,  5000),
]

# ── Tag Tier Classification ────────────────────────────────────────────────────
FOUNDATION_TAGS = {
    "implementation", "greedy", "brute force", "sortings",
    "math", "constructive algorithms",
}

CORE_TAGS = {
    "binary search", "two pointers", "data structures", "graphs",
    "dfs and similar", "trees", "dp", "number theory", "strings",
    "combinatorics", "bitmasks", "games", "shortest paths", "geometry",
}

ADVANCED_TAGS = {
    "2-sat", "fft", "flows", "string suffix structures",
    "meet-in-the-middle", "heavy-light decomposition",
    "convex hull", "divide and conquer", "chinese remainder theorem",
    "expression parsing", "schedules", "probabilities",
}

# Combined convenience set: LEARNING_TAGS is kept for backward compat
LEARNING_TAGS = FOUNDATION_TAGS | CORE_TAGS

# ── Tag Base Priorities ────────────────────────────────────────────────────────
# Higher = more foundational / higher return-on-investment for rating growth.
TAG_BASE_PRIORITY: Dict[str, int] = {
    # Foundation
    "implementation": 100, "greedy": 95, "brute force": 90,
    "sortings": 85, "math": 80, "constructive algorithms": 75,
    # Core
    "binary search": 70, "two pointers": 65, "data structures": 60,
    "graphs": 55, "dfs and similar": 50, "trees": 45, "dp": 40,
    "number theory": 35, "strings": 30, "combinatorics": 25,
    "bitmasks": 20, "games": 18, "shortest paths": 15, "geometry": 12,
    # Advanced
    "probabilities": 10, "divide and conquer": 8, "meet-in-the-middle": 6,
    "chinese remainder theorem": 5, "expression parsing": 4, "schedules": 4,
    "flows": 3, "2-sat": 2, "fft": 2, "heavy-light decomposition": 2,
    "string suffix structures": 1, "convex hull": 1,
}

# ── Stage Multipliers ──────────────────────────────────────────────────────────
# {stage_index: {tier_name: multiplier}}
STAGE_MULTIPLIERS = {
    0: {"foundation": 1.0, "core": 0.2,  "advanced": 0.0},   # Foundation
    1: {"foundation": 0.6, "core": 1.0,  "advanced": 0.05},  # Fundamental Growth
    2: {"foundation": 0.3, "core": 1.0,  "advanced": 0.4},   # Problem Solving Growth
    3: {"foundation": 0.1, "core": 0.8,  "advanced": 1.0},   # Algorithmic Growth
    4: {"foundation": 0.05,"core": 0.6,  "advanced": 1.0},   # Advanced
}


def _tag_tier(tag: str) -> str:
    if tag in FOUNDATION_TAGS:
        return "foundation"
    if tag in CORE_TAGS:
        return "core"
    return "advanced"


def get_stage_multiplier(tag: str, stage_index: int) -> float:
    """Return the priority multiplier for a tag given the user's learning stage index."""
    tier = _tag_tier(tag)
    return STAGE_MULTIPLIERS[stage_index].get(tier, 0.0)


# ── Rating / Rank Bucket Helpers ───────────────────────────────────────────────

def get_rating_bucket(rating):
    """Return the rating itself if it is a valid CF problem rating (≥800 and multiple of 100)."""
    if rating is None:
        return None
    if rating >= 800 and rating % 100 == 0:
        return rating
    return None


def get_rank_bucket(rating):
    """Return the CF rank bucket tuple (name, low, high) for a rating."""
    if rating is None:
        return None
    for name, low, high in RANK_BUCKETS:
        if low <= rating <= high:
            return (name, low, high)
    return None


def parse_bucket(bucket):
    """Parse different bucket formats and return (low, high).
    - int R  → (R, R)
    - (name, low, high) → (low, high)
    - (low, high) → (low, high)
    """
    if isinstance(bucket, int):
        return bucket, bucket
    elif isinstance(bucket, (tuple, list)):
        if len(bucket) == 3:
            return bucket[1], bucket[2]
        elif len(bucket) == 2:
            return bucket[0], bucket[1]
    raise ValueError(f"Invalid bucket format: {bucket}")


# ── Raw Difficulty Statistics ──────────────────────────────────────────────────

def analyze_tag_difficulty(attempted, solved, problem_map, bucket_func):
    """For each (tag, bucket) pair, collect the set of attempted and solved problem IDs."""
    stats = defaultdict(
        lambda: defaultdict(lambda: {"attempted": set(), "solved": set()})
    )
    for pid in attempted:
        if pid not in problem_map:
            continue
        problem = problem_map[pid]
        rating = problem["rating"]
        bucket = bucket_func(rating)
        if bucket is None:
            continue
        tags = problem["tags"]
        for tag in tags:
            stats[tag][bucket]["attempted"].add(pid)
            if pid in solved:
                stats[tag][bucket]["solved"].add(pid)
    return stats


def generate_tag_bucket_statistics(stats):
    """Convert raw sets into counts and success rates."""
    final_stats = {}
    for tag in stats:
        final_stats[tag] = {}
        for bucket in stats[tag]:
            attempts = len(stats[tag][bucket]["attempted"])
            solved   = len(stats[tag][bucket]["solved"])
            success_rate = 0
            if attempts > 0:
                success_rate = solved / attempts
            final_stats[tag][bucket] = {
                "attempts":     attempts,
                "solved":       solved,
                "success_rate": round(success_rate, 2),
            }
    return final_stats


def compute_tag_mastery(solved, problem_map):
    """Return {tag: {bucket: solve_count}} – how many problems solved per (tag, bucket).
    Used by the recommender to determine mastery more accurately."""
    mastery = defaultdict(lambda: defaultdict(int))
    for pid in solved:
        if pid not in problem_map:
            continue
        problem = problem_map[pid]
        rating = problem.get("rating")
        bucket = get_rating_bucket(rating)
        if bucket is None:
            continue
        for tag in problem.get("tags", []):
            mastery[tag][bucket] += 1
    return mastery


def calculate_max_solved_rating(solved, problem_map):
    """Calculate the maximum rating of solved problems for each tag."""
    max_solved = {}
    for pid in solved:
        if pid in problem_map:
            problem = problem_map[pid]
            rating = problem.get("rating")
            if rating is not None:
                for tag in problem.get("tags", []):
                    if tag not in max_solved or rating > max_solved[tag]:
                        max_solved[tag] = rating
    return max_solved


def get_existing_tag_buckets(problem_map, bucket_func):
    """Returns a set of (tag, bucket) tuples that actually exist in the problemset."""
    existing = set()
    for problem in problem_map.values():
        rating = problem.get("rating")
        bucket = bucket_func(rating)
        if bucket is not None:
            for tag in problem.get("tags", []):
                existing.add((tag, bucket))
    return existing


# ── Phase 7: Activity Profile ──────────────────────────────────────────────────

def build_activity_profile(submissions, solved_set, problem_map) -> ActivityProfile:
    """
    Derive the user's recent activity state from submission history.

    Activity window: last 30 days.
    activity_state:
      ACTIVE      – ≥15 solves AND seen ≤7 days ago
      MAINTAINING – 5–14 solves AND seen ≤14 days ago
      RUSTY       – 1–4 solves OR seen 15–30 days ago
      INACTIVE    – 0 solves OR not seen in >30 days
    """
    now_ts = time.time()
    cutoff_30d = now_ts - (30 * 86400)

    recent_solved_pids = set()
    last_submission_ts = None

    for sub in submissions:
        sub_ts = sub.get("creationTimeSeconds", 0)
        if last_submission_ts is None or sub_ts > last_submission_ts:
            last_submission_ts = sub_ts

        problem = sub.get("problem", {})
        contest_id = problem.get("contestId")
        index = problem.get("index")
        if not contest_id or not index:
            continue
        pid = f"{contest_id}-{index}"

        if sub_ts >= cutoff_30d and sub.get("verdict") == "OK":
            recent_solved_pids.add(pid)

    days_since_last = 999
    if last_submission_ts:
        days_since_last = int((now_ts - last_submission_ts) / 86400)

    recent_solves = len(recent_solved_pids)

    # Classify activity state
    if recent_solves >= 15 and days_since_last <= 7:
        state = "ACTIVE"
    elif recent_solves >= 5 and days_since_last <= 14:
        state = "MAINTAINING"
    elif recent_solves >= 1 and days_since_last <= 30:
        state = "RUSTY"
    else:
        state = "INACTIVE"

    # Recent solved ratings (for effective rating calc)
    last_30_solved_ratings = []
    for pid in recent_solved_pids:
        if pid in problem_map:
            r = problem_map[pid].get("rating")
            if r:
                last_30_solved_ratings.append(r)

    recent_avg = round(sum(last_30_solved_ratings) / len(last_30_solved_ratings), 1) if last_30_solved_ratings else None
    recent_max = max(last_30_solved_ratings) if last_30_solved_ratings else None

    return ActivityProfile(
        recent_solves_count=recent_solves,
        days_since_last_active=days_since_last,
        activity_state=state,
        recent_avg_solved_rating=recent_avg,
        recent_max_solved_rating=recent_max,
    )


# ── Phase 7: Effective Rating ──────────────────────────────────────────────────

def compute_effective_rating(
    current_rating: int,
    peak_rating: int,
    activity_profile: ActivityProfile,
    solved_set: set,
    problem_map: dict,
) -> EffectiveRatingProfile:
    """
    Functional skill rating adjusted for:
      - Recent practice confidence  (via activity_factor)
      - Peak rating trust level     (w_peak = 0.25 × activity_factor)
      - Rust penalty                (5 pts/day after 30 days idle, max 300)

    Formula:
      w_peak    = 0.25 × AF
      w_recent  = 0.35  (if recent solves exist)
      w_current = 1.0 - w_peak - w_recent

      R_eff = w_current×R_cur + w_peak×R_peak + w_recent×R_recent_avg - rust_penalty
      Clamped to [800, max(R_peak, R_current)].
    """
    D = activity_profile.days_since_last_active
    S30 = activity_profile.recent_solves_count

    # Rust penalty: 5 pts/day beyond 30 days, capped at 300
    rust_penalty = max(0, min(300, 5 * (D - 30))) if D > 30 else 0

    # Activity factor: 0 (completely inactive) → 1 (fully active, ≥15 solves)
    activity_factor = min(1.0, S30 / 15.0)

    # Peak weight is confidence-gated by activity
    w_peak = 0.25 * activity_factor

    # Compute recent avg from the last 30 solved problems (all time, not just 30 days)
    all_solved_ratings = []
    for pid in sorted(solved_set):
        if pid in problem_map:
            r = problem_map[pid].get("rating")
            if r:
                all_solved_ratings.append(r)
    # Use last 30 solved by submission order (already chronological via sorted set is wrong)
    # Use activity_profile.recent_avg which is already based on last 30 days
    recent_avg = activity_profile.recent_avg_solved_rating

    if recent_avg is not None:
        w_recent = 0.35
        w_current = 1.0 - w_peak - w_recent
        raw = (w_current * current_rating
               + w_peak    * peak_rating
               + w_recent  * recent_avg
               - rust_penalty)
    else:
        w_current = 1.0 - w_peak
        raw = (w_current * current_rating
               + w_peak   * peak_rating
               - rust_penalty)

    # Clamp: never below 800, never above peak (or current if no peak history)
    ceiling = max(peak_rating, current_rating)
    effective = max(800, min(round(raw), ceiling))

    return EffectiveRatingProfile(
        current_rating=current_rating,
        peak_rating=peak_rating,
        recent_avg_rating=recent_avg,
        activity_factor=round(activity_factor, 2),
        rust_penalty=rust_penalty,
        peak_weight=round(w_peak, 3),
        effective_rating=effective,
    )


# ── Phase 7: Learning Stage ────────────────────────────────────────────────────

_STAGE_BOUNDARIES = [
    (0, "Foundation",               0,    999),
    (1, "Fundamental Growth",    1000,   1399),
    (2, "Problem Solving Growth", 1400,  1799),
    (3, "Algorithmic Growth",    1800,   2199),
    (4, "Advanced",              2200,  10000),
]


def get_learning_stage(effective_rating: int) -> LearningStageProfile:
    """
    Map effective rating to a learning stage with associated growth zones.

    Strong Zone  [Reff-300, Reff-100]  – comfortable, consolidation
    Growth Zone  [Reff,     Reff+200]  – primary recommendation target
    Stretch Zone [Reff+300, Reff+500]  – aspirational push
    All values clamped to [800, …].
    """
    R = effective_rating
    stage_index, stage_name = 4, "Advanced"
    for idx, name, lo, hi in _STAGE_BOUNDARIES:
        if lo <= R <= hi:
            stage_index, stage_name = idx, name
            break

    strong_min  = max(800, R - 300)
    strong_max  = max(800, R - 100)
    growth_min  = R
    growth_max  = R + 200
    stretch_min = R + 300
    stretch_max = R + 500

    return LearningStageProfile(
        stage_name=stage_name,
        stage_index=stage_index,
        growth_zone_min=growth_min,
        growth_zone_max=growth_max,
        strong_zone_min=strong_min,
        strong_zone_max=strong_max,
        stretch_zone_min=stretch_min,
        stretch_zone_max=stretch_max,
    )


# ── Phase 7: Learning Objective ────────────────────────────────────────────────

def get_learning_objective(
    activity_profile: ActivityProfile,
    stage: LearningStageProfile,
    weak_area_count: int,
) -> LearningObjectiveProfile:
    """
    Derive the coaching objective from stage + activity + weakness count.

    Priority order:
      1. RECOVER_RUST    – if INACTIVE or RUSTY → rebuild confidence first
      2. BUILD_FUNDAMENTALS – Foundation stage → emphasise core basics
      3. STRENGTHEN_WEAK_TOPICS – ≥3 weak tags → patch gaps
      4. PUSH_GROWTH     – ACTIVE + few weak tags → push ceiling
      5. MAINTAIN_SKILLS – otherwise
    """
    state = activity_profile.activity_state
    R = stage.growth_zone_min  # = effective_rating

    if state in ("INACTIVE", "RUSTY"):
        return LearningObjectiveProfile(
            objective_type="RECOVER_RUST",
            description="Rebuilding momentum – start with comfortable problems to regain your rhythm.",
            target_difficulty=stage.strong_zone_max,
        )

    if stage.stage_index == 0:
        return LearningObjectiveProfile(
            objective_type="BUILD_FUNDAMENTALS",
            description="Foundation stage – master the core building blocks before advancing.",
            target_difficulty=stage.growth_zone_min,
        )

    if weak_area_count >= 3:
        return LearningObjectiveProfile(
            objective_type="STRENGTHEN_WEAK_TOPICS",
            description=f"Patch your weak spots – {weak_area_count} topic gaps detected at your level.",
            target_difficulty=stage.growth_zone_min,
        )

    if state == "ACTIVE":
        return LearningObjectiveProfile(
            objective_type="PUSH_GROWTH",
            description="You're grinding well – push your rating ceiling with targeted growth problems.",
            target_difficulty=stage.growth_zone_max,
        )

    return LearningObjectiveProfile(
        objective_type="MAINTAIN_SKILLS",
        description="Balanced practice – maintain and solidify your current level.",
        target_difficulty=stage.growth_zone_min,
    )


# ── Phase 7: Weighted Tag Strength ─────────────────────────────────────────────

def compute_weighted_tag_strength(
    tag: str,
    bucket: int,
    tag_bucket_stats: dict,
    all_solved_by_tag: dict,   # {tag: [(pid, rating), …]} pre-built by service layer
    mastery_threshold: int = 5,
) -> TagStrength:
    """
    Compute a continuous strength score in [0, 100] for (tag, bucket).

    Local strength:
      S_local = min(1, solves_at_bucket/mastery_threshold) × success_rate × 100

    Weighted higher-difficulty transfer:
      For each solved problem with tag T at rating r > bucket:
        weight_i = 1 + max(0, (r - bucket) / 400)
      S_transfer = min(1, Σweight_i / mastery_threshold) × 100

    Final: max(S_local, S_transfer)
    """
    stats = tag_bucket_stats.get(tag, {}).get(bucket, {})
    local_solves = stats.get("solved", 0)
    attempts     = stats.get("attempts", 0)
    success_rate = stats.get("success_rate", 0.0)

    # Local strength
    s_local = min(1.0, local_solves / mastery_threshold) * success_rate * 100

    # Weighted transfer from higher difficulty
    weighted_higher = 0.0
    for pid_rating in all_solved_by_tag.get(tag, []):
        r = pid_rating
        if r > bucket:
            weighted_higher += 1.0 + max(0.0, (r - bucket) / 400.0)

    s_transfer = min(1.0, weighted_higher / mastery_threshold) * 100

    strength_score = round(max(s_local, s_transfer), 1)

    return TagStrength(
        tag=tag,
        bucket=bucket,
        solves=local_solves,
        attempts=attempts,
        success_rate=success_rate,
        strength_score=strength_score,
        is_mastered=strength_score >= 80,
    )


def compute_all_tag_strengths(
    tag_bucket_stats: dict,
    solved_set: set,
    problem_map: dict,
    mastery_threshold: int = 5,
) -> Dict[str, Dict[int, TagStrength]]:
    """
    Compute TagStrength for every (tag, bucket) pair in the existing stats.

    Returns {tag: {bucket: TagStrength}}.
    """
    # Pre-build {tag: [rating, …]} for all solved problems (for transfer calc)
    solved_ratings_by_tag: Dict[str, list] = defaultdict(list)
    for pid in solved_set:
        if pid not in problem_map:
            continue
        r = problem_map[pid].get("rating")
        if r is None:
            continue
        for tag in problem_map[pid].get("tags", []):
            solved_ratings_by_tag[tag].append(r)

    all_strengths: Dict[str, Dict[int, TagStrength]] = {}
    for tag, buckets in tag_bucket_stats.items():
        all_strengths[tag] = {}
        for bucket in buckets:
            if not isinstance(bucket, int):
                continue   # only rating-bucket mode uses TagStrength
            strength = compute_weighted_tag_strength(
                tag, bucket, tag_bucket_stats, solved_ratings_by_tag, mastery_threshold
            )
            all_strengths[tag][bucket] = strength

    return all_strengths


# ── Legacy: classify_tag_difficulty (backed by TagStrength) ────────────────────

def classify_tag_difficulty(
    tag_bucket_stats,
    user_rating,
    peak_rating=None,
    tag_mastery=None,
    mastery_threshold=5,
    existing_tag_buckets=None,
    tag_strengths=None,        # Phase 7: optional pre-computed strengths
):
    """
    Classify each (tag, bucket) pair as weak or unexplored.

    Phase 7 change: when tag_strengths are provided, mastery suppression
    uses TagStrength.is_mastered (continuous strength-score ≥ 80) rather than
    a raw cumulative solve count. This keeps the legacy threshold path intact
    when tag_strengths is None (backward compatible with existing tests).

    Rating window:
      Floor   = max(800, user_rating - 400)
      Ceiling = max(user_rating, peak_rating) + 400
    """
    weak_areas       = []
    unexplored_areas = []

    if existing_tag_buckets:
        pairs_to_evaluate = sorted(
            list(existing_tag_buckets),
            key=lambda x: (x[0], parse_bucket(x[1])[0])
        )
    else:
        pairs_to_evaluate = []
        for tag in tag_bucket_stats:
            for bucket in tag_bucket_stats[tag]:
                pairs_to_evaluate.append((tag, bucket))

    effective_ceiling = max(user_rating, peak_rating or user_rating) + 400
    effective_floor   = max(800, user_rating - 400)

    for tag, bucket in pairs_to_evaluate:
        low, high = parse_bucket(bucket)

        # Rating window filter
        if high < effective_floor:
            continue
        if low > effective_ceiling:
            continue

        # ── Mastery suppression ────────────────────────────────────────────────
        if tag_strengths is not None and isinstance(bucket, int):
            # Phase 7 path: use continuous strength score
            ts = tag_strengths.get(tag, {}).get(bucket)
            if ts is not None and ts.is_mastered:
                continue
        elif tag_mastery is not None:
            # Legacy path: cumulative solve count
            cumulative_solves = sum(
                count
                for b, count in tag_mastery.get(tag, {}).items()
                if parse_bucket(b)[0] >= low
            )
            if cumulative_solves >= mastery_threshold:
                continue

        # Retrieve stats
        stats    = tag_bucket_stats.get(tag, {}).get(bucket)
        attempts = stats["attempts"] if stats else 0
        success_rate = stats["success_rate"] if stats else 0.0

        # Unexplored: too few attempts at this bucket + not explored at higher level
        if attempts < 5:
            higher_attempts = sum(
                s.get("attempts", 0)
                for b, s in tag_bucket_stats.get(tag, {}).items()
                if parse_bucket(b)[0] > low
            )
            if higher_attempts >= mastery_threshold:
                continue   # explored at harder level — not truly unexplored
            unexplored_areas.append((tag, bucket))

        # Weak: enough exposure but consistently failing
        elif success_rate < 0.7:
            weak_areas.append((tag, bucket))

    weak_areas.sort(key=lambda item: parse_bucket(item[1])[0])
    unexplored_areas.sort(key=lambda item: parse_bucket(item[1])[0])
    return weak_areas, unexplored_areas


# ── Phase 7: Learning Roadmap ──────────────────────────────────────────────────

def build_learning_roadmap(
    tag_strengths: Dict[str, Dict[int, TagStrength]],
    stage: LearningStageProfile,
    effective_rating: int,
    tag_bucket_stats: dict,
) -> LearningRoadmap:
    """
    Build a 3-tier roadmap by ranking all relevant tags by Learning Gain.

    Learning Gain:
      BaseGain  = TAG_BASE_PRIORITY(T) × stage_multiplier(T, stage_index)
      RFI       = 1 - strength_score/100
      Exposure  = 1 - min(1, attempts_at_or_above / 5)
      Need      = 0.6×RFI + 0.4×Exposure
      LG        = BaseGain × Need

    Roadmap tiers:
      primary_focus   – LG > 40 and strength < 50
      secondary_focus – LG 20–40 or strength 50–79
      avoid_for_now   – mastered (strength ≥ 80) or stage_multiplier = 0
    """
    # Find the rating bucket nearest to effective_rating for strength lookup
    target_bucket = (effective_rating // 100) * 100

    tag_gains: list = []
    seen_tags = set()

    for tag, buckets in tag_strengths.items():
        if tag in seen_tags:
            continue
        # Only include tags we have strategic priorities for
        if tag not in TAG_BASE_PRIORITY:
            continue
        seen_tags.add(tag)

        mult = get_stage_multiplier(tag, stage.stage_index)
        base_priority = TAG_BASE_PRIORITY.get(tag, 5)
        base_gain = base_priority * mult

        # Use the strength at the bucket closest to target_bucket
        best_bucket = min(buckets.keys(), key=lambda b: abs(b - target_bucket)) if buckets else None
        ts = buckets[best_bucket] if best_bucket is not None else None

        strength = ts.strength_score if ts else 0.0

        # Attempts at or above target bucket
        attempts_above = sum(
            s.get("attempts", 0)
            for b, s in tag_bucket_stats.get(tag, {}).items()
            if isinstance(b, int) and b >= target_bucket
        )
        exposure_factor = 1.0 - min(1.0, attempts_above / 5.0)
        rfi = 1.0 - (strength / 100.0)
        need = 0.6 * rfi + 0.4 * exposure_factor

        learning_gain = round(base_gain * need, 1)
        tag_gains.append((tag, strength, learning_gain, mult))

    tag_gains.sort(key=lambda x: x[2], reverse=True)

    # Separate truly blocked/mastered tags first
    eligible   = [(tag, s, lg, m) for tag, s, lg, m in tag_gains if m > 0.0 and s < 80]
    ineligible = [(tag, s, lg, m) for tag, s, lg, m in tag_gains if m == 0.0 or s >= 80]

    # Tier thresholds are relative: top-N by LG from eligible tags
    roadmap = LearningRoadmap()
    for i, (tag, strength, lg, mult) in enumerate(eligible):
        if i < 5:  # top 5 eligible by LG → Primary Focus
            reason = f"High-impact gap – strength {int(strength)}/100, learning gain {int(lg)}"
            roadmap.primary_focus.append((tag, reason, round(lg, 1)))
        elif i < 10:  # next 5 → Secondary Focus
            reason = f"Steady progress – strength {int(strength)}/100, learning gain {int(lg)}"
            roadmap.secondary_focus.append((tag, reason, round(lg, 1)))

    for tag, strength, lg, mult in ineligible[:8]:
        reason = "Mastered – no further recommendations needed" if strength >= 80 else "Not yet relevant for your stage"
        roadmap.avoid_for_now.append((tag, reason, round(lg, 1)))

    return roadmap