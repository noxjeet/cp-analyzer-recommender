import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sys
import os
from collections import Counter

# Boost sys.path to allow imports from app/
app_dir = os.path.dirname(os.path.abspath(__file__))
if app_dir not in sys.path:
    sys.path.append(app_dir)

from services.analyzer_service import analyze_user
from core.analyzer import parse_bucket
import api

# ── Page Config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CF Training Coach",
    page_icon="🏆",
    layout="wide",
)

# ── Global Styles ──────────────────────────────────────────────────────────────
st.markdown("""
<style>
[data-testid="stMetricLabel"] { font-size: 0.78rem; color: #888; }
[data-testid="stMetricValue"] { font-size: 1.5rem; font-weight: 700; }
h2 { border-bottom: 1px solid #333; padding-bottom: 6px; }

/* Coaching objective banner */
.objective-banner {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
    border-left: 4px solid #5b8dee;
    border-radius: 6px;
    padding: 14px 20px;
    margin: 8px 0 16px 0;
}
.objective-type  { font-size: 0.75rem; color: #5b8dee; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; }
.objective-desc  { font-size: 1.0rem;  color: #e0e0e0; margin-top: 4px; }

/* Learning stage badge */
.stage-badge {
    display: inline-block;
    background: #1e3a5f;
    color: #7ab8f5;
    font-size: 0.75rem;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 12px;
    border: 1px solid #2c5282;
    margin-left: 8px;
    vertical-align: middle;
}

/* Activity state pill */
.activity-pill {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 12px;
    margin-left: 6px;
    vertical-align: middle;
}
.activity-ACTIVE      { background:#14532d; color:#4ade80; border:1px solid #166534; }
.activity-MAINTAINING { background:#1a3a5c; color:#60a5fa; border:1px solid #1e40af; }
.activity-RUSTY       { background:#422006; color:#fb923c; border:1px solid #7c2d12; }
.activity-INACTIVE    { background:#3f1f1f; color:#f87171; border:1px solid #7f1d1d; }

/* Roadmap tiles */
.roadmap-tag {
    background: #1a1a2e;
    border: 1px solid #2a2a4a;
    border-radius: 8px;
    padding: 8px 12px;
    margin: 4px 0;
    font-size: 0.9rem;
}
.roadmap-tag .tname  { font-weight: 600; color: #e0e0e0; }
.roadmap-tag .treason{ font-size: 0.75rem; color: #888; margin-top: 2px; }
</style>
""", unsafe_allow_html=True)

# ── Cached problemset ──────────────────────────────────────────────────────────
@st.cache_data(ttl=3600)
def load_cached_problemset():
    return api.get_problemset()

# ── Session state ──────────────────────────────────────────────────────────────
if "analysis_data" not in st.session_state:
    st.session_state.analysis_data = None
if "current_handle" not in st.session_state:
    st.session_state.current_handle = ""

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("🏆 CF Training Coach")
    st.caption("Your personalised Codeforces coach. Analyse your profile and get targeted training recommendations.")
    st.divider()

    handle_input = st.text_input(
        "Codeforces Handle",
        value=st.session_state.current_handle,
        placeholder="e.g. tourist",
    )

    mastery_threshold = st.slider(
        "Mastery Threshold",
        min_value=1,
        max_value=10,
        value=5,
        help=(
            "Minimum solves in a difficulty bucket before it is considered mastered. "
            "Lower = easier to be considered proficient. Higher = stricter."
        ),
    )

    analyze_button = st.button("Analyse Profile ▶", use_container_width=True, type="primary")

    if analyze_button and handle_input.strip():
        handle = handle_input.strip()
        st.session_state.analysis_data = None
        try:
            with st.spinner("Fetching data from Codeforces…"):
                problems = load_cached_problemset()
            with st.spinner("Analysing profile…"):
                data = analyze_user(handle, problems, mastery_threshold=mastery_threshold)
                st.session_state.analysis_data = data
                st.session_state.current_handle = handle
        except Exception as e:
            err_msg = str(e)
            if "not found" in err_msg.lower() or "handles" in err_msg.lower():
                st.error(f"Handle **{handle}** not found on Codeforces. Please check the spelling.")
            elif "timeout" in err_msg.lower() or "connection" in err_msg.lower():
                st.error("Network timeout. Codeforces API may be slow or down. Try again in a moment.")
            else:
                st.error(f"Unexpected error: {err_msg}")

# ── Empty state ────────────────────────────────────────────────────────────────
if not st.session_state.analysis_data:
    st.markdown("## CF Training Coach")
    st.markdown(
        "Enter your Codeforces handle in the sidebar and click **Analyse Profile** "
        "to get a full breakdown of your performance, learning stage, roadmap, "
        "and targeted problem recommendations."
    )
    st.stop()

# ══════════════════════════════════════════════════════════════════════════════
# MAIN CANVAS
# ══════════════════════════════════════════════════════════════════════════════
data    = st.session_state.analysis_data
user    = data["user_info"]
stats   = data["submission_stats"]
history = data["rating_history"]
recs    = data["recommendations"]
handle  = st.session_state.current_handle
coaching = data.get("coaching", {})

activity  = coaching.get("activity")
eff_r     = coaching.get("effective_rating")
stage     = coaching.get("stage")
objective = coaching.get("objective")
roadmap   = coaching.get("roadmap")

# Raw profile fields
rating     = user.get("rating", "—")
max_rating = user.get("maxRating", "—")
rank       = user.get("rank", "—").title() if user.get("rank") else "—"
max_rank   = user.get("maxRank", "—").title() if user.get("maxRank") else "—"
first      = user.get("firstName", "")
last       = user.get("lastName", "")
full_name  = f"{first} {last}".strip()

# ── SECTION 1 ─ Profile Header ────────────────────────────────────────────────
name_part = f"**{full_name}** " if full_name else ""
stage_name = stage.stage_name if stage else "—"
act_state  = activity.activity_state if activity else "—"
eff_val    = eff_r.effective_rating if eff_r else rating

st.markdown(
    f"## {name_part}`{handle}`"
    f"<span class='stage-badge'>🎯 {stage_name}</span>"
    f"<span class='activity-pill activity-{act_state}'>{act_state}</span>",
    unsafe_allow_html=True,
)

# Metric row
col_r, col_eff, col_mr, col_rk, col_mrk, col_att, col_sol, col_ct = st.columns(8)
col_r.metric("Current Rating", rating)
col_eff.metric("Effective Rating", eff_val,
               delta=int(eff_val - (rating or 0)) if isinstance(rating, int) else None,
               help="Rust-adjusted functional rating. Lower when inactive.")
col_mr.metric("Peak Rating", max_rating)
col_rk.metric("Rank", rank)
col_mrk.metric("Peak Rank", max_rank)
col_att.metric("Attempted", stats["attempted_count"])
col_sol.metric("Solved", stats["solved_count"])
col_ct.metric("Contests", len(history))

# ── Coaching Objective Banner ──────────────────────────────────────────────────
if objective:
    obj_icon = {
        "BUILD_FUNDAMENTALS":    "🧱",
        "STRENGTHEN_WEAK_TOPICS":"🎯",
        "PUSH_GROWTH":           "🚀",
        "RECOVER_RUST":          "🔄",
        "MAINTAIN_SKILLS":       "⚖️",
    }.get(objective.objective_type, "📋")

    st.markdown(
        f"""<div class='objective-banner'>
            <div class='objective-type'>{obj_icon} Coaching Objective · {objective.objective_type.replace("_", " ").title()}</div>
            <div class='objective-desc'>{objective.description}</div>
            <div style='font-size:0.75rem;color:#666;margin-top:6px;'>
                Target difficulty: <b style='color:#5b8dee'>{objective.target_difficulty}</b>
                &nbsp;·&nbsp;
                Days since active: <b>{activity.days_since_last_active if activity else '—'}</b>
                &nbsp;·&nbsp;
                Last 30d solves: <b>{activity.recent_solves_count if activity else '—'}</b>
            </div>
        </div>""",
        unsafe_allow_html=True,
    )

st.divider()

# ── SECTION 2 ─ Rating Progression ───────────────────────────────────────────
st.subheader("📈 Rating Progression")

if history:
    df_hist = pd.DataFrame(history)
    df_hist["date"] = pd.to_datetime(df_hist["ratingUpdateTimeSeconds"], unit="s")

    fig_rating = go.Figure()
    fig_rating.add_trace(go.Scatter(
        x=df_hist["date"],
        y=df_hist["newRating"],
        mode="lines+markers",
        line=dict(color="#5b8dee", width=2),
        marker=dict(size=5, color="#5b8dee"),
        customdata=df_hist[["contestName", "rank", "newRating"]].values,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "Rank: %{customdata[1]}<br>"
            "Rating: %{customdata[2]}<extra></extra>"
        ),
    ))
    # Add effective rating line
    if eff_r:
        fig_rating.add_hline(
            y=eff_r.effective_rating,
            line_dash="dot",
            line_color="#f5c842",
            annotation_text=f"Effective Rating: {eff_r.effective_rating}",
            annotation_position="bottom right",
        )
    fig_rating.update_layout(
        xaxis_title="Date",
        yaxis_title="Rating",
        height=300,
        margin=dict(l=10, r=10, t=10, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(showgrid=False),
        yaxis=dict(gridcolor="#2a2a2a"),
    )
    st.plotly_chart(fig_rating, use_container_width=True)
else:
    st.info("No rated contest history found.")

st.divider()

# ── SECTION 3 ─ Learning Roadmap ──────────────────────────────────────────────
st.subheader("🗺️ Learning Roadmap")
st.caption("Topics ranked by estimated Learning Gain for your current stage.")

if roadmap:
    rm_col1, rm_col2, rm_col3 = st.columns(3)

    with rm_col1:
        st.markdown("**🔴 Primary Focus** – Coach hard here")
        if roadmap.primary_focus:
            for tag, reason, lg in roadmap.primary_focus:
                st.markdown(
                    f"<div class='roadmap-tag'>"
                    f"<div class='tname'>{tag.title()} <span style='color:#f87171;font-size:0.7rem;'>LG {int(lg)}</span></div>"
                    f"<div class='treason'>{reason}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.success("No high-priority gaps at your stage.")

    with rm_col2:
        st.markdown("**🟡 Secondary Focus** – Keep building")
        if roadmap.secondary_focus:
            for tag, reason, lg in roadmap.secondary_focus:
                st.markdown(
                    f"<div class='roadmap-tag'>"
                    f"<div class='tname'>{tag.title()} <span style='color:#fbbf24;font-size:0.7rem;'>LG {int(lg)}</span></div>"
                    f"<div class='treason'>{reason}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("Nothing here.")

    with rm_col3:
        st.markdown("**⚫ Skip For Now** – Mastered or out of range")
        if roadmap.avoid_for_now:
            for tag, reason, lg in roadmap.avoid_for_now:
                st.markdown(
                    f"<div class='roadmap-tag'>"
                    f"<div class='tname' style='color:#666'>{tag.title()}</div>"
                    f"<div class='treason'>{reason}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("Nothing here.")
else:
    st.info("Roadmap not available.")

st.divider()

# ── SECTION 4 ─ Skill Analysis ────────────────────────────────────────────────
st.subheader("🧠 Skill Analysis")

col_weak, col_active = st.columns(2)

with col_weak:
    st.markdown("#### Weak Areas by Topic")
    rating_weak = data["analysis"]["rating"]["weak_areas"]
    if rating_weak:
        tag_counts = Counter(tag for tag, _ in rating_weak)
        df_weak = (
            pd.DataFrame(tag_counts.items(), columns=["Tag", "Weak Buckets"])
            .sort_values("Weak Buckets", ascending=True)
            .tail(12)
        )
        fig_weak = px.bar(
            df_weak, x="Weak Buckets", y="Tag", orientation="h",
            color="Weak Buckets",
            color_continuous_scale=["#f5c842", "#e05c3a"],
            labels={"Weak Buckets": "# Difficulty Buckets"},
            height=360,
        )
        fig_weak.update_layout(
            margin=dict(l=10, r=10, t=10, b=10),
            coloraxis_showscale=False,
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            yaxis=dict(gridcolor="#2a2a2a"),
            xaxis=dict(showgrid=False),
        )
        st.plotly_chart(fig_weak, use_container_width=True)
    else:
        st.success("No weak areas identified at current mastery threshold.")

with col_active:
    st.markdown("#### Topic Activity (Attempted vs. Solved)")
    tag_attempts: dict = {}
    tag_solves: dict = {}
    for pid in data["attempted_problems"]:
        if pid in data["problem_map"]:
            prob = data["problem_map"][pid]
            for tag in prob.get("tags", []):
                tag_attempts[tag] = tag_attempts.get(tag, 0) + 1
                if pid in data["solved_problems"]:
                    tag_solves[tag] = tag_solves.get(tag, 0) + 1

    if tag_attempts:
        top_tags = sorted(tag_attempts, key=lambda t: tag_attempts[t], reverse=True)[:12]
        tag_data = []
        for tag in top_tags:
            tag_data.append({"Tag": tag.title(), "Status": "Solved",            "Count": tag_solves.get(tag, 0)})
            tag_data.append({"Tag": tag.title(), "Status": "Attempted Unsolved", "Count": tag_attempts[tag] - tag_solves.get(tag, 0)})
        df_tags = pd.DataFrame(tag_data)
        fig_tags = px.bar(
            df_tags, y="Tag", x="Count", color="Status", orientation="h",
            color_discrete_map={"Solved": "#2ec27e", "Attempted Unsolved": "#e05c3a"},
            height=360,
        )
        fig_tags.update_layout(
            yaxis={"categoryorder": "total ascending"},
            margin=dict(l=10, r=10, t=10, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(showgrid=False),
            yaxis_title=None,
            legend=dict(orientation="h", y=1.05, x=0),
        )
        st.plotly_chart(fig_tags, use_container_width=True)
    else:
        st.info("No submission data to chart.")

st.divider()

# ── SECTION 5 ─ Recommendations ───────────────────────────────────────────────
st.subheader("🎯 Targeted Training Problems")

if objective:
    st.caption(
        f"**{objective.objective_type.replace('_', ' ').title()}** · "
        f"Target difficulty: **{objective.target_difficulty}** · "
        f"Stage: **{stage.stage_name if stage else '—'}**"
    )

if recs:
    rec_list = []
    for pid, problem, reason in recs:
        contest_id  = problem.get("contestId", "")
        index       = problem.get("index", "")
        name        = problem.get("name", "Unknown")
        prob_rating = problem.get("rating", 0)
        tags        = ", ".join(t.title() for t in problem.get("tags", []))
        url         = (
            f"https://codeforces.com/contest/{contest_id}/problem/{index}"
            if contest_id and index else ""
        )
        rec_list.append({
            "Problem": f"{contest_id}{index}",
            "Name": name,
            "Rating": prob_rating,
            "Tags": tags,
            "Coaching Note": reason,
            "Open": url,
        })

    df_rec = pd.DataFrame(rec_list)
    st.dataframe(
        df_rec,
        column_config={
            "Open": st.column_config.LinkColumn(
                "Open Problem",
                help="Open on Codeforces in a new tab",
                display_text="Open ↗",
            ),
            "Rating": st.column_config.NumberColumn("Rating", format="%d"),
        },
        hide_index=True,
        use_container_width=True,
    )
else:
    st.success("No recommendations generated. Keep solving or adjust the mastery threshold!")

st.divider()

# ── SECTION 6 ─ Deep Dive (power-user data, collapsed) ────────────────────────
with st.expander("📋 Full Analysis Data", expanded=False):
    st.markdown("Raw weak/unexplored breakdown by rating bucket and rank bucket.")

    sub1, sub2, sub3 = st.tabs(["By Rating", "By Rank", "Coaching Details"])

    with sub1:
        rating_weak_raw    = data["analysis"]["rating"]["weak_areas"]
        rating_unexp_raw   = data["analysis"]["rating"]["unexplored_areas"]
        rating_stats       = data["analysis"]["rating"]["stats"]

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("##### 🔴 Weak")
            if rating_weak_raw:
                rows = []
                for tag, bucket in rating_weak_raw:
                    s = rating_stats.get(tag, {}).get(bucket, {})
                    rows.append({
                        "Tag": tag, "Rating": bucket,
                        "Attempts": s.get("attempts", 0),
                        "Solved": s.get("solved", 0),
                        "Rate": f"{int(s.get('success_rate', 0) * 100)}%",
                    })
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.success("None identified.")
        with c2:
            st.markdown("##### 🟡 Unexplored")
            if rating_unexp_raw:
                rows = []
                for tag, bucket in rating_unexp_raw:
                    s = rating_stats.get(tag, {}).get(bucket, {})
                    rows.append({
                        "Tag": tag, "Rating": bucket,
                        "Attempts": s.get("attempts", 0),
                    })
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.info("None to display.")

    with sub2:
        rank_weak_raw  = data["analysis"]["rank"]["weak_areas"]
        rank_unexp_raw = data["analysis"]["rank"]["unexplored_areas"]
        rank_stats     = data["analysis"]["rank"]["stats"]

        c3, c4 = st.columns(2)
        with c3:
            st.markdown("##### 🔴 Weak")
            if rank_weak_raw:
                rows = []
                for tag, bucket in rank_weak_raw:
                    s = rank_stats.get(tag, {}).get(bucket, {})
                    low, high = parse_bucket(bucket)
                    rows.append({
                        "Tag": tag, "Rank": bucket[0] if isinstance(bucket, tuple) else bucket,
                        "Range": f"{low}–{high}",
                        "Attempts": s.get("attempts", 0),
                        "Solved": s.get("solved", 0),
                        "Rate": f"{int(s.get('success_rate', 0) * 100)}%",
                    })
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.success("None identified.")
        with c4:
            st.markdown("##### 🟡 Unexplored")
            if rank_unexp_raw:
                rows = []
                for tag, bucket in rank_unexp_raw:
                    s = rank_stats.get(tag, {}).get(bucket, {})
                    low, high = parse_bucket(bucket)
                    rows.append({
                        "Tag": tag, "Rank": bucket[0] if isinstance(bucket, tuple) else bucket,
                        "Range": f"{low}–{high}",
                        "Attempts": s.get("attempts", 0),
                    })
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.info("None to display.")

    with sub3:
        st.markdown("##### Coaching Context")
        if eff_r:
            st.markdown(f"""
| Field | Value |
|---|---|
| Current Rating | {eff_r.current_rating} |
| Peak Rating | {eff_r.peak_rating} |
| Effective Rating | **{eff_r.effective_rating}** |
| Recent Avg Rating | {eff_r.recent_avg_rating or '—'} |
| Activity Factor | {eff_r.activity_factor:.2f} |
| Peak Weight | {eff_r.peak_weight:.3f} |
| Rust Penalty | {eff_r.rust_penalty} pts |
""")
        if activity:
            st.markdown(f"""
| Field | Value |
|---|---|
| Activity State | **{activity.activity_state}** |
| Last 30d Solves | {activity.recent_solves_count} |
| Days Since Active | {activity.days_since_last_active} |
| Recent Avg Solved Rating | {activity.recent_avg_solved_rating or '—'} |
| Recent Max Solved Rating | {activity.recent_max_solved_rating or '—'} |
""")
        if stage:
            st.markdown(f"""
| Zone | Range |
|---|---|
| Strong Zone | {stage.strong_zone_min} – {stage.strong_zone_max} |
| Growth Zone | {stage.growth_zone_min} – {stage.growth_zone_max} |
| Stretch Zone | {stage.stretch_zone_min} – {stage.stretch_zone_max} |
""")
