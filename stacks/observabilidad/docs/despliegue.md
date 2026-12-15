# Despliegue gradual y reversión

**Guía para instalaciones y actualizaciones autorizadas.** Revisa el [estado por fase](entrega.md) y el [archivo de energía](archivo.md) antes de recrear servicios. Si ya hay fuentes opcionales, conserva la configuración privada y regenera el Resumen enriquecido. No sustituyas un Compose ampliado por el de referencia. Para reproducir las comprobaciones sin tocar el servidor usa [el laboratorio](pruebas.md). Estas instrucciones suponen Bash y el despliegue de la guía principal. No es necesario reconstruir la TSDB, modificar la base de Grafana ni reiniciar servicios para reemplazar los JSON del directorio ya montado.

**Instalaciones con 03b y 04 separadas.** Los pasos de plantillas base y Kuma son previos a la [generación del lote de siete vistas](fase-docker.md#generar-las-siete-vistas). Si se publican las plantillas directamente se perderán la navegación y el detalle de los LXC. Genera el lote fuera del directorio vigilado y conserva las demás vistas.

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
  sha256sum grafana/dashboards/*.json opcionales/*.json colectores/*.py colectores/homelab-* > SHA256SUMS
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

Detente si algún paso falla. Espera dos destinos node, uno pve y uno cadvisor, además de kuma cuando esté activo. Los tres lectores comparten los destinos node. En Grafana comprueba permisos, UID existentes, ausencia de conflictos con las vistas nuevas, ruta de la fuente y el enlace a Kuma. Conserva una exportación privada de cambios manuales si los hubiera. El aprovisionamiento puede sobrescribir ediciones realizadas en la interfaz.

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
2. **Proxmox y LXC de RustDesk**. La instalación revisada usa el [lector local](../colectores/README.md#rd-panel-mediante-el-agente-de-proxmox) desde Proxmox y mantiene cerrado el acceso remoto a las métricas. Contrasta los nueve indicadores y la frescura antes de instalar el JSON generado. No actives el trabajo directo a la vez.
3. **VM Debian y LXC con Docker**. La VM ya usa el lector para el [catálogo de Compose](../colectores/README.md). Valida cada LXC por separado. Sin E/S inequívoca conserva la vista del invitado en PVE. Si faltan etiquetas Compose, no atribuyas métricas a una réplica hasta disponer de una correspondencia fiable.
4. **LXC de SQL Server**. Ya se ensayaron los dos procedimientos firmados con reversión. Antes de activar la recogida, comprueba el transporte privado, la cuenta restringida y la carga del motor con la [guía de SQL](integraciones.md#c--sql-server-2025). Añade el trabajo de Prometheus y comprueba tres ciclos completos antes de publicar `sql.json`. Mantén las bases internas en la vista de cada aplicación.
5. **Proxmox**. SMART del NVMe ya está activo mediante [textfile](../colectores/README.md). Contrasta los campos con el disco antes de actualizar la vista. Mantén las reglas y los contadores RAPL.
6. **LXC de Caddy, Authentik, Tailscale y Pi-hole, y aplicaciones de la VM**. Valida los endpoints localmente según [la tabla de integraciones](integraciones.md). Define uno o dos síntomas por servicio y comprueba el coste antes de añadir más series.
7. **Registros y alertas**. Ejecuta el piloto en una máquina de pruebas con presupuesto propio. El LXC de monitorización tiene margen limitado. No habilites notificaciones hasta probar la ruta de entrega y el control de acceso.

Para cada vista opcional repite la copia de la fase 1 antes del cambio. Una vez comprobado el origen, ejecuta en el **LXC de observabilidad** desde el stack, con `vista` igual a `rustdesk`, `sql`, `motores`, `nvme` o `servicios`. Para Kuma usa el procedimiento específico de abajo. Repite la verificación de la galería después de cada cambio.

```bash
(
  set -euo pipefail
  test -d "${respaldo:?}/dashboards"
  case "${vista:?}" in rustdesk|sql|motores|nvme|servicios) ;; *) exit 2 ;; esac
  temporal=$(mktemp grafana/dashboards/.nuevo.XXXXXXXX)
  trap 'rm -f -- "$temporal"' EXIT
  if [[ $vista == rustdesk ]]; then
    python3 -B "${ENTREGA:?}/colectores/vista_rdpanel.py" > "$temporal"
    chmod 644 "$temporal"
  else
    install -m 644 "${ENTREGA:?}/opcionales/$vista.json" "$temporal"
  fi
  python3 -B -c 'import json,sys; assert json.load(open(sys.argv[1]))["uid"]=="homelab-"+sys.argv[2]' "$temporal" "$vista"
  mv -f "$temporal" "grafana/dashboards/$vista.json"
)
```

### Kuma

El [endpoint oficial](https://github.com/louislam/uptime-kuma/wiki/Prometheus-Integration) requiere autenticación. **La primera clave API cambia el método de autenticación del endpoint de manera permanente** según el proyecto. Revisa primero clientes existentes y decide expresamente si realizar esa transición. La plantilla usa la clave de métricas como contraseña de Basic Auth y usuario vacío. Si el secreto ya está instalado y validado, omite su creación. En una instalación nueva usa Ajustes → Claves API en Kuma, con una clave dedicada a Prometheus.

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

En el LXC prepara un archivo privado de alias con permisos 0600 fuera de Git. Ejemplo ficticio de formato JSON para dos sondas, `{"1":"Web","2":"DNS"}`. Cada identificador activo requiere un alias único, técnico y sin datos personales. Guarda su ruta absoluta en `ALIAS_KUMA`. La [preparación de la fuente](../propuestas/fuente_kuma.py) lee SQLite en modo de consulta y contrasta los destinos vigentes con las series nativas. Si cambian las sondas, revisa el mapa. El hash de URL, host y puerto permite descartar destinos antiguos con el mismo ID. El fichero de trabajo también es privado. Tras el filtrado solo quedan el alias, job, instancia interna y nombre de métrica. Nunca añadas el ejemplo estático además del trabajo generado.

En el **LXC de observabilidad** ejecuta desde el directorio activo, con la entrega revisada en `ENTREGA`. La primera orden solo valida. Se requieren los cuatro destinos iniciales disponibles, política de 90 días y 4 GiB, red privada de Compose, Python 3.11 y el esquema SQLite compatible. Si hay un Compose adicional o ya existe el trabajo, revisa los cambios por separado. Sincronizar la carpeta del proveedor desde Git podría sobrescribir personalizaciones.

```bash
cd /opt/homelab/stacks/observabilidad
python3 -B "${ENTREGA:?}/propuestas/instalar_kuma.py" --alias "${ALIAS_KUMA:?}"
```

Solo con autorización para una breve pausa, el instalador guarda el Compose en un directorio privado, incorpora ambos secretos de lectura y recrea únicamente Prometheus. Verifica el volumen, los cinco destinos, los alias y los estados. Si falla intenta revertir al Compose anterior sin tocar los datos.

```bash
python3 -B "$ENTREGA/propuestas/instalar_kuma.py" --alias "$ALIAS_KUMA" --aplicar
python3 -B "$ENTREGA/propuestas/fuente_kuma.py" --alias "$ALIAS_KUMA" --verificar
```

Repite la comprobación tras dos intervalos de 60 s. Revisa disponibilidad, latencia y certificados frente a la aplicación. La proporción se refiere a muestras desde el comienzo de esta recogida. El historial de Kuma continúa en su base de datos. Una sonda en pausa puede dejar de publicar y resulta indistinguible de una ausencia desde Prometheus. La fuente caída, un estado de caída, un mantenimiento y la falta de datos tienen indicadores diferentes. La regla de disponibilidad se mantiene desactivada para evitar avisos duplicados.

En el **LXC**, tras validar la fuente y guardar los JSON como en la fase 1, publica las dos vistas conjuntamente. Para futuras actualizaciones de Resumen repite siempre esta compilación desde la entrega base. Verifica el visor con un servicio individual y con todos, el enlace Sondas y la continuidad del rango.

```bash
(
  set -euo pipefail
  test -d "${respaldo:?}/dashboards"
  python3 -B "${ENTREGA:?}/propuestas/activar_kuma.py" --salida "$respaldo/nuevos"
  for nombre in kuma resumen; do
    tmp=$(mktemp grafana/dashboards/.nuevo.XXXXXXXX)
    install -m 644 "$respaldo/nuevos/$nombre.json" "$tmp"
    mv -f "$tmp" "grafana/dashboards/$nombre.json"
  done
)
```

Para revertir incluye `kuma` y `resumen` en la lista de la fase 3. Restaura el Compose inmediatamente anterior que conserve 90 días y recrea únicamente Prometheus con `docker compose up -d --wait --no-deps --force-recreate --pull never prometheus`. Confirma la retención y los cuatro destinos. Conserva los secretos privados y el histórico. La primera clave cambió permanentemente la autenticación del endpoint.

### Docker y grupo de Compose

La vista Docker Compose usa el catálogo de proyecto y réplica sin modificar cAdvisor. Mantén esta vía para la instalación actual. Las siguientes pruebas con cAdvisor son una alternativa para otro entorno.

En la vista Debian el selector Grupo usa el prefijo del nombre antes del primer guion. El nombre interno de variable es `proyecto`. No constituye una identificación inequívoca de Compose. Es posible que dos proyectos compartan prefijo. Los nombres sin guion requieren adaptar el filtro. La plantilla existente descarta las etiquetas de contenedor y solo ingiere dos familias.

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

[Ocho alertas](../propuestas/alertas.yaml) cubren fallo y desaparición de orígenes, temperatura crítica o sostenida, raíz y pool, pérdida de RAPL y disponibilidad de Kuma. Están sin activar. Para el piloto en la **copia del Compose de observabilidad**, monta el fichero de solo lectura y referencia su ruta interna en `rule_files`. Ejecuta primero [las pruebas locales](pruebas.md). Verifica los grupos en `/api/v1/rules`, resuelve posibles duplicaciones con Kuma y define por separado una ruta de notificación. Para revertir retira la referencia y el montaje. No se presupone que exista Alertmanager.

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
