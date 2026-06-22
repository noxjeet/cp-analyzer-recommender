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
    page_title="CF Analyzer",
    page_icon="🏆",
    layout="wide",
)

# ── Minimal style tweaks (no gradient bloat) ───────────────────────────────────
st.markdown("""
<style>
/* Tighten up metric labels */
[data-testid="stMetricLabel"] { font-size: 0.78rem; color: #888; }
[data-testid="stMetricValue"] { font-size: 1.5rem; font-weight: 700; }
/* Make section headers feel heavier */
h2 { border-bottom: 1px solid #333; padding-bottom: 6px; }
/* Recommendation table: monospace problem IDs */
.problem-id { font-family: monospace; }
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
    st.title("🏆 CF Analyzer")
    st.caption("Analyze your Codeforces profile and get targeted problem recommendations.")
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

    analyze_button = st.button("Analyze Profile ▶", use_container_width=True, type="primary")

    if analyze_button and handle_input.strip():
        handle = handle_input.strip()
        st.session_state.analysis_data = None
        try:
            with st.spinner("Fetching data from Codeforces…"):
                problems = load_cached_problemset()
            with st.spinner("Analyzing profile…"):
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
    st.markdown("## CF Analyzer & Recommender")
    st.markdown(
        "Enter your Codeforces handle in the sidebar and click **Analyze Profile** "
        "to get a full breakdown of your performance, weak areas, and curated problem recommendations."
    )
    st.stop()

# ══════════════════════════════════════════════════════════════════════════════
# MAIN CANVAS  — single-page linear scroll
# ══════════════════════════════════════════════════════════════════════════════
data    = st.session_state.analysis_data
user    = data["user_info"]
stats   = data["submission_stats"]
history = data["rating_history"]
recs    = data["recommendations"]
handle  = st.session_state.current_handle

rating     = user.get("rating", "—")
max_rating = user.get("maxRating", "—")
rank       = user.get("rank", "—").title() if user.get("rank") else "—"
max_rank   = user.get("maxRank", "—").title() if user.get("maxRank") else "—"
first      = user.get("firstName", "")
last       = user.get("lastName", "")
full_name  = f"{first} {last}".strip()

# ── SECTION 1 ─ Profile Header ────────────────────────────────────────────────
st.markdown(f"## {'  ' + full_name if full_name else ''} `{handle}`")

col_r, col_mr, col_rk, col_mrk, col_att, col_sol, col_sr, col_ct = st.columns(8)
col_r.metric("Current Rating", rating)
col_mr.metric("Max Rating", max_rating)
col_rk.metric("Rank", rank)
col_mrk.metric("Max Rank", max_rank)
col_att.metric("Attempted", stats["attempted_count"])
col_sol.metric("Solved", stats["solved_count"])
col_sr.metric("Success Rate", f"{stats['success_rate']}%")
col_ct.metric("Contests", len(history))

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

# ── SECTION 3 ─ Skill Analysis ────────────────────────────────────────────────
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
            df_weak,
            x="Weak Buckets",
            y="Tag",
            orientation="h",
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
            df_tags,
            y="Tag",
            x="Count",
            color="Status",
            orientation="h",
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

# ── SECTION 4 ─ Recommendations ───────────────────────────────────────────────
st.subheader("🎯 Recommendations")

if recs:
    rec_list = []
    for pid, problem, reason in recs:
        contest_id = problem.get("contestId", "")
        index      = problem.get("index", "")
        name       = problem.get("name", "Unknown")
        prob_rating = problem.get("rating", 0)
        tags       = ", ".join(t.title() for t in problem.get("tags", []))
        url        = f"https://codeforces.com/contest/{contest_id}/problem/{index}" if contest_id and index else ""
        rec_list.append({
            "Problem": f"{contest_id}{index}",
            "Name": name,
            "Rating": prob_rating,
            "Tags": tags,
            "Reason": reason,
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
    st.success("No recommendations generated. Raise the mastery threshold or keep solving!")

st.divider()

# ── SECTION 5 ─ Deep Dive (power-user data, collapsed by default) ─────────────
with st.expander("📋 Full Analysis Data", expanded=False):
    st.markdown("Raw weak/unexplored breakdown by rating bucket and rank bucket.")

    sub1, sub2 = st.tabs(["By Rating", "By Rank"])

    with sub1:
        rating_weak_raw = data["analysis"]["rating"]["weak_areas"]
        rating_unexplored_raw = data["analysis"]["rating"]["unexplored_areas"]
        rating_stats = data["analysis"]["rating"]["stats"]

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
            if rating_unexplored_raw:
                rows = []
                for tag, bucket in rating_unexplored_raw:
                    s = rating_stats.get(tag, {}).get(bucket, {})
                    rows.append({
                        "Tag": tag, "Rating": bucket,
                        "Attempts": s.get("attempts", 0),
                    })
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.info("None to display.")

    with sub2:
        rank_weak_raw = data["analysis"]["rank"]["weak_areas"]
        rank_unexplored_raw = data["analysis"]["rank"]["unexplored_areas"]
        rank_stats = data["analysis"]["rank"]["stats"]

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
            if rank_unexplored_raw:
                rows = []
                for tag, bucket in rank_unexplored_raw:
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


