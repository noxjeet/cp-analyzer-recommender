import sys
import os

# Ensure app/ directory is in sys.path for absolute imports
app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if app_dir not in sys.path:
    sys.path.append(app_dir)

import api
from core.processor import (
    process_submissions,
    build_problem_map
)
from core.analyzer import (
    analyze_tag_difficulty,
    generate_tag_bucket_statistics,
    classify_tag_difficulty,
    compute_tag_mastery,
    get_rating_bucket,
    get_rank_bucket,
    get_existing_tag_buckets,
)
from core.recommender import generate_recommendations


def analyze_user(handle, problemset=None, mastery_threshold=5):
    """
    Fetches Codeforces user data, performs rating and rank based analysis,
    and returns structured results.

    Parameters
    ──────────
    handle              – Codeforces handle string
    problemset          – pre-fetched + cached problem list (passed from UI layer)
    mastery_threshold   – min solves per bucket to count as mastered (default 5,
                          wired to a sidebar slider in the UI)
    """
    # 1. Fetch user profile
    user_info = api.get_user_info(handle)

    # 2. Fetch user submissions
    submissions = api.get_user_submissions(handle)

    # 3. Fetch rating history
    rating_history = api.get_user_rating_history(handle)

    # 4. Load problemset (uses cached version if passed from UI layer)
    if problemset is None:
        problems = api.get_problemset()
    else:
        problems = problemset

    # 5. Process submissions
    attempted, solved, failed_attempts, successful_attempts = (
        process_submissions(submissions)
    )

    # 6. Build lookup map
    problem_map = build_problem_map(problems)

    # 7. Compute per-bucket mastery (evidence-based: solve count per bucket)
    tag_mastery = compute_tag_mastery(solved, problem_map)

    # 8. Run rating-based analysis
    rating_difficulty_stats = analyze_tag_difficulty(
        attempted, solved, problem_map, get_rating_bucket
    )
    rating_bucket_stats = generate_tag_bucket_statistics(rating_difficulty_stats)
    existing_rating_buckets = get_existing_tag_buckets(problem_map, get_rating_bucket)

    user_rating  = user_info.get("rating", 0)
    peak_rating  = user_info.get("maxRating", user_rating)

    rating_weak_areas, rating_unexplored_areas = classify_tag_difficulty(
        rating_bucket_stats,
        user_rating,
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        mastery_threshold=mastery_threshold,
        existing_tag_buckets=existing_rating_buckets,
    )

    # 9. Run rank-based analysis
    rank_difficulty_stats = analyze_tag_difficulty(
        attempted, solved, problem_map, get_rank_bucket
    )
    rank_bucket_stats = generate_tag_bucket_statistics(rank_difficulty_stats)
    existing_rank_buckets = get_existing_tag_buckets(problem_map, get_rank_bucket)

    rank_weak_areas, rank_unexplored_areas = classify_tag_difficulty(
        rank_bucket_stats,
        user_rating,
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        mastery_threshold=mastery_threshold,
        existing_tag_buckets=existing_rank_buckets,
    )

    # 10. Generate recommendations (rating-based weak areas drive the primary signal)
    recommendations = generate_recommendations(
        weak_areas=rating_weak_areas if rating_weak_areas else rank_weak_areas,
        unexplored_areas=rating_unexplored_areas if rating_unexplored_areas else rank_unexplored_areas,
        rating_bucket_stats=rating_bucket_stats,
        problem_map=problem_map,
        solved_set=solved,
        user_rating=user_rating,
    )

    return {
        "user_info": user_info,
        "submission_stats": {
            "attempted_count": len(attempted),
            "solved_count": len(solved),
            "failed_attempts": failed_attempts,
            "successful_attempts": successful_attempts,
            "success_rate": round(len(solved) / len(attempted) * 100, 1) if attempted else 0.0,
        },
        "rating_history": rating_history,
        "analysis": {
            "rating": {
                "weak_areas": rating_weak_areas,
                "unexplored_areas": rating_unexplored_areas,
                "stats": rating_bucket_stats,
            },
            "rank": {
                "weak_areas": rank_weak_areas,
                "unexplored_areas": rank_unexplored_areas,
                "stats": rank_bucket_stats,
            },
        },
        "recommendations": recommendations,
        "attempted_problems": attempted,
        "solved_problems": solved,
        "problem_map": problem_map,
    }
