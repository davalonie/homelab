# Acceso privado por HTTPS

## Recorrido de una conexión

El LXC de Tailscale tiene `eth0` en `vmbr0`, una IP privada estática y acceso a `/dev/net/tun`. Su servicio `tailscaled` anuncia la subred privada `/24`, aprobada en la consola de Tailscale. El reenvío IPv4 de este LXC está configurado en `/etc/sysctl.d/99-tailscale.conf`. Tanto los clientes como el subnet router inician conexiones salientes. Tailscale puede usar una conexión directa o un relé DERP. El modo de una sesión concreta se puede consultar en el cliente con `tailscale ping` al nombre Tailscale del subnet router. [Subnet routers](https://tailscale.com/docs/features/subnet-routers)

| Paso | Recorrido |
| --- | --- |
| Resolver un nombre | Cliente con DNS de Tailscale → subnet router → Pi-hole. El comodín DNS de la zona privada devuelve la IP de Caddy. |
| Abrir una aplicación | Cliente → Tailscale → subnet router → Caddy por HTTPS → backend por su IP privada en `vmbr0`. Para las aplicaciones de la VM, el último destino está en Debian. Para Grafana y Uptime Kuma, el destino configurado en la plantilla es el LXC de observabilidad. |
| Iniciar sesión con OIDC | Si la aplicación lo tiene configurado, el navegador llega a Authentik a través de Caddy y vuelve al callback de la aplicación. El login de los dos usuarios de Requiem queda pendiente de verificación. |
| Descargar paquetes e imágenes | El LXC sale directamente por la puerta de enlace Proxmox, que aplica NAT en la interfaz Wi-Fi. [Red del nodo](proxmox.md) |

En la instalación se activaron MagicDNS y **Override DNS servers**, con Pi-hole como único servidor DNS global y aceptación de DNS en los clientes configurados. Una caída de Pi-hole puede afectar también a sus consultas públicas. El comodín se configuró en `misc.dnsmasq_lines` mediante una regla `address=/<DOMINIO_PRIVADO>/<IP_CADDY>`. Un nombre nuevo de esa zona ya resuelve a Caddy. Para que llegue al backend se configura su ruta en el proxy.

Los invitados de la misma subred quedan cubiertos por la ruta anunciada. Las políticas de acceso de la tailnet determinan los puertos y destinos permitidos. El diseño usa el subnet router para el acceso privado, sin puertos entrantes en el router físico. No consta un exit node para la navegación de los clientes. Los reenvíos SSH puntuales de los manuales son opcionales. Gluetun proporciona la VPN de salida prevista para descargas del stack de Media. Su estado en ejecución se comprueba en la VM. [Stack de Media](../stacks/media/README.md)

Para comprobar la red desde un cliente autorizado, consulta un nombre de la zona con `nslookup` y comprueba que devuelve la IP de Caddy. Abre después una URL HTTPS de una aplicación. En el LXC del subnet router, `systemctl is-active tailscaled`, `sysctl net.ipv4.ip_forward` y `tailscale status` permiten revisar el servicio y el encaminamiento. Estos datos operativos se guardan en privado.

## Preparar los backends de la VM

En el `.env` de cada stack, cambia la variable de escucha de `127.0.0.1` a la IP privada de la VM. Restringe el acceso a esos puertos al LXC de Caddy desde el cortafuegos de Proxmox o mediante reglas efectivas sobre el tráfico de Docker. Aplica los cambios con `docker compose up -d --wait` desde el directorio del stack.

| Servicio | Variable de escucha | Puerto por defecto | Configuración de la aplicación |
| --- | --- | --- | --- |
| Requiem | `MUSIC_BIND` | 18400 | Ajusta `MUSIC_PUBLIC_ORIGIN` al origen HTTPS y `MUSIC_PORT` al puerto publicado. |
| Jellyfin y Seerr | `MEDIA_BIND` | 8096 y 5055 | Añade la IP del LXC de Caddy a los proxies conocidos de Jellyfin. |
| Vaultwarden | `VAULTWARDEN_BIND` | 8222 | Pon el origen HTTPS de la bóveda en `VAULTWARDEN_URL`. |
| Immich | `IMMICH_BIND` | 2283 | Sirve la fototeca en la raíz de su propio subdominio. |
| Overleaf CE+ | `OVERLEAF_BIND` | 8082 | Ajusta `OVERLEAF_SITE_URL` al origen HTTPS y añade `OVERLEAF_SECURE_COOKIE=true`. |

## Configurar Caddy en su LXC

La plantilla usa un certificado comodín con el desafío DNS-01 de DuckDNS. Proxmox conserva el proxy HTTPS del despliegue actual, que omite la verificación del certificado del backend. Los demás servicios reciben HTTP por la red privada. [Caddyfile](../infra/caddy/Caddyfile) · [Módulo DuckDNS](https://github.com/caddy-dns/duckdns)

La instalación original cargó el token desde `/etc/caddy/duckdns.env` mediante un override de systemd. La plantilla actual del repositorio usa `/etc/caddy/.env` para la zona, los nombres y los destinos. Comprueba las rutas activas con `systemctl show caddy -p EnvironmentFiles` y conserva el archivo que contiene el token. Si usas dos archivos, declara ambos como `EnvironmentFile=` en el servicio y pasa ambos a la validación con sendas opciones `--envfile`. Mantén el token en un solo archivo privado. El certificado wildcard se obtuvo con DNS-01, una delegación CNAME para la validación y el módulo DuckDNS del binario personalizado de Caddy.

1. Lleva `infra/caddy/Caddyfile` y `infra/caddy/.env.example` a un directorio de preparación en el LXC. Desde ese directorio, como root, comprueba el módulo con `caddy list-modules | grep -Fx dns.providers.duckdns`. Para crear el archivo privado por primera vez usa `test -e /etc/caddy/.env || install -m 600 .env.example /etc/caddy/.env`. Si ya existe, incorpora las variables que falten. Si guardas el token en `duckdns.env`, omite su asignación en `.env` para que una línea vacía no lo sobrescriba.
2. Rellena `/etc/caddy/.env` con la zona privada, el dominio DuckDNS que ya usas para el desafío y los destinos de los servicios. Cada `*_HOST` es un nombre completo bajo el comodín y cada `*_UPSTREAM` es una dirección con puerto, sin esquema. Los backends de Immich, Vaultwarden y Overleaf comparten la IP de la VM. El repositorio usa valores de ejemplo. [Plantilla de variables](../infra/caddy/.env.example)
3. Con `systemctl edit caddy`, añade la referencia al archivo en la sección de servicio. Si el `ExecStart` de tu unidad incluye `--environ`, añade al mismo bloque una línea `ExecStart=` y otra con el comando original quitando ese argumento. Así el arranque conserva tu binario con DuckDNS y evita imprimir el token en el diario. [Variables del servicio de Caddy](https://caddyserver.com/docs/running#environment-variables)

```ini
[Service]
EnvironmentFile=/etc/caddy/.env
```

4. Valida desde el directorio de preparación con `caddy validate --config ./Caddyfile --envfile /etc/caddy/.env`. Tras la validación, guarda una copia del Caddyfile activo en el LXC e instala la plantilla con `install -m 644 Caddyfile /etc/caddy/Caddyfile`. En la primera aplicación usa `systemctl restart caddy` para que el proceso reciba el entorno. Para cambios posteriores de rutas usa `systemctl reload caddy`. Si cambias los archivos de entorno, reinicia el servicio para que el proceso reciba sus nuevos valores.

Desde un cliente conectado a Tailscale, abre cada nombre por HTTPS y comprueba la confianza del certificado. Para verificar las rutas nuevas, consulta `/alive` en Vaultwarden, `/api/server/ping` en Immich y `/status` en Overleaf. Un nombre sin ruta dentro del comodín, si resuelve a Caddy, devuelve `404 Servicio no configurado`.

## Grafana y Uptime Kuma

El [Caddyfile](../infra/caddy/Caddyfile) incluye dos rutas bajo el certificado comodín. En el archivo de entorno que carga el servicio Caddy, añade o actualiza estas tres variables con los valores de tu red. Conserva las variables y el token existentes. [Ejemplo de entorno](../infra/caddy/.env.example)

```dotenv
GRAFANA_HOST=grafana.home.example.org
KUMA_HOST=kuma.home.example.org
OBS_LXC_IP=192.0.2.50
```

| Nombre HTTPS de ejemplo | Destino HTTP en el LXC | Comprobación desde un cliente autorizado |
| --- | --- | --- |
| `grafana.home.example.org` | `OBS_LXC_IP:3000` | Abrir `/api/health` y comprobar que `database` vale `ok`. |
| `kuma.home.example.org` | `OBS_LXC_IP:3001` | Abrir `/`, iniciar sesión y comprobar que se actualiza el estado de los monitores. |

En el LXC de observabilidad, `OBS_BIND` debe ser su IP privada. En el `.env` del stack, establece `GF_SERVER_ROOT_URL` en la URL HTTPS completa de Grafana, incluida la barra final, para que sus enlaces usen el nombre privado. Aplica el cambio con `docker compose up -d --no-deps --wait grafana`. Prometheus mantiene su puerto 9090 en loopback.

En el LXC de Caddy, comprueba primero que puedes abrir `http://IP_DEL_LXC:3000/api/health` y `http://IP_DEL_LXC:3001/`. Incorpora los dos bloques de la plantilla antes del `handle` genérico del Caddyfile activo. Valida y aplica el archivo con el entorno del servicio siguiendo los pasos anteriores. Caddy reenvía las conexiones WebSocket de las dos aplicaciones. Pi-hole ya resuelve los dos nombres mediante el comodín existente. [Proxy inverso de Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#streaming) · [Grafana detrás de un proxy](https://grafana.com/tutorials/run-grafana-behind-a-proxy/)
