"""
api.py \u2013 Codeforces REST API client.

All functions raise an Exception with a human-readable message when the
Codeforces API returns a non-OK status, leaving error handling to the caller
(typically analyzer_service.py or the Streamlit UI).

Endpoints used:
  user.info    \u2013 profile, current rating, peak rating, rank
  user.status  \u2013 submission history (capped at 5 000 most recent entries)
  user.rating  \u2013 contest rating-change history
  problemset.problems \u2013 full public problem catalogue with tags and ratings
"""
import requests

BASE_URL = "https://codeforces.com/api"


def get_user_info(handle: str) -> dict:
    """
    Fetch public profile data for a Codeforces handle.

    Returns the first element of the result array (a single user dict) which
    includes keys: handle, rating, maxRating, rank, maxRank, firstName, lastName.
    Raises Exception if the handle is not found or the API is unavailable.
    """
    url = f"{BASE_URL}/user.info?handles={handle}"
    data = requests.get(url).json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user info"))
    return data["result"][0]


def get_user_submissions(handle: str) -> list:
    """
    Fetch the most recent submissions for a Codeforces user (up to 5 000).

    Each submission dict includes problem metadata, verdict, and creation timestamp.
    Raises Exception on API error.
    """
    url = f"{BASE_URL}/user.status?handle={handle}"
    data = requests.get(url).json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user submissions"))
    return data["result"][:5000]


def get_problemset() -> list:
    """
    Fetch the full Codeforces public problem catalogue.

    Returns a list of problem dicts, each with: contestId, index, name, rating, tags.
    This is cached in the Streamlit layer with a 1-hour TTL to avoid repeated API calls.
    Raises Exception on API error.
    """
    url = f"{BASE_URL}/problemset.problems"
    data = requests.get(url).json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching problemset"))
    return data["result"]["problems"]


def get_user_rating_history(handle: str) -> list:
    """
    Fetch the full contest rating-change history for a Codeforces user.

    Returns a list of rating-change dicts, each with: contestId, contestName,
    rank, oldRating, newRating, ratingUpdateTimeSeconds.
    Returns an empty list (not an exception) for unrated users.
    Raises Exception on API error.
    """
    url = f"{BASE_URL}/user.rating?handle={handle}"
    data = requests.get(url).json()

    if data["status"] != "OK":
        raise Exception(data.get("comment", "Error fetching user rating history"))
    return data["result"]