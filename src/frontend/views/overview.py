"""Overview & Analytics dashboard view."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.frontend import api_client, components


def _fmt_float(value, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}{suffix}"


def render() -> None:
    st.title("Student Dropout Risk — Overview")
    filters = components.render_sidebar_filters("overview")
    fkey = components.to_cache_key(filters)

    try:
        summary = components.cached_summary(fkey)
    except api_client.APIError as exc:
        st.error(f"Could not load summary statistics: {exc}")
        return

    if summary["total_students"] == 0:
        st.warning(
            "No students match the current filters (or no dataset is loaded "
            "yet). Upload a CSV on the Data & Admin page to begin."
        )
        return

    # KPI Row
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Students", f"{summary['total_students']:,}")
    col2.metric(
        "Dropout Rate",
        f"{summary['dropout_rate'] * 100:.1f}%",
        delta=f"{summary['dropouts']:,} students",
        delta_color="off",
    )

    gpa1 = summary["avg_gpa_semester_1"]
    gpa2 = summary["avg_gpa_semester_2"]
    gpa_delta = None
    if gpa1 is not None and gpa2 is not None:
        gpa_delta = f"{gpa2 - gpa1:+.2f} vs Sem 1"

    col3.metric("Avg GPA (Sem 2)", _fmt_float(gpa2), delta=gpa_delta)
    col4.metric(
        "Avg Attendance",
        _fmt_float(summary["avg_attendance_rate"], "%"),
    )
    col5.metric("High-Risk Students", f"{summary['high_risk_students']:,}")

    st.divider()

    # Dropout Rate by Categorical Factor
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Dropout Rate by Factor")
        factor = st.selectbox(
            "Group students by",
            api_client.GROUP_FACTORS,
            format_func=components.format_label,
        )
        try:
            by_data = components.cached_dropout_by(factor, fkey)
        except api_client.APIError as exc:
            st.error(f"Could not load factor breakdown: {exc}")
            by_data = {"groups": []}

        groups = by_data.get("groups", [])
        if groups:
            df_groups = pd.DataFrame(groups)
            df_groups["group_label"] = df_groups["group"].astype(str)
            df_groups["dropout_pct"] = df_groups["dropout_rate"] * 100

            fig = px.bar(
                df_groups,
                x="group_label",
                y="dropout_pct",
                text=df_groups["dropout_pct"].map(lambda v: f"{v:.1f}%"),
                hover_data={
                    "group_label": False,
                    "students": ":,",
                    "dropouts": ":,",
                    "dropout_pct": ":.2f",
                },
                labels={
                    "group_label": components.format_label(factor),
                    "dropout_pct": "Dropout Rate (%)",
                },
                color="dropout_pct",
                color_continuous_scale="Reds",
            )
            fig.update_layout(
                coloraxis_showscale=False,
                margin=dict(t=20, b=20, l=20, r=20),
            )
            fig.update_traces(textposition="outside")
            st.plotly_chart(fig, use_container_width=True)

            with st.expander("View group counts table"):
                st.dataframe(
                    df_groups[
                        ["group_label", "students", "dropouts", "dropout_pct"]
                    ].rename(
                        columns={
                            "group_label": components.format_label(factor),
                            "students": "Students",
                            "dropouts": "Dropouts",
                            "dropout_pct": "Dropout Rate (%)",
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

    # Feature Correlations with Dropout
    with right:
        st.subheader("Top Dropout Drivers (Correlation)")
        top_n = st.slider("Features to display", 5, 25, 12)
        try:
            corrs = components.cached_correlations(fkey)
        except api_client.APIError as exc:
            st.error(f"Could not load correlations: {exc}")
            corrs = []

        if not corrs:
            st.info(
                "Correlations require both retained and dropped-out students "
                "in the selected cohort."
            )
        else:
            df_corr = pd.DataFrame(corrs[:top_n])
            df_corr["label"] = df_corr["feature"].map(components.format_label)
            df_corr["direction"] = df_corr["correlation"].map(
                lambda r: "Higher Dropout Risk" if r > 0 else "Protective"
            )
            df_corr = df_corr.iloc[::-1]

            fig_corr = px.bar(
                df_corr,
                x="correlation",
                y="label",
                orientation="h",
                color="direction",
                color_discrete_map={
                    "Higher Dropout Risk": "#d62728",
                    "Protective": "#1f77b4",
                },
                labels={
                    "correlation": "Pearson r with Dropout",
                    "label": "",
                    "direction": "Effect",
                },
            )
            fig_corr.update_layout(
                legend=dict(orientation="h", y=1.08),
                margin=dict(t=30, b=20, l=10, r=20),
            )
            st.plotly_chart(fig_corr, use_container_width=True)
