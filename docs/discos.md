# Bibliotecas en un disco USB

La VM Debian recibe el dispositivo USB completo desde Proxmox y monta su partición ext4 por UUID. Solo Debian monta ese sistema de archivos. Los LXC y el disco de arranque de la VM siguen en almacenamiento local. Los identificadores, las rutas de producción y las unidades generadas se guardan fuera del repositorio.

```mermaid
flowchart LR
    USB[Disco USB] -->|USB passthrough| VM[VM Debian]
    SSD[SSD] --> VM
    VM -->|ext4 por UUID| HDD[Bibliotecas]
    VM --> Local[Estado local]
    HDD --> M[Música y bibliotecas por cuenta]
    HDD --> V[Películas, series y descargas]
    HDD --> I[Fototeca, vídeos y volcados]
    Local --> A[Aplicaciones, bases de datos y cachés]
    Local --> P[Miniaturas, perfiles y caché de Immich]
```

| Proyecto | Disco externo | Disco local |
| --- | --- | --- |
| [Música](../stacks/music/README.md) | `MUSIC_DIR` completo, incluidos `.store` y los enlaces de cada cuenta | `MUSIC_RUNTIME_DIR` con bases de datos, claves, caché y estado de Navidrome |
| [Media](../stacks/media/README.md) | `MEDIA_DATA_DIR` con `library` y `torrents` | `MEDIA_CONFIG_DIR` y `MEDIA_CACHE_DIR` |
| [Immich](../stacks/immich/README.md) | `UPLOAD_LOCATION` con originales, vídeos y volcados | PostgreSQL, modelos, `SERVER_CACHE_LOCATION`, `THUMB_LOCATION` y `PROFILE_LOCATION` |

## Montaje en Debian

Si ya existe un sistema de archivos, conserva la partición y su contenido. Antes de entregar el USB a la VM, comprueba los usuarios del montaje, desmonta en el host y desactiva su montaje automático allí. Conserva una copia privada de ambas configuraciones. Comprueba en la VM el modelo, la serie, el UUID y la velocidad negociada. El identificador USB de fabricante y producto puede coincidir en dos discos iguales.

El siguiente ejemplo usa rutas ficticias. Crea un punto de montaje vacío, propiedad de root. Comprueba que está desmontado y vacío antes de protegerlo con `chattr +i` si el sistema local lo admite. El atributo se aplica al directorio subyacente. No lo apliques a la raíz del disco montado.

```fstab
UUID=<UUID_EXT4> /mnt/bibliotecas ext4 defaults,noatime,nofail,nosuid,nodev,x-systemd.device-timeout=15s 0 2
```

Valida con `findmnt --verify`, recarga systemd y arranca la unidad de montaje. Comprueba `findmnt -rn -M /mnt/bibliotecas -S UUID=<UUID_EXT4> -t ext4 -O rw` con el UUID real antes de crear directorios o copiar datos. Mantén vacío el directorio subyacente. Si falla el USB, `nofail` permite continuar el arranque. Un fallo físico en plena escritura aún puede bloquear la E/S o dañar archivos.

Para SMART, prueba primero el acceso desde Debian. Solo si el puente lo requiere, configura la excepción de UAS para su modelo concreto en la VM y comprueba su inclusión en el initramfs. Si la unidad de smartmontools excluye máquinas virtuales, usa un override limitado al dispositivo por WWN. La opción `-n standby,q` evita sondeos periódicos durante el reposo. El registro inicial del disco puede despertarlo. Revisa la actividad de ext4 y los escaneos de las aplicaciones antes de decidir una política de reposo.

La [monitorización del HDD](../stacks/observabilidad/colectores/hdd.md) cubre el montaje, la capacidad, la actividad y SMART en las vistas 07 y 07c.

## Configuración privada de Compose

Cada proyecto tiene una variante opcional `compose.hdd.yaml`. Añádela al final de `COMPOSE_FILE` en su propio `.env`. Los proyectos que usan únicamente almacenamiento local pueden seguir con la configuración base. Ejemplos para tres proyectos distintos:

```dotenv
# stacks/music/.env · con la integración de identidad ya configurada
COMPOSE_FILE=compose.yaml:compose.authentik.yaml:compose.hdd.yaml
MUSIC_RUNTIME_DIR=/srv/local/music
MUSIC_DIR=/mnt/bibliotecas/music
```

```dotenv
# stacks/media/.env · para la variante sin VPN con GPU Intel
COMPOSE_FILE=compose.yaml:compose.sin-vpn.yaml:compose.intel.yaml:compose.hdd.yaml
MEDIA_DATA_DIR=/mnt/bibliotecas/media
MEDIA_CONFIG_DIR=/srv/local/media/config
MEDIA_CACHE_DIR=/srv/local/media/cache
```

```dotenv
# stacks/immich/.env
COMPOSE_FILE=compose.yaml:compose.hdd.yaml
UPLOAD_LOCATION=/mnt/bibliotecas/immich
THUMB_LOCATION=/srv/local/immich/thumbs
PROFILE_LOCATION=/srv/local/immich/profile
DB_DATA_LOCATION=/srv/local/immich/postgres
SERVER_CACHE_LOCATION=/srv/local/immich/cache
```

Conserva las demás variables privadas. Valida en cada directorio con `docker compose config --quiet`. Evita compartir la salida completa de `config`, que puede contener credenciales. Mantén los UID y GID de los procesos y respeta los permisos de las carpetas privadas. Los montajes externos exigen rutas existentes. Jellyfin y Navidrome solo pueden leer sus bibliotecas.

## Migración y vuelta atrás

1. Guarda los Compose efectivos, los archivos de entorno y las claves en una ruta privada. Registra las versiones, los montajes y los inodos compartidos. Pausa la limpieza de torrents. Comprueba si hay descargas incompletas fuera de los bind mounts.
2. Con el UUID verificado, copia cada árbol con `rsync -aHAX --numeric-ids`. Pasa juntos los directorios que comparten inodos en una sola invocación por proyecto. Incluye los archivos ocultos. En Immich separa `thumbs` y `profile` al SSD y conserva los seis marcadores `.immich`. Deja los dos puntos de montaje correspondientes vacíos en el HDD.
3. Comprueba contenido, propietarios, permisos y grupos de enlaces. Una comparación con `rsync -aHAXnci --numeric-ids` permite revisar las diferencias sin aplicar cambios. Comprueba también que no haya archivos extra en el destino.
4. Detén solo los procesos del proyecto que usan el disco, repite la sincronización y verifica los cambios finales. Haz una copia coherente del estado local que necesites para revertir. No borres los originales.
5. Activa las rutas nuevas, valida la unidad del proyecto y arráncala. Comprueba los montajes reales con `docker inspect`, la salud, la lectura de un archivo y los enlaces duros. Reactiva la limpieza solo después de comprobar su simulación.
6. Si falla el cambio, detén la unidad afectada, deshabilítala y conserva el destino. Si hubo escrituras nuevas, concilia los archivos con sus bases de datos antes de restaurar las rutas anteriores. Recupera la configuración privada y las versiones originales. Evita arrancar dos instancias que escriban sobre el mismo estado.

## Arranque condicionado al montaje

[render.py](../infra/storage/render.py) genera una unidad por proyecto. Usa un directorio de proyectos con las subcarpetas `music`, `media` e `immich` y las rutas de datos indicadas arriba. Comprueba que los valores de Compose y los del generador coincidan. Las unidades se destinan a instalaciones ya inicializadas. En un primer arranque, sigue primero la guía del proyecto con el disco montado para crear sus marcadores y directorios.

Ejemplo para Media desde la raíz del repositorio en la VM, con una sesión de administración. Define `DISK_UUID` con el UUID conocido de antemano y ajusta las rutas. Para música usa `project=music`. Para Immich usa `project=immich` y añade `--local /srv/local/immich` al generador.

```bash
(
  set -eu
  project=media
  mount=/mnt/bibliotecas
  stacks=/srv/compose/stacks
  unit=homelab-$project.service
  mount_unit=$(systemd-escape --path --suffix=mount "$mount")
  findmnt -rn -M "$mount" -S "UUID=${DISK_UUID:?Falta el UUID esperado}" -t ext4 -O rw
  tmp=$(mktemp -d)
  python3 infra/storage/render.py "$project" --mount "$mount" --uuid "$DISK_UUID" \
      --stacks "$stacks" > "$tmp/$unit"
  systemd-analyze verify "/run/systemd/generator/$mount_unit" "$tmp/$unit"
  install -m 644 "$tmp/$unit" "/etc/systemd/system/$unit"
  systemctl daemon-reload
  systemctl start "$unit"
  systemctl enable "$unit"
)
```

El montaje solicita el arranque de los proyectos habilitados. Cada unidad comprueba UUID, ext4, escritura y directorios antes de ejecutar Compose. Usa `systemctl stop homelab-media.service` antes de mantenimiento y `systemctl start homelab-media.service` para recuperar el grupo. El estado `active (exited)` indica que la orden de arranque terminó. Comprueba los contenedores con `docker compose ps -a`. Un `docker compose up` manual elude las comprobaciones de systemd.

El arranque de Media presupone que qBittorrent usa la variante sin VPN. Si comparte red con una VPN, adapta primero la dependencia y la comprobación de salud del túnel. En música se conservan las tareas de preparación y conversión. Immich espera a PostgreSQL y Redis. Los demás contenedores no dependen de la unidad del disco.

Si usas el temporizador de limpieza de Media, añade estas condiciones desde la cuenta que lo gestiona. Ejecuta el ejemplo desde la raíz del repositorio con las mismas variables privadas. Ajusta `stacks` al directorio del proyecto desplegado para que la instancia coincida con la del temporizador.

```bash
(
  set -eu
  stacks=/srv/compose/stacks
  instance=$(systemd-escape --path --template=media-torrents@.service "$stacks/media")
  dropin="$HOME/.config/systemd/user/$instance.d"
  mkdir -p "$dropin"
  python3 infra/storage/render.py cleanup --mount /mnt/bibliotecas \
      --uuid "${DISK_UUID:?Falta el UUID esperado}" > "$dropin/storage.conf"
  systemctl --user daemon-reload
)
```

## Comprobaciones y recuperación

Comprueba con `systemctl show "$mount_unit" -p Wants` qué proyectos solicita el montaje. Con `systemctl show homelab-media.service -p BindsTo -p After` verifica la dependencia inversa. Para comprobar la política de cada contenedor usa `docker inspect --format '{{.Name}} {{.HostConfig.RestartPolicy.Name}} {{range .Mounts}}{{.Destination}} RW={{.RW}} {{end}}' NOMBRE`.

Para desconectar el disco, detén las unidades dependientes y desmonta mediante systemd. Ante un fallo de E/S, revisa el registro del kernel y el estado del sistema de archivos antes de volver a escribir. Tras reconectar el USB, verifica su identidad y arranca la unidad de montaje si está inactiva. Comprueba la salud de los proyectos y SMART. Tras un reinicio de Docker comprueba también las unidades del HDD, ya que el montaje puede haber seguido activo.

Reserva una ventana de mantenimiento para probar el arranque con y sin USB. Con el disco ausente, los proyectos que dependen de él deben quedar detenidos, el directorio subyacente debe seguir vacío y los servicios independientes deben arrancar. El passthrough requiere una [estrategia de copias independiente](copias.md).
