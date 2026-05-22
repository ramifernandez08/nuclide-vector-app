"""Núcleo numérico del Nuclide Vector — port vectorizado de Auswertung_NV_PSI_West.m.

Referencias de líneas en docstrings apuntan al script MATLAB original.
Convenciones:
  - t: vector de tiempo (años), shape (T+1,) — incluye t=0
  - At: actividad específica proyectada [Bq/g], shape (T+1, n)
  - sAt: incertidumbre de At, misma shape
  - KU: figura de mérito, shape (T+1, n_samples)
"""
from __future__ import annotations

import logging
import warnings
from typing import Any

import numpy as np

from app.io_csv import _NuclideDBExt
from app.models import AlgorithmOutput, AlgorithmParams, NuclideDB, Sample, YearResult

logger = logging.getLogger(__name__)

# Constantes (líneas 30-32 del .m)
DAYS_PER_YEAR = 365.25
HOURS_PER_DAY = 24
MINUTES_PER_HOUR = 60


def _cutoff_years(cutoff_minutes: float) -> float:
    """cutoff/hour/day/year en el .m → cutoff en años."""
    return cutoff_minutes / MINUTES_PER_HOUR / HOURS_PER_DAY / DAYS_PER_YEAR


def align_sample_to_db(
    sample: Sample,
    db: NuclideDB,
    *,
    use_lnc: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Reordena DB para que coincida con el orden de nucleidos del sample.

    Replica líneas 95-110 del .m:
        [~, idx_in_A0T] = ismember(A0T{k}{:,1}, nuc);
        values_not_in_nuc = A0T{k}{~idx_in_A0T,1};
        HWZ{k}(:,1) = NUC(idx_in_A0T, 1); ...

    Returns
    -------
    hwz, hwz_unc, ll, lnc : np.ndarray
        Arrays alineados al orden de `sample.nuclides`. Para nucleidos del sample
        no presentes en la DB, las filas correspondientes contienen NaN.
    missing : list[str]
        Nombres de nucleidos del sample que NO están en la DB.
    """
    # Index lookup nucleidos del sample → posición en DB
    db_names = db.names
    db_index = {name: i for i, name in enumerate(db_names)}

    n = len(sample.nuclides)
    idx = np.full(n, -1, dtype=np.int64)
    missing: list[str] = []
    for i, sname in enumerate(sample.nuclides):
        pos = db_index.get(sname, -1)
        if pos < 0:
            missing.append(sname)
        else:
            idx[i] = pos

    # Build arrays alineados; los missing quedan NaN y se filtran después
    hwz = np.where(idx >= 0, db.hwz[np.clip(idx, 0, None)], np.nan)
    hwz_unc = np.where(idx >= 0, db.hwz_unc[np.clip(idx, 0, None)], np.nan)
    ll = np.where(idx >= 0, db.ll[np.clip(idx, 0, None)], np.nan)

    # `lnc` viene de columna LNC si use_lnc=True, sino de No_LNC
    if isinstance(db, _NuclideDBExt):
        lnc_src = db.lnc_column(use_lnc)
    else:
        lnc_src = db.lnc
    lnc = np.where(idx >= 0, lnc_src[np.clip(idx, 0, None)], np.nan)

    return hwz, hwz_unc, ll, lnc, missing


def correct_to_extraction_date(
    activity: np.ndarray,
    activity_unc: np.ndarray,
    hwz: np.ndarray,
    hwz_unc: np.ndarray,
    delta_years: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Replica líneas 116-128 del .m. Corrige actividad a la fecha de extracción.

        A0(i,1) = A(i,1) * 2^(DT / HWZ(i))
        A0(i,2) = 2^(DT/HWZ) * sqrt( sA^2 + DT^2 * A^2 * sHWZ^2 * ln(2)^2 / HWZ^4 )

    Para nucleidos donde la actividad fue puesta a 0 por cutoff, se preservan
    los 0. Para casos NaN/Inf (e.g. nucleidos no en DB), se reemplaza por 0.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # divide-by-zero esperado en hwz=NaN
        decay = np.power(2.0, delta_years / hwz)
        a0_value = activity * decay
        var_term = (
            activity_unc**2
            + (delta_years**2) * (activity**2) * (hwz_unc**2) * (np.log(2.0) ** 2) / (hwz**4)
        )
        a0_unc = decay * np.sqrt(var_term)

    # Replica `A0(isnan(A0)) = 0 ; A0(isinf(A0)) = 0 ;` (líneas 127-128)
    a0_value = np.where(np.isfinite(a0_value), a0_value, 0.0)
    a0_unc = np.where(np.isfinite(a0_unc), a0_unc, 0.0)
    return a0_value, a0_unc


def project_specific_activity(
    a0: np.ndarray,
    a0_unc: np.ndarray,
    hwz: np.ndarray,
    hwz_unc: np.ndarray,
    mass: float,
    mass_unc: float,
    t: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Replica líneas 130-136 del .m, vectorizado sobre (t, nuclide).

        At(t,i)  = A0(i) * 2^(-t/HWZ(i)) / mass
        sAt(t,i) = 2^(-t/HWZ(i)) * sqrt(
                     (sA0^2 / m^2)
                   + (A0^2 * ln(2)^2 * sHWZ^2 * t^2 / (m^2 * HWZ^4))
                   + (A0^2 * sM^2 / m^4)
                   )

    Shapes:
        a0, a0_unc, hwz, hwz_unc : (n,)
        t : (T+1,)
        At, sAt : (T+1, n)
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        # broadcast: (T+1, 1) / (n,) → (T+1, n)
        decay = np.power(2.0, -t[:, None] / hwz[None, :])
        at = decay * a0[None, :] / mass

        term_a = (a0_unc[None, :] ** 2) / (mass**2)
        term_hwz = (
            (a0[None, :] ** 2)
            * (np.log(2.0) ** 2)
            * (hwz_unc[None, :] ** 2)
            * (t[:, None] ** 2)
            / ((mass**2) * (hwz[None, :] ** 4))
        )
        term_m = (a0[None, :] ** 2) * (mass_unc**2) / (mass**4)
        sat = decay * np.sqrt(term_a + term_hwz + term_m)

    at = np.where(np.isfinite(at), at, 0.0)
    sat = np.where(np.isfinite(sat), sat, 0.0)
    return at, sat


def nuclide_vector(at: np.ndarray, sat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Replica líneas 139-147 del .m: NV(t,j) = At(t,j) / Σ_i At(t,i) con propagación.

        sNV(t,j) = sqrt(
                     sAt(t,j)^2 * ( 1/Σ - At(t,j)/Σ^2 )^2
                   + At(t,j)^2 * ( Σ(sAt^2) - sAt(t,j)^2 ) / Σ^4
                   )

    Shapes: at, sat (T+1, n) → nv, snv (T+1, n).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        total = np.sum(at, axis=1, keepdims=True)  # (T+1, 1)
        nv = np.where(total > 0, at / total, 0.0)
        sum_sat2 = np.sum(sat**2, axis=1, keepdims=True)
        snv_sq = (
            (sat**2) * ((1.0 / total) - (at / (total**2))) ** 2
            + (at**2) * (sum_sat2 - sat**2) / (total**4)
        )
        snv = np.where(total > 0, np.sqrt(np.clip(snv_sq, 0, None)), 0.0)
    return nv, snv


def figure_of_merit(
    at: np.ndarray,
    nv: np.ndarray,
    ll: np.ndarray,
    lnc: np.ndarray,
    *,
    use_lnc: bool,
) -> np.ndarray:
    """Replica líneas 149-158 del .m.

    Si use_lnc:
        KU(t) = Σ_j(NV(t,j) / LL(j)) / Σ_j(NV(t,j) * LNC(j))
    Si no:
        KU(t) = Σ_j(At(t,j) / LL(j))    # "regla de la suma" pura

    Returns shape (T+1,).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        if use_lnc:
            num = np.sum(nv / ll[None, :], axis=1)
            den = np.sum(nv * lnc[None, :], axis=1)
            ku = np.where(den > 0, num / den, 0.0)
        else:
            ku = np.sum(at / ll[None, :], axis=1)
    return np.where(np.isfinite(ku), ku, 0.0)


def sum_rule_fractions(
    at: np.ndarray,
    sat: np.ndarray,
    ll: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Replica líneas 174-180 del .m. Por cada año, calcula R10 y sR10.

        R10(t,j) = (At(t,j)/LL(j)) / Σ_i(At(t,i)/LL(i))
        sR10(t,j) = sqrt( (1/Σ(At/LL))^4 *
                          ( ( (Σ(At/LL/LL(j)) - At(j)/LL(j)^2) * sAt(j) )^2 +
                            ( At(j)/LL(j) )^2 *
                              ( Σ(sAt^2 / LL^2) - sAt(j)^2 / LL(j)^2 )
                          ) )

    Shapes: at, sat (T+1, n) → r10, sr10 (T+1, n).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ratio = at / ll[None, :]                  # (T+1, n)
        sum_ratio = np.sum(ratio, axis=1, keepdims=True)  # (T+1, 1)
        r10 = np.where(sum_ratio > 0, ratio / sum_ratio, 0.0)

        # sR10 — vectorizamos los 2 términos del sqrt.
        # Term A:  ((Σ(At/LL^2) - At(j)/LL(j)^2) * sAt(j))^2
        #   pero ATENCIÓN: el .m escribe `sum(At./LL/LL(j))`. Esto es
        #   Σ_i (At(i)/LL(i)) / LL(j) — es decir, sum_ratio / LL(j).
        #   Luego resta `At(j)/LL(j)^2` (del propio j) — NO `At(j)/LL(j)/LL(j)`
        #   que sería lo mismo. ✓ La fórmula es:
        #     coeff_j = sum_ratio/LL(j) - At(j)/LL(j)^2
        coeff = sum_ratio / ll[None, :] - at / (ll[None, :] ** 2)
        term_a = (coeff * sat) ** 2

        # Term B: (At(j)/LL(j))^2 * (Σ(sAt^2/LL^2) - sAt(j)^2/LL(j)^2)
        sum_sat2_over_ll2 = np.sum((sat**2) / (ll[None, :] ** 2), axis=1, keepdims=True)
        term_b = (at / ll[None, :]) ** 2 * (
            sum_sat2_over_ll2 - (sat**2) / (ll[None, :] ** 2)
        )

        sr10_sq = (1.0 / sum_ratio**4) * (term_a + term_b)
        sr10 = np.where(sum_ratio > 0, np.sqrt(np.clip(sr10_sq, 0, None)), 0.0)

    r10 = np.where(np.isfinite(r10), r10, 0.0)
    sr10 = np.where(np.isfinite(sr10), sr10, 0.0)
    return r10, sr10


def select_with_10pct_rule(r10_row: np.ndarray, lim: float) -> np.ndarray:
    """Replica líneas 189-203 del .m.

    Ordena R10 descendente, acumula y devuelve los índices originales
    (en el orden de la suma acumulada) hasta superar `lim`.

    Notas vs MATLAB:
      - El .m usa `find(R10 == sorted_R10(j))` que puede matchar múltiples
        índices en caso de ties → comportamiento ambiguo. Usamos
        `np.argsort(-r10)` con orden estable, que es determinístico.
      - El comparador es `cumulative_sum > LIM` (estrictamente mayor) — se
        agrega el j que cruza, luego break.
    """
    order = np.argsort(-r10_row, kind="stable")
    sorted_vals = r10_row[order]
    cumsum = np.cumsum(sorted_vals)
    # Encontrar el primer índice donde cumsum > lim
    over = np.flatnonzero(cumsum > lim)
    if over.size == 0:
        # Si nunca supera lim, tomamos todos
        return order
    k = over[0] + 1  # inclusive del que cruza
    return order[:k]


def run_algorithm(
    samples: list[Sample],
    db: NuclideDB,
    params: AlgorithmParams,
) -> AlgorithmOutput:
    """Pipeline completo. Replica el flujo del .m:

    1. Por cada muestra k: align → cutoff → A0 → At, sAt → NV, sNV → KU(t,k)
    2. Por cada año t: argmax(KU(t,:)) → muestra envolvente k* → R10, sR10
       → 10%-rule → NV final del año → fila CSV

    Retorna AlgorithmOutput con year_results, KU matrix, time_axis, diagnostics.
    """
    if not samples:
        raise ValueError("No hay muestras para procesar")

    t = np.arange(0, params.years + 1, dtype=float)  # (T+1,)
    cutoff_y = _cutoff_years(params.cutoff_minutes)

    # Estructuras por sample
    per_sample_at: list[np.ndarray] = []
    per_sample_sat: list[np.ndarray] = []
    per_sample_ll: list[np.ndarray] = []
    per_sample_lnc: list[np.ndarray] = []
    per_sample_nuclides: list[list[str]] = []
    ku_columns: list[np.ndarray] = []
    diagnostics: list[dict[str, Any]] = []

    for sample in samples:
        hwz, hwz_unc, ll, lnc, missing = align_sample_to_db(
            sample, db, use_lnc=params.use_lnc
        )

        # Filtrar nucleidos no en DB (replica `disp` warning + descarte implícito).
        # En el .m, al ser cell array, el comportamiento real es que los missing
        # se mantienen pero con NaN — y luego `isnan(A0)=0` los anula. Replicamos
        # ese efecto: los dejamos en la lista pero su HWZ es NaN → cutoff y
        # propagación los pone a 0.
        if missing:
            logger.warning(
                "Sample '%s': nucleidos no presentes en la DB (se ignoran): %s",
                sample.filename,
                ", ".join(missing),
            )

        # Cutoff por HWZ (línea 113-114)
        # Nucleidos con HWZ < cutoff_y → actividad medida = 0.
        a = sample.activity.copy()
        sa = sample.activity_unc.copy()
        cutoff_mask = hwz < cutoff_y  # NaN < cutoff_y → False, OK
        a[cutoff_mask] = 0.0
        # El .m solo pone A(:,1)=0, NO toca A(:,2). Replicamos.

        # Corrección a fecha de extracción (líneas 116-128)
        a0, a0_unc = correct_to_extraction_date(
            a, sa, hwz, hwz_unc, sample.delta_years
        )

        # Proyección a t=0..y (líneas 130-136)
        at, sat = project_specific_activity(
            a0, a0_unc, hwz, hwz_unc, sample.mass, sample.mass_unc, t
        )

        # NV/sNV (líneas 139-147) — necesario solo si use_lnc para el cálculo de KU
        nv, _snv = nuclide_vector(at, sat)

        # KU(t,k) (líneas 149-158)
        ku = figure_of_merit(at, nv, ll, lnc, use_lnc=params.use_lnc)

        per_sample_at.append(at)
        per_sample_sat.append(sat)
        per_sample_ll.append(ll)
        per_sample_lnc.append(lnc)
        per_sample_nuclides.append(sample.nuclides)
        ku_columns.append(ku)
        diagnostics.append(
            {
                "filename": sample.filename,
                "n_nuclides": len(sample.nuclides),
                "missing_in_db": missing,
                "cutoff_dropped": [
                    n for n, m in zip(sample.nuclides, cutoff_mask) if m
                ],
                "mass_g": sample.mass,
                "delta_years": sample.delta_years,
            }
        )

    ku_matrix = np.column_stack(ku_columns)  # (T+1, n_samples)

    # Loop principal sobre tiempo — selecciona envolvente + regla 10%
    year_results: list[YearResult] = []
    for i in range(len(t)):
        # Línea 173: [val,k] = max(KU(i,:))
        k = int(np.argmax(ku_matrix[i, :]))
        at_k = per_sample_at[k]
        sat_k = per_sample_sat[k]
        ll_k = per_sample_ll[k]
        nuc_k = per_sample_nuclides[k]

        # Recalcular R10 y sR10 para esta muestra en este año (líneas 174-180).
        # Para eficiencia, podríamos cachearlo per-sample pero la complejidad
        # extra no compensa para n_samples << T.
        r10_full, sr10_full = sum_rule_fractions(at_k, sat_k, ll_k)
        r10_row = r10_full[i]
        sr10_row = sr10_full[i]

        # Regla del 10% (líneas 189-203)
        selected = select_with_10pct_rule(r10_row, params.limit_10pct)

        # NV del año — calculado sobre solo los seleccionados (líneas 216-221).
        at_sel = at_k[i, selected]
        sat_sel = sat_k[i, selected]
        sum_at_sel = float(np.sum(at_sel))
        if sum_at_sel > 0:
            nv_sel = at_sel / sum_at_sel
            sum_sat2_sel = float(np.sum(sat_sel**2))
            snv_sq = (
                (sat_sel**2) * ((1.0 / sum_at_sel) - (at_sel / (sum_at_sel**2))) ** 2
                + (at_sel**2) * (sum_sat2_sel - sat_sel**2) / (sum_at_sel**4)
            )
            snv_sel = np.sqrt(np.clip(snv_sq, 0, None))
        else:
            nv_sel = np.zeros_like(at_sel)
            snv_sel = np.zeros_like(at_sel)

        year_results.append(
            YearResult(
                year=int(t[i]),
                enveloping_sample=samples[k].filename,
                nuclides=[nuc_k[j] for j in selected.tolist()],
                sum_rule_fraction=r10_row[selected],
                sum_rule_uncertainty=sr10_row[selected],
                nv_fraction=nv_sel,
                nv_uncertainty=snv_sel,
            )
        )

    return AlgorithmOutput(
        year_results=year_results,
        ku=ku_matrix,
        sample_filenames=[s.filename for s in samples],
        time_axis=t,
        diagnostics=diagnostics,
    )
