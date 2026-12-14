# RustDesk

Elige el [servidor básico](compose.yaml) si solo necesitas ID y relay. Si necesitas gestión de equipos y autenticación de técnicos, consulta [RD Panel](rdpanel/README.md).

## Servidor básico

El servidor de ID (`hbbs`) pone en contacto a los clientes y el retransmisor (`hbbr`) transporta la sesión cuando necesitan un intermediario. El Compose publica TCP 21115–21117 y UDP 21116 en la IP privada de la VM Debian. Restringe el acceso a clientes autorizados. [Docker con RustDesk OSS](https://rustdesk.com/docs/en/self-host/rustdesk-server-oss/docker/)

### Arranque

Copia `.env.example` a `.env` y pon la IP privada de Debian en `RUSTDESK_IP`. Desde esta carpeta, en la VM y con acceso a Docker:

```bash
mkdir -p -m 700 runtime
docker compose up -d
docker compose ps
cat runtime/id_ed25519.pub
```

Conserva `runtime` entre arranques. Contiene la identidad del servidor y el registro de equipos. Distribuye solo el contenido de `id_ed25519.pub`.

### Prueba atendida

1. Conecta los dos equipos a Tailscale. En ambos abre **Ajustes → Red → Servidor ID/Relay**. Indica la IP de Debian en **Servidor ID** y pega la clave pública en **Clave**. Con esta configuración el servidor anuncia la dirección del retransmisor. Deja los campos **Relay** y **API** vacíos. [Configuración del cliente](https://rustdesk.com/docs/es/self-host/client-configuration/)
2. En el equipo asistido selecciona la aceptación por clic y habilita teclado y ratón en **Ajustes → Seguridad**. En el otro, introduce el ID del equipo asistido. Acepta allí la solicitud y prueba a escribir y hacer clic en un editor.
3. Para comprobar el consumo durante una sesión, ejecuta `docker stats --no-stream $(docker compose ps -q)` en la VM. Para ver si el retransmisor ha emparejado una sesión, consulta `docker compose logs --tail=20 hbbr`.

Para detener el servicio ejecuta `docker compose down` desde esta carpeta. Los datos se conservan en `runtime`.
