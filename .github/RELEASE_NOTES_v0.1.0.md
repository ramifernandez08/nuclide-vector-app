## Nuclide Vector App — Initial portable release

Calculadora portable en Python del **vector de nucleidos** para placas metálicas irradiadas. Aplica la regla del 10% sobre la muestra envolvente (la de mayor figura de mérito `KU`) año por año, corrigiendo decaimiento radiactivo y propagando incertidumbres. Implementación a partir de un script MATLAB de origen.

### Cómo usar

1. **Bajá `NuclideVectorApp.exe`** del asset acá abajo (~110 MB, un solo archivo).
2. **Doble-click**.
3. Esperá 8-15 segundos la primera vez — se autoextrae a `%TEMP%`.
4. Se abre el browser solo en `http://localhost:8501`.
5. Cargá los CSVs (base de datos de nucleidos + muestras), ajustá parámetros, presioná **Calcular**, descargá el CSV resultado.

**No requiere Python ni nada instalado.** Portable: copialo a USB, OneDrive, o mandalo por mail.

### Features

- Lee CSVs con auto-detección de separador (`,`/`;`/tab), decimal (`.`/`,`), encoding (UTF-8/cp1252/Latin-1), fechas (ISO, alemán DD.MM.YYYY, Excel serial).
- Cálculo vectorizado completo del decaimiento radiactivo + propagación de incertidumbre (k=1) sobre vida media, masa y actividad.
- Aplica la regla del 10% sobre la muestra envolvente (max KU) año por año.
- UI con 6 tabs: KU vs tiempo, Resultado, Evolución temporal, Actividad At, Regla del 10%, Diagnóstico.
- Visualizaciones interactivas (Plotly) del output: stacked area de la composición del NV, líneas con bandas de incertidumbre por nucleido, barras por año puntual.
- Acepta el formato MATLAB del script de origen (`Anteil-Summenregel`, `Anteil-NV`) tanto para lectura como para escritura del CSV resultado.

### Compilar desde fuente

```powershell
git clone https://github.com/ramifernandez08/nuclide-vector-app
cd nuclide-vector-app
# Instalar uv una vez: winget install astral-sh.uv
.\build.bat
```

Output: `dist\NuclideVectorApp.exe`

### Estructura de CSV de entrada

Ver [README.md](https://github.com/ramifernandez08/nuclide-vector-app/blob/main/README.md) para los detalles. La app es tolerante a varios formatos, pero los mínimos son:

- **Base de datos** (`Nuklide_LNC.csv`): 6 columnas `Nuklid, HWZ [a], Unc. [a], LL [Bq/g], LNC, No_LNC`.
- **Muestras** (`Probe_*.csv`): 7 columnas `Nuklid, Datum Entnahme, Datum Messung, Aktivität, Unsicherheit, Masse, Masse-Unsicherheit`.

### Debug

Si el `.exe` no arranca, el log está en `%TEMP%\NuclideVectorApp.log`.

### Algoritmo

Implementación bit-exact a partir del script MATLAB de origen (a la espera de validación con sample + output MATLAB del mismo run). Ver [docs/algorithm.md](https://github.com/ramifernandez08/nuclide-vector-app/blob/main/docs/algorithm.md) para las fórmulas LaTeX.

---

🤖 Generated with [Claude Code](https://claude.com/claude-code)
