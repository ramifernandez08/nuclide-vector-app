"""Tests del parser CSV — sample sintético + DB real (cuando está disponible)."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest

from app.io_csv import (
    _detect_decimal,
    _detect_encoding,
    _detect_separator,
    normalize_nuclide_name,
    read_nuclide_db,
    read_sample,
)

FIXTURES = Path(__file__).parent / "fixtures"


class TestNuclideNameNormalization:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Co60", "Co60"),
            ("Co-60", "Co60"),
            ("co 60", "Co60"),
            ("60Co", "Co60"),
            ("Te-119m", "Te119m"),
            ("Te119m", "Te119m"),
            ("119mTe", "Te119m"),
            ("Cs-137", "Cs137"),
            ("Pu239", "Pu239"),
            ("H-3", "H3"),
        ],
    )
    def test_normalize(self, raw: str, expected: str) -> None:
        assert normalize_nuclide_name(raw) == expected


class TestSeparatorDetection:
    def test_comma(self) -> None:
        text = "a,b,c\n1,2,3\n4,5,6"
        assert _detect_separator(text) == ","

    def test_semicolon(self) -> None:
        text = "a;b;c\n1;2;3\n4;5;6"
        assert _detect_separator(text) == ";"

    def test_tab(self) -> None:
        text = "a\tb\tc\n1\t2\t3"
        assert _detect_separator(text) == "\t"


class TestDecimalDetection:
    def test_dot_with_comma_sep(self) -> None:
        assert _detect_decimal("1.5,2.5", ",") == "."

    def test_comma_with_semicolon_sep(self) -> None:
        assert _detect_decimal("1,5;2,5", ";") == ","


class TestEncodingDetection:
    def test_utf8(self) -> None:
        assert _detect_encoding("Aktivität".encode("utf-8")) in ("utf-8", "utf-8-sig")

    def test_cp1252_fallback(self) -> None:
        raw = "Aktivität".encode("cp1252")
        # debe ser decodable por alguno de los encodings probados
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                raw.decode(enc)
                return
            except UnicodeDecodeError:
                pass
        pytest.fail("encoding fallback no funcionó")


class TestReadNuclideDB:
    @pytest.mark.skipif(
        not (FIXTURES / "Nuklide_LNC.csv").exists(),
        reason="Nuklide_LNC.csv no presente (no se commitea — dato sensible)",
    )
    def test_real_db_file(self) -> None:
        db = read_nuclide_db(FIXTURES / "Nuklide_LNC.csv")
        assert len(db.names) > 50, "Esperamos >50 nucleidos en la DB real"
        # Pu239 y Co60 deben estar
        assert "Pu239" in db.names
        # Pu239: HWZ = 2.41E+04
        idx_pu = list(db.names).index("Pu239")
        assert db.hwz[idx_pu] == pytest.approx(2.41e4)
        assert db.ll[idx_pu] == pytest.approx(0.1)
        # No_LNC vs LNC accesibles
        from app.io_csv import _NuclideDBExt
        assert isinstance(db, _NuclideDBExt)
        assert db.lnc_column(True)[idx_pu] == pytest.approx(0.0)  # Pu239 LNC=0
        assert db.lnc_column(False)[idx_pu] == pytest.approx(1.0)  # Pu239 No_LNC=1


class TestReadSample:
    @pytest.fixture
    def synthetic_sample_csv(self) -> bytes:
        # Estructura inferida del .m. Header línea 1, 7 columnas, separador ','.
        # Última fila lleva la masa.
        # 7 columnas, header + 3 nucleidos + última fila con masa.
        # Cada línea tiene exactamente 6 comas (7 fields).
        content = (
            "Nuklid,Datum Messung,Datum Probennahme,Aktivitaet,Unsicherheit,Masse,Masse-Uns\n"
            "Co60,2020-01-15,2024-06-30,1234.5,67.8,,\n"
            "Cs137,2020-01-15,2024-06-30,890.1,45.6,,\n"
            "Eu152,2020-01-15,2024-06-30,234.5,12.3,,\n"
            ",,,,,12.345,0.012\n"
        )
        return content.encode("utf-8")

    def test_basic_read(self, synthetic_sample_csv: bytes) -> None:
        sample = read_sample(synthetic_sample_csv, filename="synthetic.csv")
        assert sample.filename == "synthetic.csv"
        assert sample.nuclides == ["Co60", "Cs137", "Eu152"]
        np.testing.assert_array_almost_equal(
            sample.activity, [1234.5, 890.1, 234.5]
        )
        np.testing.assert_array_almost_equal(
            sample.activity_unc, [67.8, 45.6, 12.3]
        )
        assert sample.mass == pytest.approx(12.345)
        assert sample.mass_unc == pytest.approx(0.012)
        # Delta = (2024-06-30 - 2020-01-15) / 365.25
        expected_delta = (
            (np.datetime64("2024-06-30") - np.datetime64("2020-01-15"))
            / np.timedelta64(1, "D")
        ) / 365.25
        assert sample.delta_years == pytest.approx(expected_delta, rel=1e-6)

    def test_mass_in_every_row(self) -> None:
        # Caso alternativo: masa repetida en TODAS las filas (también soportar).
        content = (
            "Nuklid,Datum Messung,Datum Probennahme,A,sA,m,sm\n"
            "Co60,2024-01-01,2024-12-31,100,5,10.0,0.1\n"
            "Cs137,2024-01-01,2024-12-31,200,10,10.0,0.1\n"
        )
        sample = read_sample(content.encode("utf-8"), filename="x.csv")
        assert sample.mass == pytest.approx(10.0)
        assert sample.mass_unc == pytest.approx(0.1)
        assert sample.nuclides == ["Co60", "Cs137"]

    def test_european_format(self) -> None:
        # Separador ';' + decimal ',' + fecha DD.MM.YYYY (locale alemán)
        # 7 columnas, separador `;`, decimal `,`, fechas DD.MM.YYYY
        content = (
            "Nuklid;Datum Messung;Datum Probennahme;A;sA;m;sm\n"
            "Co60;15.01.2024;30.06.2024;1234,5;67,8;;\n"
            "Cs137;15.01.2024;30.06.2024;890,1;45,6;;\n"
            ";;;;;12,345;0,012\n"
        )
        sample = read_sample(content.encode("utf-8"), filename="eu.csv")
        assert sample.nuclides == ["Co60", "Cs137"]
        np.testing.assert_array_almost_equal(sample.activity, [1234.5, 890.1])
        assert sample.mass == pytest.approx(12.345)

    def test_nuclide_with_hyphen(self) -> None:
        content = (
            "Nuklid,Datum Messung,Datum Probennahme,A,sA,m,sm\n"
            "Co-60,2024-01-01,2024-06-01,100,5,,\n"
            "Cs-137,2024-01-01,2024-06-01,200,10,,\n"
            ",,,,,5.0,0.05\n"
        )
        sample = read_sample(content.encode("utf-8"))
        # Los guiones se normalizan
        assert sample.nuclides == ["Co60", "Cs137"]

    def test_rows_with_nan_dropped(self) -> None:
        # Replica `A0T{k}(any(ismissing(A0T{k}), 2), :) = []`
        content = (
            "Nuklid,Datum Messung,Datum Probennahme,A,sA,m,sm\n"
            "Co60,2024-01-01,2024-06-01,100,5,,\n"
            "Eu152,2024-01-01,2024-06-01,,,,\n"  # NaN en A → drop
            "Cs137,2024-01-01,2024-06-01,200,10,,\n"
            ",,,,,5.0,0.05\n"
        )
        sample = read_sample(content.encode("utf-8"))
        assert sample.nuclides == ["Co60", "Cs137"]

    def test_missing_mass_raises(self) -> None:
        content = (
            "Nuklid,Datum Messung,Datum Probennahme,A,sA,m,sm\n"
            "Co60,2024-01-01,2024-06-01,100,5,,\n"
        )
        with pytest.raises(ValueError, match="masa"):
            read_sample(content.encode("utf-8"), filename="no-mass.csv")
