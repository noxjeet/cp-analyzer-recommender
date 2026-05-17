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
    classify_tag_difficulty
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

def print_weak_areas(weak_areas):

    print("\n====== WEAK AREAS (Tag + Difficulty) ======")

    if not weak_areas:
        print("No weak areas found.")
        return

    for tag, (low, high) in weak_areas:
        print(f"- [{low}-{high}] {tag}")

def print_unexplored_areas(unexplored_areas):

    print("\n=== UNEXPLORED AREAS (Tag + Difficulty) ===")

    if not unexplored_areas:
        print("No unexplored areas found.")
        return

    for tag, (low, high) in unexplored_areas:
        print(f"- [{low}-{high}] {tag}")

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

    # Analyze tags by difficulty bucket
    tag_difficulty_stats = analyze_tag_difficulty(
        attempted,
        solved,
        problem_map
    )

    tag_bucket_stats = generate_tag_bucket_statistics(
        tag_difficulty_stats
    )

    weak_areas, unexplored_areas = classify_tag_difficulty(
        tag_bucket_stats
    )

    print_weak_areas(weak_areas)
    print_unexplored_areas(unexplored_areas)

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


if __name__ == "__main__":
    main()