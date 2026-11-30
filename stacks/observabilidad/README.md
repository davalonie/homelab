# Observabilidad

Uptime Kuma comprueba los servicios y envía los avisos. Prometheus recoge métricas de Node Exporter en Proxmox y en la VM Debian cada 15 segundos. Grafana incluye el panel **Homelab · Proxmox y Debian** con disponibilidad de los exportadores, CPU, memoria, disco, red y potencia RAPL. El despliegue previsto sitúa los tres servicios en un LXC separado de la VM. Una caída del miniPC también detiene el LXC.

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

El mismo LXC reúne observabilidad y gestión. En su copia del repositorio, `stacks/observabilidad` contiene el Compose de Kuma, Prometheus y Grafana. En `stacks/gestion` se planifican las herramientas de administración. [Plan de gestión](../gestion/README.md)

Dentro del LXC, instala Docker Engine y el complemento Compose desde el repositorio oficial para la versión de Debian instalada. El campo `configs.content` requiere Compose 2.23.1 o posterior. Instala también `git`, `curl` y `openssl`. [Docker en Debian](https://docs.docker.com/engine/install/debian/)

Para una instalación nueva, prepara la copia con las dos carpetas dentro del LXC.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch main https://github.com/davalonie/homelab.git /opt/homelab
git -C /opt/homelab sparse-checkout set stacks/observabilidad stacks/gestion
```

Si ya tienes la copia con observabilidad, ejecuta `git -C /opt/homelab sparse-checkout add stacks/gestion`. Puedes comprobar la selección con `git -C /opt/homelab sparse-checkout list` y actualizar ambas carpetas con `git -C /opt/homelab pull --ff-only`.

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

El panel utiliza los nombres de métricas predeterminados del colector `rapl` de Node Exporter. En el M920q deben aparecer las dos series anteriores. La tasa de cambio de julios por segundo durante cinco minutos da la potencia media en vatios. Se muestran el paquete del procesador y la DRAM por separado. Medir en el enchufe incluiría también almacenamiento, ventiladores y pérdidas de la fuente. [Node Exporter](https://github.com/prometheus/node_exporter) · [Contadores de energía de Linux](https://docs.kernel.org/power/powercap/powercap.html)

## Arranque y comprobación

Desde `stacks/observabilidad/` **en el LXC**, aplica el Compose completo y comprueba el estado de los dos exportadores.

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=up{job="node"}'
```

Los dos resultados, `proxmox` y `debian`, deben valer `1`. Si alguno vale `0`, consulta su `lastError` en `http://127.0.0.1:9090/api/v1/targets` desde el LXC y comprueba la dirección y el cortafuegos. En Grafana entra como `admin` con el valor de `secrets/grafana_password` y abre **Dashboards → Homelab · Proxmox y Debian**. La gráfica de potencia comienza al recibir dos muestras. Prometheus conserva hasta 15 días de datos, con un límite de 4 GiB para los bloques más el espacio del registro de escritura y los datos recientes. [Almacenamiento de Prometheus](https://prometheus.io/docs/prometheus/latest/storage/)


## Ampliaciones pendientes

El Compose actual incluye Kuma, Prometheus y Grafana. Node Exporter se prepara en los dos sistemas que se van a medir. Quedan como propuestas un exportador para la API de Proxmox y cAdvisor para los contenedores de la VM. Alloy y Loki se valorarán para enviar y conservar logs. Grafana Cloud es la opción elegida para vigilancia externa. Quedan por definir el mecanismo de aviso por ausencia de datos y sus credenciales. El OIDC de Grafana también está pendiente.
