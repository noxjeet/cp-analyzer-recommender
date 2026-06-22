def extract_problem_id(problem):
    contest_id = problem.get("contestId")
    index = problem.get("index")

    if contest_id is None or index is None:
        return None

    return f"{contest_id}-{index}"

def process_submissions(submissions):
    attempted = set()
    solved = set()
    failed_attempts = 0
    successful_attempts = 0

    for sub in submissions:

        problem = sub.get("problem")
        if not problem:
            continue

        pid = extract_problem_id(problem)

        if pid is None:
            continue

        # unique attempted problem
        attempted.add(pid)

        # unique solved problem
        if sub.get("verdict") == "OK":
            successful_attempts += 1
            solved.add(pid)
        elif sub.get("verdict") in [
            "WRONG_ANSWER",
            "TIME_LIMIT_EXCEEDED",
            "MEMORY_LIMIT_EXCEEDED",
            "COMPILATION_ERROR",
            "RUNTIME_ERROR",
            "PRESENTATION_ERROR",
            "IDLENESS_LIMIT_EXCEEDED",
            "SKIPPED"
        ]:
            failed_attempts += 1

    return attempted, solved, failed_attempts, successful_attempts

def build_problem_map(problems):

    problem_map = {}

    for p in problems:

        pid = extract_problem_id(p)

        if not pid:
            continue

        # Filter out '*special' tag as it has very little algorithmic significance
        tags = [t for t in p.get("tags", []) if t != "*special" and not t.startswith("*")]

        problem_map[pid] = {
            "rating": p.get("rating"),
            "tags": tags,
            "name": p.get("name"),
            "contestId": p.get("contestId"),
            "index": p.get("index")
        }

    return problem_map