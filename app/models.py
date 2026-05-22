"""Dataclasses para inputs/outputs del algoritmo Nuclide Vector."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class AlgorithmParams:
    """Parámetros user-defined del algoritmo (líneas 14-27 del .m)."""

    years: int = 30                # y — horizonte temporal en años
    use_lnc: bool = True           # lnc=1 → KU con LL+LNC; lnc=0 → SR con LL
    cutoff_minutes: float = 30.0   # cutoff HWZ — más corto → A=0
    limit_10pct: float = 0.9       # LIM — regla del 10%


@dataclass(frozen=True)
class NuclideDB:
    """Base de datos de nucleidos cargada desde Nuklide_LNC.csv."""

    names: np.ndarray              # shape (N,) str — nombre nucleido (formato sin guión)
    hwz: np.ndarray                # shape (N,) [a] — half-life
    hwz_unc: np.ndarray            # shape (N,) [a] — incertidumbre half-life (k=1)
    ll: np.ndarray                 # shape (N,) [Bq/g] — limit level
    lnc: np.ndarray                # shape (N,) — factor LNC (o No_LNC si use_lnc=False)

    def __post_init__(self) -> None:
        n = len(self.names)
        for arr_name in ("hwz", "hwz_unc", "ll", "lnc"):
            arr = getattr(self, arr_name)
            if len(arr) != n:
                raise ValueError(
                    f"NuclideDB: {arr_name} tiene shape {arr.shape}, esperado ({n},)"
                )


@dataclass(frozen=True)
class Sample:
    """Una muestra (un CSV → un Sample). Líneas 84-92 del .m.

    Convención de fechas confirmada con `B_Kupfer.csv` (PSI):
      - col 2 del CSV = `Datum Entnahme` = fecha de EXTRACCIÓN (más temprana)
      - col 3 del CSV = `Datum Messung`  = fecha de MEDICIÓN   (más tardía)
    `delta_years` = (medición − extracción) / 365.25 > 0.
    """

    filename: str                       # nombre del archivo (para tracking de la envolvente)
    nuclides: list[str]                 # shape (n,) — nucleidos medidos en la muestra
    activity: np.ndarray                # shape (n,) [Bq] — actividad medida
    activity_unc: np.ndarray            # shape (n,) [Bq] — incertidumbre k=1
    date_extraction: pd.Timestamp       # col 2 — Datum Entnahme
    date_measurement: pd.Timestamp      # col 3 — Datum Messung
    mass: float                         # M(1,1) [g] — masa de la muestra
    mass_unc: float                     # M(1,2) [g] — incertidumbre k=1

    @property
    def delta_years(self) -> float:
        """DT en el .m — diferencia (medición − extracción) en años (365.25 d/a).
        Positivo si la medición ocurrió DESPUÉS de la extracción."""
        days = (self.date_measurement - self.date_extraction).total_seconds() / 86400.0
        return days / 365.25


@dataclass
class YearResult:
    """Resultado por año t (una entry en KNV{i} del .m)."""

    year: int                                # t(i)
    enveloping_sample: str                   # nombre del archivo elegido por max(KU)
    nuclides: list[str]                      # nucleidos seleccionados por la regla del 10%
    sum_rule_fraction: np.ndarray            # AnteilSummenregel (R10)
    sum_rule_uncertainty: np.ndarray         # UnsSummenregel (sR10)
    nv_fraction: np.ndarray                  # AnteilNV
    nv_uncertainty: np.ndarray               # UnsNV

    def to_rows(self) -> list[dict[str, Any]]:
        """Serializa a filas para el CSV resultado."""
        return [
            {
                "Nuklid": nuc,
                "Jahr": self.year,
                "Probe": self.enveloping_sample,
                "AnteilSummenregel": float(self.sum_rule_fraction[i]),
                "UnsSummenregel": float(self.sum_rule_uncertainty[i]),
                "AnteilNV": float(self.nv_fraction[i]),
                "UnsNV": float(self.nv_uncertainty[i]),
            }
            for i, nuc in enumerate(self.nuclides)
        ]


@dataclass
class AlgorithmOutput:
    """Salida completa del pipeline run_algorithm()."""

    year_results: list[YearResult]
    ku: np.ndarray                           # shape (T+1, n_samples) — figura de mérito
    sample_filenames: list[str]              # nombres de muestras (orden columnas de ku)
    time_axis: np.ndarray                    # shape (T+1,) — años 0..y
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    # diagnostics: warnings/errores por muestra: missing_in_db, cutoff_dropped, etc.
