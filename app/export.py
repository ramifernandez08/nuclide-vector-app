"""Exportador del CSV resultado y helpers de naming."""
from __future__ import annotations

import io

import pandas as pd

from app.models import AlgorithmOutput, AlgorithmParams

# Nombres internos del DataFrame (Python-friendly). Compatibles con `YearResult.to_rows()`.
RESULT_COLUMNS = [
    "Nuklid",
    "Jahr",
    "Probe",
    "AnteilSummenregel",
    "UnsSummenregel",
    "AnteilNV",
    "UnsNV",
]

# Header literal del CSV resultado tal como lo emite el .m original (línea 168).
# Notar los guiones en `Anteil-Summenregel` y `Anteil-NV`, y los nombres cortos
# `Unsicherheit` / `Uns` para las incertidumbres.
MATLAB_RESULT_HEADER = "Nuklid,Jahr,Probe,Anteil-Summenregel,Unsicherheit,Anteil-NV,Uns"


def output_to_dataframe(output: AlgorithmOutput) -> pd.DataFrame:
    """Aplana AlgorithmOutput.year_results a DataFrame con las 7 columnas
    canónicas del .m (líneas 168 + 222 del MATLAB original)."""
    rows = []
    for yr in output.year_results:
        rows.extend(yr.to_rows())
    df = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    return df


def dataframe_to_csv_bytes(
    df: pd.DataFrame,
    *,
    decimal: str = ".",
    matlab_header: bool = True,
) -> bytes:
    """Exporta el DataFrame a bytes UTF-8.

    Si `matlab_header=True` (default), emite el header EXACTO del .m
    (`Nuklid,Jahr,Probe,Anteil-Summenregel,Unsicherheit,Anteil-NV,Uns`) seguido
    de los datos. Eso permite hacer diff bit-exact contra el output de MATLAB.
    """
    buf = io.StringIO()
    if matlab_header:
        buf.write(MATLAB_RESULT_HEADER + "\n")
        df.to_csv(buf, index=False, decimal=decimal, lineterminator="\n", header=False)
    else:
        df.to_csv(buf, index=False, decimal=decimal, lineterminator="\n")
    return buf.getvalue().encode("utf-8")


def derive_filename(params: AlgorithmParams, *, source: str = "", material: str = "", area: str = "") -> str:
    """Replica el naming del .m (línea 165):
        '<source>_<material>_<area>_lnc_<0|1>.csv'

    Si los componentes están vacíos, devuelve 'nuclide_vector_lnc_<X>.csv'.
    """
    parts = [p.strip() for p in (source, material, area) if p and p.strip()]
    prefix = "_".join(parts) if parts else "nuclide_vector"
    return f"{prefix}_lnc_{int(params.use_lnc)}.csv"
