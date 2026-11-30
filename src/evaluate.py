"""Injection-grid statistics and the hypothesis report (design 0, 4.8)."""

import pandas as pd


def censored_delay(results, horizons) -> pd.Series:
    """Delay if detected, else horizon + 1. Built in step 10."""
    raise NotImplementedError("design step 10")


def paired_delay_diff(results, detector_a, detector_b, cluster, n_boot, seed) -> dict:
    """Paired censored-delay difference with a cluster bootstrap. Built in step 10."""
    raise NotImplementedError("design step 10")


def holm(pvalues) -> pd.Series:
    """Holm-adjusted p-values. Built in step 10."""
    raise NotImplementedError("design step 10")


def hypothesis_report(results_dir) -> pd.DataFrame:
    """H1-H4 statistics, CIs and verdicts. Built in steps 10-14."""
    raise NotImplementedError("design step 10")
