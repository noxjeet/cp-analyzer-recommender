import sys
sys.path.insert(0, 'app')
from services.analyzer_service import analyze_user

data = analyze_user('vanshRA', mastery_threshold=5)

coaching  = data['coaching']
activity  = coaching['activity']
eff_r     = coaching['effective_rating']
stage     = coaching['stage']
objective = coaching['objective']
roadmap   = coaching['roadmap']
recs      = data['recommendations']

print("=== ACTIVITY ===")
print(f"  state={activity.activity_state}, solves_30d={activity.recent_solves_count}, days_idle={activity.days_since_last_active}")
print(f"  recent_avg_rating={activity.recent_avg_solved_rating}, recent_max={activity.recent_max_solved_rating}")

print("\n=== EFFECTIVE RATING ===")
print(f"  current={eff_r.current_rating}, peak={eff_r.peak_rating}")
print(f"  activity_factor={eff_r.activity_factor}, peak_weight={eff_r.peak_weight}")
print(f"  rust_penalty={eff_r.rust_penalty}")
print(f"  effective_rating={eff_r.effective_rating}")

print("\n=== LEARNING STAGE ===")
print(f"  stage={stage.stage_name} (index={stage.stage_index})")
print(f"  strong_zone=[{stage.strong_zone_min}, {stage.strong_zone_max}]")
print(f"  growth_zone=[{stage.growth_zone_min}, {stage.growth_zone_max}]")
print(f"  stretch_zone=[{stage.stretch_zone_min}, {stage.stretch_zone_max}]")

print("\n=== OBJECTIVE ===")
print(f"  type={objective.objective_type}")
print(f"  desc={objective.description}")
print(f"  target_difficulty={objective.target_difficulty}")

print("\n=== ROADMAP ===")
print("  Primary Focus:")
for tag, reason, lg in roadmap.primary_focus:
    print(f"    {tag:<25}  LG={lg:>5.1f}  | {reason}")
print("  Secondary Focus:")
for tag, reason, lg in roadmap.secondary_focus:
    print(f"    {tag:<25}  LG={lg:>5.1f}  | {reason}")
print("  Avoid For Now:")
for tag, reason, lg in roadmap.avoid_for_now:
    print(f"    {tag:<25}  LG={lg:>5.1f}  | {reason}")

print(f"\n=== RECOMMENDATIONS ({len(recs)}) ===")
for pid, problem, reason in recs:
    cid = problem.get('contestId', '')
    idx = problem.get('index', '')
    r   = problem.get('rating', 0)
    print(f"  {cid}{idx:<5}  R={r}  | {reason}")
