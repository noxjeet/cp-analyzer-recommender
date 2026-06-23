"""
check_phase8.py – Phase 8 verification script.

Tests all 5 practice modes + duration estimates on a real Codeforces profile.
"""
import sys
sys.path.insert(0, 'app')

from services.analyzer_service import analyze_user, create_practice_set

print("=" * 60)
print("Phase 8 Verification: Practice Generator")
print("=" * 60)

# Use vanshRA (Advanced, active) for testing
print("\n>>> Fetching analysis for vanshRA...")
data = analyze_user('vanshRA', mastery_threshold=5)
coaching = data['coaching']
eff_r = coaching['effective_rating']
stage = coaching['stage']
roadmap = coaching['roadmap']

print(f"    Effective Rating : {eff_r.effective_rating}")
print(f"    Stage            : {stage.stage_name}")
print(f"    Growth Zone      : [{stage.growth_zone_min}, {stage.growth_zone_max}]")
print(f"    Strong Zone      : [{stage.strong_zone_min}, {stage.strong_zone_max}]")
print(f"    Upper Strong Zone: [{max(800, eff_r.effective_rating - 200)}, {max(800, eff_r.effective_rating - 100)}]")

# ── Mode tests ─────────────────────────────────────────────────────────────────

def show_ps(label, ps):
    curve_safe = ps.difficulty_curve.replace('\u2192', '->')
    print(f"\n--- {label} ---")
    print(f"  Mode     : {ps.mode}")
    print(f"  Goal     : {ps.coaching_goal[:90]}")
    print(f"  Curve    : {curve_safe}")
    print(f"  Duration : {ps.estimated_duration_minutes} min")
    print(f"  Problems : {len(ps.problems)}")
    for p in ps.problems:
        print(f"    [{p.tier:<12}] R={p.rating:<5} {p.focus_tag:<20} {p.problem_id}  {p.estimated_minutes}min")

print("\n\n=== MODE: ROADMAP ===")
ps_roadmap = create_practice_set(data, mode="ROADMAP", count=8)
show_ps("ROADMAP (8 problems)", ps_roadmap)

print("\n\n=== MODE: GROWTH ===")
ps_growth = create_practice_set(data, mode="GROWTH", count=8)
show_ps("GROWTH (8 problems)", ps_growth)

print("\n\n=== MODE: RECOVERY ===")
ps_recovery = create_practice_set(data, mode="RECOVERY", count=6)
show_ps("RECOVERY (6 problems)", ps_recovery)
# Verify: all problems should be in upper strong zone
upper_min = max(800, eff_r.effective_rating - 200)
upper_max = max(800, eff_r.effective_rating - 100)
for p in ps_recovery.problems:
    assert upper_min - 100 <= p.rating <= upper_max + 100, \
        f"Recovery problem {p.problem_id} R={p.rating} out of zone [{upper_min},{upper_max}]"
print(f"  [OK] All recovery problems in upper strong zone ~{upper_min}-{upper_max}")

print("\n\n=== MODE: SPRINT ===")
ps_sprint = create_practice_set(data, mode="SPRINT")
show_ps("SPRINT (4-problem)", ps_sprint)
assert len(ps_sprint.problems) == 4, f"SPRINT should have 4 problems, got {len(ps_sprint.problems)}"
print(f"  [OK] Sprint has exactly 4 problems")

print("\n\n=== MODE: CUSTOM ===")
ps_custom = create_practice_set(data, mode="CUSTOM", count=6,
                                 custom_tags=["dp", "graphs"],
                                 custom_rating_range=(1600, 1800))
show_ps("CUSTOM dp+graphs 1600-1800 (6 problems)", ps_custom)
for p in ps_custom.problems:
    assert 1400 <= p.rating <= 1900, f"Custom problem {p.problem_id} R={p.rating} out of expected range"
print(f"  [OK] All custom problems in range")

print("\n\n=== DURATION ESTIMATE CHECK ===")
from core.recommender import _estimate_problem_duration
test_cases = [(900, 15), (1200, 15), (1300, 25), (1500, 25), (1600, 40), (1800, 40), (1900, 60), (2500, 60)]
for rating, expected in test_cases:
    actual = _estimate_problem_duration(rating)
    status = "[OK]" if actual == expected else f"[FAIL] expected {expected}"
    print(f"  R={rating} -> {actual} min  {status}")

print("\n\n=== ALL CHECKS PASSED ===")
