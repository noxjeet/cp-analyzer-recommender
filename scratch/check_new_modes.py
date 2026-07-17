"""
check_new_modes.py -- Phase 8 verification: new session types + PracticeSession model.

Tests:
  1. WEAK_TOPICS  mode generates problems from weak tags, no solved problems.
  2. MIXED_PRACTICE mode generates problems from mixed tag pool, no duplicates.
  3. RATING_LADDER mode generates one problem per rung in ascending difficulty.
  4. PracticeSession wraps PracticeSet correctly, metrics are derived from statuses.
  5. PracticeService create/load/update/delete round-trip.
  6. Legacy modes (ROADMAP, GROWTH, RECOVERY, SPRINT, CUSTOM) still work.
"""
import sys, os, uuid
sys.path.insert(0, 'app')

from services.analyzer_service import analyze_user, create_practice_set
from services.practice_service import PracticeService
from core.models import PracticeSession, PracticeSet, PracticeProblem

HANDLE = "vanshRA"

print("=" * 60)
print("Phase 8 – New Modes & PracticeSession Verification")
print("=" * 60)

print(f"\n>>> Fetching analysis for {HANDLE}...")
data = analyze_user(HANDLE, mastery_threshold=5)
coaching = data['coaching']
eff_r = coaching['effective_rating']
eff = eff_r.effective_rating
solved_set = data['solved_problems']

print(f"    Effective Rating : {eff}")
print(f"    Stage            : {coaching['stage'].stage_name}")

# ─────────────────────────────────────────────────────────────────────────────
# Helper

def show(label, ps):
    print(f"\n--- {label} ---")
    print(f"  Mode     : {ps.mode}")
    print(f"  Goal     : {ps.coaching_goal[:90]}")
    print(f"  Problems : {len(ps.problems)}")
    pids = [p.problem_id for p in ps.problems]
    for p in ps.problems:
        print(f"    [{p.tier:<12}] R={p.rating:<5} {p.focus_tag:<22} {p.problem_id}  {p.status}")
    # No duplicates
    assert len(pids) == len(set(pids)), "DUPLICATE PROBLEMS DETECTED"
    # No solved problems
    for pid in pids:
        assert pid not in solved_set, f"SOLVED PROBLEM IN SESSION: {pid}"
    print(f"  [OK] No duplicates, no solved problems.")


# ─────────────────────────────────────────────────────────────────────────────
# 1. WEAK_TOPICS
print("\n\n=== MODE: WEAK_TOPICS ===")
ps_weak = create_practice_set(data, mode="WEAK_TOPICS", count=8)
show("WEAK_TOPICS (8 problems)", ps_weak)

# ─────────────────────────────────────────────────────────────────────────────
# 2. MIXED_PRACTICE
print("\n\n=== MODE: MIXED_PRACTICE ===")
ps_mixed = create_practice_set(data, mode="MIXED_PRACTICE", count=10)
show("MIXED_PRACTICE (10 problems)", ps_mixed)

# ─────────────────────────────────────────────────────────────────────────────
# 3. RATING_LADDER
print("\n\n=== MODE: RATING_LADDER ===")
ps_ladder = create_practice_set(data, mode="RATING_LADDER", count=8)
show("RATING_LADDER (8 rungs)", ps_ladder)
# Verify ascending difficulty
ratings = [p.rating for p in ps_ladder.problems]
assert ratings == sorted(ratings), f"LADDER NOT ASCENDING: {ratings}"
print(f"  [OK] Ascending difficulty: {ratings}")

# ─────────────────────────────────────────────────────────────────────────────
# 4. PracticeSession model
print("\n\n=== PracticeSession Model ===")
session = PracticeService.create_session(
    handle=HANDLE,
    session_name="Test Session",
    practice_set=ps_ladder,
    effective_rating=eff,
)
assert len(session.session_id) == 32, "Session ID should be a UUID hex (32 chars)"
assert session.solved_count == 0
assert session.skipped_count == 0
assert session.pending_count == len(ps_ladder.problems)
assert session.completion_percent == 0.0
print(f"  [OK] Fresh session: pending={session.pending_count}, solved=0, pct=0.0%")

# Mark first problem SOLVED
first_pid = ps_ladder.problems[0].problem_id
updated = PracticeService.update_problem_status(HANDLE, session.session_id, first_pid, "SOLVED")
assert updated is not None
assert updated.solved_count == 1
assert updated.pending_count == len(ps_ladder.problems) - 1
assert updated.completion_percent == round(1 / len(ps_ladder.problems) * 100.0, 1)
print(f"  [OK] After 1 SOLVED: pct={updated.completion_percent}%, hardest={updated.hardest_solved_rating}")

# Mark second problem SKIPPED
if len(ps_ladder.problems) > 1:
    second_pid = ps_ladder.problems[1].problem_id
    updated2 = PracticeService.update_problem_status(HANDLE, session.session_id, second_pid, "SKIPPED")
    assert updated2.skipped_count == 1
    assert updated2.solved_count == 1
    print(f"  [OK] After 1 SKIPPED: skipped={updated2.skipped_count}")

# Re-mark first PENDING (status rollback)
rolled = PracticeService.update_problem_status(HANDLE, session.session_id, first_pid, "PENDING")
assert rolled.solved_count == 0
print(f"  [OK] Status rollback works: solved back to 0")

# ─────────────────────────────────────────────────────────────────────────────
# 5. Load / delete round-trip
print("\n\n=== PracticeService Load / Delete ===")
sessions_loaded = PracticeService.load_sessions(HANDLE)
assert any(s.session_id == session.session_id for s in sessions_loaded), "Session not persisted"
print(f"  [OK] Loaded {len(sessions_loaded)} session(s) for {HANDLE}")

deleted = PracticeService.delete_session(HANDLE, session.session_id)
assert deleted, "Delete should return True"
sessions_after = PracticeService.load_sessions(HANDLE)
assert all(s.session_id != session.session_id for s in sessions_after), "Session still exists after delete"
print(f"  [OK] Delete works; sessions remaining: {len(sessions_after)}")

# ─────────────────────────────────────────────────────────────────────────────
# 6. Legacy mode regression (quick smoke-test)
print("\n\n=== Legacy Mode Regression ===")
for mode in ("ROADMAP", "GROWTH", "RECOVERY", "SPRINT"):
    ps = create_practice_set(data, mode=mode, count=6)
    assert ps.mode == mode
    pids = [p.problem_id for p in ps.problems]
    assert len(pids) == len(set(pids)), f"Duplicates in {mode}"
    print(f"  [OK] {mode} – {len(ps.problems)} problems, no duplicates")

ps_custom = create_practice_set(data, mode="CUSTOM", count=5,
                                custom_tags=["dp"], custom_rating_range=(1600, 1900))
assert ps_custom.mode == "CUSTOM"
print(f"  [OK] CUSTOM – {len(ps_custom.problems)} problems")

print("\n\n=== ALL CHECKS PASSED ===")
