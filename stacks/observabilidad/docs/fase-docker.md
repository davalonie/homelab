# Fase 1 · Docker e inventario

**Desplegado el 15 de diciembre de 2026.** Se separaron Debian y Docker en Grafana y se habilitó el detalle de los cinco motores. Las capturas públicas son sintéticas. El inventario real, las correspondencias de invitados, las muestras y las capturas privadas se conservan fuera de Git.

| Vista activa | Alcance | Capturas por ancho |
| --- | --- | --- |
| 03b · VM Debian | Conserva `homelab-debian`, los montajes, el cálculo de RAM y el histórico del sistema. Añade MemAvailable en bytes. | [1366](capturas/fase1/debian-1366.png) · [1920](capturas/fase1/debian-1920.png) · [2560](capturas/fase1/debian-2560.png) · [390](capturas/fase1/debian-390.png) |
| 04 · Docker | Inventario global, consumo por motor, tabla interactiva, CPU, RAM, red y disco por contenedor. | [1366](capturas/fase1/docker-1366.png) · [1920](capturas/fase1/docker-1920.png) · [2560](capturas/fase1/docker-2560.png) · [390](capturas/fase1/docker-390.png) |
| 04b · Docker Compose | Selecciona un proyecto de la VM o de cualquier LXC. Las gráficas comparan todos sus contenedores. | [1366](capturas/fase1/motores-1366.png) · [1920](capturas/fase1/motores-1920.png) · [2560](capturas/fase1/motores-2560.png) · [390](capturas/fase1/motores-390.png) |
| 04c · Contenedor | Elige proyecto y contenedor. Muestra solo esa réplica, su consumo, límites, salud, reinicios y recreaciones. | [1366](capturas/fase1/contenedor-1366.png) · [1920](capturas/fase1/contenedor-1920.png) · [2560](capturas/fase1/contenedor-2560.png) · [390](capturas/fase1/contenedor-390.png) |

[![Inventario global y detalle de Docker en Grafana](capturas/fase1/docker-1920.png)](capturas/fase1/docker-1920.png)

## Navegación

- En **03 · Invitado**, pulsa **Estado**. La VM ofrece Debian y Docker filtrado por su motor. Los LXC con un único proyecto abren su ficha en 04b. En **01** puedes elegir entre el detalle Docker y el histórico de cAdvisor de la VM.
- En **04 · Docker**, los tres filtros empiezan en Todos. Pulsa una barra de motor para acotar la vista. En la tabla, pulsa un proyecto para abrir 04b o un contenedor para ir a 04c. La cabecera y la lista de versiones son globales.
- En **04b** solo eliges Proyecto. La tabla incluye detenidos y activos. Las gráficas muestran CPU, RAM, entrada y salida de red, lectura y escritura de disco cuando hay estadísticas atribuibles. La cronología de salud muestra también los periodos sin actividad.
- En **04c** el selector Contenedor depende de Proyecto. La clave interna incluye el motor, el proyecto y el alias de la réplica para separar servicios homónimos. Los límites solo se dibujan cuando hay cuota positiva. Una réplica detenida puede tener pico histórico y carecer de consumo actual. Pulsa **Ver proyecto** para volver a 04b sin perder el periodo.

## Cómo interpretar las cifras

- La cabecera suma todos los motores declarados al generar la vista. El selector Motor filtra las barras y la cronología. Si falta un lector, falla, se duplica o su marca de tiempo queda fuera del intervalo de 0 a menos de 180 segundos, la cabecera muestra [Sin total](capturas/fase1/fallo-1366.png). Las barras válidas siguen disponibles.
- «Detenidos» cuenta el estado Docker `exited`, incluidas tareas finalizadas con éxito. La salud solo cubre contenedores en marcha. Los que carecen de alias cuentan en el inventario y quedan fuera de las clasificaciones por réplica.
- En Docker se calcula la CPU sobre cinco minutos y se muestra la RAM con caché. cAdvisor usa memoria de trabajo. Para que las cifras sean comparables, 04 usa el mismo lector Docker en la VM y los LXC. En 03b se conserva la ventana adaptativa de CPU de la vista original, que puede variar al cambiar el ancho o intervalo.
- Las velocidades de red se muestran en bits por segundo. Los lectores emiten bytes y la conversión se aplica una sola vez en PromQL. El caudal de disco permanece en bytes por segundo.
- La [tabla de imágenes](capturas/fase1/imagenes-1920.png) es una instantánea fechada. En móvil admite desplazamiento horizontal. La edad mide días desde la creación de la imagen. Se actualiza al regenerar la vista con otro CSV y es independiente del periodo y los filtros. Los nombres, las versiones y los identificadores reales se mantienen en el ámbito privado.

## Reproducir el inventario privado

Generar el [CSV de Git](arquitectura.md#lista-de-imágenes-declaradas) en la raíz del repositorio. Requiere Python 3.11 o posterior y PyYAML para el conjunto de pruebas. Para cada motor autorizado, ejecutar [imagenes.py](../colectores/imagenes.py) con Python por el canal administrativo y guardar su salida estándar localmente en un directorio privado nuevo, un JSON por alias. El lector usa el socket local, no abre puertos y devuelve metadatos seleccionados. Evitar importar volcados de Docker o archivos de entorno. El acceso al socket requiere privilegios elevados.

Con las lecturas verificadas dentro de `private/lecturas/`, ejecutar en la raíz del clon el contraste sin conexión. Usar la revisión con la que se generó el inventario.

```bash
umask 077
revision=$(git rev-parse --short HEAD)
python3 -B stacks/observabilidad/tests/contrastar_imagenes.py \
  "private/inventario-compose-$revision.csv" private/lecturas/*.json > "private/contraste-$revision.csv"
```

El contraste compara proyecto y servicio, y exige una referencia de repositorio y digest coincidente. En contenedores independientes busca una única imagen coincidente. Esto no acredita una instalación con Compose. Una diferencia entre el índice multiplataforma y el manifiesto local puede requerir comprobación manual. En compilaciones locales hay que verificar la imagen final por separado. La etiqueta OCI puede describir la distribución base. El inventario aún no identifica todos los paquetes internos ni evalúa vulnerabilidades.

### Actualización automática propuesta

Actualmente se ejecuta la lectura bajo demanda y el generador inserta la tabla como Markdown en 04. La columna «Etiqueta en Git» procede del repositorio. Una coincidencia de digest verifica la imagen esperada. La versión de la aplicación puede requerir otra fuente.

La propuesta es programar una lectura diaria y ofrecer la misma operación tras un despliegue. Los lectores locales entregarían al LXC de observabilidad solo los metadatos de imagen y contenedor necesarios. El LXC contrastaría los cinco inventarios con un manifiesto de Git fechado y asociado a una revisión. Grafana seguiría sin acceso a los sockets de Docker.

Publicar solo lecturas completas y validadas. Si falta un motor, conservar el último conjunto completo, indicar su fecha y marcar el fallo de actualización. Mantener el historial de cambios privado. Comparar el identificador de imagen además de la etiqueta permite detectar sustituciones bajo el mismo nombre. La actualización del inventario no debe descargar imágenes ni recrear contenedores.

## Comparar dos inventarios

Guarda cada lectura en un directorio diferente, con los mismos alias de motor como nombres de archivo. Ejecuta [el comparador](../tests/cambios_imagenes.py) en la raíz del clon. El informe contiene nombres privados. No lo publiques.

```bash
umask 077
python3 -B stacks/observabilidad/tests/cambios_imagenes.py \
  private/lecturas-anteriores private/lecturas-actuales > private/cambios-imagenes.json
```

El comparador identifica una réplica por motor, proyecto, servicio y número. Comprueba plataforma e ID local de imagen aunque la etiqueta siga siendo la misma. Distingue una recreación con la misma imagen de un nuevo arranque por las fechas de creación e inicio. Para tareas puntuales y contenedores independientes utiliza la fecha exacta de creación dentro del motor. Rechaza claves duplicadas, motores ausentes y capturas desordenadas. Un alta con una imagen ya observada en ese motor puede corresponder a una migración.

El informe describe diferencias entre dos observaciones. Una ausencia no demuestra que se haya borrado un contenedor. Los cambios intermedios que se reviertan antes de la siguiente lectura pueden pasar inadvertidos. El comparador se ejecuta bajo demanda y no actualiza la tabla de 04.

## Generar las siete vistas

Desde `stacks/observabilidad`, prepara un directorio vacío y privado. Parte de las plantillas base y añade Kuma antes de generar la navegación. El ejemplo usa [invitados ficticios](../tests/invitados.example.json). Para el lote privado sustituye los alias, el mapa y el CSV por los del mismo corte verificado. El mapa asocia el nombre exacto de Proxmox a un alias por motor. La plantilla identifica la VM con el nombre `docker`.

```bash
umask 077
lote=$(mktemp -d)
cp grafana/dashboards/*.json opcionales/motores.json "$lote/"
python3 -B propuestas/activar_kuma.py --salida "$lote"
python3 -B propuestas/fase_docker.py "$lote" aplicaciones identidad metricas remoto datos \
  --invitados tests/invitados.example.json --contraste tests/imagenes.example.csv
python3 -B propuestas/centro_docker.py "$lote" tests/proyectos.example.json
```

El [catálogo de ejemplo](../tests/proyectos.example.json) agrupa los alias de las métricas por motor y proyecto. Para generar el catálogo privado, consulta `group by (motor, proyecto, servicio) (homelab_docker_state)` en el instante del inventario y comprueba la vigencia de los cinco lectores. Agrupa los valores de `servicio` por `motor` y `proyecto`, incluidos los detenidos. Los alias pueden diferir de los nombres del CSV. El primer motor del comando corresponde a la VM. Los enlaces desde 01 reconocen nombres Compose de la forma `proyecto-servicio-1`.

El catálogo fija los proyectos para que un intervalo largo no vuelva a ofrecer proyectos retirados. Cada alias de proyecto debe ser único entre motores. Si das de alta o retiras un proyecto, actualiza el catálogo y regenera el lote. El desplegable de contenedores de 04c se obtiene de las series del proyecto en el periodo elegido.

Solo forman parte de esta actualización `resumen.json`, `invitado.json`, `debian.json`, `docker.json`, `motores.json`, `contenedor.json` y `red.json`. En una actualización posterior parte de un lote limpio y guarda también la vista Docker que ya está instalada. No publiques los ejemplos ni sobrescribas el directorio completo.

## Validación reproducible

Desde `stacks/observabilidad`, con Docker local y [Playwright y Chromium](pruebas.md) disponibles, ejecutar cada prueba en una red desechable. El generador trabaja sobre copias temporales. El laboratorio solo usa el [ejemplo sintético](../tests/imagenes.example.csv). Reservar los JSON generados a partir de CSV reales para una ubicación privada.

```bash
python3 -B tests/test_imagenes.py
export OUT="$(mktemp -d)" FASE_DOCKER=1 KUMA=1
bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  python3 -B tests/detalle.py
  node tests/detalle.cjs
  node tests/pilotos.cjs
  node tests/visual.cjs homelab-docker homelab-debian homelab-invitado homelab-motores
  ARGS="&var-contenedor=datos/desarrollo/motor" node tests/visual.cjs homelab-contenedor
'
ESCENARIO=caida W=1366 OUT="$OUT/fallo" bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  node tests/visual.cjs homelab-docker
'
```

Para verificar las tres vistas actuales en el mismo entorno, añade el segundo paso de generación al laboratorio.

```bash
export CENTRO_DOCKER=1 KUMA=1 OUT="$(mktemp -d)"
bash tests/laboratorio.sh bash -ec '
  python3 -B tests/detalle.py
  python3 -B tests/red.py
  node tests/centro.cjs
  node tests/visual.cjs homelab-docker
  ARGS="&var-proyecto=multimedia&var-contenedor=aplicaciones/multimedia/video" node tests/visual.cjs homelab-motores homelab-contenedor
'
ESCENARIO=caida bash tests/laboratorio.sh python3 -B tests/detalle.py
```

En la primera separación de Debian y Docker, Grafana 13.3.2 y Prometheus 3.16.0 devolvieron 13 activos y dos detenidos en el escenario normal. Se probaron selectores, pérdida de fuente, vencimiento, fecha futura, navegación con periodo fijo y los cuatro anchos. Se observó el 404 conocido del recurso de traducción es-ES del complemento Prometheus. Las consultas se completaron sin errores. Para la comprobación privada se reprodujeron 130 minutos de métricas reales filtradas en un laboratorio aislado. Se revisaron las siete vistas a 390, 1366, 1920 y 2560 píxeles. El primer panel apareció entre 1,13 y 2,28 segundos. Se comprobó el recorrido desde los cinco invitados hasta la réplica y de vuelta a su proyecto, con el mismo periodo. Se contrastaron 29 réplicas activas, cinco detenidas y 20 nombres de cAdvisor. La reserva sin catálogo solo figura en el inventario. Los nombres de cAdvisor representan otra medición de contenedores de la VM y no se suman a Docker.

## Estado del piloto y pasos para ampliar

1. Se activó el [canal privado por socket Unix](../colectores/local.md) del LXC central a 60 segundos. Prometheus incorporó 59 series del lector, una de textfile y cinco propias de recogida. Se conservaron el volumen y la retención. Las lecturas de energía mantuvieron su cadencia de 15 segundos en el cambio. Comparar durante 24 horas series, memoria, errores, CPU, tráfico y crecimiento de bloques. Confirmar de nuevo la proyección tras compactar.
2. Primero se incorporaron [dos lectores desde Proxmox](../colectores/local.md#lectura-de-otros-lxc-desde-proxmox). El selector de 04b pasó a cuatro motores. El proyecto antiguo de RustDesk se retiró después y RD Panel sigue activo. Omitir E/S donde el motor no permita atribuirla. El lector conserva los estados aunque falten contadores de E/S.
3. Se completó la [migración de SQL Server](../../sqlserver/README.md) a Compose. Se comprobaron la restauración aislada con `DBCC CHECKDB`, la copia en frío por SHA-256, la identidad, el volumen y la escucha. El contenedor anterior se conserva detenido y sin reinicio automático. El quinto motor ya aparece en 04b. El lector identifica una réplica activa y cuenta la reserva en «Sin catálogo». Mantenerla visible en los totales y evitar que arranque sobre el volumen en uso.
4. Se sustituyeron seis JSON y se añadió Docker sin reinicios. Se cotejaron los 14 UID y el contenido cargado. Se verificaron los totales y el detalle de SQL con Prometheus, los seis destinos y las 18 sondas. Se ensayó la reversión localmente. Para deshacer esta primera separación, restaura las seis vistas de la reserva privada y retira únicamente el nuevo `docker.json`. Verifica los 13 UID originales. Conserva los lectores y los históricos.
5. El 15 de diciembre se actualizaron 04, 04b, 04c y los enlaces de 01 y 03. Se verificaron los 14 UID y el contenido cargado. En el corte de producción había diez proyectos, 29 réplicas activas, dos detenidas y una reserva detenida sin alias. Se contrastaron los diez selectores a 24 horas y los 31 estados individuales. En laboratorio se comprobaron gráficas, navegación entre servicios homónimos y cuatro anchos con muestras privadas y sintéticas. Para revertir únicamente esta última actualización, restaura los cinco JSON de la misma reserva y comprueba los 14 UID. No se modificaron los lectores ni los históricos.
