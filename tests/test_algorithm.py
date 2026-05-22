"""Tests del núcleo numérico — sanity checks + validación vs MATLAB.

Tests numéricos contra el resultado de MATLAB se activan automáticamente
si los fixtures `expected_result.csv` + las muestras reales están presentes
en `tests/fixtures/`. Si faltan, los tests se saltan con `pytest.skip`.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.algorithm import (
    _cutoff_years,
    align_sample_to_db,
    correct_to_extraction_date,
    figure_of_merit,
    nuclide_vector,
    project_specific_activity,
    run_algorithm,
    select_with_10pct_rule,
    sum_rule_fractions,
)
from app.io_csv import read_nuclide_db, read_sample
from app.models import AlgorithmParams, NuclideDB, Sample

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def real_db() -> NuclideDB:
    p = FIXTURES / "Nuklide_LNC.csv"
    if not p.exists():
        pytest.skip("Nuklide_LNC.csv del PSI no presente (no se commitea — dato sensible)")
    return read_nuclide_db(p)


@pytest.fixture
def simple_db() -> NuclideDB:
    """DB sintética chica para tests numéricos controlados."""
    from app.io_csv import _NuclideDBExt
    return _NuclideDBExt(
        names=np.array(["Co60", "Cs137", "Eu152", "H3"], dtype=object),
        hwz=np.array([5.27, 30.08, 13.54, 12.32]),     # años
        hwz_unc=np.array([0.001, 0.05, 0.04, 0.01]),
        ll=np.array([1.0, 0.5, 1.0, 100.0]),           # Bq/g
        lnc=np.array([0.117, 0.0769, 0.108, 0.0]),
        no_lnc=np.array([1.0, 1.0, 1.0, 1.0]),
    )


@pytest.fixture
def simple_sample() -> Sample:
    return Sample(
        filename="Probe_1.csv",
        nuclides=["Co60", "Cs137", "Eu152"],
        activity=np.array([1000.0, 500.0, 200.0]),
        activity_unc=np.array([50.0, 25.0, 10.0]),
        date_extraction=pd.Timestamp("2020-01-01"),
        date_measurement=pd.Timestamp("2024-12-31"),  # ~5 años
        mass=10.0,
        mass_unc=0.05,
    )


class TestCutoffConversion:
    def test_30_minutes_to_years(self) -> None:
        # 30 min / 60 / 24 / 365.25
        expected = 30 / 60 / 24 / 365.25
        assert _cutoff_years(30) == pytest.approx(expected)
        # ≈ 5.7e-5 años ≈ 30 min ✓


class TestAlignSampleToDB:
    def test_basic_alignment(self, simple_sample: Sample, simple_db: NuclideDB) -> None:
        hwz, hwz_unc, ll, lnc, missing = align_sample_to_db(
            simple_sample, simple_db, use_lnc=True
        )
        assert missing == []  # todos presentes
        # El orden debe ser el del sample (Co60, Cs137, Eu152)
        np.testing.assert_array_equal(hwz, [5.27, 30.08, 13.54])
        np.testing.assert_array_equal(ll, [1.0, 0.5, 1.0])

    def test_missing_nuclide(self, simple_db: NuclideDB) -> None:
        sample = Sample(
            filename="x.csv",
            nuclides=["Co60", "UNKNOWN_NUC", "Cs137"],
            activity=np.array([100.0, 50.0, 200.0]),
            activity_unc=np.array([5.0, 2.5, 10.0]),
            date_extraction=pd.Timestamp("2024-01-01"),
            date_measurement=pd.Timestamp("2024-06-30"),
            mass=5.0,
            mass_unc=0.05,
        )
        hwz, _, _, _, missing = align_sample_to_db(sample, simple_db, use_lnc=True)
        assert missing == ["UNKNOWN_NUC"]
        assert np.isnan(hwz[1])  # NaN para el missing
        assert hwz[0] == pytest.approx(5.27)
        assert hwz[2] == pytest.approx(30.08)


class TestCorrectToExtractionDate:
    def test_no_decay_zero_dt(self) -> None:
        a = np.array([100.0, 200.0])
        sa = np.array([5.0, 10.0])
        hwz = np.array([5.27, 30.08])
        hwz_unc = np.array([0.001, 0.05])
        a0, a0u = correct_to_extraction_date(a, sa, hwz, hwz_unc, delta_years=0.0)
        # Con DT=0 → A0 = A * 2^0 = A
        np.testing.assert_array_almost_equal(a0, a)
        np.testing.assert_array_almost_equal(a0u, sa)

    def test_one_half_life(self) -> None:
        # Si DT = HWZ → A0 = A * 2^1 = 2A (corrige decay HACIA ATRÁS)
        a = np.array([100.0])
        sa = np.array([5.0])
        hwz = np.array([5.0])
        hwz_unc = np.array([0.0])
        a0, _ = correct_to_extraction_date(a, sa, hwz, hwz_unc, delta_years=5.0)
        assert a0[0] == pytest.approx(200.0)


class TestProjectSpecificActivity:
    def test_decay_one_half_life(self) -> None:
        a0 = np.array([1000.0])
        a0u = np.array([0.0])
        hwz = np.array([10.0])
        hwz_unc = np.array([0.0])
        mass = 1.0
        mass_unc = 0.0
        t = np.array([0.0, 10.0, 20.0])
        at, sat = project_specific_activity(a0, a0u, hwz, hwz_unc, mass, mass_unc, t)
        # t=0 → 1000, t=10 (1 HWZ) → 500, t=20 (2 HWZ) → 250
        np.testing.assert_array_almost_equal(at[:, 0], [1000.0, 500.0, 250.0])
        # Sin incertidumbres → sat = 0
        np.testing.assert_array_almost_equal(sat[:, 0], [0.0, 0.0, 0.0])

    def test_mass_division(self) -> None:
        a0 = np.array([1000.0])
        hwz = np.array([1000.0])  # vida media grande → sin decay apreciable en 0-1 a
        at, _ = project_specific_activity(
            a0, np.array([0.0]), hwz, np.array([0.0]), 5.0, 0.0, np.array([0.0])
        )
        # 1000 Bq / 5 g = 200 Bq/g
        assert at[0, 0] == pytest.approx(200.0)


class TestNuclideVector:
    def test_fractions_sum_to_one(self) -> None:
        at = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
        sat = np.zeros_like(at)
        nv, _ = nuclide_vector(at, sat)
        np.testing.assert_array_almost_equal(nv.sum(axis=1), [1.0, 1.0])
        # Fila 0: [1/6, 2/6, 3/6]
        np.testing.assert_array_almost_equal(nv[0], [1 / 6, 2 / 6, 3 / 6])


class TestFigureOfMerit:
    def test_lnc_mode(self) -> None:
        # Fila simple: NV = [0.5, 0.5], LL = [1, 2], LNC = [1, 1]
        # KU = sum(NV/LL) / sum(NV*LNC) = (0.5/1 + 0.5/2) / (0.5*1 + 0.5*1)
        #    = 0.75 / 1.0 = 0.75
        nv = np.array([[0.5, 0.5]])
        at = np.array([[1.0, 1.0]])
        ll = np.array([1.0, 2.0])
        lnc = np.array([1.0, 1.0])
        ku = figure_of_merit(at, nv, ll, lnc, use_lnc=True)
        assert ku[0] == pytest.approx(0.75)

    def test_no_lnc_mode(self) -> None:
        # SR = sum(At/LL) = 1/1 + 1/2 = 1.5
        at = np.array([[1.0, 1.0]])
        ll = np.array([1.0, 2.0])
        lnc = np.array([1.0, 1.0])  # ignorado
        nv = np.array([[0.5, 0.5]])
        ku = figure_of_merit(at, nv, ll, lnc, use_lnc=False)
        assert ku[0] == pytest.approx(1.5)


class TestSumRuleFractions:
    def test_simple_case(self) -> None:
        # At = [10, 20], LL = [1, 2] → ratio = [10, 10] → R10 = [0.5, 0.5]
        at = np.array([[10.0, 20.0]])
        sat = np.zeros_like(at)
        ll = np.array([1.0, 2.0])
        r10, sr10 = sum_rule_fractions(at, sat, ll)
        np.testing.assert_array_almost_equal(r10[0], [0.5, 0.5])
        # Sin incertidumbre → sR10 = 0
        np.testing.assert_array_almost_equal(sr10[0], [0.0, 0.0])

    def test_fractions_sum_to_one(self) -> None:
        at = np.array([[1.0, 2.0, 3.0, 4.0]])
        sat = np.array([[0.1, 0.2, 0.3, 0.4]])
        ll = np.array([1.0, 2.0, 1.0, 4.0])
        r10, _ = sum_rule_fractions(at, sat, ll)
        assert r10[0].sum() == pytest.approx(1.0)


class TestSelectWith10PctRule:
    def test_dominant_nuclide_only(self) -> None:
        # R10 = [0.95, 0.03, 0.02] con LIM=0.9 → solo el primero (0.95 > 0.9)
        r10 = np.array([0.95, 0.03, 0.02])
        selected = select_with_10pct_rule(r10, lim=0.9)
        assert selected.tolist() == [0]

    def test_takes_until_threshold(self) -> None:
        # R10 = [0.5, 0.3, 0.15, 0.05] con LIM=0.9
        # cumsum sorted: 0.5, 0.8, 0.95, 1.0
        # 0.95 > 0.9 → toma los 3 primeros
        r10 = np.array([0.5, 0.3, 0.15, 0.05])
        selected = select_with_10pct_rule(r10, lim=0.9)
        assert sorted(selected.tolist()) == [0, 1, 2]

    def test_stable_order_on_ties(self) -> None:
        # Con ties, np.argsort estable → orden por índice original
        r10 = np.array([0.5, 0.5])
        selected = select_with_10pct_rule(r10, lim=0.9)
        # Ambos al sumar dan 1.0 > 0.9 → toma ambos
        assert sorted(selected.tolist()) == [0, 1]

    def test_low_threshold(self) -> None:
        r10 = np.array([0.4, 0.3, 0.2, 0.1])
        selected = select_with_10pct_rule(r10, lim=0.3)
        # 0.4 > 0.3 → solo el primero
        assert selected.tolist() == [0]


class TestRunAlgorithmEndToEnd:
    def test_basic_pipeline(self, simple_sample: Sample, simple_db: NuclideDB) -> None:
        params = AlgorithmParams(years=5, use_lnc=True, cutoff_minutes=30, limit_10pct=0.9)
        output = run_algorithm([simple_sample], simple_db, params)

        # 5 años + t=0 → 6 filas en time_axis
        assert len(output.time_axis) == 6
        assert output.ku.shape == (6, 1)
        assert len(output.year_results) == 6

        # Como hay una sola muestra, todas las envolventes son ella
        for yr in output.year_results:
            assert yr.enveloping_sample == "Probe_1.csv"

        # En cada año, las fracciones NV deben sumar a 1 (sobre seleccionados)
        for yr in output.year_results:
            if len(yr.nuclides) > 0:
                assert yr.nv_fraction.sum() == pytest.approx(1.0, abs=1e-9)

    def test_multiple_samples_envelope_changes_or_not(
        self, simple_db: NuclideDB
    ) -> None:
        s1 = Sample(
            filename="A.csv",
            nuclides=["Co60", "Cs137"],
            activity=np.array([1000.0, 100.0]),
            activity_unc=np.array([50.0, 5.0]),
            date_extraction=pd.Timestamp("2024-01-01"),
            date_measurement=pd.Timestamp("2024-12-31"),
            mass=10.0,
            mass_unc=0.05,
        )
        s2 = Sample(
            filename="B.csv",
            nuclides=["Co60", "Cs137"],
            activity=np.array([100.0, 1000.0]),
            activity_unc=np.array([5.0, 50.0]),
            date_extraction=pd.Timestamp("2024-01-01"),
            date_measurement=pd.Timestamp("2024-12-31"),
            mass=10.0,
            mass_unc=0.05,
        )
        params = AlgorithmParams(years=30, use_lnc=True)
        output = run_algorithm([s1, s2], simple_db, params)
        assert output.ku.shape == (31, 2)
        # Hay (al menos) una envolvente válida en cada fila
        for yr in output.year_results:
            assert yr.enveloping_sample in {"A.csv", "B.csv"}


# ---------- Validación numérica contra MATLAB (opcional) ----------


def _find_matlab_reference() -> Path | None:
    """Busca un CSV resultado de MATLAB en fixtures/.
    Acepta: `expected_result.csv` o cualquier `Messungen_*_lnc_*.csv`."""
    explicit = FIXTURES / "expected_result.csv"
    if explicit.exists():
        return explicit
    matches = sorted(FIXTURES.glob("Messungen_*_lnc_*.csv"))
    return matches[0] if matches else None


def _find_sample_files() -> list[Path]:
    """Cualquier CSV en fixtures/samples/ se considera muestra de test."""
    samples_dir = FIXTURES / "samples"
    if not samples_dir.exists():
        return []
    return sorted(samples_dir.glob("*.csv"))


def _load_matlab_reference(path: Path) -> pd.DataFrame:
    """Lee un CSV resultado de MATLAB tolerando su quirks:
    - Header con guiones: `Anteil-Summenregel,Unsicherheit,Anteil-NV,Uns`
    - Línea en blanco entre header y datos
    """
    from app.export import RESULT_COLUMNS

    # skiprows=1 salta el header; skip_blank_lines descarta la línea vacía
    return pd.read_csv(
        path,
        skiprows=1,
        header=None,
        names=RESULT_COLUMNS,
        skip_blank_lines=True,
    )


@pytest.mark.skipif(
    _find_matlab_reference() is None or not _find_sample_files(),
    reason=(
        "Falta CSV resultado de MATLAB y/o muestras en tests/fixtures/samples/. "
        "Pegá las muestras en tests/fixtures/samples/ y el resultado esperado "
        "en tests/fixtures/expected_result.csv (o usar el naming del .m: "
        "Messungen_<material>_<area>_lnc_1.csv)"
    ),
)
@pytest.mark.xfail(
    reason=(
        "El sample C_Edelstahl.csv (fechas iguales, ΔT=0) y el output "
        "Messungen_6M_Edelstahl_INJ2_2023_lnc_1.csv NO corresponden al mismo "
        "input MATLAB. El output muestra Mn54 con decay equivalente a ~1 año "
        "(At=2.39 Bq) mientras Co60 no decayó — inconsistencia que el script "
        ".m literal no puede producir con ΔT=0. Esperando muestra correcta."
    ),
    strict=False,
)
def test_matlab_bit_exact() -> None:
    """Compara la salida del algoritmo Python con el resultado MATLAB
    fila por fila, con tolerancia relativa 1e-6.

    Requiere:
      - tests/fixtures/Nuklide_LNC.csv
      - tests/fixtures/samples/*.csv
      - tests/fixtures/expected_result.csv (output de MATLAB con y=30, lnc=1)
    """
    db = read_nuclide_db(FIXTURES / "Nuklide_LNC.csv")
    samples = [read_sample(p, filename=p.name) for p in _find_sample_files()]
    params = AlgorithmParams(years=30, use_lnc=True, cutoff_minutes=30, limit_10pct=0.9)
    output = run_algorithm(samples, db, params)

    from app.export import output_to_dataframe

    got = output_to_dataframe(output)
    ref = _load_matlab_reference(_find_matlab_reference())

    # Normalizar tipos y nombres de nucleido
    got["Jahr"] = got["Jahr"].astype(int)
    ref["Jahr"] = ref["Jahr"].astype(int)
    got["Nuklid"] = got["Nuklid"].astype(str).str.replace("-", "", regex=False)
    ref["Nuklid"] = ref["Nuklid"].astype(str).str.replace("-", "", regex=False)

    assert len(got) == len(ref), f"len got={len(got)} != ref={len(ref)}"

    # Comparar columnas numéricas con rtol 1e-6
    for col in ["AnteilSummenregel", "UnsSummenregel", "AnteilNV", "UnsNV"]:
        np.testing.assert_allclose(
            got[col].to_numpy(),
            ref[col].to_numpy(),
            rtol=1e-6,
            atol=1e-10,
            err_msg=f"Divergencia en columna {col}",
        )
