from api import (
    get_user_info,
    get_user_submissions,
    get_problemset
)

from core.processor import (
    process_submissions,
    build_problem_map
)

from core.analyzer import (
    analyze_tag_difficulty,
    generate_tag_bucket_statistics,
    classify_tag_difficulty,
    get_rating_bucket,
    get_rank_bucket,
    calculate_max_solved_rating,
    get_existing_tag_buckets,
    compute_tag_mastery
)

from core.recommender import (
    generate_recommendations
)

## HELPER FUNCTIONS ##
def print_user_info(user_info):

    print("\n========== USER INFO ==========")

    print("Name       :", user_info.get("firstName", "N/A"))
    print("Rating     :", user_info.get("rating", "N/A"))
    print("Max Rating :", user_info.get("maxRating", "N/A"))
    print("Rank       :", user_info.get("rank", "N/A"))


def print_submission_stats(
    attempted,
    solved,
    failed_attempts,
    successful_attempts
):

    print("\n====== SUBMISSION STATS ======")

    print("Attempted Problems :", len(attempted))
    print("Solved Problems    :", len(solved))
    print("Failed Submissions :", failed_attempts)
    print("Successful Subs    :", successful_attempts)


def print_sample_solved_problems(solved, problem_map, limit=10):

    print("\n===== SAMPLE SOLVED PROBLEMS =====\n")

    count = 0

    for pid in solved:

        if pid not in problem_map:
            continue

        info = problem_map[pid]

        print(
            f"{pid} | "
            f"Rating: {info['rating']} | "
            f"Tags: {info['tags']}"
        )

        count += 1

        if count >= limit:
            break

def format_bucket_display(bucket):
    if isinstance(bucket, (tuple, list)) and len(bucket) == 3:
        name, low, high = bucket
        return f"{name} ({low}-{high})"
    elif isinstance(bucket, (tuple, list)) and len(bucket) == 2:
        return f"{bucket[0]}-{bucket[1]}"
    return f"{bucket}"

def print_weak_areas(weak_areas, title="WEAK AREAS (Tag + Difficulty)"):

    print(f"\n====== {title} ======")

    if not weak_areas:
        print("No weak areas found.")
        return

    for tag, bucket in weak_areas:
        print(f"- [{format_bucket_display(bucket)}] {tag}")

def print_unexplored_areas(unexplored_areas, title="UNEXPLORED AREAS (Tag + Difficulty)", limit=15):

    print(f"\n=== {title} ===")

    if not unexplored_areas:
        print("No unexplored areas found.")
        return

    displayed = unexplored_areas[:limit]
    for tag, bucket in displayed:
        print(f"- [{format_bucket_display(bucket)}] {tag}")

    if len(unexplored_areas) > limit:
        print(f"... and {len(unexplored_areas) - limit} more unexplored areas.")

def print_recommendations(recommendations):

    print("\n====== RECOMMENDED PROBLEMS ======\n")

    if not recommendations:
        print("No recommendations found.")
        return

    for pid, problem, reason in recommendations:

        print(
            f"{pid} | "
            f"Rating: {problem['rating']} | "
            f"Reason: {reason} | "
            f"Tags: {problem['tags']}"
        )

## MAIN FUNCTION ##
def main():

    handle = input("Enter Codeforces handle: ")

    # Fetch user info
    try:
        print("\nFetching user info...")
        user_info = get_user_info(handle)

    except Exception as e:

        if "not found" in str(e).lower():
            print("User not found. Please check the handle.")
        else:
            print(f"Error fetching user info: {e}")

        return

    # Fetch submissions
    try:
        print("\nFetching submissions...")
        submissions = get_user_submissions(handle)

        print("Total submissions:", len(submissions))

    except Exception as e:

        print(f"Error fetching submissions: {e}")
        return

    # Fetch problemset
    try:
        print("\nFetching problemset...")
        problems = get_problemset()

        print("Total problems:", len(problems))

    except Exception as e:

        print(f"Error fetching problemset: {e}")
        return

    # Process submissions
    attempted, solved, failed_attempts, successful_attempts = (
        process_submissions(submissions)
    )

    # Build lookup map
    problem_map = build_problem_map(problems)

    # Display output
    print_user_info(user_info)

    # Calculate max solved rating per tag for suppression
    max_solved_rating = calculate_max_solved_rating(solved, problem_map)
    tag_mastery = compute_tag_mastery(solved, problem_map)

    # 1. Analyze tags by individual rating buckets
    rating_difficulty_stats = analyze_tag_difficulty(
        attempted,
        solved,
        problem_map,
        get_rating_bucket
    )
    rating_bucket_stats = generate_tag_bucket_statistics(
        rating_difficulty_stats
    )
    existing_rating_buckets = get_existing_tag_buckets(problem_map, get_rating_bucket)

    user_rating = user_info.get("rating", 0)

    peak_rating = user_info.get("maxRating", user_rating)
    rating_weak_areas, rating_unexplored_areas = classify_tag_difficulty(
        tag_bucket_stats=rating_bucket_stats,
        user_rating=user_rating,
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        existing_tag_buckets=existing_rating_buckets
    )

    # 2. Analyze tags by Codeforces rank-based buckets
    rank_difficulty_stats = analyze_tag_difficulty(
        attempted,
        solved,
        problem_map,
        get_rank_bucket
    )
    rank_bucket_stats = generate_tag_bucket_statistics(
        rank_difficulty_stats
    )
    existing_rank_buckets = get_existing_tag_buckets(problem_map, get_rank_bucket)

    rank_weak_areas, rank_unexplored_areas = classify_tag_difficulty(
        tag_bucket_stats=rank_bucket_stats,
        user_rating=user_rating,
        peak_rating=peak_rating,
        tag_mastery=tag_mastery,
        existing_tag_buckets=existing_rank_buckets
    )

    # Print analyses
    print("\n==================================================")
    print("        ANALYSIS BY INDIVIDUAL RATINGS            ")
    print("==================================================")
    print_weak_areas(rating_weak_areas, "WEAK AREAS (BY RATING)")
    print_unexplored_areas(rating_unexplored_areas, "UNEXPLORED AREAS (BY RATING)")

    print("\n==================================================")
    print("         ANALYSIS BY CODEFORCES RANKS             ")
    print("==================================================")
    print_weak_areas(rank_weak_areas, "WEAK AREAS (BY RANK)")
    print_unexplored_areas(rank_unexplored_areas, "UNEXPLORED AREAS (BY RANK)")

    print_submission_stats(
        attempted,
        solved,
        failed_attempts,
        successful_attempts
    )

    print_sample_solved_problems(
        solved,
        problem_map
    )

    recommendations = generate_recommendations(
        weak_areas=rating_weak_areas if rating_weak_areas else rank_weak_areas,
        unexplored_areas=rating_unexplored_areas if rating_unexplored_areas else rank_unexplored_areas,
        rating_bucket_stats=rating_bucket_stats if rating_weak_areas else rank_bucket_stats,
        problem_map=problem_map,
        solved_set=solved,
        user_rating=user_rating
    )

    print_recommendations(recommendations)

if __name__ == "__main__":
    main()