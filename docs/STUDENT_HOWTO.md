# Ejercicios de física FCC-tau en IFIC

La unidad de trabajo es un fichero. Empieza con un HepMC3 o un REC de
`P8H_20261130`. Para estudiar asociaciones, añade las dos tablas Parquet
del mismo REC. Puedes usar los mismos ejemplos con ficheros que produzcas
en el ejercicio de simulación. Ejecuta los bloques en orden dentro de cada
ejercicio. Los resultados se escriben en un directorio privado.

- [Tau y polarización a nivel generador](#3-tau-y-polarización-a-nivel-generador)
- [Leer e interpretar un REC](#4-leer-e-interpretar-un-rec)
- [Eficiencia, pureza y resolución](#5-eficiencia-pureza-y-resolución)
- [Simular y reconstruir 15 eventos](#6-producir-un-rec-propio)
- [Producción y reproducibilidad de campañas](PRODUCTION_AND_REPRODUCIBILITY.md)

## 1. Clonar los repositorios

Abre Bash en IFIC con acceso SSH a GitHub. Este bloque crea los clones
en tu cuenta.

```bash
workspace="${FCC_STUDENT_WORKSPACE:-$HOME/fcc-tau-student}"
branch=integration/fcc-tau-benchmark-handover
mkdir "$workspace"
cd "$workspace"
git clone --branch "$branch" git@github.com:airqui/FCC-tau-workflow.git
git clone --branch "$branch" git@github.com:airqui/TausFCCee.git
workflow="$workspace/FCC-tau-workflow"
analysis="$workspace/TausFCCee"
for repo in "$workflow" "$analysis"; do
  git -C "$repo" remote -v
  git -C "$repo" branch --show-current
  git -C "$repo" rev-parse HEAD
done
```

Anota los commits que uses. La prueba independiente está descrita en el
[registro de entrega](STUDENT_HANDOVER_PUBLICATION.md).

## 2. Preparar entradas y resultados

Estos comandos sirven para los tres análisis locales. Cada ejemplo crea
un subdirectorio nuevo bajo `study`. Usa un nombre nuevo si repites un
comando con otros cortes.

```bash
workspace="${FCC_STUDENT_WORKSPACE:-$HOME/fcc-tau-student}"
workflow="$workspace/FCC-tau-workflow"
analysis="$workspace/TausFCCee"
resultados="${FCC_STUDENT_RESULTS:-$HOME/fcc-tau-resultados}"
mkdir -p "$resultados"
study=$(mktemp -d "$resultados/estudio.XXXXXXXX")
events=1000
raw=/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/generation/p8/20261130/hepmc/out_0.hepmc
source_dir=/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/930000000
rec="$source_dir/outputs/out_0/out_0_REC.edm4hep.root"
direct_table="$source_dir/L_direct/assignments.parquet"
ancestor_table="$source_dir/L_ancestor/assignments.parquet"
cd "$analysis"
export PYTHONPATH="$analysis${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1
mkdir "$study/mpl" "$study/font-cache"
export MPLCONFIGDIR="$study/mpl" FONTCONFIG_FILE="$study/fonts.conf"
cat > "$FONTCONFIG_FILE" <<EOF
<fontconfig>
  <dir>/usr/share/fonts</dir>
  <cachedir>$study/font-cache</cachedir>
</fontconfig>
EOF
```

Puedes definir `FCC_STUDENT_WORKSPACE` si clonaste en otro lugar y
`FCC_STUDENT_RESULTS` para guardar las salidas en un directorio escribible
de tu elección. Cambia `events` para controlar la lectura de cada ejercicio.
Usa un shell nuevo al cambiar de entorno Key4hep y repite el bloque de
variables en ese shell.

## 3. Tau y polarización a nivel generador

**Objetivo físico.** Estudiar la energía y el momento transversal del
tau terminal y su polarización longitudinal a partir de los productos
de desintegración. El HepMC3 contiene los cuatro-momentos y la genealogía
del generador.

```bash
source /cvmfs/sw.hsf.org/key4hep/releases/2026-04-08/x86_64-almalinux9-gcc14.2.0-opt/key4hep-stack/2026-04-08-i6h4f2/setup.sh
python -B examples/student/generator_tau.py "$raw" --events "$events" --out "$study/gen"
```

La polarización longitudinal del $\tau^-$ es la asimetría entre las
poblaciones de helicidad positiva y negativa, $N_+$ y $N_-$:

$$
P_L = \frac{N_+ - N_-}{N_+ + N_-}.
$$

En el sistema de reposo del par $Q=p_{\tau^-}+p_{\tau^+}$, el ángulo de
producción se mide entre el electrón incidente y el $\tau^-$ terminal:

$$
\cos\theta_\tau = \hat{\mathbf p}_{e^-}^{\,Q}
                  \cdot \hat{\mathbf p}_{\tau^-}^{\,Q}.
$$

En el sistema de reposo del $\tau^-$ (indicado por $*$), se proyecta el
vector polarimétrico $\mathbf h^*$ sobre el eje longitudinal
$\hat{\mathbf s}_L^*$ transportado desde el sistema del par:

$$
h_L = \mathbf h^* \cdot \hat{\mathbf s}_L^*.
$$

Para $\tau^-\to\pi^-\nu_\tau$, el polarímetro es la dirección del pion en
reposo del tau y la distribución ideal es

$$
\frac{1}{N}\frac{dN}{dh_L} = \frac{1+P_L h_L}{2}.
$$

Para ambos canales, el ajuste maximiza la log-verosimilitud

$$
\log L(P_L) = \sum_i \log(1+P_L h_{L,i}).
$$

Cada evento aporta un valor de $h_L$. Se ajusta un único $P_L$ por canal
para la población de un intervalo angular o para el conjunto inclusivo.

Para las convenciones y derivaciones, consulta en `TAU_SPIN_BENCHMARK.md`
los [sistemas de referencia y el ángulo](https://github.com/airqui/TausFCCee/blob/integration/fcc-tau-benchmark-handover/docs/TAU_SPIN_BENCHMARK.md#frames-production-angle-and-longitudinal-axis),
los [polarímetros](https://github.com/airqui/TausFCCee/blob/integration/fcc-tau-benchmark-handover/docs/TAU_SPIN_BENCHMARK.md#polarimeters-and-validation-history)
y la [verosimilitud](https://github.com/airqui/TausFCCee/blob/integration/fcc-tau-benchmark-handover/docs/TAU_SPIN_BENCHMARK.md#common-likelihood).

En `TausFCCee/examples/student/generator_tau.py`, el bucle
`for event in islice(...)` lee un evento cada vez. `find_beams()` y
`find_tau_pair()` de `modules/fcc_tau_spin.py` seleccionan los haces y los
taus terminales. `cos_theta_tau_minus()` calcula el ángulo en el sistema
de reposo del par. La energía y el momento transversal se toman del
cuatro-momento del tau menos en el sistema del generador.

En el mismo módulo, `inspect_terminal_decay()` y
`inspect_terminal_rho_decay()` identifican los canales limpios.
`tau_minus_pi_nu_observables()` calcula el observable del pion.
Para el rho, la macro combina `polarimetric_rho_nu()`,
`boost_four_vector()` y `tau_minus_longitudinal_axis_in_rest()`.
`project_direction()` del benchmark RAW proyecta el vector sobre ese eje.
Los histogramas de entrada muestran la densidad de $h_L$ de los eventos
que entran en el ajuste. `generator_tau.png` incluye la distribución
inclusiva y `h_l_por_intervalo.png` muestra un panel por intervalo
angular. Cada curva tiene área uno en su propio canal y selección,
con los mismos bins para π y ρ. La leyenda indica el número de entradas
y se omiten las curvas vacías. `fit_longitudinal_polarization()` usa
los valores individuales de $h_L$. `fits.csv` registra el número de
entradas, el ajuste y su intervalo estadístico. Una celda vacía indica
que el ajuste no está disponible.

Como resultado del ajuste, la figura `polarizacion_diferencial.png` superpone los canales πν y ρν. Cada
punto muestra el `P_L` ajustado en el centro de uno de los cuatro
intervalos de `cos(theta_tau)`. Las barras verticales van del límite
inferior al superior del intervalo estadístico del ajuste de máxima
verosimilitud. La figura reutiliza los ajustes de `fits.csv` y omite
los intervalos sin ajuste. La línea horizontal marca `P_L = 0`.

**Prueba una variación.** Añade un corte en energía después de construir
`tau` y antes de llenar las listas. Cambia los bins de los histogramas
en las llamadas a `hist()`. Para cambiar los bins del ajuste en tu
estudio, sustituye en la macro el agrupamiento por `bin_index()` y sus
etiquetas. El ajuste y los polarímetros viven en el módulo compartido.

## 4. Leer e interpretar un REC

**Objetivo físico.** Comparar la cinemática de partículas MC seleccionadas
con los objetos reconstruidos y ver qué candidatos vincula Pandora a la
verdad. El REC EDM4hep contiene `MCParticles`, `PandoraPFOs` y
`RecoMCTruthLink`.

En un shell nuevo, repite el bloque de variables y carga la [nightly
del ejercicio de SIM/REC](#61-cargar-key4hep). Luego ejecuta:

```bash
python -B examples/student/inspect_rec.py "$rec" --events "$events" --out "$study/rec"
```

En `TausFCCee/examples/student/inspect_rec.py`, `Reader` de podio lee
`events` por orden. Cambia los cortes en el bucle sobre cada colección.
`selected_truth_particle()` de `modules/fcc_truth_definitions.py`
aplica la selección de verdad. `kine_particle()` de
`modules/fcc_mc_comparison.py` construye la cinemática. Las llamadas a
`hist()` fijan los intervalos de momento y ángulo en
`rec_kinematics.png`. Puedes añadir otro observable a ese bloque.

El segundo bucle guarda cada relación con los índices de sus extremos
y su peso empaquetado en `links.csv`. Para interpretar sus componentes
de traza y calorímetro, consulta `decode_packed_weight()` en
`FCC-tau-workflow/src/fcc_tau_workflow/truthlink_assignment.py`.
Las tablas de asignaciones ya guardan los componentes
`track_permille` y `cluster_permille`. Un PFO puede tener varios
candidatos en el REC.

## 5. Eficiencia, pureza y resolución

**Objetivo físico.** Para una especie dada, medir qué fracción de la
verdad seleccionada tiene algún PFO asignado, qué fracción de los PFO de
esa especie tiene un ancestro seleccionado del mismo tipo y cómo se
distribuye el residuo de momento para pares únicos del mismo tipo.

```bash
python -B examples/student/association_performance.py "$rec" "$direct_table" "$ancestor_table" \
  --pdg 22 --events "$events" --out "$study/performance"
```

Los Parquet deben corresponder al REC suministrado. `L_direct` registra
el contribuyente inmediato. `L_ancestor` registra el ancestro generador
seleccionado cuando se resuelve. El ejemplo lee ambas tablas, comprueba
que comparten los índices y usa el ancestro para llenar los contadores.
La unión dentro de un fichero se hace por posición del evento y
`pfo_index`. Una fila sin ancestro queda en el denominador de pureza
si su PFO pasa la selección.

En `TausFCCee/examples/student/association_performance.py`, busca
`selected_truth` y `selected_pfos` para añadir cortes separados.
`pfo_by_truth` reúne los PFO por índice de ancestro. El último bucle
elige los pares únicos y `performance_residuals()` de
`modules/fcc_mc_comparison.py` calcula el residuo de momento.
Cambia `--pdg` para elegir otra especie o modifica los cortes y los bins
del histograma. La terminal muestra numeradores y denominadores, y el
PNG muestra la distribución del residuo para los pares seleccionados.
La macro define estos denominadores explícitamente para que puedas
adaptarlos a tu estudio.

## 6. Producir un REC propio

Los pasos siguientes conservan el ejercicio directo comprobado el 18 de
diciembre. Empieza en un shell con las variables de los ficheros del
ejercicio y configura Key4hep e ILDConfig como se indica.

### 6.1. Cargar Key4hep

Consulta las fechas de las vistas disponibles en CVMFS. Para este
ejercicio, la vista `Fri` se comprobó el 18 de diciembre de 2026.

```bash
views=/cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head
platform=x86_64-el9-gcc16-opt
for day in Mon Tue Wed Thu Fri Sat Sun; do
  candidate="$views/$day/$platform/setup.sh"
  if test -r "$candidate"; then stat -c '%y %n' "$candidate"; fi
done
setup="$views/Fri/$platform/setup.sh"
source "$setup"
export PYTHONDONTWRITEBYTECODE=1
command -v ddsim k4run
```

Las vistas rotan. Si esa compilación ya ha rotado, elige una vista
disponible y comprueba el ejercicio. [Actualización del software](SOFTWARE_UPDATES.md)

### 6.2. Usar ILDConfig oficial

Usa el checkout compartido de ILDConfig que contiene la integración oficial
de la PR #209. La ruta corresponde a una dependencia de IFIC.

```bash
ildconfig=/lhome/ific/a/airqui/FCC/fcc-tau-dependencies/ILDConfig_official_a6f8532
git -C "$ildconfig" rev-parse HEAD
git -C "$ildconfig" status --short
```

El commit debe ser `a6f8532be7b7283692bf48601c21b015d65ebe1b` y el estado
debe estar limpio. Los dos ficheros de configuración están en
`StandardConfig/production`.

### 6.3. Seleccionar la geometría

Usa el compacto `ILD_FCCee_v01` de k4geo para DDSim y reconstrucción.

```bash
compact="$K4GEO/FCCee/ILD_FCCee/compact/ILD_FCCee_v01/ILD_FCCee_v01.xml"
```

### 6.4. Preparar el directorio de trabajo

Conserva las variables en el mismo shell. Para el ejercicio de simulación,
usa 15 eventos y un directorio nuevo. Los enlaces permiten que el
steering encuentre sus ficheros auxiliares.

```bash
events=15
input="$raw"
run=$(mktemp -d "$study/sim-rec.XXXXXXXX")
mkdir "$run/steering"
ln -s "$ildconfig"/StandardConfig/production/* "$run/steering/"
cd "$run/steering"
```

### 6.5. Ejecutar DDSim

Simula los primeros `events` eventos con el boost oficial de 15 mrad.
Continúa cuando termine DDSim.

```bash
ddsim --steeringFile ddsim_steer.py --compactFile "$compact" \
  --inputFiles "$input" --outputFile "$run/out_0_SIM.edm4hep.root" \
  --numberOfEvents "$events" --crossingAngleBoost 15.e-3 > "$run/ddsim.log" 2>&1
```

### 6.6. Ejecutar la reconstrucción ILD

Usa el mismo compacto y el ajuste oficial de reconstrucción de 91 GeV.
Procesa todos los eventos del fichero SIM.

```bash
k4run ILDReconstruction.py --compactFile="$compact" --cmsEnergy 91 \
  --inputFiles="$run/out_0_SIM.edm4hep.root" --outputFileBase="$run/out_0" \
  --num-events=-1 > "$run/reconstruction.log" 2>&1

python -B - "$run" "$events" <<'PYCODE'
from pathlib import Path
import sys
from podio.root_io import Reader
for kind in ("SIM", "REC"):
    path = Path(sys.argv[1]) / f"out_0_{kind}.edm4hep.root"
    reader = Reader(str(path))
    required = ("MCParticles",) if kind == "SIM" else ("MCParticles", "PandoraPFOs", "RecoMCTruthLink")
    totals = dict.fromkeys(required, 0)
    count = 0
    for event in reader.get("events"):
        count += 1
        for name in required:
            totals[name] += len(event.get(name))
    assert count == int(sys.argv[2])
    print(kind, count, totals)
PYCODE
```

La prueba del 18 de diciembre produjo 15 eventos SIM y 15 REC. El REC
contenía en total 1.629 partículas MC, 100 PFO y 193 relaciones
`RecoMCTruthLink`. Clupatra y Conformal Tracking reconstruyen las trazas.
TrackMerger y el refitter producen `MarlinTrkTracks` para Pandora.
RecoMCTruthLinker añade los vínculos a MC después de Pandora.
[Visualización con GLCED](EVENT_DISPLAY.md)

### 6.7. Extraer las asociaciones MC–PFO

Para estudiar el rendimiento de tu REC, genera primero `L_direct` para el
contribuyente inmediato y después `L_ancestor` para el ancestro generador.
Conserva el mismo identificador de fuente en ambos comandos.

```bash
cd "$workflow"
export PYTHONPATH="$workflow/src${PYTHONPATH:+:$PYTHONPATH}"
source_id=930000000
src="$run"
rec="$run/out_0_REC.edm4hep.root"
direct="$src/L_direct"
ancestor="$src/L_ancestor"
mkdir "$direct" "$ancestor"
python -B scripts/workflow/extract_truthlink_assignments.py \
  --source-rec "$rec" --linked-rec "$rec" --source-file-id "$source_id" \
  --relation-collection RecoMCTruthLink --expected-events "$events" \
  --assignment-output "$direct/assignments.parquet" \
  --candidate-output "$direct/candidates.parquet" \
  --summary-output "$direct/extraction_summary.json"
python -B scripts/workflow/extract_lancestor_assignments.py \
  --source-rec "$rec" --sample P8H_20261130 --source-file-id "$source_id" \
  --expected-events "$events" --direct-assignment "$direct/assignments.parquet" \
  --ancestor-output "$ancestor/assignments.parquet" --summary-output "$ancestor/summary.json"
```

Para analizar este REC, usa los mismos ejemplos en el shell de SIM/REC.
Ejecuta la segunda orden después de obtener las tablas de asignaciones.

```bash
cd "$analysis"
rec="$run/out_0_REC.edm4hep.root"
python -B examples/student/inspect_rec.py "$rec" --events "$events" --out "$study/rec-propio"
python -B examples/student/association_performance.py "$rec" \
  "$run/L_direct/assignments.parquet" "$run/L_ancestor/assignments.parquet" \
  --pdg 22 --events "$events" --out "$study/rendimiento-propio"
```

Para publicar, procesar múltiples ficheros con HTCondor o reproducir
el catálogo y los benchmarks, consulta la
[guía de producción y reproducibilidad](PRODUCTION_AND_REPRODUCIBILITY.md).
