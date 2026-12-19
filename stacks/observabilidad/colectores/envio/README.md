# Envío local desde los LXC y la VM

El receptor central admite siete emisores. Consultar [contratos, despliegue y reversión de los servicios](../../docs/servicios-activos.md). Los segundos se reparten dentro del minuto para evitar que coincidan las lecturas. El LXC de observabilidad y la VM conservan sus propios lectores locales. Todos los emisores terminan después de una entrega.

| Origen | Segundo | Contenido del lote | Configuración adicional |
| --- | --- | --- | --- |
| Authentik | 05 | Docker, eventos agregados y actividad del servidor | `identidad` activo en receptor y emisor, proyecto local en `proyectos` |
| RustDesk | 15 | Docker y nueve señales de RD Panel | `"servicio":"rdpanel"` |
| Pi-hole | 25 | Resumen DNS | Ninguna |
| VM Debian | 31 | Aplicaciones y bases internas | Motor `apps` y lista de proyectos |
| SQL Server | 36 | Docker y dos filas numéricas de SQL | `"servicio":"mssql"` |
| Tailscale | 43 | Estado y contadores | Motor `vpn` |
| Caddy | 52 | Respuestas, tamaños e histograma | Motor `caddy` y mapa privado `hosts` |

Los cuatro emisores iniciales sustituyen las entradas periódicas desde Proxmox y añaden la vista **06 · Red → DNS**. Los paneles de Docker y SQL conservan sus identificadores y consultas. La vista 08 combina los dos periodos de recogida de RD Panel. El [estudio de consumo](../../docs/envio-local.md) detalla las medidas previas.

Cada minuto se inicia un proceso breve en cada origen. Docker se lee localmente con privilegios y Pi-hole mediante su CLI con la cuenta del servicio. El proceso descarta grupos y privilegios antes de enviar el lote. El LXC central ejecuta Caddy y un receptor sin acceso a Docker. El receptor escribe en una carpeta separada del [canal privado](../local.md). Solo los ficheros enlazados expresamente llegan al Node Exporter local.

## Cómo interpretar 06b

- La frecuencia, los totales y el número de dominios únicos proceden de cada resumen de FTL. El rango de Grafana selecciona las instantáneas visibles. Sumar totales consecutivos contaría consultas varias veces.
- Los porcentajes de bloqueo y caché se omiten si el total es cero. Se separan las respuestas NXDOMAIN de SERVFAIL y REFUSED. Un dominio inexistente puede ser una respuesta normal.
- El estado de recogida distingue fuente ausente, lectura inválida y recepción correcta. Una lectura fallida publica solo el estado y la fecha. Si se interrumpe el transporte, las cifras se ocultan a los 150 segundos. Usa Kuma para comprobar disponibilidad.
- El emisor admite nueve cifras del resumen y descarta el resto antes de enviarlo. Las etiquetas son fijas. El piloto no almacena dominios, clientes ni el historial de consultas DNS.

## Preparación privada

1. Conservar las definiciones activas de Compose y Grafana, el estado del puente y las últimas métricas. Verificar la restauración de energía y el margen de muestras. Sincronizar los relojes. Comprobar en Pi-hole que su CLI admite la consulta local `pihole api stats/summary` como usuario del servicio. No copiar la respuesta a registros ni a Git.
2. En el receptor y los emisores instalar `puente.py` y `recolectar.py` bajo `/usr/local/lib/homelab-envio/`. Conservar el subdirectorio `envio/` con `lotes.py` y, según el papel, `origen.py` o `Caddyfile`. Usar Python 3, systemd y archivos de programa de root sin escritura para las cuentas de los servicios. Instalar las unidades correspondientes en `/etc/systemd/system/` y recargar systemd.
3. En el centro crear cuentas de sistema separadas `homelab-tls` y `homelab-lotes` sin acceso interactivo. Colocar el binario de Caddy en `/usr/local/lib/homelab-envio/caddy`. Se probó la versión 2.11.9 de la [imagen fijada](../../propuestas/central/laboratorio.yaml). Reservar una IP privada y TCP 8443. Configurar en `/etc/homelab-tls/red` las variables `IP_RECEPTOR` y `ORIGENES`, esta última entre comillas con las IP permitidas separadas por espacios. No arrancar con variables vacías. Comprobar la escucha tras iniciar el servicio.
4. Usar una CA específica y un certificado por origen con uso de cliente. Mantener la clave de la CA fuera de los servidores. En `/etc/homelab-tls/` instalar `ca.crt`, `servidor.crt` y `servidor.key`. El certificado de servidor requiere el SAN DNS `receptor.invalid`. El emisor valida ese nombre al conectar a la IP configurada, sin resolverlo mediante DNS. En cada emisor crear la cuenta de sistema `homelab-envio` e instalar `ca.crt`, `cliente.crt`, `cliente.key` y `config.json` bajo `/etc/homelab-envio/`. Usar directorios 0750 y ficheros 0640 de root con el grupo del servicio.
5. En `/etc/homelab-lotes/origenes.json` asociar la huella SHA-256 del certificado de cliente en hexadecimal minúsculo sin separadores con su configuración. Caddy verifica el certificado y sustituye la cabecera de identidad antes de enviar al socket Unix. Solo admite POST JSON en `/metricas`. El receptor limita el cuerpo a 16 KiB, la edad a 40 s y la frecuencia a una publicación por origen cada 15 s como máximo. Rechaza fechas futuras y catálogos incompatibles. Mantener las huellas fuera de Git.
6. Crear `/var/lib/homelab-lotes/estado` con modo 0700 para el receptor y `/var/lib/homelab-lotes/salida` con 2750, propietario del receptor y grupo del Node Exporter privado. Iniciar `homelab-lotes.service` y `homelab-tls.service`. Probar los emisores en paralelo con las fuentes actuales, sin enlaces todavía. El temporizador trae el segundo 05. Ajustar `OnCalendar` en la copia de cada emisor según la tabla. Comprobar las unidades y habilitar el arranque tras validar.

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

## SQL Server y RD Panel

Añadir el campo `servicio` de la tabla al objeto del emisor **y** al registro de su huella en el receptor. Cada origen necesita su propio par de claves. Usar alias de motor distintos y reservar los nombres `mssql`, `rdpanel` y `pihole` para los ficheros específicos. Instalar junto a `puente.py` los módulos siguientes.

- En el centro, `rdpanel.py` y `sql_canal.py` para validar y representar las respuestas.
- En RustDesk, `rdpanel.py`. La lectura se hace dentro del único servicio Compose de panel, mediante loopback. El contrato de métricas de RD Panel mantiene los nueve valores agregados. La opción de [seguridad y actividad](../../docs/servicios-activos.md#rustdesk-y-nginx) añade el envío de eventos filtrados en la misma ronda.
- En SQL Server, `sql_local.py` y `sql_canal.py`. Se reutilizan el [lector restringido](../sql.md) y sus procedimientos firmados. La credencial permanece en el LXC de SQL. Verificar los dos grupos de valores antes de incluirlos en el lote.

Un fallo de lectura de la aplicación permite enviar Docker y viceversa. El receptor rechaza un lote mal formado antes de actualizar la instantánea. Cada fichero se sustituye de forma atómica. SQL conserva las 15 series anteriores. El nuevo nombre de las once señales de RD Panel empieza por `homelab_docker_rdpanel_`. Se aprovecha el filtro privado existente. Con el inventario verificado, el canal pasa de 204 a 215 muestras de 256. Las once señales antiguas dejan de entrar por el agente del host.

### Cambio de fuente en 08

1. Reservar la vista y los ficheros actuales. Verificar por separado los lotes de Docker, SQL y RD Panel y la coherencia de las huellas de los contenedores activos.
2. Enlazar `salida/rdpanel.prom` al directorio privado como `homelab_lxc_rdpanel.prom` mientras el agente de Proxmox sigue publicando. Verificar las once series, la edad y la coincidencia de las sondas. Completar cinco muestras para que la ventana de errores ya tenga datos.
3. Guardar el segundo Unix del cambio fuera de Git. Generar el JSON privado con `python3 -B colectores/vista_rdpanel.py --corte "$CORTE"` desde la carpeta del stack. Conservar ese valor al regenerar la vista. Antes del corte se evalúa el agente de Proxmox y desde el corte se usa el canal privado. Se calcula cada incremento en su propia serie. La selección temporal evita sumar ambos orígenes y deja visibles los fallos nuevos.
4. Publicar la vista y comprobar sus 13 consultas antes y después del corte. Transferir los estados de Docker entre dos rondas, como se indica abajo. Detener también los temporizadores antiguos de SQL y RD Panel y esperar a que finalicen. Sustituir el archivo de SQL por el enlace a `salida/mssql.prom`. Retirar el archivo anterior de RD Panel del directorio del agente del host para que no siga ofreciendo datos congelados.
5. Para volver atrás, recuperar los temporizadores y archivos previos de cada fuente, comprobar que se actualizan y restituir la definición anterior de 08. Retirar los enlaces nuevos y deshabilitar solo los emisores revertidos. Conservar el resto de emisores, los certificados que siguen activos y los históricos.

## Activación y reversión

- Comparar varias rondas de Docker, los estados y las tasas. Detener ambos temporizadores de ese motor, esperar a que terminen las lecturas y guardar los originales. Copiar el estado del puente a `estado/<motor>.json` con modo 0600 para el receptor. Forzar una lectura tras el intervalo mínimo. Comparar etiquetas y acumulados antes de sustituir atómicamente el archivo del puente por un enlace a `salida/<motor>.prom`. Mantener un solo escritor. Activar el temporizador local y deshabilitar el antiguo de ese motor. El cambio conserva los acumulados entre lecturas.
- Añadir al canal privado el enlace a `salida/pihole.prom`. Aplicar únicamente la lista de nombres del [filtro privado](../docker-local.yaml) y verificar la configuración con promtool. Si el Compose incorpora la configuración en línea, recrear solo Prometheus, manteniendo imagen, volumen y retención. Comprobar seis destinos, cero errores de textfile, 11 señales DNS y el límite de 256 muestras. Volver a medir la antigüedad de ambos contadores RAPL.
- Generar las vistas sobre una copia privada del lote actual mediante `python3 -B colectores/vista_dns.py DIRECTORIO` desde la carpeta del stack. Revisar el enlace añadido a `red.json` y la nueva `dns.json`. Publicar ambas de forma atómica por fichero y contrastar las definiciones cargadas. Repetir este paso al regenerar la vista de red.
- Para revertir Docker detener el nuevo temporizador, copiar el último estado compatible de vuelta al puente, restituir su archivo ordinario y reactivar solo la unidad antigua de ese motor. Verificar dos tasas sucesivas y ausencia de reinicios espurios. Para revertir DNS restaurar Red, retirar su vista DNS y el enlace del textfile, restablecer el filtro previo y detener el emisor de Pi-hole. Conservar la entrada central mientras tenga emisores activos. No eliminar la base de series.
- Los certificados del piloto duran un año. Registrar su vencimiento y renovarlos antes de esa fecha. Para rotar un cliente añadir su nueva huella, reiniciar el receptor, sustituir el par en el origen y verificar una entrega. Retirar la huella anterior y reiniciar de nuevo el receptor. Ante pérdida de una clave retirar su autorización inmediatamente. La renovación es manual.

## Pruebas locales

```bash
python3 -B tests/test_envio.py
python3 -B tests/test_aplicaciones.py
RDPANEL=1 RD_CORTE=1797183000 CENTRO_DOCKER=1 SQL_LOCAL=1 bash tests/laboratorio.sh python3 -B tests/rd_transicion.py
DNS_LOCAL=1 CENTRO_DOCKER=1 KUMA=1 SQL_LOCAL=1 bash tests/laboratorio.sh python3 -B tests/dns.py
DNS_LOCAL=1 CENTRO_DOCKER=1 KUMA=1 SQL_LOCAL=1 ESCENARIO=caida bash tests/laboratorio.sh python3 -B tests/dns.py
```
