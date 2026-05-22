# Nuclide Vector App

Port portable a Python del script MATLAB `Auswertung_NV_PSI_West.m` (F. A.
Geser, PSI/OFLD-U06). Calcula el **vector de nucleidos** para placas
irradiadas en el PSI West del HIPA aplicando la regla del 10% (ENSI B04)
sobre la muestra envolvente.

## ¿Qué hace?

1. Lee una **base de datos de nucleidos** (`Nuklide_LNC.csv`) con vida
   media, incertidumbre, límite de liberación `LL` y factor `LNC`.
2. Lee **N archivos de muestras** (uno por placa) con actividades medidas,
   incertidumbres, fechas de medición/extracción y masa.
3. Por cada muestra:
   - Anula nucleidos con `HWZ < cutoff` (default 30 min).
   - Corrige actividad a la fecha de extracción (decaimiento).
   - Proyecta actividad específica (Bq/g) a `y` años (default 30).
   - Calcula `KU(t)` — figura de mérito con o sin factor LNC.
4. Por cada año `t`:
   - Elige la **muestra envolvente** = `argmax_k KU(t, k)`.
   - Calcula `R10` (fracciones de la regla de la suma) sobre esa muestra.
   - Aplica la **regla del 10%**: suma acumulada ordenada hasta superar
     `LIM = 0.9`.
   - Calcula la fracción de cada nucleido en el `NV` y su incertidumbre.
5. Exporta un **CSV resultado** con columnas
   `Nuklid, Jahr, Probe, AnteilSummenregel, UnsSummenregel, AnteilNV, UnsNV`.

## Instalación y uso

### Opción A — Distribución portable (`.exe`)

1. Descargá `NuclideVectorApp.exe` (un solo archivo, ~200 MB).
2. Doble-click.
3. Esperá 8-15 segundos la primera vez (se autoextrae a `%TEMP%`).
4. El browser default abre solo en `http://localhost:8501`.
5. Cargá los CSVs, ajustá parámetros, presioná **Calcular**, descargá el CSV.

**No requiere** tener Python ni nada más instalado. Es portable: copialo a
una USB, OneDrive o mandalo por mail.

### Opción B — Dev (requiere Python 3.11 + `uv`)

```powershell
git clone <repo>
cd nuclide-vector-app
uv sync
uv run streamlit run streamlit_app.py
```

Abre `http://localhost:8501`.

### Opción C — Generar el `.exe` desde fuente

**Modo fácil (doble-click):**
1. Asegurate de tener [uv](https://docs.astral.sh/uv/getting-started/installation/) instalado (`winget install --id=astral-sh.uv`).
2. Doble-click `build.bat` en la raíz del proyecto.
3. Espera 5-10 minutos (la primera vez baja ~200 MB de deps).
4. Output: `dist\NuclideVectorApp.exe` — un solo archivo listo para distribuir.

**Modo PowerShell (equivalente):**
```powershell
uv sync --dev
.\build_exe.ps1
```

## Estructura de los CSV de entrada

### `Nuklide_LNC.csv` (base de datos)

```csv
Nuklid,HWZ [a],Unc. [a],LL [Bq/g],LNC,No_LNC
Co60,5.27E+00,1.00E-03,1.00E+00,0.117,1
Cs137,3.01E+01,5.00E-02,5.00E-01,0.0769,1
...
```

- Separador: `,` · decimal: `.` · header 1 línea.
- Nombres de nucleidos sin guión (`Co60`, no `Co-60`) — la app igual
  acepta y normaliza ambos formatos.

### Muestras (`Probe_*.csv`)

7 columnas con header de 1 línea:

| Col | Contenido |
|-----|-----------|
| 1   | Nuklid |
| 2   | Datum Messung (fecha de medición) |
| 3   | Datum Probennahme (fecha de extracción) |
| 4   | Aktivität [Bq] |
| 5   | Unsicherheit [Bq] (k=1) |
| 6   | Masse [g] (en la última fila o en todas) |
| 7   | Masse-Unsicherheit [g] (k=1) |

El parser auto-detecta:
- Separador (`,` `;` `\t` `|`)
- Decimal (`.` o `,`)
- Encoding (`utf-8`, `cp1252`, `latin-1`)
- Fechas (ISO `YYYY-MM-DD`, alemán `DD.MM.YYYY`, Excel serial number)

## Parámetros

| Param | Default | Significado |
|-------|---------|-------------|
| `y` | 30 | Horizonte temporal en años (`t = 0..y`) |
| `use_lnc` | `True` | Usa columna `LNC`. Si `False`, usa `No_LNC` y `KU = Σ(At/LL)` |
| `cutoff` | 30 min | Nucleidos con `HWZ < cutoff` → actividad = 0 |
| `LIM` | 0.9 | Tolerancia de la regla del 10% (suma acumulada) |

## Validación

```powershell
uv run pytest
```

Tests cubren:
- Parser CSV (separadores, encodings, formatos de fecha, normalización de nucleidos).
- Núcleo numérico (decay, propagación de incertidumbre, NV, KU, R10, regla del 10%).
- Pipeline end-to-end con DB real + sample sintético.
- **Bit-exact vs MATLAB**: skip automático si no hay `tests/fixtures/samples/*.csv`
  + `tests/fixtures/expected_result.csv`. Pegalos para activar.

## Algoritmo — detalles

Ver [`docs/algorithm.md`](docs/algorithm.md) para las fórmulas LaTeX y la
correspondencia línea-a-línea con el `.m` original.

## Licencia

Algoritmo basado en `Auswertung_NV_PSI_West.m` — Federico A. Geser, Paul
Scherrer Institut. Port a Python para uso interno del proyecto. Usar bajo
los mismos términos del original.
