"""Drift injection (design 4.8)."""

import pandas as pd


def global_families(phish, k, seed) -> pd.Series:
    """Global k-means families of all phishing URLs. Built in step 7."""
    raise NotImplementedError("design step 7")


def pick_families(fam, weeks, n, min_size, seed) -> list[int]:
    """Eligible families for injection. Built in step 7."""
    raise NotImplementedError("design step 7")


def schedule(kind, rate, cfg) -> pd.Series:
    """Injection rate per monitored week. Built in step 10."""
    raise NotImplementedError("design step 10")


def inject(stream, donors, kind, rate, onset, cfg, seed) -> pd.DataFrame:
    """Replace phishing rows with donors (adds is_injected). Built in step 10."""
    raise NotImplementedError("design step 10")


def detection(alarms, onset, horizon) -> dict:
    """Detected, delay, censored delay, pre-onset alarms. Built in step 10."""
    raise NotImplementedError("design step 10")
