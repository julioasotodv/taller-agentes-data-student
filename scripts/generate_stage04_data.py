"""Genera los datasets sintéticos de la fase 4.

El dataset de hechos conserva las columnas del CSV original, pero escala a
500.000 casos y se almacena en Parquet. El dataset de municipios añade
atributos demográficos y económicos para practicar consultas con JOIN.
"""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "stage_04_subagents_with_tools" / "data"
SEED_PATH = DATA_DIR / "allanamientos.csv"
CASES_PATH = DATA_DIR / "allanamientos.parquet"
MUNICIPALITIES_PATH = DATA_DIR / "municipios.parquet"
N_CASES = 500_000


def build_cases(seed: pd.DataFrame) -> pd.DataFrame:
    """Muestrea los patrones originales y genera un dataset reproducible."""
    cases = seed.sample(
        n=N_CASES,
        replace=True,
        random_state=42,
        ignore_index=True,
    )
    cases["id_caso"] = [f"A-{number:06d}" for number in range(1, N_CASES + 1)]
    cases["fecha"] = pd.date_range("2022-01-01", periods=N_CASES, freq="min").date
    return cases[
        [
            "id_caso",
            "fecha",
            "provincia",
            "municipio",
            "tipo_inmueble",
            "resultado",
            "num_detenidos",
            "danos_estimados_eur",
        ]
    ]


def build_municipalities(seed: pd.DataFrame) -> pd.DataFrame:
    """Crea una dimensión única por municipio y provincia."""
    municipalities = seed[["provincia", "municipio"]].drop_duplicates().sort_values(
        ["provincia", "municipio"],
        ignore_index=True,
    )
    communities = {
        "Alicante": "Comunitat Valenciana",
        "Barcelona": "Cataluña",
        "Madrid": "Comunidad de Madrid",
        "Malaga": "Andalucía",
        "Sevilla": "Andalucía",
        "Valencia": "Comunitat Valenciana",
    }
    population = [
        198900,
        103000,
        334000,
        187000,
        215000,
        790000,
        43000,
        1680000,
        230000,
        39000,
        68500,
        73000,
        115000,
        238000,
        120000,
        160000,
        21000,
        203000,
        39000,
        145000,
        58000,
        95000,
        700000,
    ]
    # Los valores son sintéticos y solo sirven para practicar agregaciones y JOIN.
    municipalities["comunidad_autonoma"] = municipalities["provincia"].map(communities)
    municipalities["poblacion"] = population[: len(municipalities)]
    municipalities["superficie_km2"] = [
        88.0,
        61.0,
        160.0,
        78.0,
        12.0,
        101.0,
        117.0,
        101.0,
        45.0,
        20.0,
        326.0,
        13.0,
        94.0,
        395.0,
        70.0,
        72.0,
        279.0,
        142.0,
        35.0,
        62.0,
        42.0,
        90.0,
        142.0,
    ][: len(municipalities)]
    municipalities["renta_media_eur"] = (
        municipalities["poblacion"] * 0 + 24_000
    ).astype("int64")
    municipalities["renta_media_eur"] += (
        municipalities.index.to_series() % 7 * 1_250
    ).astype("int64")
    municipalities["densidad_hab_km2"] = (
        municipalities["poblacion"] / municipalities["superficie_km2"]
    ).round(1)
    municipalities["nivel_urbanizacion"] = municipalities["densidad_hab_km2"].map(
        lambda value: "alta" if value >= 2_000 else "media" if value >= 500 else "baja"
    )
    return municipalities


def main() -> None:
    seed = pd.read_csv(SEED_PATH)
    cases = build_cases(seed)
    municipalities = build_municipalities(seed)
    cases.to_parquet(CASES_PATH, index=False, compression="zstd")
    municipalities.to_parquet(MUNICIPALITIES_PATH, index=False, compression="zstd")
    print(f"{CASES_PATH}: {len(cases):,} filas")
    print(f"{MUNICIPALITIES_PATH}: {len(municipalities):,} filas")


if __name__ == "__main__":
    main()
