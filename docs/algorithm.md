# Algoritmo — Cálculo del Nuclide Vector

Implementación vectorizada en Python del algoritmo de cálculo del vector
de nucleidos. Las referencias de líneas son al script MATLAB de origen.

## Notación

| Símbolo | Significado | Unidad |
|---------|-------------|--------|
| `t` | tiempo desde la extracción | a (años) |
| `y` | horizonte temporal | a |
| `HWZ_i` | vida media del nucleido `i` | a |
| `σ_HWZ,i` | incertidumbre k=1 de `HWZ_i` | a |
| `A_i` | actividad medida del nucleido `i` | Bq |
| `σ_A,i` | incertidumbre k=1 de `A_i` | Bq |
| `m` | masa de la muestra | g |
| `σ_m` | incertidumbre k=1 de `m` | g |
| `ΔT` | (fecha extracción − fecha medición) | a |
| `LL_i` | release limit del nucleido `i` | Bq/g |
| `LNC_i` | factor LNC del nucleido `i` | adim. |
| `At_i(t)` | actividad específica proyectada | Bq/g |
| `NV_i(t)` | fracción del nucleido `i` en el vector | adim. |
| `KU(t)` | figura de mérito (Konditionierungs-Umfang) | adim. |
| `R10_i(t)` | fracción del nucleido `i` en la regla de la suma | adim. |

## Paso 1 — Cutoff por vida media (líneas 113-114)

Nucleidos con `HWZ < cutoff` (default 30 min = 5.7e-5 a) se eliminan
poniendo `A_i = 0`. Esto evita inestabilidades numéricas porque sus
correcciones por decay generan factores `2^(ΔT / HWZ)` arbitrariamente
grandes.

## Paso 2 — Corrección a la fecha de extracción (líneas 116-128)

$$
A_{0,i} = A_i \cdot 2^{\Delta T / HWZ_i}
$$

$$
\sigma_{A_0,i} = 2^{\Delta T / HWZ_i} \cdot
\sqrt{ \sigma_{A,i}^2 + \frac{\Delta T^2 \cdot A_i^2 \cdot \sigma_{HWZ,i}^2 \cdot \ln^2(2)}{HWZ_i^4} }
$$

Cualquier `NaN` o `inf` resultante se sustituye por `0` (líneas 127-128).

## Paso 3 — Proyección al rango temporal (líneas 130-136)

Para `t ∈ {0, 1, ..., y}`:

$$
At_i(t) = \frac{A_{0,i}}{m} \cdot 2^{-t / HWZ_i}
$$

$$
\sigma_{At,i}(t) = 2^{-t / HWZ_i} \cdot \sqrt{
  \frac{\sigma_{A_0,i}^2}{m^2}
+ \frac{A_{0,i}^2 \cdot \ln^2(2) \cdot \sigma_{HWZ,i}^2 \cdot t^2}{m^2 \cdot HWZ_i^4}
+ \frac{A_{0,i}^2 \cdot \sigma_m^2}{m^4}
}
$$

## Paso 4 — Vector de nucleidos sin filtrar (líneas 139-147)

$$
NV_i(t) = \frac{At_i(t)}{\sum_j At_j(t)}
$$

$$
\sigma_{NV,i}(t) = \sqrt{
  \sigma_{At,i}^2 \cdot \left( \frac{1}{S} - \frac{At_i}{S^2} \right)^2
+ At_i^2 \cdot \frac{\sum_j \sigma_{At,j}^2 - \sigma_{At,i}^2}{S^4}
}
\quad \text{donde } S = \sum_j At_j(t)
$$

## Paso 5 — Figura de mérito KU (líneas 149-158)

Con factor LNC (`use_lnc = True`):

$$
KU(t) = \frac{ \sum_i NV_i(t) / LL_i }{ \sum_i NV_i(t) \cdot LNC_i }
$$

Sin factor LNC (`use_lnc = False`) — regla de la suma pura:

$$
SR(t) = \sum_i \frac{At_i(t)}{LL_i}
$$

`KU` se calcula por muestra `k` y por tiempo `t` → matriz `(T+1, n_samples)`.

## Paso 6 — Muestra envolvente por año (línea 173)

$$
k^*(t) = \arg\max_k KU(t, k)
$$

Define la muestra "envolvente" — la que rige el cálculo final del NV
para ese año.

## Paso 7 — Fracciones de la regla de la suma (líneas 174-180)

Sobre la muestra envolvente `k*`:

$$
R10_i(t) = \frac{ At_i^{k^*}(t) / LL_i }{ \sum_j At_j^{k^*}(t) / LL_j }
$$

$$
\sigma_{R10,i}(t) = \frac{1}{(\sum_j At_j/LL_j)^2} \cdot \sqrt{
  \left[ \left( \frac{\sum_j At_j/LL_j}{LL_i} - \frac{At_i}{LL_i^2} \right) \sigma_{At,i} \right]^2
+ \left( \frac{At_i}{LL_i} \right)^2 \left( \sum_j \frac{\sigma_{At,j}^2}{LL_j^2} - \frac{\sigma_{At,i}^2}{LL_i^2} \right)
}
$$

## Paso 8 — Regla del 10% (líneas 184-203)

Con `LIM = 0.9` (parámetro):

1. Ordenar `R10` descendente: `R10_sorted = sort(R10, 'descend')`.
2. Inicializar `cumsum = 0`, `selected = []`.
3. Iterar sobre `R10_sorted`:
   - Acumular: `cumsum += R10_sorted[j]`.
   - Agregar el índice original a `selected`.
   - Si `cumsum > LIM` → break.
4. `selected` contiene los nucleidos relevantes para el NV de este año.

Esto descarta nucleidos con contribución < 10% acumulada — su exclusión
del inventario nuclear no cambia significativamente el cumplimiento del
límite de liberación.

## Paso 9 — NV final del año (líneas 216-221)

Sobre los nucleidos seleccionados:

$$
NV_i^{\text{final}}(t) = \frac{ At_i(t) }{ \sum_{j \in \text{sel}} At_j(t) }
$$

(con propagación idéntica a la del Paso 4 pero restringida al subconjunto).

## Salida (CSV resultado)

Por cada año `t` ∈ `{0, ..., y}` y cada nucleido seleccionado `i`:

```text
Nuklid, Jahr, Probe, AnteilSummenregel, UnsSummenregel, AnteilNV, UnsNV
```

donde:
- `Probe` = nombre del archivo de la muestra envolvente para ese año.
- `AnteilSummenregel` = `R10_i(t)`.
- `UnsSummenregel` = `σ_R10,i(t)`.
- `AnteilNV` = `NV_i^final(t)`.
- `UnsNV` = `σ_NV,i^final(t)`.

## Diferencias vs MATLAB

- **Ties en sort**: el `.m` usa `find(R10 == sorted_R10(j))` que puede
  matchar múltiples índices ante ties. Python usa `np.argsort(-r10, kind='stable')`
  que es determinístico y respeta el orden original. En la práctica los
  ties son extremadamente improbables.
- **`sumsqr(x)`** → `np.sum(x**2)`.
- **`2.^x`** → `np.power(2.0, x)` (más estable que `2**x` para argumentos
  fraccionarios).
- **Cell arrays `A0T{k}`** → `list[Sample]` con `dataclass`.
- **`readtable`** → `pd.read_csv` con auto-detección de separador, decimal,
  encoding y formato de fecha (necesario porque el `.m` asume defaults
  no portables entre locales).
