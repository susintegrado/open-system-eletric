"""Helpers for preparing observed ONS wind generation for research backtests."""

from __future__ import annotations

import pandas as pd

REQUIRED_GENERATION_COLUMNS = {
    "din_instante",
    "id_subsistema",
    "nom_tipocombustivel",
    "cod_modalidadeoperacao",
    "id_ons",
    "ceg",
    "val_geracao",
}

TYPE_III_FORECAST_MODALITY = "pequenas usinas (tipo iii)"


def aggregate_wind_generation(
    data: pd.DataFrame,
    subsystems: tuple[str, ...] = ("NE", "N", "S", "SE"),
) -> pd.Series:
    """Return hourly wind generation per subsystem (MWmed), excluding Type III forecasts.

    Returns a MultiIndex Series (din_instante, id_subsistema) with float64 values.
    A timestamp for a subsystem is marked NaN if any selected asset in that
    subsystem at that timestamp has a blank generation value.
    """
    missing_columns = REQUIRED_GENERATION_COLUMNS.difference(data.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"missing required columns: {missing}")

    subsystem = data["id_subsistema"].astype("string").str.strip().str.upper()
    fuel = data["nom_tipocombustivel"].astype("string").str.strip().str.casefold()
    modality = data["cod_modalidadeoperacao"].astype("string").str.strip().str.casefold()

    selected_subsystems = [s.upper() for s in subsystems]
    selected = data.loc[
        subsystem.isin(selected_subsystems)
        & fuel.eq("eólica")
        & modality.ne(TYPE_III_FORECAST_MODALITY)
    ].copy()

    if selected.empty:
        index = pd.MultiIndex.from_tuples([], names=["din_instante", "id_subsistema"])
        return pd.Series([], index=index, dtype="float64", name="generation_mwmed")

    timestamps = pd.to_datetime(selected["din_instante"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("invalid din_instante in selected wind rows")

    asset_ids = selected["id_ons"].astype("string").str.strip()
    ceg_ids = selected["ceg"].astype("string").str.strip()
    invalid_asset_ids = asset_ids.isna() | asset_ids.eq("")
    invalid_ceg_ids = ceg_ids.isna() | ceg_ids.eq("")
    if invalid_asset_ids.any() or invalid_ceg_ids.any():
        raise ValueError("blank id_ons or ceg in selected wind rows")

    duplicate_rows = selected.assign(_timestamp=timestamps).duplicated(
        ["_timestamp", "id_ons", "ceg"]
    )
    if duplicate_rows.any():
        raise ValueError("duplicate timestamp/asset rows in selected wind data")

    raw_generation = selected["val_geracao"].astype("string").str.strip()
    generation = pd.to_numeric(raw_generation, errors="coerce")
    malformed = raw_generation.notna() & raw_generation.ne("") & generation.isna()
    if malformed.any():
        examples = raw_generation.loc[malformed].head(3).tolist()
        raise ValueError(f"non-numeric val_geracao values: {examples}")

    working = pd.DataFrame(
        {
            "din_instante": timestamps,
            "id_subsistema": selected["id_subsistema"].astype("string").str.strip().str.upper(),
            "generation_mwmed": generation.to_numpy(),
        }
    )
    grouped = working.groupby(["din_instante", "id_subsistema"], sort=True)[
        "generation_mwmed"
    ]
    totals = grouped.sum(min_count=1)
    incomplete = grouped.count().ne(grouped.size())
    totals.loc[incomplete] = float("nan")
    totals.index.names = ["din_instante", "id_subsistema"]
    totals.name = "generation_mwmed"
    return totals.astype("float64")


def aggregate_ne_wind_generation(data: pd.DataFrame) -> pd.Series:
    """Deprecated: use aggregate_wind_generation(subsystems=("NE",)) instead.
    
    Kept for backward compatibility. Returns single-index Series for NE only.
    """
    import warnings
    warnings.warn(
        "aggregate_ne_wind_generation is deprecated; "
        "use aggregate_wind_generation(subsystems=('NE',)) instead",
        DeprecationWarning,
        stacklevel=2,
    )
    result = aggregate_wind_generation(data, subsystems=("NE",))
    # Convert MultiIndex to single index for backward compatibility
    if isinstance(result.index, pd.MultiIndex):
        result.index = result.index.droplevel("id_subsistema")
    return result


def aggregate_subsystem_solar_generation(data: pd.DataFrame) -> pd.Series:
    """Return hourly solar generation per subsystem (MWmed), excluding Type III forecasts.

    Returns a MultiIndex Series (din_instante, id_subsistema) with float64 values.
    """
    missing_columns = REQUIRED_GENERATION_COLUMNS.difference(data.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"missing required columns: {missing}")

    subsystem = data["id_subsistema"].astype("string").str.strip().str.upper()
    fuel = data["nom_tipocombustivel"].astype("string").str.strip().str.casefold()
    modality = data["cod_modalidadeoperacao"].astype("string").str.strip().str.casefold()

    selected = data.loc[
        fuel.eq("fotovoltaica")
        & modality.ne(TYPE_III_FORECAST_MODALITY)
    ].copy()

    if selected.empty:
        index = pd.MultiIndex.from_tuples([], names=["din_instante", "id_subsistema"])
        return pd.Series([], index=index, dtype="float64", name="generation_mwmed")

    timestamps = pd.to_datetime(selected["din_instante"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("invalid din_instante in selected solar rows")

    asset_ids = selected["id_ons"].astype("string").str.strip()
    ceg_ids = selected["ceg"].astype("string").str.strip()
    invalid_asset_ids = asset_ids.isna() | asset_ids.eq("")
    invalid_ceg_ids = ceg_ids.isna() | ceg_ids.eq("")
    if invalid_asset_ids.any() or invalid_ceg_ids.any():
        raise ValueError("blank id_ons or ceg in selected solar rows")

    duplicate_rows = selected.assign(_timestamp=timestamps).duplicated(
        ["_timestamp", "id_ons", "ceg"]
    )
    if duplicate_rows.any():
        raise ValueError("duplicate timestamp/asset rows in selected solar data")

    raw_generation = selected["val_geracao"].astype("string").str.strip()
    generation = pd.to_numeric(raw_generation, errors="coerce")
    malformed = raw_generation.notna() & raw_generation.ne("") & generation.isna()
    if malformed.any():
        examples = raw_generation.loc[malformed].head(3).tolist()
        raise ValueError(f"non-numeric val_geracao values: {examples}")

    working = pd.DataFrame(
        {"din_instante": timestamps, "id_subsistema": selected["id_subsistema"].astype("string").str.strip().str.upper(), "generation_mwmed": generation.to_numpy()}
    )
    grouped = working.groupby(["din_instante", "id_subsistema"], sort=True)["generation_mwmed"]
    totals = grouped.sum(min_count=1)
    incomplete = grouped.count().ne(grouped.size())
    totals.loc[incomplete] = float("nan")
    totals.index.names = ["din_instante", "id_subsistema"]
    totals.name = "generation_mwmed"
    return totals.astype("float64")


def aggregate_subsystem_hydro_generation(data: pd.DataFrame) -> pd.Series:
    """Return hourly hydro generation per subsystem (MWmed), excluding Type III forecasts."""
    missing_columns = REQUIRED_GENERATION_COLUMNS.difference(data.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"missing required columns: {missing}")

    subsystem = data["id_subsistema"].astype("string").str.strip().str.upper()
    fuel = data["nom_tipocombustivel"].astype("string").str.strip().str.casefold()
    modality = data["cod_modalidadeoperacao"].astype("string").str.strip().str.casefold()

    selected = data.loc[
        fuel.eq("hidráulica")
        & modality.ne(TYPE_III_FORECAST_MODALITY)
    ].copy()

    if selected.empty:
        index = pd.MultiIndex.from_tuples([], names=["din_instante", "id_subsistema"])
        return pd.Series([], index=index, dtype="float64", name="generation_mwmed")

    timestamps = pd.to_datetime(selected["din_instante"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("invalid din_instante in selected hydro rows")

    asset_ids = selected["id_ons"].astype("string").str.strip()
    ceg_ids = selected["ceg"].astype("string").str.strip()
    invalid_asset_ids = asset_ids.isna() | asset_ids.eq("")
    invalid_ceg_ids = ceg_ids.isna() | ceg_ids.eq("")
    if invalid_asset_ids.any() or invalid_ceg_ids.any():
        raise ValueError("blank id_ons or ceg in selected hydro rows")

    duplicate_rows = selected.assign(_timestamp=timestamps).duplicated(
        ["_timestamp", "id_ons", "ceg"]
    )
    if duplicate_rows.any():
        raise ValueError("duplicate timestamp/asset rows in selected hydro data")

    raw_generation = selected["val_geracao"].astype("string").str.strip()
    generation = pd.to_numeric(raw_generation, errors="coerce")
    malformed = raw_generation.notna() & raw_generation.ne("") & generation.isna()
    if malformed.any():
        examples = raw_generation.loc[malformed].head(3).tolist()
        raise ValueError(f"non-numeric val_geracao values: {examples}")

    working = pd.DataFrame(
        {"din_instante": timestamps, "id_subsistema": selected["id_subsistema"].astype("string").str.strip().str.upper(), "generation_mwmed": generation.to_numpy()}
    )
    grouped = working.groupby(["din_instante", "id_subsistema"], sort=True)["generation_mwmed"]
    totals = grouped.sum(min_count=1)
    totals.index.names = ["din_instante", "id_subsistema"]
    totals.name = "generation_mwmed"
    return totals.astype("float64")




def audit_generation_frame(data: pd.DataFrame) -> dict[str, object]:
    """Summarize schema and quality checks without altering the source frame."""
    missing_columns = REQUIRED_GENERATION_COLUMNS.difference(data.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"missing required columns: {missing}")

    raw_generation = data["val_geracao"].astype("string").str.strip()
    generation = pd.to_numeric(raw_generation, errors="coerce")
    blank_generation = raw_generation.isna() | raw_generation.eq("").fillna(False)
    nonnumeric_generation = (
        raw_generation.notna() & ~blank_generation & generation.isna()
    )

    timestamps = pd.to_datetime(data["din_instante"], errors="coerce")
    subsystem = data["id_subsistema"].astype("string").str.strip().str.upper()
    fuel = data["nom_tipocombustivel"].astype("string").str.strip().str.casefold()
    modality = data["cod_modalidadeoperacao"].astype("string").str.strip()
    is_ne_wind = subsystem.eq("NE") & fuel.eq("eólica")
    is_type_iii_forecast = (
        modality.str.casefold().eq(TYPE_III_FORECAST_MODALITY).fillna(False)
    )
    is_observed_ne_wind = is_ne_wind & ~is_type_iii_forecast
    observed_rows = data.loc[is_observed_ne_wind]
    observed_timestamps = timestamps.loc[is_observed_ne_wind]
    observed_duplicates = observed_rows.assign(
        _timestamp=observed_timestamps.to_numpy()
    ).duplicated(["_timestamp", "id_ons", "ceg"])

    observed_modalities = {
        str(key): int(value)
        for key, value in modality.loc[is_observed_ne_wind]
        .value_counts(dropna=False)
        .items()
    }
    valid_timestamps = timestamps.dropna()

    return {
        "total_rows": int(len(data)),
        "columns": [str(column) for column in data.columns],
        "timestamp_start": (
            str(valid_timestamps.min()) if not valid_timestamps.empty else None
        ),
        "timestamp_end": (
            str(valid_timestamps.max()) if not valid_timestamps.empty else None
        ),
        "distinct_timestamps": int(valid_timestamps.nunique()),
        "invalid_timestamp_rows": int(timestamps.isna().sum()),
        "generation_blank_rows": int(blank_generation.sum()),
        "generation_nonnumeric_rows": int(nonnumeric_generation.sum()),
        "generation_negative_rows": int(generation.lt(0).fillna(False).sum()),
        "generation_zero_rows": int(generation.eq(0).fillna(False).sum()),
        "ne_wind_rows": int(is_ne_wind.sum()),
        "ne_wind_forecast_rows": int((is_ne_wind & is_type_iii_forecast).sum()),
        "ne_wind_observed_rows": int(is_observed_ne_wind.sum()),
        "ne_wind_observed_missing_generation_rows": int(
            generation.loc[is_observed_ne_wind].isna().sum()
        ),
        "ne_wind_observed_negative_generation_rows": int(
            generation.loc[is_observed_ne_wind].lt(0).fillna(False).sum()
        ),
        "ne_wind_observed_duplicate_asset_timestamp_rows": int(
            observed_duplicates.sum()
        ),
        "ne_wind_observed_distinct_assets": int(
            observed_rows[["id_ons", "ceg"]].drop_duplicates().shape[0]
        ),
        "ne_wind_observed_modalities": observed_modalities,
    }
