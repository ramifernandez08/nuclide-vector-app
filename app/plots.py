"""Figuras Plotly para la UI Streamlit.

Cinco gráficos principales:
1. KU(t) por muestra — log scale (replica el plot del .m, líneas 231-248)
2. At(t) por nucleido — log scale, una traza por nucleido
3. R10(t) por nucleido — escala lineal, línea horizontal en 0.1
4. Composición del NV año por año — stacked area sobre el output CSV
5. Evolución de fracciones (NV o regla del 10%) por nucleido — líneas
"""
from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from app.models import AlgorithmOutput


def ku_vs_time(output: AlgorithmOutput, *, use_lnc: bool) -> go.Figure:
    """Replica el plot principal del .m (líneas 231-248).

    Eje X: Zeit [a]
    Eje Y: KU(x) [log] si use_lnc, sino SR(x) [log]
    """
    fig = go.Figure()
    t = output.time_axis
    for k, fname in enumerate(output.sample_filenames):
        fig.add_trace(
            go.Scatter(
                x=t,
                y=output.ku[:, k],
                mode="lines",
                name=fname,
                line=dict(width=1.5),
                hovertemplate="t=%{x} a<br>%{y:.3e}<extra>" + fname + "</extra>",
            )
        )
    ylabel = "KU(x)" if use_lnc else "SR(x)"
    fig.update_layout(
        xaxis_title="Zeit [a]",
        yaxis_title=ylabel,
        yaxis_type="log",
        template="plotly_white",
        height=480,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=60, r=20, t=40, b=50),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#eee")
    fig.update_yaxes(showgrid=True, gridcolor="#eee", exponentformat="power")
    return fig


def specific_activity_vs_time(
    at: np.ndarray,
    sat: np.ndarray,
    nuclides: list[str],
    time_axis: np.ndarray,
    *,
    title: str = "",
) -> go.Figure:
    """At(t) por nucleido — uno por traza. Log scale en Y.

    `at`, `sat`: shape (T+1, n)
    """
    fig = go.Figure()
    for j, nuc in enumerate(nuclides):
        # Filtrar nucleidos completamente cero (cutoff / NaN)
        if not np.any(at[:, j] > 0):
            continue
        fig.add_trace(
            go.Scatter(
                x=time_axis,
                y=at[:, j],
                mode="lines",
                name=nuc,
                hovertemplate=f"{nuc}<br>t=%{{x}} a<br>A=%{{y:.3e}} Bq/g<extra></extra>",
            )
        )
    fig.update_layout(
        xaxis_title="Zeit [a]",
        yaxis_title="Spezifische Aktivität [Bq/g]",
        yaxis_type="log",
        template="plotly_white",
        height=520,
        title=title,
        legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02),
        margin=dict(l=60, r=160, t=40, b=50),
    )
    return fig


def sum_rule_vs_time(
    r10: np.ndarray,
    nuclides: list[str],
    time_axis: np.ndarray,
    *,
    title: str = "",
) -> go.Figure:
    """R10(t) por nucleido. Lineal, línea horizontal en 0.1."""
    fig = go.Figure()
    for j, nuc in enumerate(nuclides):
        if not np.any(r10[:, j] > 1e-6):
            continue
        fig.add_trace(
            go.Scatter(
                x=time_axis,
                y=r10[:, j],
                mode="lines",
                name=nuc,
                hovertemplate=f"{nuc}<br>t=%{{x}} a<br>R10=%{{y:.3f}}<extra></extra>",
            )
        )
    fig.add_hline(
        y=0.1,
        line_dash="dash",
        line_color="black",
        annotation_text="0.1",
        annotation_position="right",
    )
    fig.update_layout(
        xaxis_title="Zeit [a]",
        yaxis_title="Anteile der Summenregel [-]",
        template="plotly_white",
        height=520,
        title=title,
        legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02),
        margin=dict(l=60, r=160, t=40, b=50),
    )
    return fig


# ---------- Visualización del output (CSV resultado año por año) ----------

# Tipos de columna que el CSV de salida puede tener (interno o MATLAB)
_NV_COL_CANDIDATES = ("AnteilNV", "Anteil-NV", "Anteil_NV", "Fraction_NV")
_NV_UNC_COL_CANDIDATES = ("UnsNV", "Uns", "Unsicherheit-NV")
_SR_COL_CANDIDATES = ("AnteilSummenregel", "Anteil-Summenregel", "AnteilSR")
_SR_UNC_COL_CANDIDATES = ("UnsSummenregel", "Unsicherheit", "UnsSR")
_YEAR_COL_CANDIDATES = ("Jahr", "Year", "year", "anio", "año")
_NUCLIDE_COL_CANDIDATES = ("Nuklid", "Nuclide", "nuclide", "Nuc")


def _pick_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def normalize_result_csv(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza un DataFrame con resultado CSV al esquema canónico interno:
    columnas `Nuklid, Jahr, Probe, AnteilSummenregel, UnsSummenregel, AnteilNV, UnsNV`.

    Acepta variantes del header MATLAB (`Anteil-Summenregel`, `Anteil-NV`,
    `Unsicherheit`, `Uns`).
    """
    df = df.copy()
    col_year = _pick_column(df, _YEAR_COL_CANDIDATES)
    col_nuc = _pick_column(df, _NUCLIDE_COL_CANDIDATES)
    col_sr = _pick_column(df, _SR_COL_CANDIDATES)
    col_sr_u = _pick_column(df, _SR_UNC_COL_CANDIDATES)
    col_nv = _pick_column(df, _NV_COL_CANDIDATES)
    col_nv_u = _pick_column(df, _NV_UNC_COL_CANDIDATES)
    rename = {}
    if col_year and col_year != "Jahr":
        rename[col_year] = "Jahr"
    if col_nuc and col_nuc != "Nuklid":
        rename[col_nuc] = "Nuklid"
    if col_sr:
        rename[col_sr] = "AnteilSummenregel"
    if col_sr_u:
        rename[col_sr_u] = "UnsSummenregel"
    if col_nv:
        rename[col_nv] = "AnteilNV"
    if col_nv_u:
        rename[col_nv_u] = "UnsNV"
    df = df.rename(columns=rename)
    # Coerce tipos
    if "Jahr" in df.columns:
        df["Jahr"] = pd.to_numeric(df["Jahr"], errors="coerce").astype("Int64")
    for c in ("AnteilSummenregel", "UnsSummenregel", "AnteilNV", "UnsNV"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "Nuklid" in df.columns:
        df["Nuklid"] = df["Nuklid"].astype(str).str.strip()
    return df


def nv_stacked_area(df: pd.DataFrame, *, title: str = "") -> go.Figure:
    """Stacked area de la composición del Nuclide Vector año por año.

    Una banda por nucleido. Eje X = Jahr, Y = fracción acumulada (∑ = 1 por año).
    Hueco para nucleidos ausentes en algunos años (e.g., cortos vivos en años
    posteriores). Los huecos se rellenan con 0 para mantener la suma consistente.
    """
    df = normalize_result_csv(df).dropna(subset=["Jahr", "Nuklid", "AnteilNV"])
    pivot = (
        df.pivot_table(index="Jahr", columns="Nuklid", values="AnteilNV", aggfunc="sum")
        .fillna(0.0)
        .sort_index()
    )
    # Ordenar nucleidos por la fracción promedio descendente — los dominantes abajo
    order = pivot.mean(axis=0).sort_values(ascending=False).index.tolist()
    pivot = pivot[order]

    fig = go.Figure()
    for nuc in order:
        fig.add_trace(
            go.Scatter(
                x=pivot.index,
                y=pivot[nuc],
                stackgroup="nv",
                name=nuc,
                mode="lines",
                line=dict(width=0.5),
                hovertemplate=f"{nuc}<br>t=%{{x}} a<br>Anteil-NV=%{{y:.4f}}<extra></extra>",
            )
        )
    fig.update_layout(
        title=title,
        xaxis_title="Zeit [a]",
        yaxis_title="Anteil im Nuklidvektor [-]",
        yaxis=dict(range=[0, 1.0], tickformat=".0%"),
        template="plotly_white",
        height=520,
        legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02),
        margin=dict(l=60, r=160, t=50, b=50),
        hovermode="x unified",
    )
    return fig


def fraction_lines(
    df: pd.DataFrame,
    *,
    metric: Literal["nv", "sum_rule"] = "nv",
    title: str = "",
    log_y: bool = False,
) -> go.Figure:
    """Líneas: evolución de la fracción (NV o regla 10%) por nucleido a lo largo del tiempo.

    `metric="nv"` → AnteilNV; `metric="sum_rule"` → AnteilSummenregel.
    """
    df = normalize_result_csv(df).dropna(subset=["Jahr", "Nuklid"])
    value_col = "AnteilNV" if metric == "nv" else "AnteilSummenregel"
    unc_col = "UnsNV" if metric == "nv" else "UnsSummenregel"
    if value_col not in df.columns:
        raise ValueError(f"Columna '{value_col}' no encontrada en el CSV resultado")
    df = df.dropna(subset=[value_col])
    pivot = (
        df.pivot_table(index="Jahr", columns="Nuklid", values=value_col, aggfunc="sum")
        .sort_index()
    )
    if unc_col in df.columns:
        pivot_unc = (
            df.pivot_table(index="Jahr", columns="Nuklid", values=unc_col, aggfunc="sum")
            .reindex(index=pivot.index, columns=pivot.columns)
        )
    else:
        pivot_unc = pd.DataFrame(0.0, index=pivot.index, columns=pivot.columns)

    palette = px.colors.qualitative.Bold + px.colors.qualitative.Vivid
    fig = go.Figure()
    for i, nuc in enumerate(pivot.columns):
        color = palette[i % len(palette)]
        y = pivot[nuc].to_numpy(dtype=float)
        u = pivot_unc[nuc].to_numpy(dtype=float)
        # Banda de incertidumbre (sólo donde y>0 — evita renderizar para nucleidos
        # ausentes en ciertos años).
        mask = np.isfinite(y)
        x = pivot.index.to_numpy(dtype=float)[mask]
        y_m = y[mask]
        u_m = np.where(np.isfinite(u[mask]), u[mask], 0.0)
        if y_m.size == 0:
            continue
        upper = y_m + u_m
        lower = np.clip(y_m - u_m, 0.0, None)
        fig.add_trace(
            go.Scatter(
                x=np.concatenate([x, x[::-1]]),
                y=np.concatenate([upper, lower[::-1]]),
                fill="toself",
                fillcolor=color,
                line=dict(width=0),
                opacity=0.18,
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x,
                y=y_m,
                mode="lines+markers",
                name=nuc,
                line=dict(color=color, width=1.8),
                marker=dict(size=5),
                hovertemplate=f"{nuc}<br>t=%{{x}} a<br>{value_col}=%{{y:.4f}}<extra></extra>",
            )
        )

    ylab = "Anteil im Nuklidvektor [-]" if metric == "nv" else "Anteil-Summenregel [-]"
    fig.update_layout(
        title=title,
        xaxis_title="Zeit [a]",
        yaxis_title=ylab,
        template="plotly_white",
        height=520,
        legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02),
        margin=dict(l=60, r=160, t=50, b=50),
        hovermode="x unified",
    )
    if log_y:
        fig.update_yaxes(type="log", exponentformat="power")
    else:
        fig.update_yaxes(range=[0, 1.05], tickformat=".0%")
    return fig


def year_bar(df: pd.DataFrame, year: int, *, title: str = "") -> go.Figure:
    """Barra horizontal de la composición NV + barra de la regla del 10% para un año específico.
    Útil para inspeccionar un año puntual."""
    df = normalize_result_csv(df)
    sub = df[df["Jahr"] == year].sort_values("AnteilNV", ascending=True)
    if sub.empty:
        return go.Figure().update_layout(title=f"Sin datos para el año {year}")
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=sub["Nuklid"],
            x=sub["AnteilNV"],
            error_x=dict(
                type="data",
                array=sub.get("UnsNV", pd.Series(0, index=sub.index)).fillna(0).to_numpy(),
                visible=True,
            ),
            orientation="h",
            name="Anteil-NV",
            marker_color="#1f77b4",
            hovertemplate="%{y}<br>Anteil-NV=%{x:.4f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=sub["Nuklid"],
            x=sub["AnteilSummenregel"],
            error_x=dict(
                type="data",
                array=sub.get("UnsSummenregel", pd.Series(0, index=sub.index)).fillna(0).to_numpy(),
                visible=True,
            ),
            orientation="h",
            name="Anteil-Summenregel",
            marker_color="#ff7f0e",
            hovertemplate="%{y}<br>Anteil-SR=%{x:.4f}<extra></extra>",
        )
    )
    fig.update_layout(
        title=title or f"Año {year}",
        xaxis_title="Fracción [-]",
        yaxis_title="",
        barmode="group",
        template="plotly_white",
        height=max(360, 28 * len(sub) + 120),
        margin=dict(l=80, r=20, t=60, b=50),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig.update_xaxes(range=[0, 1.05], tickformat=".0%")
    return fig
