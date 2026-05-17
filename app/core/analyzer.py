from collections import defaultdict

# -- Centralized bucket configuration --
# Each bucket is a (min_rating, max_rating) tuple (both ends inclusive).
RATING_BUCKETS = [
    (800,  1199),
    (1200, 1399),
    (1400, 1599),
    (1600, 1799),
    (1800, 1999),
    (2000, 2199),
    (2200, 2399),
    (2400, 2599),
    (2600, 2799),
    (2800, 2999),
    (3000, 5000),
]

def get_rating_bucket(rating):
    """Return the matching (low, high) bucket tuple for a given rating.
    Returns None if rating is None or doesn't fit any bucket."""

    if rating is None:
        return None

    for low, high in RATING_BUCKETS:
        if low <= rating <= high:
            return (low, high)

    return None

def analyze_tag_difficulty(attempted, solved, problem_map):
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

        bucket = get_rating_bucket(rating)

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

def classify_tag_difficulty(tag_bucket_stats):
    """Classify each (tag, bucket) pair as weak or unexplored.

    Thresholds:
    - unexplored : attempted fewer than 5 unique problems in this area
    - weak       : attempted 5+ problems but solved less than 70% of them

    Results are sorted by the bucket's minimum rating (ascending).
    """

    weak_areas       = []
    unexplored_areas = []

    for tag in tag_bucket_stats:

        for bucket, stats in tag_bucket_stats[tag].items():

            attempts     = stats["attempts"]
            success_rate = stats["success_rate"]

            # unexplored: too few unique problems tried to form a judgment
            if attempts < 5:
                unexplored_areas.append((tag, bucket))

            # weak: enough exposure but consistently failing to solve
            elif success_rate < 0.7:
                weak_areas.append((tag, bucket))

    # sort by the bucket's minimum rating so output reads low → high
    weak_areas.sort(key=lambda item: item[1][0])
    unexplored_areas.sort(key=lambda item: item[1][0])

    return weak_areas, unexplored_areas