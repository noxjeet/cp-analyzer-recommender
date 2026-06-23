import sys
import os

# Add app to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../app')))

from core.analyzer import (
    get_rating_bucket,
    get_rank_bucket,
    calculate_max_solved_rating,
    classify_tag_difficulty,
    analyze_tag_difficulty,
    generate_tag_bucket_statistics,
    parse_bucket,
    get_existing_tag_buckets
)
from core.recommender import (
    recommend_for_weak_area,
    generate_recommendations
)

def test_pipeline():
    print("Running Pipeline Tests...")

    # 1. Test parse_bucket
    assert parse_bucket(1700) == (1700, 1700)
    assert parse_bucket(("Newbie", 800, 1100)) == (800, 1100)
    assert parse_bucket((1200, 1300)) == (1200, 1300)
    print("[OK] parse_bucket matches expectations.")

    # 2. Setup mock data
    problem_map = {
        "1-A": {"rating": 800, "tags": ["dfs"]},
        "2-A": {"rating": 1200, "tags": ["dfs"]},
        "3-A": {"rating": 1400, "tags": ["dfs"]},
        "4-A": {"rating": 1700, "tags": ["dfs"]},
        "5-A": {"rating": 1700, "tags": ["graphs"]},
        "6-A": {"rating": 1800, "tags": ["graphs"]},
    }

    # User solved 3-A (DFS 1400)
    solved = {"3-A"}
    attempted = {"1-A", "2-A", "3-A", "4-A", "5-A", "6-A"}

    # 3. Test calculate_max_solved_rating
    max_solved = calculate_max_solved_rating(solved, problem_map)
    assert max_solved.get("dfs") == 1400
    assert max_solved.get("graphs") is None
    print("[OK] calculate_max_solved_rating matches expectations.")

    # 4. Test Rating Bucket Analysis with Suppression
    rating_stats = analyze_tag_difficulty(attempted, solved, problem_map, get_rating_bucket)
    rating_bucket_stats = generate_tag_bucket_statistics(rating_stats)
    existing_rating = get_existing_tag_buckets(problem_map, get_rating_bucket)

    # Classify difficulty with user rating 1600
    weak, unexplored = classify_tag_difficulty(rating_bucket_stats, 1600, max_solved, existing_rating)

    # Since user solved 1400 DFS:
    # - DFS 800 and 1200 should be suppressed (800 <= 1400, 1200 <= 1400)
    # - DFS 1400 should also be suppressed (1400 <= 1400)
    # - DFS 1700 is > 1400, but is it above user_rating + 400? 1700 <= 1600 + 400 (2000), so 1700 DFS should be included!
    dfs_buckets = [b for tag, b in weak + unexplored if tag == "dfs"]
    assert 800 not in dfs_buckets
    assert 1200 not in dfs_buckets
    assert 1400 not in dfs_buckets
    assert 1700 in dfs_buckets
    print("[OK] Single-rating bucket suppression matches expectations.")

    # 5. Test Rank Bucket Analysis with Suppression
    rank_stats = analyze_tag_difficulty(attempted, solved, problem_map, get_rank_bucket)
    rank_bucket_stats = generate_tag_bucket_statistics(rank_stats)
    existing_rank = get_existing_tag_buckets(problem_map, get_rank_bucket)
    weak_ranks, unexplored_ranks = classify_tag_difficulty(rank_bucket_stats, 1600, max_solved, existing_rank)

    # Since user solved 1400 DFS:
    # - Newbie ("Newbie", 800, 1100) high is 1100 <= 1400, so suppressed.
    # - Pupil ("Pupil", 1200, 1300) high is 1300 <= 1400, so suppressed.
    # - Specialist ("Specialist", 1400, 1500) high is 1500 > 1400, so NOT suppressed.
    dfs_rank_names = [b[0] for tag, b in weak_ranks + unexplored_ranks if tag == "dfs"]
    assert "Newbie" not in dfs_rank_names
    assert "Pupil" not in dfs_rank_names
    assert "Specialist" in dfs_rank_names
    print("[OK] Rank-based bucket suppression matches expectations.")

    print("\nAll pipeline tests passed successfully!")

if __name__ == "__main__":
    test_pipeline()
