import sys
sys.path.insert(0, 'app')
from services.analyzer_service import analyze_user

data = analyze_user('vanshRA', mastery_threshold=5)

recs         = data['recommendations']
unexplored   = data['analysis']['rating']['unexplored_areas']
weak         = data['analysis']['rating']['weak_areas']
stats        = data['analysis']['rating']['stats']

print("=== RECOMMENDATIONS ===")
for pid, prob, reason in recs:
    r = prob.get('rating', '?')
    print(f"  [{r}]  {reason}")

print()
print("=== UNEXPLORED AREAS (first 15) ===")
for tag, bucket in unexplored[:15]:
    higher = sum(
        s.get('attempts', 0)
        for b, s in stats.get(tag, {}).items()
        if b > bucket
    )
    print(f"  {tag} @ {bucket}   higher_attempts={higher}")

print()
print(f"Total weak: {len(weak)}   Total unexplored: {len(unexplored)}")

# Verify no unexplored entry has higher_attempts >= 5
violations = [
    (tag, bucket)
    for tag, bucket in unexplored
    if sum(s.get('attempts',0) for b, s in stats.get(tag,{}).items() if b > bucket) >= 5
]
print()
if violations:
    print("VIOLATIONS (unexplored despite higher attempts >= 5):", violations)
else:
    print("CLEAN: No unexplored entry has >= 5 attempts at a higher bucket.")
