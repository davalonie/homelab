# Centralizar la observabilidad en un LXC

**Evaluación de 15 de diciembre de 2026. Pruebas iniciales de registros en laboratorio.** Se recomienda mantener Grafana, Prometheus, Uptime Kuma, PVE Exporter y el archivo energético donde están. Para el futuro panel 14, probar Loki monolítico, **un Alloy** y una entrada HTTPS privada en el mismo LXC. Mantener el origen de cada señal junto a su servicio. La propuesta [de paneles](arquitectura.md) y esta prueba son independientes del Compose operativo.

**Despliegue del 19 de diciembre.** Tras el [ensayo](envio-local.md), Authentik, Pi-hole, SQL Server y RustDesk [envían métricas al centro](../colectores/envio/README.md) mediante una entrada mTLS independiente del proxy de usuarios. Los lectores periódicos ya prescinden de `pct exec`. Falta comparar la energía con una jornada equivalente. La ampliación incorpora Tailscale, el proxy y la VM. El [canal de eventos de Caddy](servicios-activos.md) usa un Alloy y un Loki centrales. Los orígenes envían cifras y el receptor genera las transiciones.

## Qué trasladar y qué conservar

| Herramienta | Decisión y motivo |
| --- | --- |
| Grafana, Prometheus, Kuma, PVE Exporter, archivo diario | Ya están centralizados. Preservar datos, credenciales, reglas de cálculo, montaje y configuración privada de Kuma. Las alertas futuras pueden evaluarse en Prometheus. Medir antes de añadir otro proceso de notificación. |
| Node Exporter, RAPL, temperaturas y SMART | Conservar el acceso local al kernel y al disco. Recoger desde Prometheus. Los lectores de SMART y RD Panel terminan entre rondas. Un Alloy remoto no obtiene por sí mismo el sistema de archivos de los invitados. |
| cAdvisor y lector de Compose | Conservar ambos en la VM. El primero mantiene las series de CPU y memoria de trabajo de las vistas 04 y 04c. El segundo mide inventario, salud, reinicios y uso con otra cadencia y definiciones. No sumar los dos recuentos. Evitar desplegar cAdvisor por defecto en cada LXC. |
| Otros motores Docker | Reutilizar el agente ya instalado en observabilidad si se valida su acceso privado. En los demás, estudiar lectores locales con catálogo de alias. Evitar poner un trabajo adicional de Prometheus por cada contenedor. No exponer la API del motor ni montar los sockets en el servidor central. |
| APIs y métricas de aplicaciones | Consultar desde el centro si ya hay una ruta privada, autorización de lectura acotada y respuesta agregada. Si la respuesta incluye sesiones, identidades o rutas, filtrar en origen. Reutilizar los [adaptadores de aplicaciones](aplicaciones.md) y escalonar los procesos. No crear un contenedor permanente por API. |
| SQL Server | El cliente local lee dos módulos firmados cada minuto. El [canal privado](../colectores/sql.md) entrega las cifras a Prometheus sin un exportador permanente. La estimación de SQL Exporter corresponde a la alternativa de laboratorio. |
| Logs | Una sola cadena de recepción, filtrado e indexación. Los equipos envían códigos limitados. El envío remoto necesita un productor en cada origen o una capacidad nativa equivalente. |

El diagnóstico de solo lectura cubrió el host, la VM y los siete LXC. Todos ejecutan systemd-journald y disponen de Python 3, OpenSSL y curl. No se encontró rsyslog activo, systemd-journal-upload ni Alloy instalado. En los cinco motores Docker había 34 contenedores incluidos los detenidos, 23 con el controlador `local` y 11 con `json-file`. Se consultó el controlador de cada contenedor además del valor predeterminado del motor. No se extrajeron mensajes reales para este ensayo.

## Recogida de registros

```text
Equipo de origen                                LXC de observabilidad
journald, Docker o aplicación                    ┌───────────────────────────────┐
   │                                             │ HTTPS privado, solo escritura │
   └─ lector breve, filtro, lote ─── mTLS ──────► │ Caddy → Alloy → Loki          │
                                                 │                 ↑             │
                                                 │ Grafana → lectura restringida │
                                                 └───────────────────────────────┘
```

**Origen.** Recoger localmente solo los eventos elegidos. La propuesta es un temporizador con desfase entre equipos, un lote cada 30–60 s y una credencial por emisor. Validar hora, código y gravedad antes del envío. No transportar mensajes, usuarios, rutas, IP, URL, parámetros ni cabeceras originales. Para Docker, una transición de salud y un contenedor que termina no son necesariamente errores de aplicación. La ausencia de eventos tampoco prueba disponibilidad.

**Entrada.** Una instancia pequeña y aislada de Caddy en el LXC de observabilidad permite una sola entrada de escritura y evita modificar el proxy de aplicaciones. Exigir [certificados de cliente válidos](https://caddyserver.com/docs/caddyfile/directives/tls), vincular la [huella verificada](https://caddyserver.com/docs/caddyfile/concepts) al emisor y aceptar solo POST de texto a una ruta acotada. El [límite de cuerpo](https://caddyserver.com/docs/caddyfile/directives/request_body) del ensayo es 4 KB. Cada identidad conduce a una entrada de Alloy con etiquetas estáticas del servidor. Prever solapamiento de huellas al renovar los certificados. La pasarela podría compartirse con Caddy existente si se verifica la separación entre redes y se cifra también el segundo tramo. El ensayo usa una instancia dedicada.

**Receptor.** [loki.source.api](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.api/) admite texto por `/loki/api/v1/raw`. La entrada raw asigna hora de recepción. Para conservar la hora del suceso, el cuerpo de prueba incluye milisegundos Unix, gravedad y código. [loki.process](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.process/) comprueba el formato, aplica la hora original, rechaza eventos de más de diez minutos, limita por aplicación y conserva solo el código como texto. El ensayo admite dos emisores y cuatro códigos. En una ampliación, asociar el certificado a un origen y aceptar solo sus alias de aplicación y contenedor predefinidos. Medir la cardinalidad antes de ampliar.

**Destino.** Loki queda aislado. [Loki requiere controlar la autenticación y las rutas](https://grafana.com/docs/loki/latest/operations/authentication/). Solo Alloy tendrá escritura. Grafana necesitará una vía de consulta privada de solo lectura, con los permisos de organización revisados. La propuesta mantiene [72 h de retención con compactor](https://grafana.com/docs/loki/latest/operations/storage/filesystem/) y un volumen con cuota propia. El borrado es asíncrono. Una retención temporal por sí sola no protege el disco de Prometheus. Si el LXC se detiene, se pierden simultáneamente la consola y la recogida central. Conservar los registros locales para el diagnóstico independiente.

### Comparación de alternativas

- **Un Alloy por equipo.** Permite lectura continua de [journald](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.journal/) y [Docker](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.docker/). Añade agentes residentes, mantenimientos y permisos. Reservar un segundo Alloy en Debian si los lectores periódicos pierden eventos importantes.
- **Syslog a Alloy.** El [receptor TCP de Alloy](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.syslog/) acepta RFC 5424. Instalar y mantener reenviadores, certificados, colas y filtros en los equipos tendría un coste. [Cambiar el controlador de Docker](https://docs.docker.com/engine/logging/configure/) para enviar syslog requeriría recrear los contenedores afectados. Evitar ese cambio global.
- **Journald y eventos del motor.** [journalctl](https://manpages.debian.org/trixie/systemd/journalctl.1.en.html) permite seleccionar campos y usar cursores. [systemd-journal-upload](https://www.freedesktop.org/software/systemd/man/latest/systemd-journal-upload.service.html) transfiere el contenido de las entradas. No encaja con la política de enviar solo códigos. [Docker events](https://docs.docker.com/reference/cli/docker/system/events/) recupera solo los últimos 256 eventos y su sondeo puede perder transiciones. Para mensajes de aplicaciones, usar [docker logs](https://docs.docker.com/reference/cli/docker/container/logs/) mediante un lector local restringido si se justifica. Evitar leer directamente [los archivos internos de Docker](https://docs.docker.com/engine/logging/drivers/local/). [El control del daemon es privilegiado](https://docs.docker.com/engine/security/).
- **Envío directo a Loki.** Podría ahorrar el proceso de Alloy. Exigiría reproducir el control central de etiquetas, formato, antigüedad y caudal en otro componente. Se prefiere mantener un solo punto de validación.

## RAM y límites de Compose

En el host, el cgroup de observabilidad tenía un techo de 2048 MiB. Se midieron 1997 MiB cargados al grupo, de los que unos 844 MiB eran caché de archivo inactiva. La memoria activa aproximada era **1153 MiB**, con otros 74 MiB en swap. El pico acumulado fue 2034 MiB incluyendo caché. El contador de presión `high` había registrado eventos y no hubo terminaciones por falta de memoria. El máximo visto por el proceso dentro del LXC no mostraba el límite efectivo del grupo padre. Comprobar ambos niveles con [cgroups v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).

La instalación actual tiene cuatro contenedores sin techo individual. Docker informó de soporte para límites de memoria e intercambio. El pico del grupo de Grafana alcanzó 1203 MiB con caché aunque su uso activo rondaba los 334 MiB. Un límite de 350 MiB basado en esa foto sería arriesgado.

| Nuevo componente | PSS de prueba | Tope de Compose probado | Función |
| --- | ---: | ---: | --- |
| Alloy | 219,5–221,6 MiB | 384 MiB | Dos receptores en un proceso, validación y envío |
| Loki | 137,4–140,3 MiB | 512 MiB | Ingesta y consultas sintéticas de baja carga |
| Caddy privado | 49,2–49,4 MiB | 96 MiB | Autenticación de emisores y separación de rutas |
| Total adicional del ensayo | **406–411 MiB** | **992 MiB** | Excluye clientes simulados |

Los intervalos recogen dos lecturas al final de dos ejecuciones breves. No son máximos de carga sostenida.

El laboratorio usa [mem_limit y memswap_limit](https://docs.docker.com/reference/compose-file/container-spec/#memswap_limit) iguales en cada contenedor nuevo. Por ejemplo, `mem_limit: 384m` y `memswap_limit: 384m` para Alloy. Se verificaron los tres valores en bytes, `memory.swap.max=0`, cero reinicios y ausencia de muertes por OOM. Las cifras son techos, no reservas. El kernel [puede terminar el proceso](https://docs.docker.com/engine/containers/resource_constraints/) al agotarse la memoria. El límite de un contenedor tampoco deja espacio automáticamente para los demás.

**Capacidad propuesta.** Preferir 4 GiB como techo inicial del LXC compartido. Los 1153 MiB activos observados más los 992 MiB de límites nuevos ya superarían 2048 MiB si coincidieran. No fijar de golpe límites a los servicios existentes. Medir su memoria durante consultas amplias, compactaciones y reinicios y dejar margen a systemd, Docker y el sistema de archivos. Como comprobación de encaje, con 4096 MiB y 992 MiB para registros quedan 3104 MiB para todo lo demás. Reservar en el presupuesto al menos 640 MiB para el sistema y picos deja 2464 MiB para los servicios existentes y futuras ampliaciones centrales. Revisar dónde ejecutar SQL Exporter antes de comprometer ese margen. Cambiar límites activos mediante Compose puede requerir recrear contenedores. No hay un cambio preparado para aplicar al stack activo.

### Estimación para todo el homelab

Partiendo de la medición anterior de 1,18 GiB activos, incluidos el LXC y los agentes externos, la prueba añade del orden de 0,40 GiB de PSS. Son métodos de medida distintos. Para planificar, presupuestar 0,4–1 GiB de registros centrales y otros 0,4–0,9 GiB para crecimiento de métricas, SQL Exporter, lectores escalonados y alertas. Se obtiene un **orden de magnitud de 2–3,1 GiB para el conjunto**. No incluye bases de datos internas, un segundo Alloy, ni el consumo propio de las aplicaciones. No es una medición de la futura instalación ni una garantía en picos. No sumar de nuevo al total los 4 GiB propuestos como límite del LXC.

### Cuánto supone otro Alloy

Se midió la memoria proporcional o PSS de procesos sin tráfico en el mismo kernel y con la misma configuración. [Linux reparte las páginas compartidas entre procesos al calcular la PSS](https://docs.kernel.org/filesystems/proc.html). RSS suma esas páginas en cada uno.

| Escenario sintético | RSS total | PSS total | Aumento de PSS respecto a una instancia |
| --- | ---: | ---: | ---: |
| Un proceso | 220,8 MiB | 220,1 MiB | — |
| Dos procesos con el mismo archivo ejecutable | 442,5 MiB | 263,5 MiB | 43,4 MiB |
| Dos procesos con copias independientes | 407,2 MiB | 405,4 MiB | 185,3 MiB |

La VM tiene su propio kernel. En los LXC, compartir el kernel no implica que todos usen las mismas páginas de ejecutable. No se midieron nueve instalaciones ni una carga de 72 h. Evitar extrapolar nueve veces la RSS como ahorro garantizado. La PSS de la tabla de registros incluye páginas del binario, algunas recuperables. El cargo al cgroup del laboratorio puede ser menor porque los binarios montados se habían leído desde el host. No sumar PSS, uso activo y caché como si fuesen independientes.

## Evidencia y repetición en laboratorio

[Compose aislado](../propuestas/central/laboratorio.yaml) · [Pasarela](../propuestas/central/Caddyfile) · [Alloy](../propuestas/central/central.alloy) · [Loki](../propuestas/loki.yaml) · [Prueba de recepción](../tests/central.py)

- Red Docker `none`, loopback compartido únicamente por los contenedores de prueba y su simulador, sin puertos publicados. Certificados efímeros y almacenamiento temporal. El simulador emula el salto de red y puede consultar directamente el Loki de prueba para contrastar la salida. En producción, el emisor solo deberá alcanzar la pasarela.
- Comprobados el rechazo sin certificado, el certificado firmado pero sin permiso, GET, rutas no autorizadas y cuerpo excesivo. Dos certificados válidos seleccionaron distintos orígenes. Sobre siete líneas iniciales se recuperaron tres eventos con su hora original. Se descartaron dos códigos ajenos al origen, una línea con contenido adicional y un evento caducado.
- Un evento por segundo y origen durante 30 s dio 60 de 60. El primer límite de diez eventos de golpe recortó un lote de 50 a diez. Con margen de 64 y tasa sostenida de dos por segundo por aplicación se admitió el lote de 60. De 96 eventos simultáneos se conservaron 64, se registraron 32 descartes en `loki_process_dropped_lines_by_label_total` y pasó el evento del otro emisor. El cliente obtuvo éxito HTTP incluso con descartes. Es una ayuda de diagnóstico, inadecuada como auditoría exhaustiva.
- Si se necesitasen recuentos exactos, medir en el origen antes de limitar y publicar contadores específicos en Prometheus. Un emisor que genere más de 64 eventos entre rondas deberá acortar el intervalo, resumir o espaciar lotes. La pasarela limita el tamaño de cada envío y el límite de Alloy actúa después de recibirlo. Falta limitar el volumen de peticiones por emisor antes de admitir tráfico de red.

En un **equipo Linux amd64 de pruebas**, desde `stacks/observabilidad`, se necesitan Docker local con Compose y cgroups v2, Bash, OpenSSL, curl, unzip y las dos imágenes fijadas en el Compose de laboratorio. El ejemplo descarga [Alloy 1.23.0](https://github.com/grafana/alloy/releases/tag/v1.23.0) y [Loki 3.7.11](https://github.com/grafana/loki/releases/tag/v3.7.11). Las sumas se refieren a los ZIP de esas versiones. Los scripts eliminan sus propios contenedores y temporales. Las imágenes pueden quedar en la caché.

```bash
(
  set -euo pipefail
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  curl -fsSL https://github.com/grafana/alloy/releases/download/v1.23.0/alloy-linux-amd64.zip -o "$work/alloy.zip"
  curl -fsSL https://github.com/grafana/loki/releases/download/v3.7.11/loki-linux-amd64.zip -o "$work/loki.zip"
  (
    cd "$work"
    echo '4f29754be839b01d336fc5cc1432a78f8e8c1dc6b827cc92d9f5adfcea5a7863  alloy.zip' | sha256sum -c -
    echo '85063c20203a7c1f24c2eaab3b057ae088a849118a1ee7828351785ce195af79  loki.zip' | sha256sum -c -
    unzip -q alloy.zip
    unzip -q loki.zip
    chmod +x alloy-linux-amd64 loki-linux-amd64
  )
  export ALLOY="$work/alloy-linux-amd64" LOKI="$work/loki-linux-amd64"
  "$ALLOY" validate propuestas/central/central.alloy
  "$LOKI" -config.file=propuestas/loki.yaml -verify-config=true
  tests/central.sh
  tests/memoria_alloy.sh
)
```

## Decisiones antes de producción

1. Acordar presupuesto de RAM y cuota de disco separada para Loki. Conservar el volumen, los 90 días y los 4 GiB de Prometheus. Medir el crecimiento de bloques durante una semana. La cuota de Loki debe cubrir también WAL, índices y compactación.
2. Elegir un primer emisor y validar sus eventos con datos agregados. Preparar un lector local de privilegios mínimos, cursor duradero, cola acotada, reintentos, control de duplicados y de relojes adelantados. Las pruebas actuales usan clientes sintéticos. No existe aún transporte real desde los LXC.
3. Definir certificados, rotación, límites por emisor, red privada y permisos de consulta. No publicar directamente los puertos de Loki ni Alloy. Diseñar la separación de redes del despliegue. El Compose aislado del ensayo descarta datos al salir.
4. Tras autorización, medir 72 h con una sola fuente, forzar escenarios de fallo solo en el laboratorio y evaluar picos de RAM, pérdidas, tiempo de consulta, borrado efectivo y continuidad de RAPL. Después decidir si desplegar otros emisores o un Alloy adicional en Debian.
5. Para revertir, detener únicamente el emisor añadido, quitar su referencia de escritura y los enlaces nuevos. Si se retira la prueba, conservar el volumen de Loki e historial de Prometheus. No tocar las fuentes locales de diagnóstico.
