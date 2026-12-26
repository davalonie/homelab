# Monitorización del HDD de bibliotecas

La VM Debian recibe el disco USB por passthrough. El lector publica datos en el directorio textfile del Node Exporter existente. Así se mantiene el filtro de montajes de Debian. No hace falta abrir puertos, dar acceso al disco a Grafana ni iniciar otro exportador.

| Vista | Datos |
| --- | --- |
| 07 · Almacenamiento | Montaje, espacio, actividad, caudal, operaciones, latencia y previsión del HDD. Se conservan las gráficas del host y el NVMe. |
| 07b · Salud NVMe | SMART del SSD del host. Mantiene su lector y sus límites propios. |
| 07c · Salud HDD | Energía, temperatura, sectores, CRC, ciclos, horas, último autotest y estado del sondeo. |

## Recogida en Debian

El [lector](hdd.py) está pensado para un único HDD SATA sobre USB con SAT, partición ext4 directa y contadores ATA compatibles. Los identificadores se guardan en la VM. Las nuevas métricas publican el nombre de dispositivo del kernel solo en `homelab_hdd_device_info`. Las consultas cruzan ese dato con las series nativas de E/S por trabajo, instancia y dispositivo. Si cambia la letra, se conserva la selección del disco mediante su WWN.

- Cada minuto, `fs` comprueba WWN y UUID, la relación física entre disco y partición y el montaje de la VM. Toma la capacidad del sistema de archivos abierto y consulta los errores de ext4. Los estados de montaje son 0 ausente o incorrecto, 1 lectura y escritura, 2 solo lectura. Si falta el montaje, se omite la capacidad para evitar atribuir el espacio de la raíz al HDD.
- Cada diez minutos, `smart` ejecuta [smartctl](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) con `-d sat -n standby,3,5`. El código 3 señala reposo, el 5 indica que la consulta energética no está soportada. El lector omite los atributos durante el reposo. El gráfico muestra muestras puntuales. Los puentes USB pueden comportarse de forma distinta y hay que comprobar el resultado con el dispositivo real.
- Los lectores reemplazan cada archivo de forma atómica. Las vistas descartan muestras de más de tres minutos para el montaje y de más de 1.300 segundos para SMART. Sin operaciones no se calcula latencia. La previsión requiere un descenso del espacio disponible y 150 muestras horarias en siete días. Las cargas iniciales pueden sesgarla.
- La ausencia de E/S no demuestra reposo. Compara los incrementos de arranques y paradas con los ciclos de carga de cabezales. El lector no programa autotests, no fuerza el reposo y no modifica las opciones de energía. Mantén smartd para la supervisión local.

## Instalación del lector

Usa la [guía de montaje](../../../docs/discos.md). Verifica antes los dispositivos y el usuario de Node Exporter. Este ejemplo presupone el grupo `prometheus` y el directorio textfile de Debian. Conserva una copia privada antes de actualizar una instalación existente. Ejecuta estos pasos en Bash desde `colectores/` en la VM con permisos de administración.

Guarda en `/etc/homelab-metricas/hdd.json` un objeto privado con los campos `wwn` (0x seguido de 16 dígitos hexadecimales en minúsculas), `uuid` (UUID del sistema de archivos) y `mount` (ruta absoluta sin espacios). Usa un directorio de root con modo 700 y archivo con modo 600. El ejemplo instala la excepción de acceso al disco exclusivamente en la instancia SMART.

```bash
(
  set -eu
  test -d /var/lib/prometheus/node-exporter
  install -d -m 755 /usr/local/lib/homelab
  install -m 644 hdd.py /usr/local/lib/homelab/
  install -m 644 homelab-hdd@.service homelab-hdd@{fs,smart}.timer /etc/systemd/system/
  instance=smart
  dropin=/etc/systemd/system/homelab-hdd@${instance}.service.d
  install -d -m 755 "$dropin"
  python3 -I -B - "$dropin/device.conf" <<'PY'
import json, runpy, sys
from pathlib import Path
reader = runpy.run_path("/usr/local/lib/homelab/hdd.py")
cfg = json.loads(Path("/etc/homelab-metricas/hdd.json").read_text())
config, filesystem = reader["config"], reader["filesystem"]
disk, part, mount = config(cfg)
if filesystem(disk, part, mount)["mount_state"] != 1:
    raise SystemExit("Comprueba identidad y montaje antes de activar el lector")
template = Path("hdd_smart.conf.example").read_text()
with Path(sys.argv[1]).open("x") as handle:
    handle.write(template.replace("@WWN@", cfg["wwn"]))
PY
  systemctl daemon-reload
  systemd-analyze verify homelab-hdd@{fs,smart}.timer
  systemctl start homelab-hdd@{fs,smart}.service
  grep -qx 'homelab_hdd_fs_success 1' /var/lib/prometheus/node-exporter/homelab_hdd_fs.prom
  grep -qx 'homelab_hdd_smart_success 1' /var/lib/prometheus/node-exporter/homelab_hdd_smart.prom
  systemctl enable --now homelab-hdd@{fs,smart}.timer
)
```

Comprueba en Prometheus que `node_textfile_scrape_error{host="debian"}` vale 0 y `homelab_hdd_mount_state{host="debian"}` vale 1. Si una unidad no puede leer el disco, revisa su registro y la compatibilidad con SAT. No amplíes los permisos del grupo de Node Exporter sobre los dispositivos.

## Grafana y alertas

[El generador](vista_hdd.py) produce dos JSON. Por defecto utiliza la base pública. Para conservar personalizaciones, indica copias privadas de las dos vistas instaladas con `--discos` y `--nvme`. No subas los JSON generados a Git. Prepara la salida en un directorio vacío.

```bash
destino=$(mktemp -d)
python3 -B vista_hdd.py "$destino"
python3 -B -m unittest discover -s . -p test_hdd.py
python3 -B probar_hdd.py
```

El último comando necesita `promtool`. Prueba la selección entre dos discos, las unidades de latencia, la caducidad de datos y las [reglas de alerta](hdd.rules.yaml). Instala los dos archivos generados en el directorio de aprovisionamiento de Grafana con permisos de lectura para el contenedor. Verifica los paneles importados. La plantilla 07b permanece intacta.

Añade el grupo `bibliotecas_usb` una sola vez a la lista `groups` del fichero activo de reglas. Conserva los demás grupos. Comprueba el fichero combinado con `promtool check rules` y la configuración completa con `promtool check config`. Si Docker monta un fichero individual, conserva el inodo para que el contenedor vea el cambio. Recarga Prometheus con SIGHUP y espera una evaluación completa. Comprueba la salud de cada regla en `/api/v1/rules`.

Las siete alertas cubren recogida interrumpida, montaje ausente o de solo lectura, espacio disponible inferior al 5 %, fallo de sondeo SMART, salud del disco o errores ext4, incremento de CRC o sectores reasignados y temperatura de al menos 50 °C durante 11 minutos. Este último es un umbral operativo ajustable. Las reglas se evalúan localmente. El envío de notificaciones requiere un canal adicional.

## Reversión

Restaura el fichero de reglas anterior conservando su inodo, valida y recarga Prometheus. Restaura la vista 07 y retira el JSON de 07c del directorio aprovisionado. Deshabilita y detén ambos temporizadores con `systemctl disable --now homelab-hdd@{fs,smart}.timer`. Espera a que terminen las lecturas en curso y retira los dos archivos `homelab_hdd_*.prom`. Conserva la configuración privada para recuperar el lector. El montaje y los servicios que usan las bibliotecas funcionan independientemente de estos temporizadores.
