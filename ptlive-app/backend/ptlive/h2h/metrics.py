"""H2H matchup stat definitions (shared with frontend H2H_MATCHUP_METRICS)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Transform = Literal["identity", "complement"]
Scale = Literal["rate", "pct"]


@dataclass(frozen=True)
class H2hMetricConfig:
    key: str
    label: str
    value_key: str
    percentile_key: str
    scale: Scale
    hitter_transform: Transform
    pitcher_transform: Transform
    """
    When True, flip pitcher Savant percentile before Log5: higher pitcher percentile
    means better pitching (suppresses the event), which hurts the hitter.
    """
    pitcher_percentile_invert: bool = True


H2H_METRICS: tuple[H2hMetricConfig, ...] = (
    H2hMetricConfig(
        key="pct_xba",
        label="xBA",
        value_key="est_ba",
        percentile_key="pct_xba",
        scale="rate",
        hitter_transform="identity",
        pitcher_transform="identity",
        pitcher_percentile_invert=True,
    ),
    H2hMetricConfig(
        key="pct_brl_percent",
        label="Barrel %",
        value_key="brl_percent",
        percentile_key="pct_brl_percent",
        scale="pct",
        hitter_transform="identity",
        pitcher_transform="identity",
        pitcher_percentile_invert=True,
    ),
    H2hMetricConfig(
        key="pct_chase_percent",
        label="Chase %",
        value_key="chase_percent",
        percentile_key="pct_chase_percent",
        scale="pct",
        hitter_transform="complement",
        pitcher_transform="complement",
        pitcher_percentile_invert=True,
    ),
    H2hMetricConfig(
        key="pct_whiff_percent",
        label="Whiff %",
        value_key="whiff_percent",
        percentile_key="pct_whiff_percent",
        scale="pct",
        hitter_transform="complement",
        pitcher_transform="complement",
        pitcher_percentile_invert=True,
    ),
    H2hMetricConfig(
        key="pct_k_percent",
        label="K %",
        value_key="k_percent",
        percentile_key="pct_k_percent",
        scale="pct",
        hitter_transform="complement",
        pitcher_transform="complement",
        pitcher_percentile_invert=True,
    ),
    H2hMetricConfig(
        key="pct_bb_percent",
        label="BB %",
        value_key="bb_percent",
        percentile_key="pct_bb_percent",
        scale="pct",
        hitter_transform="identity",
        pitcher_transform="identity",
        pitcher_percentile_invert=True,
    ),
)
