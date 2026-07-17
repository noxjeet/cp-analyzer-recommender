"""
processor.py \u2013 Submission processing and problem-map construction.

Responsibilities:
  - Extract a canonical problem ID ("contestId-index") from Codeforces API objects.
  - Walk a raw submission list and build the attempted / solved sets plus attempt counters.
  - Build the global problem map {pid: {rating, tags, name, contestId, index}} used by
    the analyzer and recommender throughout the application.
"""


def extract_problem_id(problem: dict):
    """
    Return the canonical problem ID string "<contestId>-<index>", e.g. "1934-D2".
    Returns None if either field is missing.
    """
    contest_id = problem.get("contestId")
    index = problem.get("index")

    if contest_id is None or index is None:
        return None

    return f"{contest_id}-{index}"


def process_submissions(submissions: list):
    """
    Walk a raw Codeforces submission list and return four values:

    attempted           – set of unique problem IDs the user has touched
    solved              – set of unique problem IDs with verdict OK
    failed_attempts     – total number of non-OK submissions
    successful_attempts – total number of OK submissions (may exceed len(solved)
                          because the same problem can be solved multiple times)

    Only canonical Codeforces verdict strings are counted as failures so that
    system verdicts (e.g. TESTING, PARTIAL) don't pollute the counters.
    """
    attempted = set()
    solved = set()
    failed_attempts = 0
    successful_attempts = 0

    # Verdicts that count as a genuine failed attempt
    _FAILED_VERDICTS = {
        "WRONG_ANSWER",
        "TIME_LIMIT_EXCEEDED",
        "MEMORY_LIMIT_EXCEEDED",
        "COMPILATION_ERROR",
        "RUNTIME_ERROR",
        "PRESENTATION_ERROR",
        "IDLENESS_LIMIT_EXCEEDED",
        "SKIPPED",
    }

    for sub in submissions:

        problem = sub.get("problem")
        if not problem:
            continue

        pid = extract_problem_id(problem)
        if pid is None:
            continue

        attempted.add(pid)

        verdict = sub.get("verdict")
        if verdict == "OK":
            successful_attempts += 1
            solved.add(pid)
        elif verdict in _FAILED_VERDICTS:
            failed_attempts += 1

    return attempted, solved, failed_attempts, successful_attempts


def build_problem_map(problems: list) -> dict:
    """
    Build a fast lookup dict {pid: problem_meta} from the raw Codeforces problemset.

    Each value contains:
      rating     – integer difficulty rating (may be None if unrated)
      tags       – list of algorithm tags, with '*special' and other meta-tags removed
      name       – problem title string
      contestId  – integer contest ID
      index      – problem index string (e.g. "A", "D2")

    Meta-tags beginning with '*' (e.g. '*special') are stripped because they carry
    no algorithmic information and would pollute tag-based analysis.
    """
    problem_map = {}

    for p in problems:

        pid = extract_problem_id(p)
        if not pid:
            continue

        # Strip Codeforces meta-tags (e.g. '*special') — no algorithmic significance
        tags = [t for t in p.get("tags", []) if not t.startswith("*")]

        problem_map[pid] = {
            "rating":    p.get("rating"),
            "tags":      tags,
            "name":      p.get("name"),
            "contestId": p.get("contestId"),
            "index":     p.get("index"),
        }

    return problem_map