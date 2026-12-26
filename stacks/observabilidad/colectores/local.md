# Piloto de Docker en el LXC central

La lectura del motor local se puede aislar del Node Exporter general del LXC. El lector de Docker escribe un archivo privado por minuto. Una segunda instancia del binario instalado de Node Exporter recibe conexiones en un socket Unix de systemd y solo lee los archivos de la carpeta privada. Prometheus monta en lectura la carpeta del canal y consulta el trabajo `docker-local` cada minuto. El socket del motor Docker queda fuera de ambos procesos de métricas.

La opción [`__unix_socket__` de Prometheus](https://prometheus.io/docs/prometheus/latest/configuration/configuration/#relabel_config) se ha probado con la imagen fijada en Compose, junto con [textfile de Node Exporter](https://github.com/prometheus/node_exporter#textfile-collector) y la activación por descriptor de systemd. La entrada de red del agente general permanece intacta. El nuevo servicio tiene un límite de 48 MiB. El lector se ejecuta por rondas y conserva los contadores en un directorio diferente.

Desde el 19 de diciembre, [los emisores locales](envio/README.md) entregan al receptor central las métricas de Docker de Authentik, RustDesk y SQL Server, las del propio SQL Server, las de RD Panel y el resumen DNS de Pi-hole. El puente de Proxmox queda como reserva. El trabajo privado incluye 215 muestras de 256 con el inventario verificado.

## Piloto inicial

Se agregó el motor del LXC central a **04b · Docker Compose** mediante su selector existente. El lector publicó inicialmente 59 series de Docker. Prometheus conserva además el indicador de textfile y cinco series automáticas. A 60 segundos, las 65 series equivalen a unos 8,4 millones de muestras en 90 días. La estimación de 8 a 16 MiB de datos comprimidos a 1–2 bytes por muestra excluye bloques temporales, índices y WAL.

La primera revisión dio unos 10,4 MiB de memoria proporcional (PSS) para la instancia privada de Node Exporter, un máximo transitorio de unos 21 MiB para el lector y unos 0,13 segundos de CPU por ronda. Son observaciones iniciales. Se comprobaron los seis destinos, la misma imagen y volumen, el inicio del histórico RAPL y 15 segundos entre lecturas durante el cambio. El agente general siguió sin publicar las series nuevas.

En una reproducción local del JSON activo con muestras reales se contrastaron el inventario, las sondas y el diagnóstico. Solo aparecen tasas tras dos lecturas. Durante el piloto, el lector descartaba la E/S al detectar varias capas de almacenamiento. Tampoco se observaron cuotas explícitas.

## Disco por contenedor

El 16 de diciembre de 2026 se actualizaron los lectores de Proxmox y del LXC central. Docker ya ofrecía los bytes del contenedor en el volumen lógico, el pool, el volumen de datos y el NVMe. En SQL Server sumar las cuatro filas habría cuadruplicado el tráfico observado. El lector [identifica el único disco físico](README.md) y conserva exclusivamente el contador del contenedor en esa capa. La comprobación se ejecuta en cada origen y se mantienen las etiquetas anteriores.

Las vistas 04, 04b y 04c calculan la tasa en B/s sobre cinco minutos. Hacen falta dos muestras. Un valor de cero indica que el contador no avanzó en las muestras disponibles. «Sin E/S atribuible» indica que la consulta carece de datos utilizables. El histórico de los LXC empieza con la corrección. La [vista 10](sql.md) mide por separado la actividad de SQL Server en sus ficheros.

Para revertir el cambio, restaurar la copia previa de cada lector en su propio origen. Conservar el estado y comprobar la siguiente ronda de los cuatro motores. Las series anteriores seguirán disponibles hasta su caducidad.

### Discos independientes en la VM

Para una VM con la raíz en un disco virtual alojado en NVMe y un HDD de datos independiente, añade este campo junto a `motor` y `catalogo` en el JSON privado del lector local. Ajusta la ruta al montaje real.

```json
{
  "discos_io": {"nvme": "/", "hdd": "/mnt/bibliotecas"}
}
```

En cada ronda el lector resuelve los montajes con `/proc/self/mountinfo` y las particiones con `/sys/dev/block`. No abre la biblioteca ni consulta SMART. Los nombres indican la función de cada disco en esta VM. La serie NVMe mide la E/S atribuida al contenedor en el disco virtual, que puede diferir de las escrituras físicas del host por la caché y otras capas.

Las vistas Docker, proyecto y contenedor conservan los totales y añaden lectura y escritura por disco. Cada réplica solo aporta series de los dispositivos que Docker identifica en sus estadísticas. Si los montajes apuntan al mismo disco o hay capas ambiguas, se conserva el criterio de una única raíz medida. El envío remoto de los LXC sigue usando el formato anterior.

Guarda el lector, la configuración privada y las vistas antes de actualizar. Instala el lector local y espera dos rondas del temporizador. Comprueba en Prometheus las tasas de `homelab_docker_read_bytes_total`, `homelab_docker_nvme_read_bytes_total` y `homelab_docker_hdd_read_bytes_total` para una réplica que usa ambos discos. Repite con `written` en lugar de `read`. La primera ronda fija la referencia. Los huecos históricos se conservan. Para revertir, restaura los archivos guardados sin borrar los acumulados de uso.

## Lectura de otros LXC desde Proxmox

Ruta anterior para reversión. Dejar los temporizadores del puente desactivados cuando se use el [envío local](envio/README.md).

**04b · Docker Compose** incorporó Authentik, RustDesk y SQL Server sin cambiar su JSON. El canal privado de los cuatro LXC comparte una recogida cada 60 segundos. El 15 de diciembre se observaron 178 muestras filtradas de un máximo de 256. La VM conserva su recogida independiente.

| Origen | Series Docker | Activos | Detenidos |
| --- | ---: | ---: | ---: |
| Observabilidad | 59 | 4 | 0 |
| Authentik | 48 | 3 | 0 |
| RustDesk | 44 | 1 | 3 |
| SQL Server | 26 | 1 | 1 |
| Total de los LXC | 177 | 9 | 4 |

La muestra adicional indica si hubo errores de lectura de textfile. Prometheus genera además cinco series propias de recogida. La ampliación de SQL Server aporta unos 3,37 millones de muestras en 90 días, entre 3,2 y 6,4 MiB a 1–2 bytes por muestra, antes de índices y WAL. El lector se limita a Docker. La sonda TCP de Kuma y la ausencia de una comprobación interna de salud en el contenedor son señales independientes.

El [lector](puente.py) usa dos llamadas locales a `pct exec` como administrador del hipervisor. La primera ejecuta el código del host por la entrada estándar del Python del invitado. El invitado recibe las claves de su catálogo. Solo devuelve índices, estados, huellas, marcas temporales y cifras de uso y límites. Las réplicas sin alias solo aportan recuentos. El host valida la estructura y los nombres de métricas, calcula incrementos y construye etiquetas a partir del catálogo privado. La segunda llamada ejecuta un programa fijo en el LXC central y le entrega las métricas por la entrada estándar. Sustituye atómicamente un archivo por motor con permisos `root:prometheus 0640`. La cuenta de Prometheus carece de acceso a Docker. Los tres LXC de aplicaciones quedan sin agentes nuevos y sin puertos de métricas.

Cada [servicio](homelab-docker-lxc@.service) tiene un límite de 192 MiB y 45 s. Un bloqueo común serializa el trabajo de los tres lectores. El [temporizador](homelab-docker-lxc@.timer) lo inicia cada minuto. En las primeras rondas con los tres lectores se registraron picos transitorios de 135–136 MiB por unidad. Cada lectura consumió entre 1,50 y 1,63 s de CPU en el host. Juntas equivalen aproximadamente al 8 % de un núcleo a intervalos de 60 s. Medir de nuevo con carga normal. Las lecturas mediante `pct` explican que el coste supere al del lector local. La memoria máxima de cada unidad no representa una reserva permanente.

### Preparar y comprobar una fuente

Requiere autorización para operar en Proxmox y en el LXC de destino. Confirmar que el canal privado ya está activo. Verificar los dos identificadores del inventario y los tres intérpretes Python antes de instalar. Usar alias únicos, sin compartirlos con el motor central ni con la VM. Reservar hasta 64 series por fuente adicional al dimensionar el [límite del trabajo](docker-local.yaml). Este ejemplo es ficticio.

```json
{
  "origen": 501,
  "destino": 502,
  "motor": "identidad",
  "catalogo": {"acceso/web/1": ["acceso", "servidor"]}
}
```

1. Comprobar que no hay rutas previas en conflicto y conservar una reserva privada. Instalar `puente.py` y `recolectar.py` juntos en `/usr/local/lib/observabilidad/docker-lxc/`. Dejar el catálogo privado como `/etc/homelab-docker-lxc/identidad.json`. Directorios de root en modo 0700 y ficheros en 0600. Mantener el estado que administra systemd en `/var/lib/homelab-docker-lxc/`.
2. Validar las unidades con `systemd-analyze verify` e instalar las dos plantillas en `/etc/systemd/system/` en modo 0644. Ejecutar `systemctl daemon-reload` una vez. Para probar sin publicar, ejecutar `python3 -IB /usr/local/lib/observabilidad/docker-lxc/puente.py identidad --comprobar`. Contrastar el inventario con el motor. El ensayo usa un estado desechable.
3. Definir `motor=identidad` y ejecutar `systemctl start homelab-docker-lxc@${motor}.service`. Comprobar desde el LXC central que el archivo nuevo aparece en el socket, el lector publica éxito y el indicador de error de textfile sigue en cero. Activar `systemctl enable --now homelab-docker-lxc@${motor}.timer`. Tras dos ciclos, verificar en el destino con `python3 -IB tests/pilotos.py motores --docker-local --motor identidad --stdin < opcionales/motores.json`. Repetir para los motores previos. Comprobar los selectores y las tasas en Grafana.
4. Si el origen falla o el presupuesto se supera, se publica solo la fecha y el fallo de ese motor. El estado acumulado se conserva. Si falla la entrega, comprobar la edad del último archivo. A los 180 s se ocultan los datos antiguos. Vigilar también la unidad y el trabajo completo, ya que el canal es compartido.
5. Para retirar esa fuente, ejecutar `systemctl disable --now homelab-docker-lxc@${motor}.timer`, esperar a que finalice su servicio y trasladar únicamente `/var/lib/homelab-docker-textfile/homelab_lxc_identidad.prom` del destino a una reserva privada fuera del directorio. Conservar su estado y catálogo en privado. Verificar en la ronda siguiente la desaparición de las series actuales y la salud de los demás motores. Retirar las plantillas comunes y recargar systemd solo al retirar la última fuente del puente. Mantener intactos el socket, el lector central y el histórico.

### Comprobación de una reserva detenida

La [migración a Compose](../../sqlserver/README.md) conserva el contenedor original para la vuelta atrás. Cuenta en «Detenidos» y en «Sin catálogo». No tiene etiquetas de Compose. La única réplica que ofrece detalle es la activa. Antes de validar las métricas, comprobar en Docker que el original coincide con el ID reservado, está en estado `exited` con salida cero, tiene desactivado el reinicio y existe un único escritor del volumen.

En la comprobación de ese motor, añadir `--reserva-detenida` junto a `--docker-local --motor "$motor"` en [pilotos.py](../tests/pilotos.py). Se exige exactamente un contenedor sin catálogo en estado `exited` y coincidencia de los siete recuentos de estado con las réplicas identificadas y la reserva. El lector conserva los totales y no exporta el ID. Estas métricas por sí solas no permiten acreditar la identidad del contenedor detenido. En los demás motores mantener la verificación estricta por defecto. Retirar la opción si se retira la reserva en otra intervención autorizada.

## Ensayo aislado

Desde `stacks/observabilidad`, con Docker local y el binario de Node Exporter 1.9 disponible, ejecutar las siguientes pruebas. Si el binario está fuera del PATH, definir `NODE_EXPORTER` con su ruta absoluta. Preparar [Playwright y Chromium](../docs/pruebas.md) para el ensayo de Grafana.

```bash
python3 -B -m unittest discover -s colectores
colectores/probar_local.sh
export OUT="$(mktemp -d)"
FASE_DOCKER=1 KUMA=1 bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  for motor in metricas identidad remoto; do
    python3 -B tests/pilotos.py motores --docker-local --motor "$motor"
  done
  python3 -B tests/pilotos.py motores
  node tests/pilotos.cjs
  ARGS="&var-motor=metricas&var-proyecto=observacion&var-servicio=paneles" node tests/visual.cjs homelab-motores
'
```

El ensayo del canal usa una carpeta privada, un descriptor heredado y un Prometheus aislado sin red. Acorta el intervalo a seis segundos. Deben entrar tres indicadores de éxito, tres contadores y un indicador de error de textfile. Se descarta la serie de control. Grafana usa datos sintéticos. Se esperan dos series ausentes en el panel 14 del motor central porque la muestra del LXC omite la E/S de disco. La VM conserva las dos.

## Preparación de la primera instalación

Solo tras autorizar el piloto, en el LXC central. La instalación requiere un usuario y grupo `prometheus` sin acceso a Docker, un Node Exporter con `--web.systemd-socket` y Prometheus con GID 65534, que en este LXC corresponde a `nogroup`. Para otro GID, adaptar y verificar el grupo antes de crear el socket. Confirmar que no hay remapeo de usuarios de Docker. La carpeta exterior de modo 0700 limita el acceso a root en el LXC. El montaje de solo lectura empieza en la subcarpeta `canal`, accesible para el proceso de Prometheus.

1. Guardar y verificar el [corte RAPL](../docs/archivo.md) y comprobar espacio, retención, destinos y volumen de Prometheus. Verificar los alias del [catálogo privado](docker.example.json) con las etiquetas del motor. El alias de motor debe ser exclusivo.
2. Trabajar desde una copia privada de esta carpeta, con el catálogo adaptado como `docker.json` de modo 0600. Comprobar que todas las rutas de destino son nuevas y de confianza. Si ya hay un lector o una unidad, revisar el despliegue existente antes de actualizar.
3. Preparar el [Compose candidato](preparar_local.py) fuera de la carpeta de aprovisionamiento. La utilidad compara el modelo efectivo con el original y permite solo el nuevo montaje y el [trabajo filtrado](docker-local.yaml). Ningún cambio entra en el Compose base del repositorio.

```bash
set -euo pipefail
umask 077
lector=$PWD
cd "${STACK:?Ruta del stack activo}"
reserva=$(mktemp -d /root/piloto-docker.XXXXXXXX)
cp -p compose.yaml "$reserva/anterior.yaml"
python3 -IB "$lector/preparar_local.py" compose.yaml "$reserva/candidato.yaml"
docker compose --project-directory "$PWD" -f "$reserva/candidato.yaml" config --format json |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["configs"]["prometheus"]["content"])' |
  docker compose exec -T prometheus promtool check config /dev/stdin
```

La ruta del textfile cambia exclusivamente en la copia de la unidad del piloto. El agente general no debe publicar ninguna de estas métricas.

```bash
install -d -m 0700 /var/lib/homelab-docker-private
install -d -m 0711 /var/lib/homelab-docker-private/canal
install -d -m 0750 -g prometheus /var/lib/homelab-docker-textfile
install -d -m 0700 /etc/homelab-metricas
install -d -m 0755 /usr/local/lib/homelab
install -m 0600 "$lector/docker.json" /etc/homelab-metricas/
install -m 0644 "$lector/recolectar.py" /usr/local/lib/homelab/
sed 's@/var/lib/prometheus/node-exporter@/var/lib/homelab-docker-textfile@g' \
  "$lector/homelab-docker.service" > "$reserva/homelab-docker.service"
install -m 0644 "$reserva/homelab-docker.service" "$lector/homelab-docker.timer" \
  "$lector"/homelab-textfile.{socket,service} /etc/systemd/system/
systemd-analyze verify /etc/systemd/system/homelab-{docker.service,docker.timer,textfile.socket,textfile.service}
systemctl daemon-reload
systemctl start homelab-docker.service homelab-textfile.socket
curl -fsS --unix-socket /var/lib/homelab-docker-private/canal/metrics.sock http://localhost/metrics |
  grep -E '^homelab_docker_(success|running|healthy|unchecked|unmapped)|^node_textfile_scrape_error'
```

Contrastar la salida con Docker. Exigir éxito, cero errores de textfile y todas las réplicas previstas. Confirmar que el agente TCP general sigue sin estas series. Activar únicamente `homelab-docker.timer` y `homelab-textfile.socket` con `systemctl enable --now`. El servicio de textfile arranca al recibir la primera conexión. Comprobar la segunda ronda.

## Aplicación y retorno

Recrear solo Prometheus en la ventana autorizada. Mantener el mismo volumen, la imagen local, el resto de destinos y los límites de retención. Comprobar que el original no cambió antes de sustituirlo.

```bash
cmp compose.yaml "$reserva/anterior.yaml"
cambio=$(mktemp ./compose-piloto.XXXXXXXX)
cp "$reserva/candidato.yaml" "$cambio"
chmod --reference=compose.yaml "$cambio"
mv -T "$cambio" compose.yaml
docker compose up -d --wait --wait-timeout 90 --no-deps --force-recreate --pull never prometheus
```

Verificar el volumen, los destinos anteriores y `up{job="docker-local"}`, la fecha inicial de RAPL, la retención activa, las sondas de Kuma y la ausencia de duplicados por motor. Tras dos recogidas válidas ejecutar `python3 -IB tests/pilotos.py motores --docker-local --stdin < opcionales/motores.json` desde una copia privada de las pruebas en el LXC. Verificar el selector de motor en Grafana. Comparar CPU, memoria, errores y bloques a las 24 horas y tras compactación para revisar la proyección de retención.

Si falla la activación o la comprobación, restituir `$reserva/anterior.yaml` por sustitución atómica y repetir la misma orden de Compose para Prometheus. Verificar los destinos originales. Deshabilitar y detener el temporizador y el socket nuevos, esperar al final del lector y detener el servicio privado. Retirar a la reserva solo las cuatro unidades creadas, recargar systemd y guardar el catálogo, el estado y la última muestra en privado. Mantener el agente compartido, los volúmenes y los históricos.
