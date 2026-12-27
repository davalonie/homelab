# RustDesk con RD Panel

El [proyecto Compose](compose.yaml) reúne el panel, la API, el servidor de ID y el relay. Es una alternativa al [servidor básico](../README.md). Evita ejecutar ambas variantes en la misma dirección y puertos.

## Preparación

1. Crea `.env` con `test -e .env || install -m 600 .env.example .env`. Sustituye los valores de la [plantilla](.env.example).
2. Elige la dirección de escucha en `BIND_IP`. Usa un nombre HTTPS para `API_HOST`, sin esquema, y configura el proxy de confianza en `CADDY_IP`. Elige un nombre de servidor de ID en `NATIVE_HOST` y un destino con puerto en `PUBLIC_RELAY` que los clientes puedan alcanzar.
3. Para una instalación nueva, genera una clave JWT aleatoria y guárdala en `RUSTDESK_API_JWT_KEY`. Para recuperar una instalación existente, conserva su clave y los datos originales.
4. Prepara `data/` con permisos de escritura para el usuario configurado en Compose. La plantilla usa `RDPANEL_HBBS_AUTHZ_FAIL_CLOSED=true`. Revisa esta opción antes de actualizar una instalación existente.
5. Ejecuta `docker compose config --quiet`, `docker compose up -d` y `docker compose ps`. Comprueba la identidad del servidor antes de distribuir su clave pública.

## Entrada desde Internet con Nginx

Si los clientes llegan sin VPN, la [plantilla de Nginx](nginx.conf.example) publica el panel y la API solo para quien usa el nombre correcto. El acceso por IP o con otro nombre se corta sin mostrar el certificado, y las rutas desconocidas también se cortan. La pantalla de acceso y la administración quedan disponibles para quien conozca el nombre, así que protege las cuentas con contraseñas únicas y segundo factor.

1. Sustituye la dirección y el nombre de ejemplo. Copia primero solo los bloques del puerto 80 en `/etc/nginx/conf.d/`, ejecuta `nginx -t` y recarga Nginx.
2. Solicita el certificado con `certbot certonly --webroot -w /var/www/letsencrypt -d soporte.example.org`. Añade después los bloques del puerto 443, repite `nginx -t` y recarga.
3. Desde otra red, comprueba que el nombre abre el panel, que la dirección IP no responde y que un cliente sigue apareciendo en línea. Ensaya la renovación con `certbot renew --dry-run`.

## IP de origen en la auditoría

Por defecto el panel solo confía en la IPv4 de Caddy. Si también recibe peticiones de Nginx, indica en `NGINX_IP` exclusivamente la IPv4 de ese salto vista por RD Panel. Verifica antes que Nginx sustituye la cabecera recibida mediante `proxy_set_header X-Forwarded-For $remote_addr;` y que ningún cliente puede presentarse al panel desde esa dirección. No confíes en una subred entera. En un proxy local esta IP puede coincidir con `BIND_IP`. Confírmalo en la auditoría antes de configurarlo.

Tras el siguiente acceso legítimo, compara la hora y dirección en Nginx y en la auditoría. El cambio no reescribe los registros anteriores. La [investigación de actividad en Grafana](../../observabilidad/docs/servicios-activos.md#cómo-investigar-en-08d) es opcional.

## Comprobaciones y recuperación

El endpoint `GET /healthz` permite comprobar el estado de la aplicación y su base de datos. Para [monitorizarlo](../../observabilidad/README.md#disponibilidad-con-kuma), limita el acceso a la ruta y los orígenes necesarios. Verifica una conexión de cliente por separado.

Guarda el directorio `data/` completo y el entorno de configuración en una [copia privada](../../../docs/copias.md). Incluye las bases de datos, la identidad del servidor y las claves de cifrado.
