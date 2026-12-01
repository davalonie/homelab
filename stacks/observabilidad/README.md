# Observabilidad

Uptime Kuma comprueba los servicios y envía los avisos. Grafana presenta tres dashboards enlazados. Prometheus consulta Node Exporter en Proxmox y Debian, cAdvisor en la VM y la API de Proxmox a través de PVE Exporter. La VM y el LXC de observabilidad comparten el mismo host físico.

## Actualizar un despliegue existente

### VM Debian con Docker

En la VM que aloja las aplicaciones, guarda `CADVISOR_BIND=IP_PRIVADA_DE_LA_VM` en el `.env` de este directorio. Sustituye el marcador también en la comprobación. El proyecto Compose de cAdvisor es independiente de los stacks de aplicaciones y del LXC. Requiere el Docker Engine del sistema. cAdvisor lee los cgroups y accede a los sockets de Docker y containerd. Limita el acceso al puerto 8085 a la red privada de monitorización.

```bash
git -C /opt/homelab pull --ff-only
cd /opt/homelab/stacks/observabilidad
nano .env
docker compose -f compose.cadvisor.yaml up -d --wait
curl -fsS http://IP_PRIVADA_DE_LA_VM:8085/metrics |
  grep '^container_memory_working_set_bytes{' | grep -E 'name="[^"]+"' | head -5
```

Si tu clon usa sparse checkout y falta esta carpeta, ejecuta primero `git -C /opt/homelab sparse-checkout add stacks/observabilidad`. Una fila con el nombre de un contenedor confirma que cAdvisor descubre Docker. [cAdvisor](https://github.com/google/cadvisor)

### Nodo Proxmox

Consulta el nombre DNS que figura en el certificado de la API. El ejemplo utiliza la CA interna habitual de Proxmox. Si instalaste un certificado propio en pveproxy, usa su nombre DNS y la CA correspondiente. Prepara un usuario dedicado con el rol de lectura `PVEAuditor` y un token para el exportador. Ejecuta las órdenes de creación de usuario y token una sola vez. Guarda el valor del token para introducirlo en el LXC.

```bash
openssl x509 -in /etc/pve/local/pve-ssl.pem -noout -ext subjectAltName
pveum user add monitor@pve
pveum acl modify / --users monitor@pve --roles PVEAuditor
pveum user token add monitor@pve grafana --privsep 0
```

El token hereda los permisos del usuario dedicado. Copia al LXC el certificado público de la CA. Sustituye el ID cuando corresponda.

```bash
read -rp 'ID del LXC de observabilidad: ' CTID
pct exec "$CTID" -- install -d -m 700 /opt/homelab/stacks/observabilidad/secrets
pct push "$CTID" /etc/pve/pve-root-ca.pem /opt/homelab/stacks/observabilidad/secrets/pve_ca.crt
pct exec "$CTID" -- chmod 444 /opt/homelab/stacks/observabilidad/secrets/pve_ca.crt
```

### LXC de observabilidad

Actualiza el clon existente. Desde una consola Bash de root en el LXC, guarda el **valor** del token cuando te lo pida. El directorio privado protege el fichero en disco y Compose lo monta en el exportador.

```bash
git -C /opt/homelab pull --ff-only
cd /opt/homelab/stacks/observabilidad
(
  set -eu
  umask 077
  read -rsp 'Valor del token de Proxmox: ' token
  echo
  test -n "$token"
  tmp=$(mktemp secrets/.pve-token.XXXXXX)
  trap 'rm -f "$tmp"' EXIT
  printf '%s\n' "$token" > "$tmp"
  chmod 444 "$tmp"
  mv "$tmp" secrets/pve_token
)
```

Añade estas claves al `.env` **del LXC** junto a las existentes. Usa la IP privada de la VM para cAdvisor. Para la API usa un nombre incluido en el certificado y la IP de Proxmox en el bridge. Compose resuelve ese nombre a esa IP dentro del exportador y verifica el certificado con la CA copiada. El puerto 9221 queda en la red interna del Compose. [PVE Exporter](https://github.com/prometheus-pve/prometheus-pve-exporter)

```dotenv
CADVISOR_TARGET=192.0.2.40:8085
COMPOSE_PROFILES=pve
PVE_API_HOST=proxmox
PVE_API_IP=192.0.2.20
```

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=up'
```

Espera al menos un minuto para la primera consulta a Proxmox. Deben aparecer dos destinos `node`, uno `cadvisor` y uno `pve` con valor `1`. La sección de Docker necesita muestras de cAdvisor y la tabla de invitados necesita que la API responda. Las instalaciones con solo Node Exporter pueden activar estos dos orígenes por etapas.

### Dashboards y enlace a Kuma

- **Energía** muestra la potencia reciente entre dos lecturas del paquete de CPU y la DRAM, su media y los kWh del periodo, energía diaria y coste. Cambia **Tarifa (€/kWh)** usando un punto decimal. El valor inicial es 0.20. La proyección anual usa 8.760 horas y la potencia media de las últimas 168 horas al final del periodo. Prometheus comprueba que las series se remontan al principio de la semana. Los totales y el coste requieren al menos el 95 % de las muestras previstas con el intervalo de 15 segundos. La sección **Mini-PC estimado** aplica un **Margen del mini-PC (%)** editable (10 % inicial) a las lecturas de CPU y DRAM para aproximar discos, ventiladores, otros componentes y pérdidas de la fuente. Sus cuatro tarjetas muestran potencia media, energía del periodo, coste del periodo y proyección anual. Con margen 0 se obtienen las cifras de CPU y DRAM. Los huecos, reinicios y vueltas del contador pueden reducir la precisión.
- **Proxmox y LXC** conserva el enlace del dashboard anterior. Incluye CPU y memoria del host, espacio de la raíz y de `local-lvm`, red y una tabla de invitados. Usa el selector para seguir la CPU y la RAM de un LXC o de la VM.
- **Debian y Docker** muestra la RAM **en uso** (`MemTotal − MemAvailable`), la **disponible** y la caché en curvas independientes. Los rankings muestran los cinco contenedores con mayor uso actual de CPU y memoria. El selector sirve para ver el histórico individual. `1 vCPU` equivale a un núcleo ocupado y la RAM de cAdvisor es el *working set*. Para seleccionar el sistema de archivos de los datos, consulta `findmnt -T /srv/homelab` en Debian.
- **Disponibilidad · Kuma** abre los monitores existentes mediante Caddy. En su LXC, incorpora esta línea al principio de `handle @grafana` y recarga el servicio con su entorno habitual. El destino reutiliza la variable privada del proxy. [Plantilla Caddy](../../infra/caddy/Caddyfile)

```caddyfile
redir /disponibilidad https://{$KUMA_HOST:kuma.invalid}/ 302
```

## Red del LXC en Proxmox

Desde `root@proxmox`, identifica el CT de observabilidad y Pi-hole con `pct list`. El bridge privado `vmbr0` usa direcciones estáticas. Consulta la plantilla, el espacio en `local-lvm`, los invitados y las direcciones asignadas antes de reservar una IP libre. Las configuraciones de las VM pueden guardar la IP dentro del invitado. [Inventario y salida por NAT Wi-Fi](../../docs/proxmox.md)

Este ejemplo toma de Pi-hole su IP y la puerta de enlace del mismo bridge. Elegimos Pi-hole como DNS del CT para que los monitores HTTPS de Kuma resuelvan el comodín privado. Las notificaciones por nombre también dependerán de Pi-hole. Usar un resolvedor público para el CT exige decidir cómo resolverá Kuma la zona privada. La detección externa de una caída completa se tratará por separado.

En una misma sesión Bash del nodo, prepara los valores privados. Introduce la IP libre **sin** el sufijo `/24`.

```bash
CT_DNS=$(pct list | awk 'NR > 1 && $NF == "pihole" {print $1}')
RED_DNS=$(pct config "$CT_DNS" | sed -n 's/^net0: //p')
PIHOLE_IP=$(tr ',' '\n' <<< "$RED_DNS" | sed -nE 's|^ip=([0-9.]+)/24$|\1|p')
PROXMOX_IP=$(tr ',' '\n' <<< "$RED_DNS" | sed -n 's/^gw=//p')
printf 'Red de referencia: %s\n' "$RED_DNS"
read -rp 'IPv4 libre y reservada para observabilidad: ' CANDIDATA
OBS_IP=$(python3 - "$CANDIDATA" "$PROXMOX_IP" "$PIHOLE_IP" <<'PY'
from ipaddress import IPv4Address, IPv4Network
import sys

ip, gateway, dns = map(IPv4Address, sys.argv[1:])
red = IPv4Network(f"{gateway}/24", strict=False)
if ip not in red or ip in (red.network_address, red.broadcast_address, gateway, dns):
    sys.exit("Elige una dirección de host libre del /24 de vmbr0.")
print(ip)
PY
)
```

Comprueba que la referencia contiene `bridge=vmbr0` y que la puerta de enlace coincide con `ip -4 -br address show dev vmbr0`. Usa la sección que corresponda al estado del CT.

### Corregir el CT ya creado con DHCP

En la interfaz web también puedes editar **Red → eth0** para introducir la IP estática con prefijo `/24` y la puerta de enlace, y después **DNS** para indicar Pi-hole. Este bloque equivalente mantiene la MAC, el bridge y las opciones de firewall presentes en `net0`. Reinicia el CT de observabilidad que ya está en marcha para aplicar la configuración. El disco se conserva.

```bash
(
  set -eu -o pipefail
  CTID=$(pct list | awk 'NR > 1 && $NF == "observabilidad" {print $1}')
  RED=$(pct config "${CTID:?Revisa el nombre del CT en pct list}" | sed -n 's/^net0: //p')
  case ",$RED," in
    *,bridge=vmbr0,*) ;;
    *) echo 'Revisa el bridge de net0 antes de continuar.'; exit 1 ;;
  esac
  BASE=$(tr ',' '\n' <<< "$RED" | grep -vE '^(ip|gw)=' | paste -sd, -)
  pct set "$CTID" --net0 "$BASE,ip=${OBS_IP:?}/24,gw=${PROXMOX_IP:?}" --nameserver "${PIHOLE_IP:?}"
  pct reboot "$CTID"
)
```

### Crear un CT cuando todavía no existe

La plantilla de referencia es Debian 13 amd64 en `local`. El bloque propone 2 vCPU, 2 GiB de RAM, 512 MiB de swap y 16 GiB en `local-lvm`. Confirma ese volumen de plantilla con `pveam list local`. El arranque automático queda habilitado. Si el inventario confirma el orden deseado, puedes asignar `--startup order=5`. [Contenedores de Proxmox](https://pve.proxmox.com/pve-docs/chapter-pct.html)

```bash
(
  set -eu -o pipefail
  if pct list | awk 'NR > 1 && $NF ~ /^observabil(idad|ity)$/ {found=1} END {exit !found}'; then
    echo 'Ya existe el CT de observabilidad. Revisa su red en la sección anterior.'
    exit 1
  fi
  CTID=$(pvesh get /cluster/nextid)
  PLANTILLA=local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst
  pct create "$CTID" "$PLANTILLA" --hostname observabilidad --ostype debian --arch amd64 \
    --unprivileged 1 --features nesting=1,keyctl=1 --cores 2 --memory 2048 \
    --swap 512 --rootfs local-lvm:16 --onboot 1 \
    --net0 "name=eth0,bridge=vmbr0,ip=${OBS_IP:?}/24,gw=${PROXMOX_IP:?}" --nameserver "${PIHOLE_IP:?}"
  pct start "$CTID"
)
```

Comprueba la ruta y el DNS desde la consola del nodo antes de instalar Docker. La ruta por defecto debe pasar por la IP de Proxmox en `vmbr0`. Para comprobar también la zona privada, consulta después con `getent hosts` un nombre real de Caddy y verifica que devuelve su IP privada.

```bash
CTID=$(pct list | awk 'NR > 1 && $NF == "observabilidad" {print $1}')
pct exec "$CTID" -- ip -4 -br address show dev eth0
pct exec "$CTID" -- ip -4 route
pct exec "$CTID" -- getent hosts deb.debian.org
pct exec "$CTID" -- apt-get update
pct enter "$CTID"
```

## Preparar los servicios

Dentro del LXC, instala Docker Engine y el complemento Compose desde el repositorio oficial para la versión de Debian instalada. El campo `configs.content` requiere Compose 2.23.1 o posterior. Instala también `git`, `curl` y `openssl`. [Docker en Debian](https://docs.docker.com/engine/install/debian/)

Para una instalación nueva, clona el repositorio dentro del LXC y selecciona el stack de observabilidad.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch main https://github.com/davalonie/homelab.git /opt/homelab
git -C /opt/homelab sparse-checkout set stacks/observabilidad
```

Si ya tienes el clon en el LXC, usa `git -C /opt/homelab sparse-checkout set stacks/observabilidad` y actualízalo con `git -C /opt/homelab pull --ff-only`.

Desde una consola de root **del LXC**, prepara los directorios y la contraseña inicial de Grafana. Los UID 65534 y 472 corresponden a los usuarios de las imágenes de Prometheus y Grafana. El directorio privado `secrets/` protege el archivo que Grafana lee dentro del contenedor.

```bash
cd /opt/homelab/stacks/observabilidad
test -e .env || install -m 600 .env.example .env
install -d -m 700 secrets
test -s secrets/grafana_password || (umask 077 && openssl rand -hex 24 > secrets/grafana_password)
chmod 444 secrets/grafana_password
install -d -m 750 /srv/homelab/observabilidad/kuma
install -d -m 750 -o 65534 -g 65534 /srv/homelab/observabilidad/prometheus
install -d -m 750 -o 472 -g 0 /srv/homelab/observabilidad/grafana
```

En `.env`, sustituye `PROXMOX_TARGET` y `DEBIAN_TARGET` por la dirección privada y el puerto de cada exportador. Si cambias `OBS_DATA_DIR`, prepara allí los mismos tres directorios. Para servir las interfaces vía Caddy, establece `OBS_BIND` en la IP estática del LXC y configura el acceso a 3001 y 3000 desde la IP privada de Caddy. La política de firewall efectiva está pendiente de verificación. Limita el alta inicial de Kuma al administrador. Prometheus permanece en el puerto 9090 de loopback del LXC. La ruta de Tailscale y la regla NAT existentes ya cubren el nuevo invitado. [DNS, certificado wildcard y rutas de Caddy](../../docs/tailscale.md)

## Disponibilidad con Kuma

Arranca primero `docker compose up -d --wait uptime-kuma`. En el asistente de Kuma selecciona SQLite y crea el administrador. Configura estos monitores con las direcciones de tu red y un intervalo inicial de 60 segundos.

| Monitor | Tipo | Destino |
| --- | --- | --- |
| Debian | Puerto TCP | IP de la VM y puerto 22, si SSH está habilitado. Usa la IP para comprobar la VM aunque falle DNS. |
| Jellyfin | HTTP(s) | Nombre HTTPS de Jellyfin con la ruta `/health` |
| Vaultwarden | HTTP(s) | Nombre HTTPS de Vaultwarden con la ruta `/alive` |
| Immich | HTTP(s) | Nombre HTTPS de Immich con la ruta `/api/server/ping` |
| Overleaf | HTTP(s) | Nombre HTTPS de Overleaf con la ruta `/status` |

Mantén la validación TLS para las comprobaciones a través de Caddy. En **Ajustes → Notificaciones**, configura un canal accesible cuando la VM esté apagada, envía la prueba y asígnalo a los monitores. Para ensayar un aviso de caída, crea un monitor TCP temporal a un puerto cerrado, asígnale el canal, espera el aviso y elimina ese monitor. [Uptime Kuma](https://github.com/louislam/uptime-kuma)

## Métricas de los dos hosts

Permite TCP 9100 desde la IP del LXC hacia el nodo Proxmox y la VM Debian y restringe las conexiones desde otras redes. Ejecuta estos comandos como root **en ambos hosts**.

```bash
apt-get update
apt-get install --no-install-recommends prometheus-node-exporter
systemctl enable --now prometheus-node-exporter
curl -fsS http://127.0.0.1:9100/metrics | grep '^node_uname_info'
```

**Solo en el nodo Proxmox**, el exportador necesita leer los archivos `energy_uj` del kernel. La regla udev da lectura al grupo `prometheus` sobre esos contadores Intel y se reaplica al aparecer los dispositivos. Con `CTID` igual al ID del LXC que contiene esta copia del repositorio, ejecuta los comandos en Proxmox.

```bash
pct pull "$CTID" /opt/homelab/stacks/observabilidad/70-homelab-rapl.rules /etc/udev/rules.d/70-homelab-rapl.rules
udevadm control --reload-rules
udevadm trigger --action=change --subsystem-match=powercap
udevadm settle
curl -fsS http://127.0.0.1:9100/metrics | grep -E '^node_rapl_(package|dram)_joules_total'
```

El panel utiliza los nombres de métricas predeterminados del colector `rapl` de Node Exporter. En el M920q deben aparecer las dos series anteriores. La gráfica **Potencia reciente · CPU y DRAM** muestra la potencia conjunta entre dos lecturas consecutivas (normalmente 15 s). Al ampliar el rango de tiempo, cada punto conserva el máximo observado en su intervalo. La gráfica de cinco minutos muestra la potencia media del procesador y de la DRAM por separado. Medir en el enchufe incluiría también almacenamiento, ventiladores y pérdidas de la fuente. [Node Exporter](https://github.com/prometheus/node_exporter) · [Contadores de energía de Linux](https://docs.kernel.org/power/powercap/powercap.html)

## Arranque y comprobación

Desde `stacks/observabilidad/` **en el LXC**, aplica el Compose completo y comprueba el estado de los dos exportadores.

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=up{job="node"}'
```

Los dos resultados, `proxmox` y `debian`, deben valer `1`. Si alguno vale `0`, consulta su `lastError` en `http://127.0.0.1:9090/api/v1/targets` desde el LXC y comprueba la dirección y el cortafuegos. En Grafana entra como `admin` con el valor de `secrets/grafana_password` y busca los dashboards con la etiqueta `homelab`. La gráfica de potencia comienza al recibir dos muestras. Prometheus conserva hasta 15 días de datos, con un límite de 4 GiB para los bloques más el espacio del registro de escritura y los datos recientes. [Almacenamiento de Prometheus](https://prometheus.io/docs/prometheus/latest/storage/)


## Ampliaciones pendientes

Alloy y Loki se valorarán para enviar y conservar logs. Grafana Cloud es la opción elegida para vigilancia externa. Quedan por definir el mecanismo de aviso por ausencia de datos y sus credenciales. El OIDC de Grafana también está pendiente.
