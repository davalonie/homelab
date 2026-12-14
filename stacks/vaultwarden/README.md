# Vaultwarden

Vaultwarden guarda la bóveda, los adjuntos y su base SQLite en `VAULTWARDEN_DATA_DIR`. La bóveda web exige HTTPS, también durante el alta en localhost. Si usas Caddy para terminar TLS, configura el puerto HTTP del servicio como destino. El registro y las invitaciones están cerrados por defecto. [Requisitos de la bóveda web](https://github.com/dani-garcia/vaultwarden/tree/1.37.5#installation)

## Primer arranque

Desde `stacks/vaultwarden/` en la VM Debian, prepara `.env` con `test -e .env || install -m 600 .env.example .env`. Si ya arrancaste el stack por HTTP, edita el archivo existente y conserva `VAULTWARDEN_DATA_DIR` para seguir usando los mismos datos.

- Pon en `VAULTWARDEN_BIND` la IP privada de la VM accesible desde Caddy, y en `VAULTWARDEN_URL` el origen HTTPS completo que abrirá el navegador, por ejemplo `https://vaultwarden.home.example.org`. Deja `VAULTWARDEN_SIGNUPS_ALLOWED=false` en el archivo.
- Configura el DNS privado para que el nombre de la bóveda resuelva al proxy. En la plantilla de Caddy, `VAULTWARDEN_HOST` es ese nombre sin esquema y `VAULTWARDEN_UPSTREAM` es la IP de la VM con el puerto publicado (por defecto, 8222). Restringe ese puerto al proxy. [Configuración de Caddy y DNS](../../docs/tailscale.md)

Ejecuta `docker compose up -d --wait`. Desde tu equipo, abre `/alive` bajo el nombre HTTPS de la bóveda y comprueba que el navegador acepta el certificado. En `/api/config`, el campo `environment.vault` debe coincidir con ese origen HTTPS.

Para crear la primera cuenta, abre temporalmente el registro desde la VM.

```bash
VAULTWARDEN_SIGNUPS_ALLOWED=true docker compose up -d --wait
```

Abre la raíz de la bóveda por HTTPS, crea tu cuenta y guarda la contraseña maestra. Vuelve a ejecutar `docker compose up -d --wait` para cerrar el registro. En `/api/config`, `settings.disableUserRegistration` debe quedar en `true`. Inicia sesión y crea una entrada de prueba. [Configuración del registro](https://github.com/dani-garcia/vaultwarden/wiki/Disable-registration-of-new-users)

## Copia y recuperación

Detén el servicio con `docker compose stop`, copia todo `VAULTWARDEN_DATA_DIR` y `.env` a un destino cifrado en otro disco y vuelve a arrancar con `docker compose up -d --wait`. El directorio completo conserva también las claves y los adjuntos. Para probar la recuperación, restaura esa copia en un directorio vacío con la misma versión y propietarios, arranca el stack y comprueba que puedes abrir una entrada y descargar un adjunto. [Copias de Vaultwarden](https://github.com/dani-garcia/vaultwarden/wiki/Backing-up-your-vault)
