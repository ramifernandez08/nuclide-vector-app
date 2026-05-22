"""Parser CSV flexible — auto-detecta separador, decimal, encoding, formato de fechas.

El script MATLAB original (Auswertung_NV_PSI_West.m) usa `readtable` con defaults
no especificados — la app debe ser tolerante a inputs con separador `,` o `;`,
decimal `.` o `,`, encoding UTF-8 / Latin-1 / Windows-1252, fechas en formato
Excel serial / ISO / alemán (DD.MM.YYYY)."""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pandas as pd

from app.models import NuclideDB, Sample

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_SEPARATORS = (",", ";", "\t", "|")
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%d.%m.%Y",
    "%d.%m.%Y %H:%M:%S",
    "%d/%m/%Y",
    "%m/%d/%Y",
)


def _read_bytes(source: str | Path | bytes | BinaryIO) -> bytes:
    """Acepta path, bytes o file-like (Streamlit UploadedFile)."""
    if isinstance(source, bytes):
        return source
    if hasattr(source, "read"):
        data = source.read()
        if isinstance(data, str):
            return data.encode("utf-8")
        return data
    return Path(source).read_bytes()


def _detect_encoding(raw: bytes) -> str:
    for enc in _ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "utf-8"  # fallback — replace errors at decode time


def _detect_separator(text: str) -> str:
    """Sniffer con fallback a heurística por frecuencia."""
    sample = "\n".join(text.splitlines()[:20])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters="".join(_SEPARATORS))
        return dialect.delimiter
    except csv.Error:
        counts = {sep: sample.count(sep) for sep in _SEPARATORS}
        return max(counts, key=lambda k: counts[k])


def _detect_decimal(text: str, sep: str) -> str:
    """Detección de decimal por conteo de patrones.

    Cuando el separador es `,`, el decimal siempre es `.` (no puede ambiguar).
    En otros casos (`;`, `\\t`, `|`), buscamos cuál de los dos formatos
    `\\d+\\.\\d+` vs `\\d+,\\d+` aparece más en el texto. Esto cubre tanto
    locale alemán (`;` + `,`) como el caso de B_Kupfer.csv (`;` + `.`).
    """
    if sep == ",":
        return "."
    # Contar floats con cada decimal candidate
    dot_count = len(re.findall(r"\d+\.\d+", text))
    comma_count = len(re.findall(r"\d+,\d+", text))
    if comma_count > dot_count:
        return ","
    return "."


def _parse_date(value) -> pd.Timestamp:
    """Acepta:
    - Excel serial number (días desde 1899-12-30, convención de Excel)
    - String en formatos ISO, alemán o americano
    - pd.Timestamp / datetime ya parseado
    """
    if pd.isna(value):
        return pd.NaT
    if isinstance(value, pd.Timestamp):
        return value
    if isinstance(value, (int, float, np.integer, np.floating)):
        # Excel serial: días desde 1899-12-30 (la "fecha cero" de Excel).
        # MATLAB datenum usa 0000-01-00 — pero readtable convierte a datetime
        # con detección automática. Asumimos Excel-serial si es numérico.
        return pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(value))
    s = str(value).strip()
    if not s:
        return pd.NaT
    # Intentar formatos conocidos
    for fmt in _DATE_FORMATS:
        try:
            return pd.Timestamp(pd.to_datetime(s, format=fmt))
        except (ValueError, TypeError):
            continue
    # Fallback al parser flexible de pandas
    try:
        return pd.Timestamp(pd.to_datetime(s, dayfirst=True))
    except (ValueError, TypeError):
        return pd.NaT


def _decode_text(raw: bytes) -> str:
    enc = _detect_encoding(raw)
    return raw.decode(enc, errors="replace")


def _read_dataframe(
    raw: bytes,
    *,
    header: int | None = 0,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Lee un CSV a DataFrame detectando separador y decimal.
    Retorna (df, detected) donde detected es {'separator': ..., 'decimal': ..., 'encoding': ...}."""
    enc = _detect_encoding(raw)
    text = raw.decode(enc, errors="replace")
    sep = _detect_separator(text)
    decimal = _detect_decimal(text, sep)
    df = pd.read_csv(
        io.StringIO(text),
        sep=sep,
        decimal=decimal,
        header=header,
        skip_blank_lines=True,
        engine="python",
    )
    # Strip whitespace de los headers
    if df.columns.dtype == object:
        df.columns = [str(c).strip() for c in df.columns]
    return df, {"separator": sep, "decimal": decimal, "encoding": enc}


# Formato directo: símbolo (1-2 letras) + separador opcional + masa + estado opcional
_NUC_FORWARD = re.compile(r"^([A-Za-z]{1,2})[\s\-_]*(\d+)([\s\-_]*([a-zA-Z]))?$")
# Formato inverso: masa + estado opcional + símbolo (1-2 letras)
_NUC_INVERSE = re.compile(r"^(\d+)([a-z])?([A-Za-z]{1,2})$")


def normalize_nuclide_name(name: str) -> str:
    """Normaliza nombres de nucleidos a formato canónico (sin guión).

    Acepta: 'Co-60', 'Co 60', 'co60', '60Co', 'Co60m', 'Te-119m', '119mTe'.
    Devuelve: 'Co60', 'Co60m', 'Te119m'.
    """
    s = str(name).strip()
    if not s:
        return s
    # Formato inverso "60Co" / "119mTe" — match más estricto primero
    m_inv = _NUC_INVERSE.match(s)
    if m_inv:
        mass = m_inv.group(1)
        state = (m_inv.group(2) or "").lower()
        sym = m_inv.group(3)
        # Capitalizar correctamente: primera letra mayúscula, resto minúscula
        sym = sym[:1].upper() + sym[1:].lower()
        return f"{sym}{mass}{state}"
    # Formato directo "Co-60" / "Co60" / "Te-119m" / "co 60"
    m = _NUC_FORWARD.match(s)
    if m:
        sym = m.group(1)
        sym = sym[:1].upper() + sym[1:].lower()
        mass = m.group(2)
        state = (m.group(4) or "").lower()
        return f"{sym}{mass}{state}"
    return s


def read_nuclide_db(source: str | Path | bytes | BinaryIO) -> NuclideDB:
    """Lee `Nuklide_LNC.csv`. Estructura confirmada con el archivo real:
    columnas Nuklid, HWZ [a], Unc. [a], LL [Bq/g], LNC, No_LNC."""
    raw = _read_bytes(source)
    df, _meta = _read_dataframe(raw, header=0)
    if df.shape[1] < 6:
        raise ValueError(
            f"Nuklide_LNC.csv: esperado 6 columnas (Nuklid, HWZ, Unc, LL, LNC, No_LNC), "
            f"recibido {df.shape[1]}"
        )
    # Tomamos por posición — los headers pueden variar levemente entre archivos
    names = np.asarray(
        [normalize_nuclide_name(x) for x in df.iloc[:, 0].astype(str)],
        dtype=object,
    )
    hwz = pd.to_numeric(df.iloc[:, 1], errors="coerce").to_numpy(dtype=float)
    hwz_unc = pd.to_numeric(df.iloc[:, 2], errors="coerce").to_numpy(dtype=float)
    ll = pd.to_numeric(df.iloc[:, 3], errors="coerce").to_numpy(dtype=float)
    lnc_col = pd.to_numeric(df.iloc[:, 4], errors="coerce").to_numpy(dtype=float)
    nolnc_col = pd.to_numeric(df.iloc[:, 5], errors="coerce").to_numpy(dtype=float)
    # En NuclideDB guardamos AMBAS columnas; el caller elige cuál usar según AlgorithmParams.use_lnc.
    # Trick: guardamos lnc=LNC y dejamos nolnc como atributo extra via __post_init__.
    return _NuclideDBExt(
        names=names,
        hwz=hwz,
        hwz_unc=hwz_unc,
        ll=ll,
        lnc=lnc_col,
        no_lnc=nolnc_col,
    )


from dataclasses import dataclass


@dataclass(frozen=True)
class _NuclideDBExt(NuclideDB):
    """NuclideDB extendida con la columna No_LNC. El algoritmo elige
    `lnc` o `no_lnc` según `AlgorithmParams.use_lnc` (líneas 37-41 del .m)."""

    no_lnc: np.ndarray = None  # type: ignore[assignment]

    def lnc_column(self, use_lnc: bool) -> np.ndarray:
        return self.lnc if use_lnc else self.no_lnc


def read_sample(source: str | Path | bytes | BinaryIO, *, filename: str | None = None) -> Sample:
    """Lee un CSV de muestra. Estructura esperada (header 1 línea):

    Col 1: Nuklid (str)
    Col 2: Datum Messung (date / Excel serial)
    Col 3: Datum Probennahme (date / Excel serial)
    Col 4: Aktivität [Bq]
    Col 5: Unsicherheit [Bq]
    Col 6: Masse [g]   (probable en TODAS las filas o solo en la última)
    Col 7: Masse-Unsicherheit [g]

    Filas con NaN en cualquier columna (1-5) son nucleidos no medidos y se descartan
    (replica `A0T{k}(any(ismissing(A0T{k}), 2), :) = []`).
    """
    raw = _read_bytes(source)
    df, _meta = _read_dataframe(raw, header=0)

    if df.shape[1] < 7:
        raise ValueError(
            f"CSV de muestra: esperado >=7 columnas (Nuklid, fecha_med, fecha_ext, A, sA, "
            f"masa, smasa), recibido {df.shape[1]} en archivo '{filename or '?'}'"
        )

    fname = filename or (
        Path(source).name if isinstance(source, (str, Path)) else "uploaded.csv"
    )

    # Masa: el .m hace `M = table2array(A0T{k}(end,6:7))` — toma la ÚLTIMA fila.
    # Capturamos eso ANTES de filtrar NaN, porque la última fila puede ser
    # una fila "summary" con solo masa.
    mass = float(pd.to_numeric(df.iloc[-1, 5], errors="coerce"))
    mass_unc = float(pd.to_numeric(df.iloc[-1, 6], errors="coerce"))
    if np.isnan(mass):
        # Fallback: buscar la primera masa no-NaN en la columna 6
        col6 = pd.to_numeric(df.iloc[:, 5], errors="coerce").dropna()
        if col6.empty:
            raise ValueError(f"CSV '{fname}': no se encontró masa en la columna 6")
        mass = float(col6.iloc[-1])
        col7 = pd.to_numeric(df.iloc[:, 6], errors="coerce").dropna()
        mass_unc = float(col7.iloc[-1]) if not col7.empty else 0.0
    if np.isnan(mass_unc):
        mass_unc = 0.0

    # Filtrar filas con NaN en columnas 1-5 (Nuklid, fechas, A, sA).
    relevant = df.iloc[:, 0:5].copy()
    # Re-parsear columnas numéricas
    relevant.iloc[:, 3] = pd.to_numeric(relevant.iloc[:, 3], errors="coerce")
    relevant.iloc[:, 4] = pd.to_numeric(relevant.iloc[:, 4], errors="coerce")
    # Mantener solo filas con Nuklid no vacío y A no-NaN
    mask = (
        relevant.iloc[:, 0].astype(str).str.strip().ne("")
        & relevant.iloc[:, 0].notna()
        & relevant.iloc[:, 3].notna()
        & relevant.iloc[:, 4].notna()
    )
    valid = df.loc[mask].copy()

    if valid.empty:
        raise ValueError(f"CSV '{fname}': no hay filas con nucleido + actividad válidos")

    nuclides = [normalize_nuclide_name(x) for x in valid.iloc[:, 0].astype(str)]
    activity = pd.to_numeric(valid.iloc[:, 3], errors="coerce").to_numpy(dtype=float)
    activity_unc = pd.to_numeric(valid.iloc[:, 4], errors="coerce").to_numpy(dtype=float)

    # Fechas: col 2 = Datum Entnahme (extracción), col 3 = Datum Messung (medición).
    # En la práctica todas las filas tienen las mismas fechas (gamma-spec mide
    # todos los nucleidos en una sola corrida) — tomamos la primera fila válida.
    date_extr = _parse_date(valid.iloc[0, 1])
    date_meas = _parse_date(valid.iloc[0, 2])
    if pd.isna(date_meas) or pd.isna(date_extr):
        raise ValueError(
            f"CSV '{fname}': no se pudieron parsear las fechas "
            f"(columnas 2 y 3, fila 1): '{valid.iloc[0, 1]}', '{valid.iloc[0, 2]}'"
        )

    return Sample(
        filename=fname,
        nuclides=nuclides,
        activity=activity,
        activity_unc=activity_unc,
        date_extraction=date_extr,
        date_measurement=date_meas,
        mass=mass,
        mass_unc=mass_unc,
    )


def read_samples(sources: list) -> list[Sample]:
    """Lee múltiples muestras. Acepta lista de paths o tuplas (filename, bytes/buffer)."""
    samples: list[Sample] = []
    for src in sources:
        if isinstance(src, tuple) and len(src) == 2:
            fname, payload = src
            samples.append(read_sample(payload, filename=fname))
        else:
            samples.append(read_sample(src))
    return samples
