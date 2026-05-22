"""UI Streamlit del Nuclide Vector calculator.

Ejecutar local:
    uv run streamlit run streamlit_app.py

Empaquetado (.exe):
    .\\build_exe.ps1
"""
from __future__ import annotations

import io
import logging
import traceback

import pandas as pd
import streamlit as st

from app.algorithm import (
    align_sample_to_db,
    correct_to_extraction_date,
    project_specific_activity,
    run_algorithm,
    sum_rule_fractions,
)
from app.export import (
    RESULT_COLUMNS,
    dataframe_to_csv_bytes,
    derive_filename,
    output_to_dataframe,
)
from app.io_csv import read_nuclide_db, read_sample
from app.models import AlgorithmParams
from app.plots import (
    fraction_lines,
    ku_vs_time,
    normalize_result_csv,
    nv_stacked_area,
    specific_activity_vs_time,
    sum_rule_vs_time,
    year_bar,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nuclide_vector_app")


st.set_page_config(
    page_title="Nuclide Vector — PSI West",
    page_icon="⚛️",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": "Nuclide Vector — Port portable de `Auswertung_NV_PSI_West.m` (F. A. Geser, PSI/OFLD-U06).",
        "Get help": None,
        "Report a bug": None,
    },
)

# Hide cloud-oriented chrome (Deploy button, running/connecting status, header
# menu, footer "Made with Streamlit"). Necesario para que el .exe portable se
# vea como una app nativa y no como un dashboard de Streamlit Cloud.
st.markdown(
    """
    <style>
        /* Deploy button (top-right) */
        .stDeployButton { display: none !important; }
        button[data-testid="stBaseButton-header"] { display: none !important; }

        /* Running/Connecting status indicator (top-right, justo a la izquierda del Deploy) */
        [data-testid="stStatusWidget"] { display: none !important; }

        /* Header bar entero (también esconde el hamburguesa que toolbarMode=viewer ya minimiza) */
        header[data-testid="stHeader"] { background: transparent !important; }
        header[data-testid="stHeader"] [data-testid="stToolbar"] { display: none !important; }

        /* Footer "Made with Streamlit" + watermark */
        footer { visibility: hidden !important; }
        [data-testid="stDecoration"] { display: none !important; }

        /* Bordes / paddings más ajustados para look nativo */
        .block-container { padding-top: 1.5rem !important; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- Sidebar: inputs ----------
with st.sidebar:
    st.title("⚛️ Nuclide Vector")
    st.caption("Port portable de `Auswertung_NV_PSI_West.m`")

    st.divider()
    st.subheader("1. Base de datos de nucleidos")
    db_file = st.file_uploader(
        "Nuklide_LNC.csv",
        type=["csv"],
        help="6 columnas: Nuklid, HWZ [a], Unc. [a], LL [Bq/g], LNC, No_LNC",
        key="db_upload",
    )

    st.subheader("2. Muestras")
    sample_files = st.file_uploader(
        "Probe_*.csv (uno o más)",
        type=["csv"],
        accept_multiple_files=True,
        help="7 columnas: Nuklid, Datum Messung, Datum Probennahme, Aktivität, "
        "Unsicherheit, Masse, Masse-Unsicherheit",
        key="sample_upload",
    )

    st.subheader("3. Parámetros")
    years = st.slider("y — años a evaluar", min_value=1, max_value=100, value=30)
    use_lnc = st.toggle("Usar factores LNC", value=True, help="lnc=1 → columna LNC; lnc=0 → No_LNC")
    cutoff_minutes = st.slider(
        "Cutoff HWZ [min]",
        min_value=1,
        max_value=240,
        value=30,
        help="Nucleidos con vida media menor a este valor se anulan (A=0)",
    )
    limit_10pct = st.slider(
        "Tolerancia regla del 10% (LIM)",
        min_value=0.5,
        max_value=0.99,
        value=0.9,
        step=0.01,
        help="Suma acumulada hasta superar este valor",
    )

    st.subheader("4. Naming (opcional)")
    source = st.text_input("Source", value="", placeholder="e.g. Messungen")
    material = st.text_input("Material", value="", placeholder="e.g. Edelstahl")
    area = st.text_input("Areal", value="", placeholder="e.g. TM_2018")

    st.divider()
    calc_btn = st.button("🧮 Calcular", type="primary", use_container_width=True)


# ---------- Main ----------
st.title("Cálculo del Nuclide Vector")
st.caption(
    "Lee una base de datos de nucleidos + N muestras, corrige actividades por "
    "decaimiento, proyecta a `y` años, aplica regla del 10% sobre la muestra envolvente "
    "y exporta el CSV resultado año por año."
)


def _do_compute():
    """Ejecuta el pipeline y guarda resultados en session_state."""
    if db_file is None:
        st.error("Falta la base de datos `Nuklide_LNC.csv` en el sidebar.")
        return
    if not sample_files:
        st.error("Falta al menos un CSV de muestra en el sidebar.")
        return

    params = AlgorithmParams(
        years=int(years),
        use_lnc=bool(use_lnc),
        cutoff_minutes=float(cutoff_minutes),
        limit_10pct=float(limit_10pct),
    )

    try:
        with st.spinner("Leyendo base de datos..."):
            db = read_nuclide_db(db_file.getvalue())
            log.info("DB cargada: %d nucleidos", len(db.names))
    except Exception as err:
        st.error(f"Error leyendo la base de datos:\n```\n{err}\n```")
        log.error("read_nuclide_db failed:\n%s", traceback.format_exc())
        return

    try:
        with st.spinner(f"Leyendo {len(sample_files)} muestras..."):
            samples = []
            for uf in sample_files:
                samples.append(read_sample(uf.getvalue(), filename=uf.name))
            log.info(
                "Muestras cargadas: %s",
                [(s.filename, len(s.nuclides)) for s in samples],
            )
    except Exception as err:
        st.error(f"Error leyendo muestras:\n```\n{err}\n```")
        log.error("read_sample failed:\n%s", traceback.format_exc())
        return

    try:
        with st.spinner("Calculando..."):
            output = run_algorithm(samples, db, params)
            log.info("Algoritmo OK: %d años computados", len(output.year_results))
    except Exception as err:
        st.error(f"Error en el cálculo:\n```\n{err}\n```")
        log.error("run_algorithm failed:\n%s", traceback.format_exc())
        return

    st.session_state["output"] = output
    st.session_state["params"] = params
    st.session_state["db"] = db
    st.session_state["samples"] = samples
    st.session_state["naming"] = (source, material, area)


if calc_btn:
    _do_compute()


output = st.session_state.get("output")
if output is None:
    st.info(
        "👈 Cargá la base de datos, las muestras y presioná **Calcular**.\n\n"
        "**Formato esperado:**\n"
        "- DB: `Nuklid, HWZ [a], Unc. [a], LL [Bq/g], LNC, No_LNC` (encoding UTF-8, separador `,`)\n"
        "- Muestras: `Nuklid, Datum Messung, Datum Probennahme, Aktivität, Unsicherheit, "
        "Masse, Masse-Unsicherheit` (la masa va en la última fila)"
    )
    st.stop()

# ---------- Resultados ----------
params: AlgorithmParams = st.session_state["params"]
samples = st.session_state["samples"]
db = st.session_state["db"]
source, material, area = st.session_state["naming"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Muestras", len(samples))
c2.metric("Años calculados", len(output.year_results))
c3.metric("Modo", "LNC" if params.use_lnc else "Sin LNC")
c4.metric(
    "Envolvente t=0",
    output.year_results[0].enveloping_sample if output.year_results else "—",
)

# Warnings por muestra
diag_with_missing = [d for d in output.diagnostics if d["missing_in_db"]]
if diag_with_missing:
    with st.expander(f"⚠️ Nucleidos no encontrados en la DB ({len(diag_with_missing)} muestras)", expanded=False):
        for d in diag_with_missing:
            st.write(f"**{d['filename']}**: {', '.join(d['missing_in_db'])}")

tab_ku, tab_result, tab_evolution, tab_at, tab_r10, tab_diag = st.tabs(
    [
        "📈 KU vs tiempo",
        "📋 Resultado",
        "📊 Evolución temporal",
        "📉 Actividad At",
        "🎯 Regla del 10%",
        "🔧 Diagnóstico",
    ]
)

with tab_ku:
    st.plotly_chart(ku_vs_time(output, use_lnc=params.use_lnc), use_container_width=True)
    st.caption(
        f"Figura de mérito **{'KU' if params.use_lnc else 'SR'}** por muestra, en escala log. "
        "El máximo en cada año define la muestra envolvente para esa fila del CSV resultado."
    )

with tab_result:
    df = output_to_dataframe(output)
    st.write(f"**{len(df)} filas** · descargá el CSV final ↓")

    csv_bytes = dataframe_to_csv_bytes(df)
    filename = derive_filename(params, source=source, material=material, area=area)
    st.download_button(
        "⬇️ Descargar CSV resultado",
        data=csv_bytes,
        file_name=filename,
        mime="text/csv",
        type="primary",
        use_container_width=False,
    )

    # Filtro por año
    years_avail = sorted(df["Jahr"].unique().tolist())
    sel_year = st.selectbox("Filtrar por año:", options=["(todos)"] + years_avail, index=0)
    if sel_year != "(todos)":
        df_view = df[df["Jahr"] == sel_year]
    else:
        df_view = df
    st.dataframe(df_view, use_container_width=True, hide_index=True)

with tab_evolution:
    st.markdown(
        "Visualización año por año del **vector de nucleidos** y la **regla de la suma** "
        "tras aplicar la regla del 10%. Por default se muestra el resultado del cálculo "
        "actual — opcionalmente podés cargar un CSV externo (e.g. output de MATLAB) "
        "para compararlo o visualizarlo solo."
    )

    use_external = st.toggle(
        "Cargar CSV resultado externo (para visualizar sin recalcular)",
        value=False,
        help="Acepta el formato MATLAB (Anteil-Summenregel, Anteil-NV) o el formato interno.",
    )
    if use_external:
        ext_upload = st.file_uploader(
            "Subí el CSV resultado",
            type=["csv"],
            key="external_result_upload",
        )
        if ext_upload is None:
            st.info("Esperando archivo…")
            st.stop()
        # Tolerar el header con guiones + línea en blanco del MATLAB
        raw = ext_upload.getvalue().decode("utf-8", errors="replace")
        try:
            df_plot = pd.read_csv(io.StringIO(raw), skip_blank_lines=True)
        except Exception as err:
            st.error(f"No se pudo leer el CSV externo:\n```\n{err}\n```")
            st.stop()
        df_plot = normalize_result_csv(df_plot)
        st.caption(f"Cargado: **{ext_upload.name}** · {len(df_plot)} filas")
    else:
        df_plot = output_to_dataframe(output)

    if df_plot.empty:
        st.warning("El CSV resultado está vacío.")
        st.stop()

    # Plot 1 — Stacked area del NV año por año
    st.subheader("Composición del Nuclide Vector (Anteil-NV)")
    st.plotly_chart(
        nv_stacked_area(df_plot, title="Fracción de cada nucleido en el NV vs tiempo"),
        use_container_width=True,
    )
    st.caption(
        "Stacked area: cada banda es un nucleido. La suma por año = 100% (los nucleidos "
        "ausentes en algunos años fueron filtrados por la regla del 10%)."
    )

    # Plot 2 — Líneas por nucleido
    st.subheader("Evolución temporal por nucleido")
    col_m, col_log = st.columns([3, 1])
    with col_m:
        metric_choice = st.radio(
            "Métrica:",
            options=[
                ("nv", "Anteil-NV (fracción en el vector)"),
                ("sum_rule", "Anteil-Summenregel (regla del 10%)"),
            ],
            format_func=lambda x: x[1],
            horizontal=True,
            key="evolution_metric",
        )
    with col_log:
        log_y = st.toggle("Eje Y log", value=False, key="evolution_log")

    metric_key = metric_choice[0]
    st.plotly_chart(
        fraction_lines(
            df_plot,
            metric=metric_key,
            title=f"{'Anteil-NV' if metric_key == 'nv' else 'Anteil-Summenregel'} por nucleido",
            log_y=log_y,
        ),
        use_container_width=True,
    )
    st.caption("Banda de incertidumbre ±σ por nucleido. Click en la leyenda para aislar trazas.")

    # Plot 3 — Año puntual (barras)
    st.subheader("Detalle por año")
    df_plot_years = (
        df_plot["Jahr"].dropna().astype(int).unique().tolist()
        if "Jahr" in df_plot.columns
        else []
    )
    if df_plot_years:
        df_plot_years.sort()
        sel_y = st.slider(
            "Año:",
            min_value=int(min(df_plot_years)),
            max_value=int(max(df_plot_years)),
            value=int(df_plot_years[0]),
            step=1,
        )
        st.plotly_chart(
            year_bar(df_plot, year=sel_y, title=f"Composición en t = {sel_y} a"),
            use_container_width=True,
        )

with tab_at:
    # Mostrar At de la muestra envolvente en t=0 (o la primera)
    env_t0 = output.year_results[0].enveloping_sample if output.year_results else samples[0].filename
    sel_sample = st.selectbox(
        "Muestra:",
        options=output.sample_filenames,
        index=output.sample_filenames.index(env_t0) if env_t0 in output.sample_filenames else 0,
    )
    k = output.sample_filenames.index(sel_sample)
    sample = samples[k]
    # Recalcular at/sat para el plot — barato comparado al algoritmo completo
    hwz, hwz_unc, ll, lnc, _missing = align_sample_to_db(sample, db, use_lnc=params.use_lnc)
    a = sample.activity.copy()
    sa = sample.activity_unc.copy()
    cutoff_y = params.cutoff_minutes / 60.0 / 24.0 / 365.25
    a[hwz < cutoff_y] = 0.0
    a0, a0u = correct_to_extraction_date(a, sa, hwz, hwz_unc, sample.delta_years)
    at_k, sat_k = project_specific_activity(
        a0, a0u, hwz, hwz_unc, sample.mass, sample.mass_unc, output.time_axis
    )
    st.plotly_chart(
        specific_activity_vs_time(
            at_k, sat_k, sample.nuclides, output.time_axis, title=f"At(t) — {sel_sample}"
        ),
        use_container_width=True,
    )

with tab_r10:
    sel_sample_r = st.selectbox(
        "Muestra:",
        options=output.sample_filenames,
        index=output.sample_filenames.index(env_t0) if env_t0 in output.sample_filenames else 0,
        key="r10_sample",
    )
    k = output.sample_filenames.index(sel_sample_r)
    sample = samples[k]
    hwz, hwz_unc, ll, _lnc, _miss = align_sample_to_db(sample, db, use_lnc=params.use_lnc)
    a = sample.activity.copy()
    sa = sample.activity_unc.copy()
    cutoff_y = params.cutoff_minutes / 60.0 / 24.0 / 365.25
    a[hwz < cutoff_y] = 0.0
    a0, a0u = correct_to_extraction_date(a, sa, hwz, hwz_unc, sample.delta_years)
    at_k, sat_k = project_specific_activity(
        a0, a0u, hwz, hwz_unc, sample.mass, sample.mass_unc, output.time_axis
    )
    r10_k, _sr10_k = sum_rule_fractions(at_k, sat_k, ll)
    st.plotly_chart(
        sum_rule_vs_time(r10_k, sample.nuclides, output.time_axis, title=f"R10(t) — {sel_sample_r}"),
        use_container_width=True,
    )

with tab_diag:
    st.subheader("Por muestra")
    diag_df = pd.DataFrame(
        [
            {
                "Muestra": d["filename"],
                "# nucleidos": d["n_nuclides"],
                "Masa [g]": f"{d['mass_g']:.4f}",
                "ΔT [a]": f"{d['delta_years']:.4f}",
                "Faltantes en DB": ", ".join(d["missing_in_db"]) if d["missing_in_db"] else "—",
                "Anulados por cutoff": ", ".join(d["cutoff_dropped"]) if d["cutoff_dropped"] else "—",
            }
            for d in output.diagnostics
        ]
    )
    st.dataframe(diag_df, use_container_width=True, hide_index=True)

    st.subheader("Muestra envolvente por año")
    env_df = pd.DataFrame(
        [
            {"Año": yr.year, "Envolvente": yr.enveloping_sample, "# nucleidos NV": len(yr.nuclides)}
            for yr in output.year_results
        ]
    )
    st.dataframe(env_df, use_container_width=True, hide_index=True)


# Footer
st.divider()
st.caption(
    "Implementación basada en `Auswertung_NV_PSI_West.m` — F. A. Geser, PSI/OFLD-U06. "
    "Cualquier discrepancia numérica vs el script MATLAB original es un bug; "
    "reportar con CSVs de input + output de referencia."
)
