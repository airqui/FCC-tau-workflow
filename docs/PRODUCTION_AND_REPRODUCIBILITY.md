# Producción y reproducibilidad de campañas

La referencia científica actual es la **producción oficial PYTHIA8
`P8H_20261130` de 100.000 eventos**, simulada y reconstruida con
`ILD_FCCee_v01`. Sus resultados permiten estudiar la reconstrucción,
la identificación de partículas y los productos de desintegración del tau.
El ejemplo histórico de 10.000 eventos se conserva para reproducir los
resultados de aquel conjunto. Para analizar un fichero individual, sigue
la [guía de ejercicios](STUDENT_HOWTO.md).

## Datos de generador, simulación y reconstrucción

| Fichero | Información física |
| --- | --- |
| RAW (HepMC3) | Registro del generador, con partículas, cuatro-momentos, vértices y genealogía. Permite estudiar la cinemática y las desintegraciones antes de simular el detector. |
| SIM (EDM4hep) | Resultado del transporte de partículas por el detector simulado. Contiene información MC y depósitos simulados en los subdetectores, que sirven de entrada a la reconstrucción. |
| REC (EDM4hep) | Resultado de la reconstrucción. Incluye `PandoraPFOs` (objetos reconstruidos mediante *particle flow*), `MCParticles` (verdad MC almacenada) y los vínculos entre ambos. |

`RecoMCTruthLink` contiene los candidatos a contribuyente MC de cada
PFO. Los pesos empaquetados recogen las contribuciones de traza y
calorímetro. Un PFO puede tener varios candidatos. `L_direct` selecciona
un contribuyente MC inmediato a partir de esos vínculos, que puede ser
una partícula secundaria. `L_ancestor` sigue su genealogía hasta el
ancestro más cercano que satisface la selección de verdad de generador.
Si la asignación carece de un candidato único según las reglas del
extractor, queda sin resolver. Los dos extractores están en
`scripts/workflow/extract_truthlink_assignments.py` y
`scripts/workflow/extract_lancestor_assignments.py`.

## 1. Configurar una campaña

Usa el perfil y el manifiesto de entrada registrados para la campaña
que quieras reproducir. Por ejemplo, estos son los de noviembre de 2026:

```bash
workspace="${FCC_STUDENT_WORKSPACE:-$HOME/fcc-tau-student}"
workflow="$workspace/FCC-tau-workflow"
profile="$workflow/configs/campaigns/pythia8_20261130_official.yaml"
inputs="$workflow/configs/campaigns/pythia8_20261130_official.inputs.yaml"
source_id=930000000
setup=/cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Mon/x86_64-el9-gcc16-opt/setup.sh
```

Para una campaña nueva, copia ambos ficheros a un directorio de trabajo.
Ajusta `input_manifest` para que apunte al manifiesto de la copia,
`software.ildconfig_checkout` a la ruta del checkout fijado y
`outputs.root` a un directorio nuevo. Registra las entradas y sus
identificadores de fuente estables en el manifiesto. La ruta relativa
de ILDConfig del perfil oficial presupone la estructura del mantenedor.

La vista `Mon` rota. Antes de ejecutar un perfil, verifica que la
compilación disponible corresponde a las revisiones registradas.
Conserva el perfil histórico y sigue la
[actualización del software](SOFTWARE_UPDATES.md#3-qualify-the-new-profile)
para cualificar un perfil nuevo si la vista ha cambiado.

Las sumas SHA-256 sirven para reproducir y publicar campañas. Tras cargar
el entorno fijado, puedes cotejar el compacto con `detector.compact_sha256`:

```bash
compact="$K4GEO/FCCee/ILD_FCCee/compact/ILD_FCCee_v01/ILD_FCCee_v01.xml"
sha256sum "$setup" "$compact"
```

El extractor `extract_truthlink_assignments.py` admite
`--checksum-linked-rec` para registrar también la suma del REC enlazado.

## 2. Ejecutar con HTCondor

En una sesión de envío de IFIC, usa un perfil cualificado. Los workers
deben poder leer el clon, el perfil, el manifiesto y las entradas, y
escribir en el directorio de salida. La plantilla solicita ocho CPU,
4 GiB de memoria y 2 GiB de disco por trabajo. Encola una fuente por trabajo.

```bash
: "${STUDENT_SHARED_ROOT:?Define un directorio autorizado y escribible en Lustre}"
batch=$(mktemp -d "$STUDENT_SHARED_ROOT/fcc-tau-batch.XXXXXXXX")
mkdir "$batch/condor-log"
printf '%s\n' "$source_id" > "$batch/sources.txt"
cd "$workflow"
args=(-append "repo_root=$workflow" -append "campaign=$profile"
      -append "key4hep_setup=$setup" -append "production_root=$batch"
      -append "log_dir=$batch/condor-log" -append "queue_file=$batch/sources.txt"
      "$workflow/condor/templates/pythia8_20261130_official.sub")
condor_submit -dry-run "$batch/condor-log/dry-run.classads" "${args[@]}"
# Envía los trabajos solo después de revisar los ClassAds.
condor_submit "${args[@]}"
```

Si la prueba de envío falla con `Failed to determine my IP address`,
usa una sesión de envío de IFIC con acceso a las interfaces de red.
Puedes comprobar la configuración local desde el clon con
`bash condor/wrappers/run_pinned_campaign_job.sh "$profile" "$setup" "$batch" "$source_id" --check-only`.

```bash
cluster=TU_CLUSTER_ID
job="$cluster.0"
condor_q "$cluster"
condor_q "$job" -af JobStatus HoldReason
condor_history "$job" -limit 1 -af JobStatus ExitBySignal ExitCode
```

Consulta `condor-log/<source>.<cluster>.<proc>.{out,err,log}` y los
registros de cada etapa. Conserva los productos fallidos y reintenta
solo las fuentes afectadas en un directorio nuevo. Si REC ya pasó, puedes
reutilizarlo y extraer las asignaciones en rutas nuevas. Publica una vez
que todas las fuentes requeridas hayan pasado.

## 3. Publicar los ficheros y sus comprobaciones técnicas

Un manifiesto es un inventario de ficheros. El de entrada identifica
las fuentes del generador y el de productos reúne los REC, las tablas
de asociaciones y sus comprobantes. `V2` identifica el formato de ese
inventario en el código. Los comprobantes registran controles técnicos,
como recuentos, colecciones esperadas, consistencia de las asociaciones
y sumas de verificación. La interpretación física se hace en el análisis.

Para la producción compartida de noviembre, el
[procedimiento de Lustre](/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/README.md)
documenta `bash validate.sh 10k` y `bash validate.sh 100k`. Para otras
campañas, usa el publicador tras validar REC y las dos extracciones.
Para una salida de HTCondor, exporta primero `FCC_TAU_PRODUCTION="$batch"`.
Repite `--source-id` por cada fuente validada de ese directorio.

```bash
cd "$workflow"
published="$FCC_TAU_PRODUCTION/manifests"
python -B scripts/workflow/publish_campaign_products.py "$profile" \
  --production-root "$FCC_TAU_PRODUCTION" --source-id "$source_id" \
  --output-dir "$published"
manifest="$published/products.yaml"
python -B scripts/validation/validate_contracts.py --product-manifest "$manifest"
```

El publicador verifica la procedencia, las sumas, las colecciones REC y
el inventario de asignaciones. Conserva `products.yaml`,
`interface_validation.json` y los manifiestos de cada fuente.
La clave de evento es `(sample, source_file_id, event_in_file)` y la de
PFO añade `pfo_index`. Conserva los identificadores al reintentar y los
eventos sin PFO en el inventario.

`validate_contracts.py` verifica el esquema, las rutas y los campos de
identidad. El publicador verifica además las sumas y el inventario. El
lector del catálogo vuelve a comprobar las sumas de los productos que
lee y su correspondencia con los eventos, los PFO y los ancestros.

## 4. Estudiar el rendimiento de la reconstrucción y los decaimientos del tau

El catálogo llamado `Phase 2B_v4` en los ficheros compara la verdad MC
seleccionada con los objetos reconstruidos por Pandora. Para la muestra
oficial de 100.000 eventos, los resultados y su configuración se encuentran
en [el catálogo de la producción oficial](/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/analysis/phase2b_v4_100k/PLOT_CATALOG.md).
En ese mismo directorio están `PLOT_GALLERY.md` y `REPRODUCE.md`.
Los ficheros de entrada del catálogo son `validation_100k/products.yaml`
y `validation_100k/interface_validation.json` bajo
`/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/`.

El catálogo reúne estos estudios:

- Distribuciones de momento, energía y ángulos de las `MCParticles`
  seleccionadas y de los `PandoraPFOs`, junto con multiplicidades por evento
  y composición por especie, tipo reconstruido y carga.
- Eficiencia de asociación MC–PFO y recuentos de partículas con un PFO,
  con varios PFO y un representante elegido, con empate ambiguo o sin
  PFO asignado. Los diagnósticos por PFO recogen además los estados de
  la asignación, incluidos los casos sin ancestro resuelto.
- Eficiencia y pureza del tipo de partícula asignado por Pandora, con
  matrices que comparan especies según el valor absoluto del código PDG.
  Estas medidas caracterizan el tipo que guarda Pandora. La validación
  de CPID requeriría evaluar las salidas de CPID.
- Respuesta en momento `p_REC / p_MC` para partículas cargadas y en
  energía `E_REC / E_MC` para fotones. Se usan pares exclusivos de
  `L_ancestor`, con igualdad de carga para las partículas cargadas y
  un PFO neutro de tipo fotón para los fotones. También se estudian
  residuos de momento y angulares. Se resumen con la mediana y la
  semianchura del intervalo central del 68 %, `(q84 − q16) / 2`.
- Origen de los fotones a partir de la genealogía MC, con distribuciones
  cinemáticas, fracciones de asociación y respuesta en energía por grupo.
- Categorías de desintegración del tau terminal, como los modos leptónicos
  y hadrónicos de una o tres partículas cargadas. Se cuentan sus productos
  visibles, los piones neutros de la topología y la presencia de kaones.

### Denominadores de las eficiencias y purezas

| Medida | Numerador | Denominador |
| --- | --- | --- |
| Eficiencia de reconstrucción con asociación MC–PFO aceptada | Partículas MC con un solo PFO asignado por `L_ancestor`, o con varios y un representante elegido sin empate | Todas las partículas MC seleccionadas de la especie, en el intervalo correspondiente si la medida es diferencial |
| Eficiencia de identificación por Pandora | Partículas MC con exactamente un PFO asignado por `L_ancestor` y el mismo código PDG absoluto | Todas las partículas MC seleccionadas de la especie |
| Fracción de acierto condicionada a un solo PFO | El mismo recuento de identificaciones correctas | Partículas MC seleccionadas de la especie con exactamente un PFO asignado |
| Pureza del tipo Pandora | PFO seleccionados cuyo ancestro resuelto tiene el mismo código PDG absoluto | Todos los PFO seleccionados de ese tipo Pandora, incluidos los ambiguos y no resueltos |

La eficiencia de reconstrucción que se publica incluye el requisito de
asociación aceptada. El recuento `with_any_assigned_pfo` incluye también
los empates. La selección inclusiva mantiene la población de partida.
La fiducial aplica `p > 1 GeV` y `|cos θ| < 0.95`. Las eficiencias y
la respuesta aplican el corte al objeto MC. En la pureza y los espectros
de PFO, el corte se aplica a los propios PFO.

### Dónde se construyen los observables

Las rutas siguientes son relativas al clon de TausFCCee:

| Tarea | Fichero y funciones |
| --- | --- |
| Ejecutar el catálogo y fijar cortes e intervalos | `scripts/analysis/run_phase2b_catalogue.py` (`main()`, `load_config()`). La configuración está en `configs/analysis/fcc_performance_catalogue_v4.yaml` y cada ejecución guarda su `CONFIG.yaml`. |
| Leer REC, seleccionar verdad y formar pares | `scripts/analysis/run_phase2a_performance.py` (`collect()`, `matching_tables()`, `response_row()`, `tau_rows()`). La selección MC reside en `selected_truth_particle()` de `modules/fcc_truth_definitions.py`. |
| Aplicar cortes, clasificar fotones y tabular los productos del tau | `scripts/analysis/run_phase2b_refinement.py` (`run_refinement()`, `selection_tables()`, `classify_photon()`, `origin_tables()`, `daughter_tables()`). La clasificación del tau terminal está en `classify_terminal_tau()` de `modules/fcc_mc_comparison.py`. |
| Construir los histogramas y las matrices | `prepare_tables()` y `spectra()` en `scripts/analysis/run_phase2b_catalogue.py`. Las matrices de eficiencia y pureza se construyen en `pandora_matrices()` de `modules/fcc_catalogue_v3.py`. |
| Calcular y representar residuos y resoluciones | `performance_residuals()` de `modules/fcc_mc_comparison.py` calcula los residuos por par. `residual_tables()` de `scripts/analysis/run_phase2b_refinement.py` crea histogramas y resúmenes por intervalo. `render_refinement()` de `modules/fcc_performance_refinement_plots.py` genera las figuras, incluidas las matrices y las de residuos. |

### Reproducir el ejemplo histórico de 10.000 eventos

Usa el manifiesto histórico validado y su comprobante de interfaz.
El [procedimiento de reproducción histórico](/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/REPRODUCE.md)
registra el entorno original. Si la vista `Thu` ha rotado, comprueba un
reemplazo compatible con las entradas existentes y registra el entorno
utilizado.

```bash
analysis="${FCC_STUDENT_WORKSPACE:-$HOME/fcc-tau-student}/TausFCCee"
cd "$analysis"
source /cvmfs/sft-nightlies.cern.ch/lcg/views/devkey-head/Thu/x86_64-el9-gcc16-opt/setup.sh
reference10k=/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35
v4="$reference10k/analysis/phase2b_v4"
resultados="${FCC_STUDENT_RESULTS:-$HOME/fcc-tau-resultados}"
mkdir -p "$resultados"
replay=$(mktemp -d "$resultados/phase2b-v4.XXXXXXXX")
mkdir "$replay/matplotlib"
config="$v4/CONFIG.yaml"
MPLCONFIGDIR="$replay/matplotlib" XDG_CACHE_HOME="$replay" \
  OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  python -B scripts/analysis/run_phase2b_catalogue.py \
    --config "$config" \
    --manifest "$reference10k/manifests/products.yaml" \
    --interface-receipt "$reference10k/manifests/interface_validation.json" \
    --output-dir "$replay/catalogue"
```

La ejecución histórica guarda 57 figuras PNG por selección (inclusiva y
fiducial), 84 tablas CSV y ocho conjuntos Parquet. El catálogo comprueba
el inventario, las fuentes y las identidades de los eventos sin PFO.
