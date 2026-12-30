# Observabilidad

Grafana, Prometheus, Uptime Kuma, PVE Exporter, Alloy, Loki y el archivo energético comparten un LXC. Para una instalación nueva empieza por [preparar los servicios](#preparar-los-servicios).

## Arquitectura de observabilidad

[![Flujo de métricas desde Proxmox, Debian y las aplicaciones hasta el LXC de observabilidad y los paneles de Grafana](docs/Arquitectura%20de%20observabilidad.png)](docs/Arquitectura%20de%20observabilidad.png)

[Ampliar el diagrama](docs/Arquitectura%20de%20observabilidad.png) · [Arquitectura general del homelab](../../README.md#arquitectura) · [Mapa de paneles](docs/arquitectura.md)

El diagrama es anterior a la separación de **03b · VM Debian** y **04 · Docker**. Consulta el [mapa actual](docs/arquitectura.md) para ver las 28 vistas activas. Desde **06 · Red** abre [06b · DNS](colectores/envio/README.md) para comparar consultas, bloqueos, caché y errores de Pi-hole.

Las flechas moradas siguen el flujo de los datos. Prometheus consulta periódicamente Node Exporter en Proxmox y Debian, cAdvisor en la VM, PVE Exporter y Uptime Kuma. Grafana consulta Prometheus y muestra también el informe histórico que el proceso diario genera a partir de los cierres de energía guardados en SQLite.

El ámbar discontinuo refleja la planificación original del diagrama. [Proxy, VPN, aplicaciones, identidad y eventos](docs/servicios-activos.md) ya están activos. Desde **08** se abren **08b · Seguridad de RustDesk**, **08c · Nginx** y **08d · Registro de actividad**. [El desglose de respuestas 2xx](docs/servicios-activos.md#cómo-interpretar-una-ráfaga-de-nginx) distingue API, HTML, estáticos y otros en 08c y en las ráfagas de 08d. [La investigación en 08d](docs/servicios-activos.md#detalle-opcional-con-ip-y-país) permite filtrar por IP, alias y país y abrir la auditoría de RD Panel. Un único Alloy lee eventos filtrados de Caddy, RustDesk y Nginx y los entrega a Loki. El [HDD de bibliotecas](colectores/hdd.md) está integrado en 07 y 07c. Sigue pendiente la integración de las copias independientes.

## Centro de control

Empieza en **01 · Homelab**. Comprueba primero la recogida de métricas y el estado de los invitados. Abre Kuma para contrastar la experiencia de los clientes. Pulsa un nombre de Proxmox o una barra de Docker para investigar el recurso sin perder el intervalo. El botón **Explorar** descubre las vistas por etiqueta. En [10 · Bases de datos](colectores/sql.md) puedes revisar sesiones, bloqueos, espacio, registro y E/S de SQL Server. La lectura privada se renueva cada minuto.

[![Resumen de Grafana con datos sintéticos](docs/capturas/fase1/resumen-1366.png)](docs/galeria.md)

| Guía | Contenido |
| --- | --- |
| [Entrega](docs/entrega.md) | Progreso, alcance y lista de archivos. |
| [Arquitectura de paneles](docs/arquitectura.md) | Distribución acordada de las familias 01 a 14 y alcance de cada servicio. |
| [Fase 1 · Docker](docs/fase-docker.md) | Inventario privado, navegación por motor y detalle de las réplicas en la VM y cuatro LXC. |
| [Centralización](docs/centralizacion.md) | Qué conservar en cada equipo, piloto de Alloy y límites de memoria. |
| [Auditoría](docs/auditoria.md) | Inventario público agregado, versiones, límites y presupuesto. |
| [Galería](docs/galeria.md) | Vistas activas y opcionales, comparación visual y comprobaciones. |
| [Matriz de conservación](docs/matriz.md) | Referencia Git, paneles, variables, PromQL original y familias actuales. |
| [Energía](docs/energia.md) | Medición, estimación, cobertura, umbrales y regresión numérica. |
| [Pruebas](docs/pruebas.md) | Resultados, laboratorio reproducible y revisión de privacidad. |
| [Despliegue y recuperación](docs/despliegue.md) | Procedimiento para actualizar dashboards y revertir sin tocar históricos. |
| [Integraciones](docs/integraciones.md) | SQL Server, RD Panel, aplicaciones, registros y copias. |

El [archivo energético](docs/archivo.md) conserva cierres UTC independientes de la TSDB. La [activación de Kuma](docs/despliegue.md#kuma) incorpora disponibilidad al resumen en una entrega separada. Los [lectores locales](colectores/README.md) de RD Panel, Docker en Debian y en [cuatro LXC](colectores/local.md), y SMART del NVMe ya alimentan sus vistas. En instalaciones nuevas son opcionales. Se habilitan por separado. Consulta el [estado verificado](docs/entrega.md) antes de actualizar la instalación.

En una instalación base el proveedor lee ocho vistas de `grafana/dashboards/`. Usa las tres fuentes de métricas ya existentes, Node Exporter, PVE Exporter y cAdvisor. Las siete vistas de `opcionales/` y las configuraciones de `propuestas/` se activan por separado. La instalación revisada incluye la integración de Kuma y el informe diario. El perfil PVE, los dos Node Exporter y cAdvisor son necesarios para cubrir todas las vistas principales. Sin ellos se verá información parcial.

**Si ya tienes el stack operativo y solo vas a actualizar los dashboards**, sigue [la guía de despliegue](docs/despliegue.md). Los comandos siguientes corresponden al alta de componentes de infraestructura. Un pull en el clon montado puede actualizar Grafana de inmediato.

## Añadir exportadores a un despliegue existente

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

- **Energía** muestra la potencia reciente entre dos lecturas del paquete de CPU y la DRAM, su media y los kWh del periodo, energía diaria y coste. Cambia **Tarifa (€/kWh)** usando un punto decimal. El valor inicial es 0.20. La proyección anual usa 8.760 horas y la potencia media de las últimas 168 horas al final del periodo. Prometheus comprueba que las series se remontan al principio de la semana. Los totales y el coste requieren al menos el 95 % de las muestras previstas con el intervalo de 15 segundos. La fila **Estimación** aplica un **Margen del servidor (%)** editable (10 % inicial) a las lecturas de CPU y DRAM para aproximar discos, ventiladores, otros componentes y pérdidas de la fuente. Sus cuatro tarjetas muestran potencia media, energía del periodo, coste del periodo y proyección anual. Con margen 0 se obtienen las cifras de CPU y DRAM. Los huecos, reinicios y vueltas del contador pueden reducir la precisión.
- **Proxmox** conserva el enlace del dashboard anterior. Incluye CPU y memoria del host, espacio de la raíz y de `local-lvm`, red y una tabla de invitados. Usa el selector para seguir la CPU y la RAM de un LXC o de la VM.
- **03b · VM Debian** muestra la RAM **en uso** (`MemTotal − MemAvailable`), la **disponible** y la caché en curvas independientes. [04 · Docker](docs/fase-docker.md) muestra los cinco motores, las cinco réplicas con más consumo y el histórico de todos los contenedores con lecturas. Pulsa el proyecto en la tabla para comparar sus contenedores en **04b** o el nombre del contenedor para abrir **04c**. Allí puedes cambiar de proyecto y elegir una de sus réplicas. `1 vCPU` equivale a un núcleo ocupado. Docker incluye caché en la RAM. La memoria de trabajo de cAdvisor se conserva por separado. Para seleccionar el sistema de archivos de los datos, consulta `findmnt -T /srv/homelab` en Debian.
- **06 · Red** compara la entrada y la salida de cada VM y LXC desde el punto de vista del invitado. La cronología de interfaces ocupa todo el ancho. Las velocidades de red se expresan en bits por segundo, con escala automática (kb/s, Mb/s o Gb/s). El volumen recibido y enviado se mide en bytes. El caudal de disco se mantiene en bytes por segundo.
- **Disponibilidad · Kuma** abre los monitores existentes mediante Caddy. Si utilizas otro Caddyfile, puedes incorporar esta línea al principio de `handle @grafana`. El destino reutiliza la variable privada del proxy. [Plantilla Caddy](../../infra/caddy/Caddyfile)

```caddyfile
redir /disponibilidad https://{$KUMA_HOST:kuma.invalid}/ 302
```

## Red del servidor de monitorización

Elige un servidor con acceso a los destinos que quieras comprobar. Si utilizas un LXC, configura su dirección, puerta de enlace y DNS según la [guía de virtualización](../../docs/proxmox.md). Comprueba que puede resolver los nombres privados y que los certificados son válidos desde el monitor.

## Preparar los servicios

En el servidor, instala Docker Engine y el complemento Compose desde el repositorio oficial para la versión de Debian instalada. El campo `configs.content` requiere Compose 2.23.1 o posterior. Instala también `git`, `curl` y `openssl`. [Docker en Debian](https://docs.docker.com/engine/install/debian/)

Para una instalación nueva, define `REPO_URL` con la URL del repositorio. Clónalo en el servidor y selecciona el stack de observabilidad.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch main "${REPO_URL:?Indica la URL del repositorio}" /opt/homelab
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

En `.env`, sustituye `PROXMOX_TARGET` y `DEBIAN_TARGET` por la dirección privada y el puerto de cada exportador. Si cambias `OBS_DATA_DIR`, prepara allí los mismos tres directorios. Para servir las interfaces vía Caddy, establece `OBS_BIND` en la IP estática del LXC y configura el acceso a 3001 y 3000 desde la IP privada de Caddy. Limita el alta inicial de Kuma al administrador. Prometheus permanece en el puerto 9090 de loopback del LXC. [DNS, certificado wildcard y rutas de Caddy](../../docs/tailscale.md)

## Disponibilidad con Kuma

Arranca primero `docker compose up -d --wait uptime-kuma`. En el asistente de Kuma selecciona SQLite y crea el administrador. Configura estos monitores con las direcciones de tu red y un intervalo inicial de 60 segundos.

| Monitor | Tipo | Destino |
| --- | --- | --- |
| Debian | Puerto TCP | IP de la VM y puerto 22, si SSH está habilitado. Usa la IP para comprobar la VM aunque falle DNS. |
| Jellyfin | HTTP(s) | Nombre HTTPS de Jellyfin con la ruta `/health` |
| Vaultwarden | HTTP(s) | Nombre HTTPS de Vaultwarden con la ruta `/alive` |
| Immich | HTTP(s) | Nombre HTTPS de Immich con la ruta `/api/server/ping` |
| Overleaf | HTTP(s) | Nombre HTTPS de Overleaf con la ruta `/status` |
| OpenCloud | HTTP(s) | Nombre HTTPS de OpenCloud con la ruta `/status.php` |
| SQL Server 2025 | Puerto TCP | Dirección del servidor SQL, puerto `1433`. |
| RustDesk - Panel | HTTP(s) | `GET https://rustdesk-api.home.example.org/healthz` con el nombre privado real y código esperado `200`. |
| RustDesk - Servidor ID | Puerto TCP | Dirección del servidor RustDesk, puerto `21116`. |
| RustDesk - Relay | Puerto TCP | Dirección del servidor RustDesk, puerto `21117`. |

Las pruebas TCP comprueban que el servicio acepta conexiones. La sonda de Kuma para [SQL Server](../sqlserver/README.md) funciona sin credenciales. La vista 10 utiliza una cuenta distinta y dos procedimientos firmados. Las dos pruebas de RustDesk no cubren UDP ni una sesión remota completa.

Para [RD Panel](../rustdesk/rdpanel/README.md), adapta el nombre de ejemplo. Una respuesta sana contiene `{"db":"ok","status":"ok"}`. Si utilizas un proxy, puedes autorizar únicamente `GET /healthz` desde el origen del monitor. Verifica que las rutas de administración mantengan sus restricciones.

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

El panel utiliza los nombres de métricas predeterminados del colector `rapl` de Node Exporter. La disponibilidad de las series depende del hardware. La gráfica **Picos · CPU y DRAM** muestra la potencia conjunta entre dos lecturas consecutivas (normalmente 15 s). Al ampliar el rango de tiempo, cada punto conserva el máximo observado en su intervalo. La gráfica de cinco minutos muestra la potencia media del procesador y de la DRAM por separado. Medir en el enchufe incluiría también almacenamiento, ventiladores y pérdidas de la fuente. [Node Exporter](https://github.com/prometheus/node_exporter) · [Contadores de energía de Linux](https://docs.kernel.org/power/powercap/powercap.html)

## Arranque y comprobación

Desde `stacks/observabilidad/` **en el LXC**, aplica el Compose completo y comprueba el estado de los dos exportadores.

```bash
docker compose config --quiet
docker compose up -d --wait
curl -fsSG http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=up{job="node"}'
```

Los dos resultados, `proxmox` y `debian`, deben valer `1`. Si alguno vale `0`, consulta su `lastError` en `http://127.0.0.1:9090/api/v1/targets` desde el LXC y comprueba la dirección y el cortafuegos. En Grafana entra como `admin` con el valor de `secrets/grafana_password` y busca los dashboards con la etiqueta `homelab`. La gráfica de potencia comienza al recibir dos muestras. Prometheus conserva hasta 90 días con un límite de 4 GiB. El primer límite alcanzado recorta bloques antiguos. Reserva espacio para la escritura, la cabeza y la compactación. [Almacenamiento de Prometheus](https://prometheus.io/docs/prometheus/latest/storage/)
