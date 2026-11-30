"""Canary labels: stratified recall estimate and the blind-spot rate C1 (design 4.4)."""

import pandas as pd


def sample_canary(df, scores, novelty, ref, n, stratified_share, oversample, seed) -> pd.DataFrame:
    """Stratified + blind-spot canary sample. Built in step 11."""
    raise NotImplementedError("design step 11")


def canary_recall(sample, band_sizes, t, n_boot, seed) -> tuple[float, float, float]:
    """Stratified recall estimate with bootstrap CI. Built in step 11."""
    raise NotImplementedError("design step 11")


def blind_spot_rate(sample) -> float:
    """C1: phishing share in the blind-spot sample. Built in step 11."""
    raise NotImplementedError("design step 11")
