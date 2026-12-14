# Archivo energético diario

El dashboard **05b · Archivo energético** compara días, meses y años UTC. La última fecha del bloque de calidad identifica el cierre más reciente. La vista es una instantánea, independiente del selector temporal. Abre **Energía en detalle** para estudiar picos, márgenes y proyecciones mientras Prometheus conserve las muestras. La [guía de energía](energia.md) explica los límites físicos de RAPL.

El [programa de cierre](../historico/archivo.py) usa Python 3.11 o posterior con SQLite y biblioteca estándar. El archivo `/var/lib/rapl/diario.sqlite` se conserva durante al menos cinco años, sin borrado automático. Puede recuperarse por separado aunque haya caducado todo el detalle. El [generador](../historico/vista.py) escribe tablas nativas de Grafana en JSON. Grafana solo lee esa instantánea. El contenido es privado y debe quedar fuera de Git.

## Cómo se calculan los cierres

- Cada fecha abarca desde las 00 h UTC, excluidas, hasta las 00 h UTC del día siguiente, incluidas. Un día tiene 86 400 segundos incluso durante cambios de hora locales. La [semántica temporal de PromQL](https://prometheus.io/docs/prometheus/latest/querying/basics/#range-vector-selectors) asigna la muestra de medianoche al día que termina. Se omite el día abierto.
- Se exige una serie por dominio y se conserva la cadencia de 15 segundos. La cobertura es el menor recuento de CPU y DRAM dividido entre 5 760, en porcentaje. A partir de 5 472 muestras por dominio se aceptan los kWh. La calidad indica **con huecos** si faltan muestras o si el mayor intervalo supera los 22,5 s. Si falta un dominio o la cobertura es insuficiente, ambos kWh quedan nulos. Esto evita sumar como total la barra de un único componente que aún puede verse en el panel diario de Energía. Si faltan ambos dominios en el calendario ya iniciado se registra **sin datos**.
- Los kWh se calculan por dominio con [increase](https://prometheus.io/docs/prometheus/latest/querying/functions/#increase) sobre un día y conversión desde julios por 3 600 000. El cálculo local reproduce la [extrapolación de Prometheus 3.16](https://github.com/prometheus/prometheus/blob/v3.16.0/promql/functions.go) para contadores ordinarios. Los descensos se tratan como reinicios. No se puede distinguir cada vuelta del contador y puede perderse energía al cruzarla. Se guardan los recuentos, los descensos dentro de cada día y el intervalo máximo sin lecturas, incluidos los bordes. Un periodo con huecos puede estar sesgado incluso si supera el umbral.
- Cada cierre conectado compara también los incrementos con el propio Prometheus local. Una discrepancia superior a la tolerancia de 10⁻¹⁰ relativa y absoluta o varias series candidatas cancelan la transacción. Se registran el origen y, para importaciones, el SHA-256 del corte. La clave primaria es la fecha. Un corte posterior solo sustituye al anterior si conserva al menos ambos recuentos y mejora la cantidad o el intervalo máximo. Las tarifas se conservan.
- El coste de cada día válido equivale a la suma de kWh de CPU y DRAM multiplicada por su tarifa documentada. Cada subtotal indica días válidos frente a días naturales del periodo. El coste agregado queda vacío si algún día válido carece de precio. El margen del equipo y la proyección a 8 760 h son hipótesis configurables en Energía. No se adjudican a días históricos.

## Capacidad y coste operativo

[Capacidad](../historico/capacidad.py) lee los directorios `prometheus`, `kuma` y, si existe, `loki` bajo `/srv/homelab/observabilidad`. Para otra ubicación adapta `--datos` en la unidad. Mide bloques de disco asignados a ficheros, espacio libre del sistema de archivos de Prometheus, fecha inicial del bloque TSDB más antiguo y política activa. El primer bloque puede contener otras métricas distintas de RAPL. No presupongas que sus límites son los de una serie concreta. La ausencia de Loki se muestra sin datos. Las retenciones de Kuma y Loki son independientes de la de Prometheus.

Con al menos 12 h de bloques, la estimación usa los últimos siete días de bloques cerrados, incluido el bloque que cruza el borde. Para la política de 90 días y 4 GiB se multiplican los bytes diarios por 99, incluidos nueve días de reserva para compactación. Se suma el mayor entre 0,35 GiB y la ocupación actual de WAL y cabeza. El resultado se compara con el menor entre 4 GiB y el espacio disponible más el ocupado por Prometheus. La [retención de Prometheus](https://prometheus.io/docs/prometheus/latest/storage/) depende de cuál de los dos límites se alcance primero. La reserva es una estimación. Un aumento de series, cambios en la compresión o el crecimiento de otros servicios pueden acortar el historial.

Si faltan bloques o se solapan durante una compactación, la lectura de capacidad puede fallar sin impedir el cierre energético. La vista fecha la instantánea utilizada. Al generar la vista se descartan mediciones con al menos 36 h de antigüedad. Si el temporizador deja de funcionar, la propia vista permanece congelada. Comprueba siempre la fecha del último cierre.

En el laboratorio, 1 830 fechas con precios y su procedencia ocuparon 471 040 bytes en SQLite y 134 059 bytes en el JSON. Son medidas sintéticas. Reserva espacio adicional para sustituciones atómicas, transacciones y exportaciones. El servicio tiene un límite propuesto de memoria de 128 MiB. No mantiene procesos en espera. El cierre habitual relee dos días mediante cuatro consultas locales. Durante el primer llenado sin archivo previo o tras una interrupción recupera hasta 90 días por lotes de siete, como máximo 52 consultas. Una ausencia más larga deja los días irrecuperables sin datos.

## Pruebas en el equipo local

Desde `stacks/observabilidad`, ejecuta los ensayos con el Prometheus de la versión fijada en Compose, descargado según la [guía de pruebas](pruebas.md). Para una ejecución sin Docker omite la variable `ARCHIVO_PROMQL`. La prueba del motor quedará marcada como omitida.

```bash
ARCHIVO_PROMQL=1 python3 -B tests/test_archivo.py -v
systemd-analyze verify "$PWD"/historico/archivo-rapl.{service,timer}
systemd-analyze calendar '*-*-* 00:10:00 UTC'
```

Para contrastar un corte privado, define `CORTE` con la ruta absoluta de la carpeta que contiene `rapl.json.gz` y `SHA256SUMS`. El contenedor aislado usa un volumen temporal y no tiene red. La prueba compara el archivo importado, las consultas del cierre y los resultados de las dos expresiones del panel 6.

```bash
RAPL_EXPORT="${CORTE:?}/rapl.json.gz" ARCHIVO_PROMQL=1 \
  python3 -B tests/test_archivo.py Archivo.test_prometheus -v
```

El ensayo sintético incluye el 29 de febrero, la muestra de medianoche, el 95 % exacto y una muestra menos, reinicios, día ausente, precios diferentes, cero, tarifa desconocida, duplicados, archivo alterado y restauración después de 1 830 días sin detalle. También genera y publica en un directorio temporal la vista restaurada.

## Instalación propuesta en el LXC de observabilidad

Se requiere autorización antes de instalar. Ejecuta como administrador en Bash desde `stacks/observabilidad` de la entrega revisada. Confirma los directorios efectivos, que el usuario y el destino del informe están libres y que la ruta queda ignorada por Git. En el LXC el proveedor ya debe montar `grafana/dashboards`. Si no hay clon en producción verifica por separado que los datos privados se mantengan fuera de la entrega pública.

```bash
(
  set -euo pipefail
  stack=/opt/homelab/stacks/observabilidad
  test -d "$stack/grafana/dashboards"
  test ! -e "$stack/grafana/dashboards/historico.json"
  test ! -e /opt/rapl
  test ! -e /var/lib/rapl
  if test -d /opt/homelab/.git; then
    git -C "$stack" check-ignore -q grafana/dashboards/historico.json
  fi
  python3 -c 'import sqlite3,sys; assert sys.version_info >= (3,11) and hasattr(sqlite3.Connection, "deserialize")'
  useradd --system --user-group --home-dir /var/lib/rapl --no-create-home --shell /usr/sbin/nologin archivo-rapl
  install -d -m 755 /opt/rapl
  install -d -o archivo-rapl -g archivo-rapl -m 700 /var/lib/rapl
  install -m 644 historico/{archivo,exportar,capacidad,vista,publicar}.py /opt/rapl/
  systemd-analyze verify "$PWD"/historico/archivo-rapl.{service,timer}
  install -m 644 historico/archivo-rapl.{service,timer} /etc/systemd/system/
  systemctl daemon-reload
)
```

Para preservar los días recuperables, transfiere el corte privado verificado al LXC por el canal de administración. Define `CORTE` en esa máquina. Las órdenes siguientes solo leen los contadores exportados, sin necesidad de credenciales de Grafana. El programa de importación verifica la suma. Conserva el original fuera del LXC.

```bash
(
  set -euo pipefail
  (cd "${CORTE:?}" && sha256sum -c SHA256SUMS)
  install -d -m 700 -o archivo-rapl -g archivo-rapl /var/lib/rapl/corte
  install -m 600 -o archivo-rapl -g archivo-rapl "$CORTE"/{rapl.json.gz,SHA256SUMS} /var/lib/rapl/corte/
  runuser -u archivo-rapl -- python3 -EsB /opt/rapl/archivo.py \
    --db /var/lib/rapl/diario.sqlite --importar /var/lib/rapl/corte/rapl.json.gz
)
```

El [servicio](../historico/archivo-rapl.service) consulta Prometheus en loopback con un usuario sin acceso a Docker. Dos órdenes auxiliares con [privilegios de administrador](https://man7.org/linux/man-pages/man5/systemd.service.5.html) leen los tamaños y [publican](../historico/publicar.py) únicamente el JSON del UID previsto mediante sustitución atómica. Mantén los scripts en propiedad de root. El [temporizador](../historico/archivo-rapl.timer) cierra a las 00:10 UTC y recupera una activación omitida al arrancar. Se admiten hasta tres intentos por hora espaciados al menos cinco minutos tras un fallo.

```bash
(
  set -euo pipefail
  systemctl start archivo-rapl.service
  systemctl show archivo-rapl.service -p Result -p MemoryPeak -p CPUUsageNSec
  runuser -u archivo-rapl -- python3 -EsB /opt/rapl/archivo.py --db /var/lib/rapl/diario.sqlite --estado
  systemctl enable --now archivo-rapl.timer
  systemctl list-timers archivo-rapl.timer
)
```

Comprueba la fecha, los kWh y la ausencia de tarifas inventadas en Grafana. Contrasta al menos un cierre con Energía usando medianoches UTC. Examina `journalctl -u archivo-rapl.service -n 40` si hay discrepancias. Verifica los límites de memoria y permisos en el LXC antes de considerar operativa la automatización.

## Tarifas privadas

El fichero CSV requiere las columnas `fecha,eur_kwh`. Usa punto decimal, una fila por fecha cerrada y sin datos identificativos. Los campos vacíos eliminan una tarifa asignada a esa fecha. Las fechas omitidas conservan el valor previo. La tabla `origen_tarifa` guarda la huella SHA-256 de la última importación por fecha. Conserva el CSV original en privado. Una tarifa con franjas o que cambia dentro del día UTC requiere un precio efectivo ponderado documentado. En su ausencia deja el día sin precio.

En el LXC, define `TARIFAS` con la ruta absoluta del CSV y regenera la vista tras cargarlo.

```bash
(
  set -euo pipefail
  install -o archivo-rapl -g archivo-rapl -m 600 "${TARIFAS:?}" /var/lib/rapl/tarifas.csv
  runuser -u archivo-rapl -- python3 -EsB /opt/rapl/archivo.py \
    --db /var/lib/rapl/diario.sqlite --tarifas /var/lib/rapl/tarifas.csv
  systemctl start archivo-rapl.service
)
```

## Exportación, recuperación y reversión

En el LXC, la [copia consistente de SQLite](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup) crea un directorio nuevo. La restauración solo acepta un destino inexistente. Este ensayo comprueba la integridad y genera la vista a partir de la copia sin acceder a Prometheus. Conserva la exportación en almacenamiento privado independiente del disco del LXC.

```bash
(
  set -euo pipefail
  corte=/var/lib/rapl/exportacion-$(date -u +%Y%m%dT%H%M%SZ)
  runuser -u archivo-rapl -- python3 -EsB /opt/rapl/archivo.py --db /var/lib/rapl/diario.sqlite --exportar "$corte"
  (cd "$corte" && sha256sum -c SHA256SUMS)
  runuser -u archivo-rapl -- python3 -EsB /opt/rapl/archivo.py --db "$corte/prueba.sqlite" --restaurar "$corte"
  runuser -u archivo-rapl -- python3 -IB /opt/rapl/vista.py --db "$corte/prueba.sqlite" --salida "$corte/prueba.json"
)
```

Para recuperar el servicio tras perder la base, desactiva el temporizador y detén la unidad. Usa `--restaurar` con la exportación verificada, cambiando el destino a `/var/lib/rapl/diario.sqlite` únicamente si esa ruta está libre. Si hay una base existente conserva el directorio completo aparte antes de sustituirlo. Comprueba el estado y vuelve a arrancar el servicio y el temporizador con la secuencia de instalación.

Para actualizar, exporta la base, conserva las versiones anteriores de `/opt/rapl` y las dos unidades, detén el temporizador y el servicio, reemplaza solo los scripts y las unidades con los comandos `install` anteriores, recarga systemd y repite las verificaciones. Para revertir el código vuelve a instalar esas versiones previas. Para retirar la vista nueva sin perder el archivo, ejecuta en el LXC lo siguiente.

```bash
(
  set -euo pipefail
  systemctl disable --now archivo-rapl.timer
  systemctl stop archivo-rapl.service
  destino=$(mktemp -d /root/rapl-previo.XXXXXXXX)
  mv /opt/homelab/stacks/observabilidad/grafana/dashboards/historico.json "$destino/"
)
```

El directorio SQLite queda intacto. Los ocho dashboards de partida y las políticas de Prometheus y Kuma se mantienen.
