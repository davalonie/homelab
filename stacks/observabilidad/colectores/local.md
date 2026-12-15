# Piloto de Docker en el LXC central

La lectura del motor local se puede aislar del Node Exporter general del LXC. El lector de Docker escribe un archivo privado por minuto. Una segunda instancia del binario instalado de Node Exporter recibe conexiones en un socket Unix de systemd y solo lee ese archivo. Prometheus monta en lectura la carpeta del canal y consulta el trabajo `docker-local` cada minuto. El socket del motor Docker queda fuera de ambos procesos de métricas.

La opción [`__unix_socket__` de Prometheus](https://prometheus.io/docs/prometheus/latest/configuration/configuration/#relabel_config) se ha probado con la imagen fijada en Compose, junto con [textfile de Node Exporter](https://github.com/prometheus/node_exporter#textfile-collector) y la activación por descriptor de systemd. La entrada de red del agente general permanece intacta. El nuevo servicio tiene un límite de 48 MiB. El lector se ejecuta por rondas y conserva los contadores en un directorio diferente.

## Piloto activo

Se agregó el motor del LXC central a **04b · Docker Compose** mediante su selector existente. El lector publica 59 series de Docker. Prometheus conserva además el indicador de textfile y cinco series automáticas. A 60 segundos, las 65 series equivalen a unos 8,4 millones de muestras en 90 días. La estimación de 8 a 16 MiB de datos comprimidos a 1–2 bytes por muestra excluye bloques temporales, índices y WAL.

La primera revisión dio unos 10,4 MiB de memoria proporcional (PSS) para la instancia privada de Node Exporter, un máximo transitorio de unos 21 MiB para el lector y unos 0,13 segundos de CPU por ronda. Son observaciones iniciales. Se comprobaron los seis destinos, la misma imagen y volumen, el inicio del histórico RAPL y 15 segundos entre lecturas durante el cambio. El agente general siguió sin publicar las series nuevas.

En una reproducción local del JSON activo con muestras reales se contrastaron el inventario, las sondas y el diagnóstico. Solo aparecen tasas tras dos lecturas. El LXC no facilita E/S individual ni cuotas explícitas en los contenedores observados. El panel activo de disco indica «Datos insuficientes». El [generador de la siguiente entrega](../propuestas/fase_docker.py) muestra «Sin E/S atribuible». Los demás motores LXC siguen pendientes.

## Ensayo aislado

Desde `stacks/observabilidad`, con Docker local y el binario de Node Exporter 1.9 disponible, ejecutar las siguientes pruebas. Si el binario está fuera del PATH, definir `NODE_EXPORTER` con su ruta absoluta. Preparar [Playwright y Chromium](../docs/pruebas.md) para el ensayo de Grafana.

```bash
python3 -B -m unittest discover -s colectores
colectores/probar_local.sh
export OUT="$(mktemp -d)"
FASE_DOCKER=1 KUMA=1 bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  python3 -B tests/pilotos.py motores --docker-local
  python3 -B tests/pilotos.py motores
  node tests/pilotos.cjs
  ARGS="&var-motor=metricas&var-proyecto=observacion&var-servicio=paneles" node tests/visual.cjs homelab-motores
'
```

El ensayo del canal usa una carpeta privada, un descriptor heredado y un Prometheus aislado sin red. Acorta el intervalo a seis segundos. Deben entrar el indicador Docker y el error de textfile, y descartarse la serie de control. Grafana usa datos sintéticos. Se esperan dos series ausentes en el panel 14 del motor central porque la muestra del LXC omite la E/S de disco. La VM conserva las dos.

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

Verificar el volumen, los destinos anteriores y `up{job="docker-local"}`, la fecha inicial de RAPL, la retención activa, las sondas de Kuma y la ausencia de duplicados por motor. Tras dos recogidas válidas ejecutar `python3 -IB tests/pilotos.py motores --docker-local --stdin < opcionales/motores.json` desde una copia privada de las pruebas en el LXC. Verificar el selector de motor en Grafana. Comparar CPU, memoria, errores y bloques a las 24 horas y tras compactación antes de ampliar.

Si falla la activación o la comprobación, restituir `$reserva/anterior.yaml` por sustitución atómica y repetir la misma orden de Compose para Prometheus. Verificar los destinos originales. Deshabilitar y detener el temporizador y el socket nuevos, esperar al final del lector y detener el servicio privado. Retirar a la reserva solo las cuatro unidades creadas, recargar systemd y guardar el catálogo, el estado y la última muestra en privado. Mantener el agente compartido, los volúmenes y los históricos.
