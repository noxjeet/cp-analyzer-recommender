from collections import defaultdict

# -- Centralized bucket configurations --
# Codeforces rank buckets: name, low_rating, high_rating
RANK_BUCKETS = [
    ("Newbie", 800, 1100),
    ("Pupil", 1200, 1300),
    ("Specialist", 1400, 1500),
    ("Expert", 1600, 1800),
    ("Candidate Master", 1900, 2000),
    ("Master", 2100, 2200),
    ("International Master", 2300, 2300),
    ("Grandmaster", 2400, 2500),
    ("International Grandmaster", 2600, 2900),
    ("Legendary Grandmaster", 3000, 5000),
]

# ------------------------------------------------------------------
# Tag tier classification
# ------------------------------------------------------------------
# Beginner / intermediate tags — always eligible for recommendation.
LEARNING_TAGS = {
    "implementation", "math", "greedy", "dp", "graphs", "dfs and similar",
    "sortings", "binary search", "two pointers", "number theory",
    "brute force", "constructive algorithms", "bitmasks", "strings",
    "data structures", "trees", "combinatorics", "probabilities",
    "games", "shortest paths", "geometry",
}

# Advanced / specialist tags — only recommended when user_rating >= 1800.
ADVANCED_TAGS = {
    "2-sat", "fft", "flows", "string suffix structures",
    "meet-in-the-middle", "heavy-light decomposition",
    "convex hull", "divide and conquer", "chinese remainder theorem",
    "expression parsing", "schedules",
}


def get_rating_bucket(rating):
    """Return the rating itself if it is a valid Codeforces problem rating (>= 800 and multiple of 100), else None."""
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
    """Parses different bucket formats and returns (low, high).
    - If bucket is integer R: returns (R, R)
    - If bucket is tuple (name, low, high): returns (low, high)
    - If bucket is tuple (low, high): returns (low, high)
    """
    if isinstance(bucket, int):
        return bucket, bucket
    elif isinstance(bucket, (tuple, list)):
        if len(bucket) == 3:
            return bucket[1], bucket[2]
        elif len(bucket) == 2:
            return bucket[0], bucket[1]
    raise ValueError(f"Invalid bucket format: {bucket}")


def analyze_tag_difficulty(attempted, solved, problem_map, bucket_func):
    """For each (tag, bucket) pair, collect the set of attempted and solved problem IDs."""

    stats = defaultdict(
        lambda: defaultdict(
            lambda: {
                "attempted": set(),
                "solved": set()
            }
        )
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
                "success_rate": round(success_rate, 2)
            }

    return final_stats


def compute_tag_mastery(solved, problem_map):
    """Return {tag: {bucket: solve_count}} – how many problems solved per (tag, bucket).

    Used by the recommender to determine mastery more accurately than
    the old max_solved_rating approach.
    """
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


def classify_tag_difficulty(
    tag_bucket_stats,
    user_rating,
    peak_rating=None,
    tag_mastery=None,
    mastery_threshold=5,
    existing_tag_buckets=None,
):
    """Classify each (tag, bucket) pair as weak or unexplored.

    Mastery model (cross-bucket, evidence-based):
    ─────────────────────────────────────────────────────────────────
    A (tag, bucket) is MASTERED — and therefore suppressed — when:

        sum(solves for tag T at all buckets with bucket_rating >= this bucket's low)
            >= mastery_threshold

    This fixes the "exact bucket" regression from Phase 5. If a user has
    solved 8 DSU problems at rating 1600, the DSU bucket at 800 is suppressed
    because the cumulative solve count at-or-above 800 is 8 >= threshold.

    Thresholds:
    ─────────────────────────────────────────────────────────────────
    - unexplored : attempted fewer than 5 unique problems in this area
    - weak       : attempted 5+ problems but solved less than 70% of them

    Rating window:
    ─────────────────────────────────────────────────────────────────
    Floor : max(800, user_rating - 400)         -- don't recommend trivially easy problems
    Ceiling: max(user_rating, peak_rating) + 400  -- use peak to handle rating drops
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

        # --- Rating window: floor and ceiling ---
        if high < effective_floor:
            # Problem difficulty is trivially below user's current level
            continue
        if low > effective_ceiling:
            # Problem difficulty is too far above user's level
            continue

        # --- Cross-bucket mastery suppression ---
        # A bucket is suppressed when the user has solved >= mastery_threshold
        # problems in this tag at THIS difficulty level OR ANY HIGHER level.
        # Example: 8 DSU solves at 1600 → DSU-800 is suppressed.
        if tag_mastery is not None:
            cumulative_solves = sum(
                count
                for b, count in tag_mastery.get(tag, {}).items()
                if parse_bucket(b)[0] >= low
            )
            if cumulative_solves >= mastery_threshold:
                continue

        # Retrieve stats
        stats = tag_bucket_stats.get(tag, {}).get(bucket)
        attempts = stats["attempts"] if stats else 0
        success_rate = stats["success_rate"] if stats else 0.0

        # unexplored: too few unique problems tried in this specific bucket
        if attempts < 5:
            # Before labelling as "unexplored", check whether the user has already
            # attempted this tag at STRICTLY HIGHER difficulty levels.
            # If cumulative attempts at higher buckets >= mastery_threshold, the user
            # has clearly explored this topic — just at harder problems.
            # Recommending it at an easier level as "never explored" is misleading.
            higher_attempts = sum(
                s.get("attempts", 0)
                for b, s in tag_bucket_stats.get(tag, {}).items()
                if parse_bucket(b)[0] > low
            )
            if higher_attempts >= mastery_threshold:
                continue  # explored at harder level — not truly unexplored
            unexplored_areas.append((tag, bucket))

        # weak: enough exposure but consistently failing to solve
        elif success_rate < 0.7:
            weak_areas.append((tag, bucket))

    # sort by the bucket's minimum rating so output reads low -> high
    weak_areas.sort(key=lambda item: parse_bucket(item[1])[0])
    unexplored_areas.sort(key=lambda item: parse_bucket(item[1])[0])

    return weak_areas, unexplored_areas