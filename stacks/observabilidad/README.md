# Observabilidad

Uptime Kuma comprueba los servicios y envía los avisos. Prometheus recoge métricas de Node Exporter en Proxmox y en la VM Debian cada 15 segundos. Grafana incluye el panel **Homelab · Proxmox y Debian** con disponibilidad de los exportadores, CPU, memoria, disco, red y potencia RAPL. Los tres servicios viven en un LXC separado de la VM. Una caída del miniPC también detiene el LXC.

## Preparar el LXC

En Proxmox, usa la plantilla Debian estándar ya descargada. Para dos exportadores, empieza con un LXC no privilegiado de 2 vCPU, 2 GiB de RAM y 24 GiB de disco. Habilita `nesting` y `keyctl` para Docker y el arranque automático del invitado. Asigna una IP privada estable, mediante reserva DHCP o configuración estática, y usa el DNS privado que resuelve los nombres de Caddy. [Contenedores de Proxmox](https://pve.proxmox.com/pve-docs/chapter-pct.html)

Ejecuta este bloque una vez como `root@proxmox`. El ejemplo selecciona una plantilla de `local`, usa `local-lvm` para el disco y pide DHCP en `vmbr0`. Ajusta esos nombres a tu nodo con `pvesm status` y `qm config 200`. Si usas una dirección estática, sustituye `ip=dhcp` por `ip=IP_LIBRE/PREFIJO,gw=PUERTA_DE_ENLACE`.

```bash
CTID=$(pvesh get /cluster/nextid)
PLANTILLA=$(pveam list local | awk '$1 ~ /:vztmpl\/debian-[0-9]+-standard_.*_amd64\.tar\./ {print $1}' | sort -V | tail -n 1)
if [ -n "$PLANTILLA" ]; then
  pct create "$CTID" "$PLANTILLA" --hostname observabilidad --ostype debian \
    --unprivileged 1 --features nesting=1,keyctl=1 --cores 2 --memory 2048 \
    --swap 512 --rootfs local-lvm:24 --net0 name=eth0,bridge=vmbr0,ip=dhcp \
    --onboot 1 && pct start "$CTID" && pct enter "$CTID"
else
  echo 'Comprueba en qué almacenamiento está la plantilla con pvesm status --content vztmpl.'
fi
```

Dentro del LXC, instala Docker Engine y el complemento Compose desde el repositorio oficial para la versión de Debian instalada. El campo `configs.content` requiere Compose 2.23.1 o posterior. Instala también `git`, `curl` y `openssl` y coloca el repositorio del homelab en `/opt/homelab`. [Docker en Debian](https://docs.docker.com/engine/install/debian/)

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

En `.env`, sustituye `PROXMOX_TARGET` y `DEBIAN_TARGET` por la dirección privada y el puerto de cada exportador. Si cambias `OBS_DATA_DIR`, prepara allí los mismos tres directorios. Para el primer acceso, con SSH habilitado en el LXC, abre un túnel desde tu ordenador y visita `http://localhost:3001` para Kuma y `http://localhost:3000` para Grafana.

```bash
ssh -N -L 3001:127.0.0.1:3001 -L 3000:127.0.0.1:3000 usuario@IP_DEL_LXC
```

Para acceder desde la LAN o Caddy, ajusta `OBS_BIND` a la IP privada del LXC y limita en el cortafuegos de Proxmox quién puede llegar a 3001 y 3000. Completa el alta del primer administrador de Kuma desde el equipo de administración antes de dar acceso a más clientes. Prometheus escucha en el puerto 9090 de loopback del LXC.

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
