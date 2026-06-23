import sys
sys.path.insert(0, 'app')
from services.analyzer_service import analyze_user

data = analyze_user('JC_404', mastery_threshold=5)
coaching = data['coaching']
act = coaching['activity']
eff = coaching['effective_rating']
stage = coaching['stage']
obj = coaching['objective']
roadmap = coaching['roadmap']
recs = data['recommendations']

print(f'State={act.activity_state}  Eff={eff.effective_rating}  Stage={stage.stage_name}')
print(f'Objective: {obj.objective_type} -> target={obj.target_difficulty}')
print(f'Primary Focus ({len(roadmap.primary_focus)}):')
for tag, r, lg in roadmap.primary_focus:
    print(f'  {tag:<25} LG={lg}')
print(f'Secondary Focus ({len(roadmap.secondary_focus)}):')
for tag, r, lg in roadmap.secondary_focus:
    print(f'  {tag:<25} LG={lg}')
print(f'Recs ({len(recs)}):')
for pid, p, reason in recs:
    rating = p.get('rating', 0)
    print(f'  R={rating}  {reason[:90]}')
