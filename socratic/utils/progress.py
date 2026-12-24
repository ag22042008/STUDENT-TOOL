"""Socratic Tutor Pandas progress aggregation helpers."""

import pandas as pd


def aggregate_progress(history: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Group session history by Subject & Topic and identify Weak / Strong areas."""
    df = pd.DataFrame(history)

    # Group by Subject and Topic, averaging hints_used, and keeping any self_solved as max/any
    agg_df = df.groupby(["subject", "topic"]).agg(
        hints_used=("hints_used", "mean"),
        self_solved=("self_solved", "any"),
    ).reset_index()

    # Identify Weak and Strong Areas
    weak_areas = agg_df[agg_df["hints_used"] >= 3]
    strong_areas = agg_df[(agg_df["hints_used"] <= 1) & (agg_df["self_solved"] == True)]
    return agg_df, weak_areas, strong_areas
