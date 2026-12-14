# Despliegue gradual y reversión

**Fase posterior con autorización.** Ningún comando de despliegue se ha ejecutado en producción. Para reproducir las comprobaciones sin tocar el servidor usa [el laboratorio](pruebas.md). Estas instrucciones suponen Bash y el despliegue de la guía principal. No es necesario reconstruir la TSDB, modificar la base de Grafana ni reiniciar servicios para reemplazar los JSON del directorio ya montado.

## 0. Antes de tocar el LXC

En el equipo de revisión, desde la raíz de un clon que contenga la revisión aprobada, prepara una entrega. No actualices directamente un clon que tenga los dashboards montados en Grafana. El [proveedor de ficheros](https://grafana.com/docs/grafana/latest/administration/provisioning/) puede aplicar los cambios mientras se actualiza Git. Guarda los ficheros de despliegue fuera del repositorio. Repite este proceso con cada versión revisada.

```bash
(
  set -euo pipefail
  umask 077
  destino=$(mktemp -d)
  git archive "${REVISION:?Define el commit revisado}" stacks/observabilidad |
    tar -xf - -C "$destino"
  cd "$destino/stacks/observabilidad"
  sha256sum grafana/dashboards/*.json opcionales/*.json > SHA256SUMS
  printf 'Entrega para transferir por el canal privado de administración: %s\n' "$PWD"
)
```

En el **LXC de observabilidad** coloca esa entrega en una ruta privada fuera del clon y de los volúmenes de datos. Establece `ENTREGA` en la carpeta que contiene `SHA256SUMS`. Verifica que el proveedor y la fuente de la instalación existente coinciden con la entrega. Revisa antes las diferencias locales, incluidas las descripciones del despliegue original.

```bash
cd /opt/homelab/stacks/observabilidad
(
  set -euo pipefail
  cd "${ENTREGA:?Indica la ruta de la entrega}"
  sha256sum -c SHA256SUMS
)
cmp grafana/provider.yaml "$ENTREGA/grafana/provider.yaml"
cmp grafana/datasource.yaml "$ENTREGA/grafana/datasource.yaml"
docker compose ps
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=count by(job) (up == 1)'
```

Detente si algún paso falla. Espera dos destinos node, uno pve y uno cadvisor. En Grafana comprueba permisos, UID existentes, ausencia de conflictos con las vistas nuevas, ruta de la fuente y el enlace a Kuma. Conserva una exportación privada de cambios manuales si los hubiera. El aprovisionamiento puede sobrescribir ediciones realizadas en la interfaz.

## 1. Dashboards principales

En el **LXC de observabilidad**, desde el directorio anterior y en la misma sesión, crea un punto de reversión independiente por actualización.

```bash
respaldo=$(mktemp -d /root/grafana-previa.XXXXXXXX)
cp -a grafana/dashboards "$respaldo/"
printf 'Guarda esta ruta privada para revertir: %s\n' "$respaldo"
```

Tras comprobar la copia, instala las ocho vistas como conjunto por sus enlaces cruzados. Si es una instalación inicial sigue primero la [guía del stack](../README.md#preparar-los-servicios). El directorio montado permanece en su sitio. Los ficheros temporales no tienen extensión JSON.

```bash
(
  set -euo pipefail
  test -d "${respaldo:?}/dashboards"
  for nombre in hosts invitado debian contenedor energia red discos resumen; do
    origen="${ENTREGA:?}/grafana/dashboards/$nombre.json"
    temporal=$(mktemp grafana/dashboards/.nuevo.XXXXXXXX)
    install -m 644 "$origen" "$temporal"
    mv -f "$temporal" "grafana/dashboards/$nombre.json"
  done
)
```

Espera al menos dos ciclos del proveedor. En Grafana busca la etiqueta `homelab`, abre **01 · Homelab** y ejecuta la [comprobación por vista](galeria.md). Revisa los intervalos 15 min, 1 h, 6 h, 24 h y 7 días. Para 14 días confirma antes la cobertura. Compara los enlaces de invitado y contenedor con el rango elegido y la energía con margen cero. El título del resumen lo coloca primero. Si quieres que sea la página inicial, selecciónalo en las preferencias de Grafana y registra la preferencia anterior. No se fuerza una preferencia global.

El cambio de ficheros en un clon activo deja diferencias de Git intencionadas. Reconcílialas con la revisión aprobada en la siguiente actualización planificada. Mantén fuera de Git las personalizaciones y el respaldo. Para otra actualización repite desde la fase 0. No uses comandos de limpieza de volúmenes.

## 2. Integraciones opcionales, una por vez

1. **LXC de observabilidad**. Integra Kuma con el trabajo de abajo. Compara al menos tres intervalos, revisa mantenimiento y caducidad de certificados. No deduzcas disponibilidad de Internet de un enlace físico.
2. **LXC de RustDesk**. Configura únicamente la fuente agregada de RD Panel y su acceso desde Prometheus. Verifica los nueve indicadores mediante [la guía de integraciones](integraciones.md) antes de incorporar `rustdesk.json`.
3. **VM Debian y LXC con Docker**. Añade el proyecto real y más familias solo si son necesarias. Haz una prueba en un motor antes de pasar al siguiente. Los LXC de identidad, observabilidad, RustDesk y SQL tienen motores independientes. En un LXC sin acceso apropiado a cgroups, conserva las métricas de PVE. No habilites privilegios adicionales de forma automática.
4. **LXC de SQL Server**. Pilota un procedimiento firmado y un exportador en loopback. Valida permisos y presión sobre el motor con la [guía de SQL](integraciones.md). Después añade el trabajo y `sql.json`. En las otras bases empieza por los healthchecks existentes.
5. **Proxmox y productores de copias**. Revisa por qué la tarea está deshabilitada sin activarla a ciegas. Evalúa SMART y el directorio textfile del agente. Exige una restauración de ensayo y datos del planificador antes de confiar en `copias.json`. No cambies la regla RAPL si siguen llegando los dos contadores.
6. **LXC de Caddy, Authentik, Tailscale y Pi-hole, y aplicaciones de la VM**. Valida los endpoints localmente según [la tabla de integraciones](integraciones.md). Define uno o dos síntomas por servicio y comprueba el coste antes de añadir más series.
7. **Registros y alertas**. Ejecuta el piloto en una máquina de pruebas con presupuesto propio. El LXC de monitorización tiene margen limitado. No habilites notificaciones hasta probar la ruta de entrega y el control de acceso.

Para cada vista opcional repite la copia de la fase 1 antes del cambio. Una vez comprobado el origen, ejecuta en el **LXC de observabilidad** desde el stack, con `vista` igual a `kuma`, `rustdesk`, `sql` o `copias`. Repite la verificación de la galería después de cada cambio.

```bash
(
  set -euo pipefail
  test -d "${respaldo:?}/dashboards"
  case "${vista:?}" in kuma|rustdesk|sql|copias) ;; *) exit 2 ;; esac
  temporal=$(mktemp grafana/dashboards/.nuevo.XXXXXXXX)
  install -m 644 "${ENTREGA:?}/opcionales/$vista.json" "$temporal"
  mv -f "$temporal" "grafana/dashboards/$vista.json"
)
```

### Kuma

El [endpoint oficial](https://github.com/louislam/uptime-kuma/wiki/Prometheus-Integration) requiere autenticación. **La primera clave API cambia el método de autenticación del endpoint de manera permanente** según el proyecto. Revisa primero clientes existentes y decide expresamente si realizar esa transición. La plantilla usa la clave de métricas como contraseña de Basic Auth y usuario vacío. Se comprobó el código de la versión instalada, sin crear ni probar claves.

En el **LXC de observabilidad** guarda la clave privada solo cuando se haya autorizado. Usa el directorio `secrets` protegido del stack. Introduce el valor sin eco.

```bash
(
  set -euo pipefail
  umask 077
  test ! -e secrets/kuma_metrics
  read -rsp 'Clave de métricas de Kuma: ' clave
  echo
  test -n "$clave"
  printf '%s' "$clave" > secrets/kuma_metrics
  chmod 444 secrets/kuma_metrics
)
```

En una copia privada de Compose añade `secrets: [kuma_metrics]` al servicio Prometheus y `kuma_metrics: {file: ./secrets/kuma_metrics}` al mapa raíz de secretos. Integra solo el elemento de `scrape_configs` de [kuma.yaml](../propuestas/kuma.yaml). Cambia el mapa de ID ficticios a alias técnicos únicos en privado. Descarta los que falten en el mapa y las etiquetas de URL, nombre original, host, puerto y etiquetas de usuario antes de persistir. La serie de ID se usa solo para mantener unicidad. No compartas la configuración privada. Las dos familias de certificados requieren sondas TLS. Verifica que se actualicen antes de graficarlas.

Aplica las [comprobaciones del trabajo](integraciones.md#secuencia-de-trabajo). Revisa el agregado siguiente en el **LXC de observabilidad**. Un alias con más de una serie exige corregir la correspondencia.

```bash
curl -fsSG http://127.0.0.1:9090/api/v1/query \
  --data-urlencode 'query=count by(servicio) (monitor_status{job="kuma"})'
```

Para revertir retira la vista y el trabajo de la copia de Compose, restaura la definición previa de secretos, reaplica solo Prometheus y revoca únicamente la clave dedicada si ya no hay consumidores. Esto no revierte la transición del método de autenticación de Kuma.

### Docker y grupo de Compose

Hoy el selector Grupo usa el prefijo del nombre antes del primer guion. El nombre interno de variable es `proyecto`. No constituye una identificación inequívoca de Compose. Es posible que dos proyectos compartan prefijo. Los nombres sin guion requieren adaptar el filtro. La plantilla existente descarta las etiquetas de contenedor y solo ingiere dos familias.

En la **VM Debian**, conserva `--store_container_labels=false`. Prueba [la lista de etiquetas permitidas de cAdvisor](https://github.com/google/cadvisor/blob/master/docs/runtime_options.md) con `--whitelisted_container_labels=com.docker.compose.project`. Antes de modificar el trabajo en Prometheus comprueba que únicamente se expone el proyecto y que el valor coincide con Docker. Revisa la diferencia de series porque cambiar las etiquetas crea nuevas series.

```bash
docker compose -f compose.cadvisor.yaml config --quiet
docker compose -f compose.cadvisor.yaml up -d --wait --no-deps cadvisor
curl -fsS "http://${CADVISOR_BIND:?}:8085/metrics" |
  awk '/^container_memory_working_set_bytes\{/ && /container_label_com_docker_compose_project="/ {n++} END {print n+0}'
```

Cuando se confirme la etiqueta, adapta el selector de grupo a `label_values(container_memory_working_set_bytes{job="cadvisor",instance="${servidor}"}, container_label_com_docker_compose_project)`, elimina la extracción por prefijo y sustituye los filtros por prefijo de nombre de las consultas y del selector dependiente por `container_label_com_docker_compose_project=~"${proyecto:regex}"`. Comprueba en una copia de laboratorio los contenedores sin proyecto y el historial antes y después de la transición.

Para red, E/S y límites, inspecciona primero las familias de la versión local con esos colectores habilitados en pruebas. Amplía después la lista permitida de Prometheus. Los contenedores con espacio de red compartido pueden duplicar tráfico. Para salud y detenciones utiliza inventario filtrado del motor con estados y contadores agregados. El montaje de un socket Docker con `:ro` no limita las operaciones de su API. Evita lectores con privilegios innecesarios. Un piloto adicional de cAdvisor por LXC puede presupuestarse inicialmente en 64–128 MiB y 0,1 vCPU media por motor, pendiente de medida. Etiqueta los destinos de forma estable. Adapta el inventario esperado en 01 y los enlaces a Debian al incorporar otros servidores. Para revertir restaura el Compose del exportador y el filtro anterior de Prometheus.

### Alertas propuestas

[Cuatro alertas](../propuestas/alertas.yaml) cubren fallo y desaparición de orígenes, límite térmico crítico y raíz por debajo del 5 % libre. Están sin activar. Para el piloto en la **copia del Compose de observabilidad**, monta el fichero de solo lectura y referencia su ruta interna en `rule_files`. Ejecuta primero [las pruebas locales](pruebas.md). Verifica los grupos en `/api/v1/rules`, resuelve posibles duplicaciones con Kuma y define por separado una ruta de notificación. Para revertir retira la referencia y el montaje. No se presupone que exista Alertmanager.

## 3. Revertir los dashboards

En el **LXC de observabilidad** utiliza el respaldo de la misma fase. Revisa diferencias antes de revertir. Retira solo los JSON incorporados por la fase elegida. El proveedor puede retirar del catálogo los UID que desaparezcan. El ejemplo devuelve las ocho vistas principales al punto anterior. Para una opcional sustituye el contenido de `vistas` por su nombre sin extensión.

```bash
(
  set -euo pipefail
  test -d "${respaldo:?}/dashboards"
  vistas=(hosts invitado debian contenedor energia red discos resumen)
  retirados=$(mktemp -d "$respaldo/retirados.XXXXXXXX")
  for nombre in "${vistas[@]}"; do
    actual="grafana/dashboards/$nombre.json"
    previo="$respaldo/dashboards/$nombre.json"
    if test -f "$previo"; then
      temporal=$(mktemp grafana/dashboards/.revertir.XXXXXXXX)
      cp -p "$previo" "$temporal"
      mv -f "$temporal" "$actual"
    elif test -f "$actual"; then
      mv "$actual" "$retirados/"
    fi
  done
)
```

Comprueba otra vez los UID originales, variables, enlaces y paneles de energía. Si se cambió la preferencia de inicio, restaura su valor previo. Conserva el respaldo y los datos persistentes de Grafana, Prometheus y Kuma.
