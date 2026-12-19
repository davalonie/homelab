# Envío local de Authentik y Pi-hole

El piloto del 19 de diciembre de 2026 cubre el **motor Docker del LXC de Authentik** y los **totales DNS de Pi-hole**. Para consultar Pi-hole, abre **06 · Red → DNS**. Los paneles de Docker conservan sus identificadores y consultas. El [estudio de consumo](../../docs/envio-local.md) explica qué queda por comparar antes de migrar SQL Server o RustDesk.

Cada minuto se inicia un proceso breve en cada origen. Docker se lee localmente con privilegios y Pi-hole mediante su CLI con la cuenta del servicio. El proceso descarta grupos y privilegios antes de enviar el lote. El LXC central ejecuta Caddy y un receptor sin acceso a Docker. El receptor escribe en una carpeta separada del [canal privado](../local.md). Solo los ficheros enlazados expresamente llegan al Node Exporter local.

## Cómo interpretar 06b

- La frecuencia, los totales y el número de dominios únicos proceden de cada resumen de FTL. El rango de Grafana selecciona las instantáneas visibles. Sumar totales consecutivos contaría consultas varias veces.
- Los porcentajes de bloqueo y caché se omiten si el total es cero. Se separan las respuestas NXDOMAIN de SERVFAIL y REFUSED. Un dominio inexistente puede ser una respuesta normal.
- El estado de recogida distingue fuente ausente, lectura inválida y recepción correcta. Una lectura fallida publica solo el estado y la fecha. Si se interrumpe el transporte, las cifras se ocultan a los 150 segundos. Usa Kuma para comprobar disponibilidad.
- El emisor admite nueve cifras del resumen y descarta el resto antes de enviarlo. Las etiquetas son fijas. El piloto no almacena dominios, clientes ni el historial de consultas DNS.

## Preparación privada

1. Conservar las definiciones activas de Compose y Grafana, el estado del puente y las últimas métricas. Verificar la restauración de energía y el margen de muestras. Sincronizar los relojes. Comprobar en Pi-hole que su CLI admite la consulta local `pihole api stats/summary` como usuario del servicio. No copiar la respuesta a registros ni a Git.
2. En los tres LXC instalar `puente.py` y `recolectar.py` bajo `/usr/local/lib/homelab-envio/`. Conservar el subdirectorio `envio/` con `lotes.py` y, según el papel, `origen.py` o `Caddyfile`. Usar Python 3, systemd y archivos de programa de root sin escritura para las cuentas de los servicios. Instalar las unidades correspondientes en `/etc/systemd/system/` y recargar systemd.
3. En el centro crear cuentas de sistema separadas `homelab-tls` y `homelab-lotes` sin acceso interactivo. Colocar el binario de Caddy en `/usr/local/lib/homelab-envio/caddy`. Se probó la versión 2.11.9 de la [imagen fijada](../../propuestas/central/laboratorio.yaml). Reservar una IP privada y TCP 8443. Configurar en `/etc/homelab-tls/red` las variables `IP_RECEPTOR` y `ORIGENES`, esta última entre comillas con las IP permitidas separadas por espacios. No arrancar con variables vacías. Comprobar la escucha tras iniciar el servicio.
4. Usar una CA específica y un certificado por origen con uso de cliente. Mantener la clave de la CA fuera de los servidores. En `/etc/homelab-tls/` instalar `ca.crt`, `servidor.crt` y `servidor.key`. El certificado de servidor requiere el SAN DNS `receptor.invalid`. El emisor valida ese nombre al conectar a la IP configurada, sin resolverlo mediante DNS. En cada emisor crear la cuenta de sistema `homelab-envio` e instalar `ca.crt`, `cliente.crt`, `cliente.key` y `config.json` bajo `/etc/homelab-envio/`. Usar directorios 0750 y ficheros 0640 de root con el grupo del servicio.
5. En `/etc/homelab-lotes/origenes.json` asociar la huella SHA-256 del certificado de cliente en hexadecimal minúsculo sin separadores con su configuración. Caddy verifica el certificado y sustituye la cabecera de identidad antes de enviar al socket Unix. Solo admite POST JSON en `/metricas`. El receptor limita el cuerpo a 16 KiB, la edad a 40 s y la frecuencia a una publicación por origen cada 15 s como máximo. Rechaza fechas futuras y catálogos incompatibles. Mantener las huellas fuera de Git.
6. Crear `/var/lib/homelab-lotes/estado` con modo 0700 para el receptor y `/var/lib/homelab-lotes/salida` con 2750, propietario del receptor y grupo del Node Exporter privado. Iniciar `homelab-lotes.service` y `homelab-tls.service`. Probar los emisores en paralelo con las fuentes actuales, sin enlaces todavía. El temporizador de Docker se activa en el segundo 05. Cambiar el segundo a 25 en la copia de Pi-hole. Comprobar las unidades y habilitar el arranque tras validar.

Ejemplos de estructura del receptor y de los dos ficheros independientes de los emisores, en el mismo orden. Sustituir marcadores y direcciones. El orden de las claves de Docker debe coincidir con el catálogo central. Solo se envían índices, estados, huellas de instancia, marcas temporales, límites y contadores permitidos.

```json
{
  "<huella-docker>": {"motor":"identidad","catalogo":{"grupo/web/1":["grupo","web"]}},
  "<huella-dns>": {"motor":"pihole"}
}
```

```json
{"host":"192.0.2.10","motor":"identidad","claves":["grupo/web/1"]}
```

```json
{"host":"192.0.2.10","motor":"pihole"}
```

## Activación y reversión

- Comparar diez rondas de Docker, los estados y las tasas. Detener ambos temporizadores de ese motor, esperar a que terminen las lecturas y guardar los originales. Copiar el estado del puente a `estado/<motor>.json` con modo 0600 para el receptor. Forzar una lectura tras el intervalo mínimo. Comparar etiquetas y acumulados antes de sustituir atómicamente el archivo del puente por un enlace a `salida/<motor>.prom`. Mantener un solo escritor. Activar el temporizador local y deshabilitar el antiguo de ese motor. El cambio conserva los acumulados entre lecturas.
- Añadir al canal privado el enlace a `salida/pihole.prom`. Aplicar únicamente la lista de nombres del [filtro privado](../docker-local.yaml) y verificar la configuración con promtool. Si el Compose incorpora la configuración en línea, recrear solo Prometheus, manteniendo imagen, volumen y retención. Comprobar seis destinos, cero errores de textfile, 11 señales DNS y el límite de 256 muestras. Volver a medir la antigüedad de ambos contadores RAPL.
- Generar las vistas sobre una copia privada del lote actual mediante `python3 -B colectores/vista_dns.py DIRECTORIO` desde la carpeta del stack. Revisar el enlace añadido a `red.json` y la nueva `dns.json`. Publicar ambas de forma atómica por fichero y contrastar las definiciones cargadas. Repetir este paso al regenerar la vista de red.
- Para revertir Docker detener el nuevo temporizador, copiar el último estado compatible de vuelta al puente, restituir su archivo ordinario y reactivar solo la unidad antigua de ese motor. Verificar dos tasas sucesivas y ausencia de reinicios espurios. Para revertir DNS restaurar Red, retirar su vista DNS y el enlace del textfile, restablecer el filtro previo y detener el emisor de Pi-hole. Conservar la entrada central mientras tenga emisores activos. No eliminar la base de series.
- Los certificados del piloto duran un año. Registrar su vencimiento y renovarlos antes de esa fecha. Para rotar un cliente añadir su nueva huella, reiniciar el receptor, sustituir el par en el origen y verificar una entrega. Retirar la huella anterior y reiniciar de nuevo el receptor. Ante pérdida de una clave retirar su autorización inmediatamente. La renovación es manual.

## Pruebas locales

```bash
python3 -B tests/test_envio.py
DNS_LOCAL=1 CENTRO_DOCKER=1 KUMA=1 SQL_LOCAL=1 bash tests/laboratorio.sh python3 -B tests/dns.py
DNS_LOCAL=1 CENTRO_DOCKER=1 KUMA=1 SQL_LOCAL=1 ESCENARIO=caida bash tests/laboratorio.sh python3 -B tests/dns.py
```
