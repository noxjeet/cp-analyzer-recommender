"""
recommender.py – Evidence-based, deterministic recommendation engine.

Key design decisions vs. Phase 5:
─────────────────────────────────────────────────────────────────────
1. DETERMINISTIC: No random.shuffle. Candidates sorted by rating ascending
   (lower difficulty first within a weak bucket = more accessible).
2. EVIDENCE REASONS: Reason strings carry attempt/solve/rate data so the
   user understands *why* a problem was recommended.
3. ADVANCED TAG GATE: Tags in ADVANCED_TAGS are skipped for users rated < 1800.
4. DIVERSITY CAP: Max 2 recommendations per tag across the full list.
5. PRIORITY SCORING: weak areas before unexplored, then by success_rate asc,
   then by bucket difficulty asc.
"""
import sys
import os
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)

from core.analyzer import parse_bucket, ADVANCED_TAGS

# ── Constants ──────────────────────────────────────────────────────
ADVANCED_TAG_RATING_GATE = 1800
MAX_PER_TAG  = 2     # diversity cap
MAX_TOTAL    = 10    # fixed recommendation limit


def _is_advanced_tag_blocked(tag: str, user_rating: int) -> bool:
    """Return True if this tag should be skipped for this user's rating."""
    return tag in ADVANCED_TAGS and user_rating < ADVANCED_TAG_RATING_GATE


def filter_problems(
    problem_map,
    solved_set,
    tag=None,
    min_rating=None,
    max_rating=None,
):
    """Return unsolved problems matching the given tag and rating range, sorted by rating asc."""
    candidates = []

    for pid, problem in problem_map.items():
        if pid in solved_set:
            continue

        rating = problem["rating"]
        if rating is None:
            continue
        if tag and tag not in problem["tags"]:
            continue
        if min_rating and rating < min_rating:
            continue
        if max_rating and rating > max_rating:
            continue

        candidates.append((pid, problem))

    # Deterministic: sort by rating ascending so easier problems surface first
    candidates.sort(key=lambda x: x[1].get("rating", 0))
    return candidates


def _build_reason(tag: str, area_type: str, attempts: int, solved: int, success_rate: float) -> str:
    """Return a human-readable, evidence-based reason string."""
    if area_type == "weak":
        return (
            f"Weak {tag.title()} – "
            f"{solved}/{attempts} solved ({int(success_rate * 100)}% success rate)"
        )
    else:  # unexplored
        if attempts == 0:
            return f"Unexplored {tag.title()} – never attempted at this level"
        return (
            f"Underexplored {tag.title()} – "
            f"only {attempts} attempt(s) so far, build exposure"
        )


def recommend_for_area(
    tag: str,
    bucket,
    area_type: str,
    stats_dict: dict,
    problem_map: dict,
    solved_set: set,
    user_rating: int,
    limit: int = 2,
):
    """Return up to `limit` recommendation tuples for a single (tag, bucket) pair.

    Returns list of (pid, problem, reason, priority).
    priority = (area_rank, success_rate, bucket_low)
    """
    # Block advanced tags for low-rated users
    if _is_advanced_tag_blocked(tag, user_rating):
        return []

    low, high = parse_bucket(bucket)

    # For single-rating buckets: allow ±100 around the bucket rating
    # For rank-range buckets: recommend within the full range
    if low == high:
        min_rating = max(800, low - 100)
        max_rating = high
    else:
        min_rating = low
        max_rating = high

    candidates = filter_problems(
        problem_map, solved_set, tag=tag,
        min_rating=min_rating, max_rating=max_rating,
    )

    if not candidates:
        return []

    # Retrieve stats for reason string
    bucket_stats = stats_dict.get(tag, {}).get(bucket, {})
    attempts     = bucket_stats.get("attempts", 0)
    solved_count = bucket_stats.get("solved", 0)
    success_rate = bucket_stats.get("success_rate", 0.0)

    reason = _build_reason(tag, area_type, attempts, solved_count, success_rate)

    # Priority tuple: (area rank, success_rate asc, bucket low asc)
    area_rank = 0 if area_type == "weak" else 1
    priority  = (area_rank, round(success_rate, 2), low)

    return [
        (pid, problem, reason, priority)
        for pid, problem in candidates[:limit]
    ]


def generate_recommendations(
    weak_areas: list,
    unexplored_areas: list,
    rating_bucket_stats: dict,
    problem_map: dict,
    solved_set: set,
    user_rating: int,
    limit: int = MAX_TOTAL,
):
    """Generate the final ranked, diverse, deduplicated recommendation list.

    Returns list of (pid, problem, reason) — same shape as Phase 5 so the
    service layer and UI stay compatible.

    Parameters
    ──────────
    weak_areas          – list of (tag, bucket) from classify_tag_difficulty
    unexplored_areas    – list of (tag, bucket) from classify_tag_difficulty
    rating_bucket_stats – {tag: {bucket: {attempts, solved, success_rate}}}
    problem_map         – full problem lookup dict
    solved_set          – set of solved problem IDs
    user_rating         – current user rating (used for advanced tag gate)
    limit               – max total recs (default 10, "show more" = 20)
    """
    raw: list[tuple] = []  # (pid, problem, reason, priority)

    # Collect from weak areas first
    for tag, bucket in weak_areas:
        recs = recommend_for_area(
            tag, bucket, "weak", rating_bucket_stats,
            problem_map, solved_set, user_rating, limit=2,
        )
        raw.extend(recs)

    # Then from unexplored
    for tag, bucket in unexplored_areas:
        recs = recommend_for_area(
            tag, bucket, "unexplored", rating_bucket_stats,
            problem_map, solved_set, user_rating, limit=2,
        )
        raw.extend(recs)

    # Deduplicate by problem ID (keep first occurrence, which has highest priority)
    seen_pids: set = set()
    deduped: list[tuple] = []
    for pid, problem, reason, priority in raw:
        if pid not in seen_pids:
            seen_pids.add(pid)
            deduped.append((pid, problem, reason, priority))

    # Sort by priority: (area_rank, success_rate, bucket_low) ascending
    deduped.sort(key=lambda x: x[3])

    # Diversity cap: max MAX_PER_TAG per tag across the final list
    tag_counts: dict = {}
    diverse: list[tuple] = []
    for pid, problem, reason, priority in deduped:
        primary_tag = problem["tags"][0] if problem.get("tags") else "__none__"
        count = tag_counts.get(primary_tag, 0)
        if count < MAX_PER_TAG:
            tag_counts[primary_tag] = count + 1
            diverse.append((pid, problem, reason))

    # Apply limit (fixed at 10)
    return diverse[:min(limit, MAX_TOTAL)]