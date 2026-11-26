import pandas as pd
import pytest

from src.agents.preprocessing.ons_ramp_data import (
    aggregate_ne_wind_generation,
    aggregate_wind_generation,
    audit_generation_frame,
)


def rows(*items):
    columns = [
        "din_instante",
        "id_subsistema",
        "nom_tipocombustivel",
        "cod_modalidadeoperacao",
        "id_ons",
        "ceg",
        "val_geracao",
    ]
    return pd.DataFrame(items, columns=columns)


def test_aggregation_sums_ne_wind_and_excludes_type_iii_forecasts():
    df = rows(
        ("2025-01-01 00:00:00", "NE", "Eólica", "Conjunto de Usinas", "A", "-", "10.5"),
        ("2025-01-01 00:00:00", "NE", "Eólica", "Pequenas Usinas (Tipo III)", "B", "-", "900"),
        ("2025-01-01 00:00:00", "NE", "Fotovoltaica", "TIPO I", "C", "-", "80"),
        ("2025-01-01 00:00:00", "SE", "Eólica", "TIPO I", "D", "-", "70"),
        ("2025-01-01 01:00:00", "NE", "Eólica", "TIPO I", "E", "-", "5"),
        ("2025-01-01 01:00:00", "NE", "Eólica", "TIPO II-B", "F", "-", "7"),
    )

    series = aggregate_ne_wind_generation(df)

    assert series.index.tolist() == [
        pd.Timestamp("2025-01-01 00:00:00"),
        pd.Timestamp("2025-01-01 01:00:00"),
    ]
    assert series.tolist() == [10.5, 12.0]
    assert series.name == "generation_mwmed"


def test_missing_asset_generation_invalidates_hour_instead_of_becoming_zero():
    df = rows(
        ("2025-01-01 00:00:00", "NE", "Eólica", "Conjunto de Usinas", "A", "-", ""),
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "B", "-", "10"),
        ("2025-01-01 01:00:00", "NE", "Eólica", "TIPO I", "C", "-", "0"),
    )

    series = aggregate_ne_wind_generation(df)

    assert pd.isna(series.loc[pd.Timestamp("2025-01-01 00:00:00")])
    assert series.loc[pd.Timestamp("2025-01-01 01:00:00")] == 0.0


def test_duplicate_asset_timestamp_is_rejected_to_prevent_double_counting():
    df = rows(
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "A", "CEG-A", "10"),
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "A", "CEG-A", "10"),
    )

    with pytest.raises(ValueError, match="duplicate"):
        aggregate_ne_wind_generation(df)


def test_missing_required_column_is_rejected():
    df = pd.DataFrame({"din_instante": ["2025-01-01 00:00:00"]})

    with pytest.raises(ValueError, match="missing required columns"):
        aggregate_ne_wind_generation(df)


def test_audit_counts_negative_generation_rows_by_scope():
    df = rows(
        ("2026-08-01 00:00:00", "NE", "Eólica", "TIPO I", "A", "-", "-0.5"),
        ("2026-08-01 00:00:00", "NE", "Fotovoltaica", "TIPO I", "B", "-", "-1.0"),
    )

    audit = audit_generation_frame(df)

    assert audit["generation_negative_rows"] == 2
    assert audit["ne_wind_observed_negative_generation_rows"] == 1


def test_audit_counts_blanks_and_separates_type_iii_forecast_rows():
    df = rows(
        ("2025-01-01 00:00:00", "NE", "Eólica", "Conjunto de Usinas", "A", "-", "10"),
        ("2025-01-01 00:00:00", "NE", "Eólica", "Conjunto de Usinas", "B", "-", ""),
        (
            "2025-01-01 00:00:00",
            "NE",
            "Eólica",
            "Pequenas Usinas (Tipo III)",
            "C",
            "-",
            "900",
        ),
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "D", "-", "not-a-number"),
        ("2025-01-01 00:00:00", "SE", "Eólica", "TIPO I", "E", "-", "40"),
    )

    audit = audit_generation_frame(df)

    assert audit["total_rows"] == 5
    assert audit["generation_blank_rows"] == 1
    assert audit["generation_nonnumeric_rows"] == 1
    assert audit["ne_wind_rows"] == 4
    assert audit["ne_wind_forecast_rows"] == 1
    assert audit["ne_wind_observed_rows"] == 3
    assert audit["ne_wind_observed_missing_generation_rows"] == 2
    assert audit["ne_wind_observed_modalities"] == {
        "Conjunto de Usinas": 2,
        "TIPO I": 1,
    }


def test_aggregate_wind_generation_multisubsystem_multiindex():
    """F1.1: aggregate_wind_generation agrega N/S/SE com MultiIndex (din_instante, id_subsistema)."""
    df = rows(
        ("2025-01-01 00:00:00", "N", "Eólica", "TIPO I", "A", "-", "10"),
        ("2025-01-01 00:00:00", "N", "Eólica", "TIPO II-B", "B", "-", "5"),
        ("2025-01-01 00:00:00", "S", "Eólica", "TIPO I", "C", "-", "20"),
        ("2025-01-01 00:00:00", "SE", "Eólica", "TIPO I", "D", "-", "30"),
        ("2025-01-01 01:00:00", "N", "Eólica", "TIPO I", "E", "-", "7"),
        # Solar e tipo III forecast devem ser excluídos
        ("2025-01-01 00:00:00", "N", "Fotovoltaica", "TIPO I", "F", "-", "999"),
        ("2025-01-01 00:00:00", "N", "Eólica", "Pequenas Usinas (Tipo III)", "G", "-", "900"),
    )

    series = aggregate_wind_generation(df, subsystems=("N", "S", "SE"))

    expected_index = pd.MultiIndex.from_tuples(
        [
            (pd.Timestamp("2025-01-01 00:00:00"), "N"),
            (pd.Timestamp("2025-01-01 00:00:00"), "S"),
            (pd.Timestamp("2025-01-01 00:00:00"), "SE"),
            (pd.Timestamp("2025-01-01 01:00:00"), "N"),
        ],
        names=["din_instante", "id_subsistema"],
    )
    assert series.index.tolist() == expected_index.tolist()
    assert series.loc[(pd.Timestamp("2025-01-01 00:00:00"), "N")] == 15.0
    assert series.loc[(pd.Timestamp("2025-01-01 00:00:00"), "S")] == 20.0
    assert series.loc[(pd.Timestamp("2025-01-01 00:00:00"), "SE")] == 30.0
    assert series.loc[(pd.Timestamp("2025-01-01 01:00:00"), "N")] == 7.0
    assert series.name == "generation_mwmed"


def test_aggregate_wind_generation_unknown_subsystem_returns_empty_series():
    """F1.1 negativo: subsistema desconhecido retorna série vazia documentada (não lança)."""
    df = rows(
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "A", "-", "10"),
    )

    series = aggregate_wind_generation(df, subsystems=("ZZ",))

    assert series.empty
    assert series.index.names == ["din_instante", "id_subsistema"]


def test_aggregate_wind_generation_missing_component_invalidates_subsystem_hour():
    """F1.1: componente em branco anula a hora daquele subsistema (não vira zero)."""
    df = rows(
        ("2025-01-01 00:00:00", "S", "Eólica", "TIPO I", "A", "-", ""),
        ("2025-01-01 00:00:00", "S", "Eólica", "TIPO II-B", "B", "-", "10"),
    )

    series = aggregate_wind_generation(df, subsystems=("S",))

    assert pd.isna(series.loc[(pd.Timestamp("2025-01-01 00:00:00"), "S")])
