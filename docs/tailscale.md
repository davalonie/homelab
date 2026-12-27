# Acceso privado y HTTPS

Puedes utilizar Tailscale para llegar a un servidor privado. Cuando los clientes necesiten alcanzar otros equipos, configura un router de subred y anuncia únicamente los prefijos necesarios. Revisa qué destinos y puertos pueden usar los clientes autorizados. [Guía de routers de subred](https://tailscale.com/docs/features/subnet-routers)

## Nombres y destinos

Elige una zona DNS que controles y configura la resolución de los nombres de las aplicaciones desde los clientes. Para los servicios web que usen un proxy inverso, el nombre debe resolver a la dirección del proxy. Para servicios TCP nativos, usa un destino que admita ese protocolo.

| Variable | Valor de ejemplo | Uso |
| --- | --- | --- |
| `HOMELAB_ZONE` | `home.example.org` | Zona del certificado comodín. |
| `MUSIC_HOST` | `music.home.example.org` | Nombre HTTPS de una aplicación. |
| `MUSIC_UPSTREAM` | `192.0.2.40:18400` | Destino de la aplicación accesible para el proxy. |

Ajusta el origen público de cada aplicación a su URL HTTPS, incluidos los callbacks OIDC cuando corresponda. Si el proxy está en otro equipo, elige una dirección de escucha accesible desde él y restringe los accesos al backend.

## Configurar Caddy

1. Adapta el [Caddyfile](../infra/caddy/Caddyfile) y la [plantilla de variables](../infra/caddy/.env.example). Conserva solo los bloques que vayas a utilizar. El ejemplo de certificado requiere el [módulo DuckDNS](https://github.com/caddy-dns/duckdns) y una delegación DNS compatible.
2. Guarda las variables en un archivo privado con permisos restringidos. Si usas systemd, configura `EnvironmentFile=` en el servicio para que Caddy reciba el entorno. Evita imprimirlo en el diario.
3. Valida la configuración antes de instalarla. Desde el directorio de preparación, ejecuta `caddy validate --config Caddyfile --adapter caddyfile --envfile .env`. Guarda una copia privada de la configuración anterior.
4. Aplica la configuración y prueba desde un cliente autorizado. Si cambias variables cargadas por systemd, asegúrate de que el servicio reciba el entorno actualizado.

La plantilla corta la conexión, sin responder, a quien entra por IP o con un nombre sin configurar. La única excepción es `caddy.HOMELAB_ZONE`, que contesta `200` a la dirección de `OBS_LXC_IP` para vigilar Caddy desde Uptime Kuma.

Comprueba la resolución DNS y la confianza del certificado. Para diagnosticar un error, compara el acceso al backend desde el proxy con la petición HTTPS desde el cliente. Si usas [Uptime Kuma](../stacks/observabilidad/README.md#disponibilidad-con-kuma), comprueba la ruta también desde el monitor.
