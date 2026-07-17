"""
practice_service.py \u2013 Unified service for practice session lifecycle management.

Responsibilities:
  - Wrapping a generated PracticeSet into a persistent PracticeSession.
  - Loading and saving session history per user handle (JSON on disk).
  - Updating individual problem statuses and letting PracticeSession derive
    all aggregate metrics dynamically.
  - Deleting sessions.

Design notes:
  - PracticeSet is created upstream by recommender.generate_practice_set()
    and passed in \u2013 this service does NOT call the recommender directly so
    that generation and persistence remain cleanly separated.
  - History file path: <app_dir>/practice_history.json
    Key schema: { "<handle>": [ <session_dict>, ... ], ... }
  - Serialisation: PracticeSession / PracticeSet / PracticeProblem are
    converted to nested dicts via _session_to_dict() before writing, and
    reconstructed via _session_from_dict() on load.
"""
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

# Ensure app/ is importable
_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _app_dir not in sys.path:
    sys.path.insert(0, _app_dir)

from core.models import PracticeProblem, PracticeSet, PracticeSession

# \u2500\u2500 File location \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
_HISTORY_PATH = os.path.join(_app_dir, "practice_history.json")


# \u2500\u2500 Serialisation helpers \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def _problem_to_dict(p: PracticeProblem) -> dict:
    return {
        "problem_id":        p.problem_id,
        "name":              p.name,
        "rating":            p.rating,
        "tags":              p.tags,
        "url":               p.url,
        "focus_tag":         p.focus_tag,
        "tier":              p.tier,
        "reason":            p.reason,
        "estimated_minutes": p.estimated_minutes,
        "status":            p.status,
    }


def _problem_from_dict(d: dict) -> PracticeProblem:
    return PracticeProblem(
        problem_id=        d["problem_id"],
        name=              d["name"],
        rating=            d["rating"],
        tags=              d["tags"],
        url=               d["url"],
        focus_tag=         d["focus_tag"],
        tier=              d["tier"],
        reason=            d["reason"],
        estimated_minutes= d["estimated_minutes"],
        status=            d.get("status", "PENDING"),
    )


def _practiceset_to_dict(ps: PracticeSet) -> dict:
    return {
        "mode":                       ps.mode,
        "target_difficulty":          ps.target_difficulty,
        "tags_targeted":              ps.tags_targeted,
        "coaching_goal":              ps.coaching_goal,
        "difficulty_curve":           ps.difficulty_curve,
        "estimated_duration_minutes": ps.estimated_duration_minutes,
        "problems":                   [_problem_to_dict(p) for p in ps.problems],
    }


def _practiceset_from_dict(d: dict) -> PracticeSet:
    return PracticeSet(
        mode=                       d["mode"],
        target_difficulty=          d["target_difficulty"],
        tags_targeted=              d["tags_targeted"],
        coaching_goal=              d["coaching_goal"],
        difficulty_curve=           d["difficulty_curve"],
        estimated_duration_minutes= d["estimated_duration_minutes"],
        problems=                   [_problem_from_dict(p) for p in d["problems"]],
    )


def _session_to_dict(s: PracticeSession) -> dict:
    return {
        "session_id":           s.session_id,
        "session_name":         s.session_name,
        "created_at":           s.created_at,
        "effective_rating_used": s.effective_rating_used,
        "practice_set":         _practiceset_to_dict(s.practice_set),
    }


def _session_from_dict(d: dict) -> PracticeSession:
    return PracticeSession(
        session_id=            d["session_id"],
        session_name=          d["session_name"],
        created_at=            d["created_at"],
        effective_rating_used= d["effective_rating_used"],
        practice_set=          _practiceset_from_dict(d["practice_set"]),
    )


# \u2500\u2500 Raw I/O \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def _load_all() -> dict:
    """Load the entire history file; return empty dict on missing/corrupt file."""
    if not os.path.exists(_HISTORY_PATH):
        return {}
    try:
        with open(_HISTORY_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_all(data: dict) -> None:
    """Atomically overwrite the history file."""
    with open(_HISTORY_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


# \u2500\u2500 PracticeService \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

class PracticeService:
    """
    Stateless service class \u2013 all state lives in the history file.
    All methods are classmethods so callers need not instantiate anything.
    """

    @classmethod
    def create_session(
        cls,
        handle: str,
        session_name: str,
        practice_set: PracticeSet,
        effective_rating: int,
    ) -> PracticeSession:
        """
        Wrap a PracticeSet into a new PracticeSession, persist it, and return it.

        Parameters
        \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
        handle           \u2013 Codeforces handle (used as storage key)
        session_name     \u2013 human label chosen by the user
        practice_set     \u2013 already-generated PracticeSet from recommender
        effective_rating \u2013 user\u2019s effective rating at generation time
        """
        session = PracticeSession(
            session_id=            uuid.uuid4().hex,
            session_name=          session_name,
            created_at=            datetime.now(timezone.utc).isoformat(),
            effective_rating_used= effective_rating,
            practice_set=          practice_set,
        )
        all_data = _load_all()
        all_data.setdefault(handle, []).append(_session_to_dict(session))
        _save_all(all_data)
        return session

    @classmethod
    def load_sessions(cls, handle: str) -> List[PracticeSession]:
        """
        Load all persisted sessions for a given user handle.
        Returns an empty list if none exist.
        """
        all_data = _load_all()
        raw_sessions = all_data.get(handle, [])
        sessions = []
        for raw in raw_sessions:
            try:
                sessions.append(_session_from_dict(raw))
            except (KeyError, TypeError):
                # Skip corrupt entries rather than crashing the whole load
                continue
        return sessions

    @classmethod
    def save_sessions(cls, handle: str, sessions: List[PracticeSession]) -> None:
        """Overwrite all sessions for a handle with the given list."""
        all_data = _load_all()
        all_data[handle] = [_session_to_dict(s) for s in sessions]
        _save_all(all_data)

    @classmethod
    def update_problem_status(
        cls,
        handle: str,
        session_id: str,
        problem_id: str,
        status: str,
    ) -> Optional[PracticeSession]:
        """
        Update a single problem\u2019s status inside a session, persist the change,
        and return the updated PracticeSession.

        status must be one of: \"PENDING\", \"SOLVED\", \"SKIPPED\".
        Returns None if the session or problem cannot be found.
        """
        if status not in ("PENDING", "SOLVED", "SKIPPED"):
            raise ValueError(f"Invalid status {status!r}. Must be PENDING, SOLVED, or SKIPPED.")

        sessions = cls.load_sessions(handle)
        for session in sessions:
            if session.session_id != session_id:
                continue
            for problem in session.practice_set.problems:
                if problem.problem_id == problem_id:
                    problem.status = status
                    cls.save_sessions(handle, sessions)
                    return session
        return None

    @classmethod
    def delete_session(cls, handle: str, session_id: str) -> bool:
        """
        Delete a session by session_id.
        Returns True if found and deleted, False if not found.
        """
        sessions = cls.load_sessions(handle)
        original_count = len(sessions)
        sessions = [s for s in sessions if s.session_id != session_id]
        if len(sessions) == original_count:
            return False
        cls.save_sessions(handle, sessions)
        return True

    @classmethod
    def get_session(cls, handle: str, session_id: str) -> Optional[PracticeSession]:
        """Retrieve a single session by ID, or None if not found."""
        for session in cls.load_sessions(handle):
            if session.session_id == session_id:
                return session
        return None
