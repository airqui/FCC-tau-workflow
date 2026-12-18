# Producción y reproducibilidad de campañas

Esta guía reúne la configuración de campañas, HTCondor, la publicación y
la reproducción del catálogo. Para analizar un fichero, sigue la
[guía de ejercicios](STUDENT_HOWTO.md).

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

## 3. Publicar y revisar el manifiesto V2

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
colector de Phase 2B vuelve a comprobar las sumas de los productos que
lee y su correspondencia con los eventos, los PFO y los ancestros.

## 4. Reproducir Phase 2B_v4

Usa el manifiesto histórico validado de 10k y su comprobante de interfaz.
El [procedimiento v4](/lhome/ific/a/airqui/FCC/pythia8_pr209_10k_psbc35/analysis/phase2b_v4/REPRODUCE.md)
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

El catálogo de referencia contiene 57 PNG inclusivos, 57 fiduciales,
84 tablas CSV y ocho conjuntos Parquet. `CONFIG.yaml` contiene los
intervalos de los histogramas y los cortes. La selección inclusiva no
aplica cortes y la fiducial usa `p > 1 GeV` y `|cos θ| < 0.95`.

Para reutilizar la producción de noviembre, busca
`validation_100k/products.yaml` y su comprobante en
`/lustre/ific.uv.es/prj/gl/abehep.flc/FCC/ILD20261130/`.
Usa el comprobante emitido por el publicador. El catálogo valida el
manifiesto, las fuentes y las identidades de los eventos sin PFO.
