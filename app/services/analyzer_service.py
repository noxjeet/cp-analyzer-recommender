import sys
import os

# Ensure app/ directory is in sys.path for absolute imports
app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if app_dir not in sys.path:
    sys.path.append(app_dir)

import api
from core.processor import process_submissions, build_problem_map
from core.analyzer import (
    analyze_tag_difficulty,
    generate_tag_bucket_statistics,
    classify_tag_difficulty,
    compute_tag_mastery,
    get_rating_bucket,
    get_rank_bucket,
    get_existing_tag_buckets,
    # Phase 7
    build_activity_profile,
    compute_effective_rating,
    get_learning_stage,
    get_learning_objective,
    compute_all_tag_strengths,
    build_learning_roadmap,
)
from core.recommender import generate_recommendations, generate_practice_set


def analyze_user(handle, problemset=None, mastery_threshold=5):
    """
    Fetches Codeforces user data, performs full Phase 7 analysis, and returns
    structured results including coaching context (activity, effective rating,
    learning stage, objective, roadmap).

    Parameters
    ──────────
    handle              – Codeforces handle string
    problemset          – pre-fetched + cached problem list (passed from UI layer)
    mastery_threshold   – min solves to count as mastered (sidebar slider, default 5)
    """
    # 1. Fetch user profile
    user_info = api.get_user_info(handle)

    # 2. Fetch user submissions
    submissions = api.get_user_submissions(handle)

    # 3. Fetch rating history
    rating_history = api.get_user_rating_history(handle)

    # 4. Load problemset (cached if passed from UI)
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

    # 7. User rating info
    user_rating = user_info.get("rating", 0) or 0
    peak_rating = user_info.get("maxRating", user_rating) or user_rating

    # ── Phase 7: Coaching context ──────────────────────────────────────────────

    # 8. Activity Profile
    activity_profile = build_activity_profile(submissions, solved, problem_map)

    # 9. Effective Rating
    effective_rating_profile = compute_effective_rating(
        current_rating=user_rating,
        peak_rating=peak_rating,
        activity_profile=activity_profile,
        solved_set=solved,
        problem_map=problem_map,
    )
    eff_rating = effective_rating_profile.effective_rating

    # 10. Rating-based tag difficulty analysis (using effective_rating as user anchor)
    rating_difficulty_stats = analyze_tag_difficulty(
        attempted, solved, problem_map, get_rating_bucket
    )
    rating_bucket_stats = generate_tag_bucket_statistics(rating_difficulty_stats)
    existing_rating_buckets = get_existing_tag_buckets(problem_map, get_rating_bucket)

    # 11. Compute weighted Tag Strengths (Phase 7 continuous strength model)
    tag_strengths = compute_all_tag_strengths(
        rating_bucket_stats, solved, problem_map, mastery_threshold
    )

    # 12. Classify weak/unexplored areas using TagStrength mastery model
    tag_mastery = compute_tag_mastery(solved, problem_map)

    rating_weak_areas, rating_unexplored_areas = classify_tag_difficulty(
        rating_bucket_stats,
        eff_rating,              # use effective_rating for floor/ceiling window
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        mastery_threshold=mastery_threshold,
        existing_tag_buckets=existing_rating_buckets,
        tag_strengths=tag_strengths,
    )

    # 13. Rank-based analysis (kept for deep-dive UI)
    rank_difficulty_stats = analyze_tag_difficulty(
        attempted, solved, problem_map, get_rank_bucket
    )
    rank_bucket_stats = generate_tag_bucket_statistics(rank_difficulty_stats)
    existing_rank_buckets = get_existing_tag_buckets(problem_map, get_rank_bucket)

    rank_weak_areas, rank_unexplored_areas = classify_tag_difficulty(
        rank_bucket_stats,
        eff_rating,
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        mastery_threshold=mastery_threshold,
        existing_tag_buckets=existing_rank_buckets,
    )

    # 14. Learning Stage + Objective
    stage = get_learning_stage(eff_rating)
    weak_area_count = len(rating_weak_areas) + len(rank_weak_areas)
    objective = get_learning_objective(activity_profile, stage, weak_area_count)

    # 15. Learning Roadmap
    roadmap = build_learning_roadmap(
        tag_strengths=tag_strengths,
        stage=stage,
        effective_rating=eff_rating,
        tag_bucket_stats=rating_bucket_stats,
    )

    # 16. Generate recommendations (Learning Gain-driven)
    weak_src       = rating_weak_areas if rating_weak_areas else rank_weak_areas
    unexplored_src = rating_unexplored_areas if rating_unexplored_areas else rank_unexplored_areas

    recommendations = generate_recommendations(
        weak_areas=weak_src,
        unexplored_areas=unexplored_src,
        rating_bucket_stats=rating_bucket_stats,
        problem_map=problem_map,
        solved_set=solved,
        user_rating=user_rating,
        stage=stage,
        objective=objective,
        tag_strengths=tag_strengths,
    )

    return {
        # ── Core data (backward-compatible keys) ──────────────────────────────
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
        # ── Phase 7: Coaching context ──────────────────────────────────────────
        "coaching": {
            "activity":         activity_profile,
            "effective_rating": effective_rating_profile,
            "stage":            stage,
            "objective":        objective,
            "roadmap":          roadmap,
            "tag_strengths":    tag_strengths,
        },
    }


# ── Phase 8: Practice Set Generator ────────────────────────────────────────────────────

def create_practice_set(
    analysis_data: dict,
    mode: str,
    count: int = 10,
    custom_tags: list = None,
    custom_rating_range: tuple = None,
):
    """
    Build a PracticeSet from an already-analysed user’s data dict.

    Parameters
    ──────────
    analysis_data       – the dict returned by analyze_user()
    mode                – one of: CUSTOM, ROADMAP, GROWTH, RECOVERY, SPRINT,
                          WEAK_TOPICS, MIXED_PRACTICE, RATING_LADDER
    count               – number of problems to generate (ignored for SPRINT)
    custom_tags         – list of tag strings (CUSTOM mode only)
    custom_rating_range – (min, max) tuple (CUSTOM mode only)

    Returns PracticeSet
    """
    coaching     = analysis_data["coaching"]
    analysis     = analysis_data["analysis"]
    stage        = coaching["stage"]
    roadmap      = coaching["roadmap"]
    tag_strengths = coaching["tag_strengths"]
    eff_r        = coaching["effective_rating"]
    problem_map  = analysis_data["problem_map"]
    solved_set   = analysis_data["solved_problems"]
    rating_bucket_stats = analysis["rating"]["stats"]
    user_rating  = analysis_data["user_info"].get("rating", 0) or 0

    # Provide weak / unexplored areas for the new session modes
    weak_areas       = analysis["rating"]["weak_areas"]
    unexplored_areas = analysis["rating"]["unexplored_areas"]

    return generate_practice_set(
        mode=mode,
        problem_map=problem_map,
        solved_set=solved_set,
        tag_strengths=tag_strengths,
        rating_bucket_stats=rating_bucket_stats,
        effective_rating=eff_r.effective_rating,
        stage=stage,
        roadmap=roadmap,
        user_rating=user_rating,
        count=count,
        custom_tags=custom_tags,
        custom_rating_range=custom_rating_range,
        weak_areas=weak_areas,
        unexplored_areas=unexplored_areas,
    )
