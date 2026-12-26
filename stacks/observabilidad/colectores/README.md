# Lectores de Docker, NVMe y RD Panel

**Activos en la instalación revisada** para Docker en la VM y en los [LXC de observabilidad, Authentik, RustDesk y SQL Server](local.md), SMART del NVMe y [RD Panel en el LXC de RustDesk](envio/README.md). Las instalaciones nuevas deben elegir los lectores de forma individual. Ningún fichero de esta carpeta se activa con Compose. Publicar cada vista únicamente después de verificar sus fuentes en el host correspondiente. Los históricos del lector empiezan con su instalación. La vista Debian conserva cAdvisor, sus series y su selector por prefijo.

| Vista | Finalidad y selección | Capturas del laboratorio |
| --- | --- | --- |
| [04b · Docker Compose](../opcionales/motores.json) | Seleccionar motor, proyecto Compose real y alias de réplica. El inventario superior incluye todo el motor. La sección de proyecto compara las sondas de todas sus réplicas catalogadas. | [1366](../docs/capturas/motores-1366.png) · [1920](../docs/capturas/motores-1920.png) · [2560](../docs/capturas/motores-2560.png) · [390](../docs/capturas/motores-390.png) |
| [07b · Salud NVMe](../opcionales/nvme.json) | Seleccionar disco. Estado SMART, errores de datos, desgaste estimado, reserva, temperatura compuesta y capacidad. | [1366](../docs/capturas/nvme-1366.png) · [1920](../docs/capturas/nvme-1920.png) · [2560](../docs/capturas/nvme-2560.png) · [390](../docs/capturas/nvme-390.png) |

## Qué se mide

[El lector](recolectar.py) usa Python 3.10+ estándar y publica archivos `.prom` atómicamente para [textfile de Node Exporter](https://github.com/prometheus/node_exporter#textfile-collector). Mantener un solo lector por motor o disco y alias únicos entre destinos. No emitir datos de una máquina dos veces. Prometheus conserva las etiquetas de destino, cuya configuración debe quedar en privado.

- **Docker cada 60 s.** `homelab_docker_*` por `motor`. Recuentos de estados para todo el inventario, incluidos contenedores detenidos. Una tarea inicializadora finalizada puede ser normal. Las sondas solo cuentan procesos activos. La vista usa el estado para marcar las réplicas inactivas como «Sin actividad» y la lectura de uso como «No procede». `unchecked` significa que falta la sonda. `unmapped` incluye tareas puntuales y réplicas sin alias. No se publican nombres del motor, mensajes de salud, etiquetas arbitrarias, rutas ni identificadores.
- **Detalle de Compose.** En el [catálogo](docker.example.json) cada clave privada une proyecto, servicio y número de réplica de las etiquetas de [Compose](https://docs.docker.com/reference/compose-file/services/#labels). Cada par de valores asigna alias públicos `proyecto` y `servicio` exclusivos. Para dos réplicas usa por ejemplo `video-1` y `video-2`. Configura manualmente los alias, sin deducirlos del nombre. Dos contenedores simultáneos de una misma réplica invalidan la lectura para no confundir una sustitución en curso. Los nombres de la VM y los LXC no tienen que coincidir con los alias.
- **Reinicios.** Un avance en RestartCount o un nuevo StartedAt de la misma identidad cuenta como reinicio. Si cambian ambos se usa el mayor incremento. Un cambio de identidad en la misma réplica cuenta como recreación. La primera observación establece la referencia. El lector conserva una huella local de la identidad, el inicio y los acumulados en un fichero 0600 fuera del directorio publicado. Puede perder eventos entre rondas, sobre todo reinicios manuales y sustituciones múltiples. Restaurar el estado anterior si se revierte. No reciclar alias.
- **Recursos.** El CLI local proyecta solo los campos necesarios de `docker container inspect`. Para evitar redondeos y distinguir dispositivos, el lector solicita [estadísticas de Docker Engine](https://docs.docker.com/reference/api/engine/version/v1.44/#tag/Container/operation/ContainerStats) por GET al socket Unix local con `stream=false&one-shot=true`. Verificar compatibilidad de API 1.44. No publica el socket. Un límite cero significa que el contenedor carece de cuota explícita de CPU o memoria. No refleja restricciones del LXC padre, afinidad ni CPU shares. `memory_bytes` incluye caché, a diferencia del [cliente Docker](https://docs.docker.com/reference/cli/docker/container/stats/) y del working set de cAdvisor.
- **Red.** Solo se atribuye tráfico a un dueño de espacio de red con una única interfaz ethN. Se excluyen modo host, contenedores que comparten el espacio de otro, túneles, loopback y conexiones ambiguas. Si una aplicación sale por la VPN, el propietario del espacio puede acumular tráfico de ambas. No sumar al tráfico físico de 06.
- **Disco.** Con un solo dispositivo se usan sus contadores. En la VM, el [desglose opcional por montaje](local.md#discos-independientes-en-la-vm) permite sumar discos independientes identificados. Si Docker devuelve varias capas, el lector recorre las particiones y dependencias de `/sys/dev/block` y busca el contador del disco común. Cada sentido requiere un contador único por disco. Se omite la E/S ambigua. Nunca se suman los bytes de las capas de LVM. Los contadores de uso suman incrementos observados de muestras consecutivas del mismo arranque. Una recreación establece una nueva base. Las tasas de cinco minutos pueden subestimar actividad con huecos.
- **NVMe cada 15 min.** `homelab_nvme_*` por `disco`. [smartctl](https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html) abre el namespace en lectura. El lector descarta la salida bruta y los identificadores. Interpreta los bits 0–2 como error de recogida y el bit 3 como fallo de salud. La capacidad del namespace y la reserva del controlador no indican el espacio libre. Un desgaste superior al 100 % es posible. El estado SMART por sí solo no garantiza integridad futura. Para tendencias térmicas rápidas usar hwmon en Energía. No sustituir sus límites por umbrales arbitrarios.
- **Ausencia de datos.** `success` refleja la última ronda, `timestamp_seconds` su fecha, `stats_success` la obtención de alguna estadística de una réplica activa. Las vistas filtran rondas fallidas o antiguas a partir de 180 s para Docker y 2100 s para NVMe. Un fichero obsoleto puede seguir presente aunque el timer haya fallado. Vigilar también `up`, `node_textfile_scrape_error`, antigüedad y faltas completas por origen. Los campos opcionales ausentes se omiten.

## Despliegue posterior, una fuente cada vez

Se requiere autorización antes de ejecutar en el homelab. Primero verificar el margen de retención. Empezar por Docker en la **VM Debian**, continuar por cada **LXC con Docker** y probar SMART únicamente en **Proxmox**. No tocar los servicios de aplicaciones ni RAPL. Guardar una copia privada de unidades, configuración y JSON anteriores antes de actualizar. Ejecutar como root en el equipo indicado, desde este directorio.

### Transporte

En la **VM y Proxmox**, reutilizar el agente existente. Comprobar directorio efectivo y permisos. Las unidades suponen que el directorio es de confianza, que root puede escribir sin capacidades extra, que nadie sin privilegios puede modificarlo y que el grupo prometheus puede leerlo. Adaptar la ruta en ambas líneas de la unidad si difiere. Si el directorio no cumple esas condiciones, detener el piloto y preparar uno exclusivo para textfile. No cambiar propietarios de directorios compartidos.

```bash
systemctl cat prometheus-node-exporter
prometheus-node-exporter --help 2>&1 | grep -F 'collector.textfile.directory'
namei -l /var/lib/prometheus/node-exporter
curl -fsS http://127.0.0.1:9100/metrics | grep '^node_textfile_scrape_error '
```

Los cuatro LXC aportan CPU, memoria, [E/S por contenedor](local.md#disco-por-contenedor) y tráfico de red cuando se puede atribuir. El LXC de observabilidad dispone de agente general. Para recoger únicamente Docker en el mismo LXC se ha activado un [piloto privado por socket Unix](local.md). El [lector de Proxmox](local.md#lectura-de-otros-lxc-desde-proxmox) entrega por el mismo canal los datos de Docker de Authentik, RustDesk y SQL Server. Tras la [migración de SQL Server](../../sqlserver/README.md), su contenedor activo se identifica por proyecto, servicio y número de réplica. El anterior sigue detenido y sin etiquetas Compose. Se incluye en los totales y en «Sin catálogo». El lector no se conecta a las bases de datos.

### Alternativa de red sin desplegar

Solo para un **LXC sin agente** donde se haya decidido y autorizado un destino de red independiente, usar una instancia mínima de Node Exporter restringida a textfile. Obtener un binario verificado para Debian y una cuenta de sistema sin sesión con grupo prometheus. Evitar que la instalación arranque un servicio predeterminado en todas las interfaces. Preparar previamente una dirección privada dedicada, acceso de red limitado a Prometheus y certificados privados con SAN del servidor y una CA de cliente exclusiva para Prometheus. La cuenta del agente solo debe poder leer el fichero de métricas y sus propios certificados. Sin acceso al grupo docker. El siguiente comando de comprobación se ejecuta en primer plano como prueba antes de persistir las mismas opciones en la unidad del nuevo agente.

```bash
install -d -o root -g prometheus -m 0750 /etc/homelab-metricas /var/lib/prometheus/node-exporter
install -o root -g prometheus -m 0640 web.yaml /etc/homelab-metricas/web.yaml
# Provisionar por canal privado servidor.crt, servidor.key y ca-prometheus.crt con lectura del agente.
read -rp 'Dirección privada del LXC: ' DIRECCION
runuser -u prometheus -- /usr/bin/prometheus-node-exporter \
  --collector.disable-defaults --collector.textfile \
  --collector.textfile.directory=/var/lib/prometheus/node-exporter \
  --web.disable-exporter-metrics --web.listen-address="${DIRECCION:?}:9100" \
  --web.config.file=/etc/homelab-metricas/web.yaml
```

En el **LXC de observabilidad**, incorporar [el fragmento de Prometheus](prometheus.yaml) a la configuración privada únicamente para LXC nuevos, con certificados montados en lectura solo para Prometheus. Probar acceso con TLS mutuo y rechazo sin certificado. No usar proxy público ni desactivar verificación. Si no se puede aislar el agente, aplazar esta fuente. Verificar el trabajo con promtool antes de aplicar según la [guía de integraciones](../docs/integraciones.md).

### Lectores

El lector de Docker necesita acceso al socket local. Aunque solo ejecuta operaciones de consulta, el permiso de acceso al socket permite administrar el motor. Su unidad corta red IP y capacidades adicionales. El lector NVMe limita el dispositivo en lectura, pero necesita la capacidad amplia SYS_ADMIN para comandos administrativos del kernel. Revisar la unidad y el dispositivo antes de aprobar. No conceder esos permisos a Grafana, Prometheus o Node Exporter.

En el **equipo que produce la métrica**, elegir `tipo=docker` para VM/LXC o `tipo=nvme` para Proxmox. Ajustar `DeviceAllow` localmente si se cambia el dispositivo de ejemplo. Adaptar el catálogo en el fichero privado. El directorio de configuración no debe ser escribible por el agente.

```bash
tipo=docker
install -d -m 0755 /usr/local/lib/homelab
test -d /etc/homelab-metricas || install -d -m 0750 -g prometheus /etc/homelab-metricas
install -m 0755 recolectar.py /usr/local/lib/homelab/
config="/etc/homelab-metricas/$tipo.json"
test -e "$config" || install -m 0600 "$tipo.example.json" "$config"
nano "$config"
install -m 0644 "homelab-$tipo.service" "homelab-$tipo.timer" /etc/systemd/system/
systemd-analyze verify "/etc/systemd/system/homelab-$tipo."{service,timer}
systemctl daemon-reload
systemctl start "homelab-$tipo.service"
grep "^homelab_${tipo}_success" "/var/lib/prometheus/node-exporter/homelab_$tipo.prom"
```

Confirmar resultado 1, campos esperados, alias y ausencia de etiquetas privadas. Comparar totales con `docker container ls -aq | wc -l`, sondas con las de los proyectos, cuotas con inspect y salud NVMe con `smartctl -q noserial -H -A /dev/nvme0n1` en la consola local. No copiar salidas privadas al repositorio. Validar restricciones de systemd especialmente dentro de LXC. Solo tras revisar el resultado y el incremento de series, activar la repetición.

```bash
systemctl enable --now "homelab-$tipo.timer"
systemctl list-timers "homelab-$tipo.timer"
systemctl show "homelab-$tipo.service" -p Result -p CPUUsageNSec -p MemoryPeak
```

En Prometheus verificar `count by(motor) ({__name__=~"homelab_docker_.*"})` y `count by(disco) ({__name__=~"homelab_nvme_.*"})`. Estimar como máximo 15 series base por motor, 13 por réplica activa y 9 por NVMe, más las métricas del agente. En los hosts con scrape de 15 s se almacenan cuatro muestras por minuto aunque el texto cambie más despacio. Para 20 réplicas y 275 series, unos 1,58 millones de puntos al día. A 1–2 bytes por muestra, unos 136–272 MiB para 90 días sin WAL, índices ni compactaciones. Presupuesto inicial sin medir de 32–96 MiB transitorios y menos de un segundo de CPU por ronda por motor. Reservar otros 32–64 MiB por agente nuevo. Medir antes de ampliar.

En el **LXC de observabilidad**, cuando haya datos verificados, copiar solo la vista correspondiente desde `stacks/observabilidad`. Para actualizar, repetir la validación del lector y la vista tras guardar las versiones previas. Mantener el estado privado al cambiar la versión.

```bash
vista=motores   # nvme para SMART
install -m 0644 "opcionales/$vista.json" "grafana/dashboards/$vista.json"
```

Comprobar el UID en Grafana, seleccionar dos motores si existen y contrastar antigüedad, sondas, contadores y huecos. Para revertir, restaurar la vista anterior o retirar exclusivamente la que se acaba de activar. En el productor, desactivar el timer con `systemctl disable --now "homelab-$tipo.timer"`, esperar al fin del servicio y mover el archivo correspondiente fuera del directorio textfile. Conservar configuración y estado privados para recuperar la serie. Restaurar las unidades anteriores y ejecutar `systemctl daemon-reload`. Retirar el trabajo y agente dedicados al LXC solo si no alimentan otros servicios. No detener Node Exporter compartido.

## Verificación local

Desde esta carpeta, en un equipo de pruebas con Python 3, cliente Docker, promtool, systemd-analyze, Node Exporter, curl y OpenSSL.

```bash
python3 -B test_colectores.py -v
systemd-analyze verify homelab-*.service homelab-*.timer
./probar_textfile.sh
```

Pasaron cinco pruebas, incluida la CLI real dirigida a un socket simulado, casos de reinicio y recreación, estados sin sonda, fallos de lectura, deduplicación, omisión de campos y SMART con error de salud. También se verificaron las unidades y la sintaxis del trabajo con promtool 2.45.3. Node Exporter 1.7.0 sirvió el archivo de prueba por HTTPS en loopback con certificados efímeros y rechazó el acceso sin certificado.

En el [laboratorio](../docs/pruebas.md), Grafana 13.3.2 y Prometheus 3.16.0 cargaron ambas vistas opcionales con [ocho horas sintéticas](muestras.py). Se evaluaron 32 destinos, 42 solicitudes distintas tras reutilizar consultas, sin errores ni vacíos en el caso normal. Se contrastaron dos selecciones de motor y la supresión de las lecturas después de 181 s sin actualización. Playwright revisó las cuatro resoluciones. Se ajustó la altura de las tarjetas, el contraste de límites y la leyenda de sondas. Sin títulos truncados en la última ronda. Persistió el 404 del recurso de traducción es-ES del complemento Prometheus. Las [pruebas de aceptación](../docs/pruebas.md#aceptación-de-cada-lector) incluyen el contraste real con la VM y el disco. El [informe de recursos](../docs/entrega.md) mide las primeras rondas. Falta observar varias compactaciones y validar los demás motores.

## RD Panel mediante el agente de Proxmox

Esta es la ruta anterior, conservada para revertir. Para el envío activo y el histórico de 08 sigue la [guía de cambio de fuente](envio/README.md#cambio-de-fuente-en-08). Evita habilitar ambas rutas fuera del contraste previo al cambio.

Alternativa para una instalación donde el cortafuegos limita el acceso a la interfaz de administración. La [variante local](vista_rdpanel.py) del dashboard 08 conserva el UID y sus diez paneles y añade el resultado del lector. No combines esta ruta con el scraping directo del mismo servicio. Consulta las [capturas en portátil](../docs/capturas/rdpanel-local-1366.png), [escritorio](../docs/capturas/rdpanel-local-1920.png), [pantalla grande](../docs/capturas/rdpanel-local-2560.png) y [móvil](../docs/capturas/rdpanel-local-390.png), todas sintéticas.

El [lector](rdpanel.py) usa una orden fija con `pct exec` como administrador del host. En el LXC se identifica el único servicio Compose llamado `panel`, se consulta la interfaz de métricas en loopback del contenedor y se filtran las muestras sin etiquetas. Solo salen hacia Node Exporter nueve valores numéricos de la lista permitida y dos indicadores de recogida. Se rechazan duplicados, valores no finitos y estados imposibles. No se monta el socket de Docker ni se abre la interfaz a otra red. Se requiere confiar en el hipervisor y en el LXC. El proceso de lectura necesita privilegios de administración y no se deben aceptar órdenes ni identificadores arbitrarios de usuarios.

Desde `stacks/observabilidad` en la **máquina de pruebas**, ejecuta el laboratorio con Playwright configurado según la [guía](../docs/pruebas.md). Comprueba que desaparece el último valor a partir de 150 s sin lecturas.

```bash
RDPANEL=1 tests/laboratorio.sh bash -ec 'python3 -B tests/rdpanel.py && node tests/visual.cjs homelab-rustdesk'
RDPANEL=1 ESCENARIO=caida tests/laboratorio.sh python3 -B tests/rdpanel.py
```

En **Proxmox**, solo tras autorización, define `CT_PANEL` con el número privado del LXC y ejecuta desde la carpeta de colectores de una entrega revisada. Verifica antes que los destinos no existan y que el directorio textfile pertenezca a root sin escritura para otros usuarios. Conserva una copia al actualizar.

```bash
(
  set -euo pipefail
  [[ ${CT_PANEL:?} =~ ^[1-9][0-9]{2,8}$ ]]
  python3 -IB rdpanel.py "$CT_PANEL" --comprobar
  systemd-analyze verify "$PWD"/homelab-rdpanel@.{service,timer}
  test ! -e /usr/local/lib/observabilidad/rdpanel.py
  test ! -e /var/lib/prometheus/node-exporter/homelab_rdpanel.prom
  install -d -m 755 /usr/local/lib/observabilidad
  install -m 644 rdpanel.py /usr/local/lib/observabilidad/
  install -m 644 homelab-rdpanel@.{service,timer} /etc/systemd/system/
  systemctl daemon-reload
  systemctl start "homelab-rdpanel@$CT_PANEL.service"
  systemctl enable --now "homelab-rdpanel@$CT_PANEL.timer"
)
```

En el **LXC de observabilidad** confirma que `homelab_rdpanel_success{host="proxmox"}` vale 1 y `node_textfile_scrape_error{host="proxmox"}` vale 0. Contrasta los agregados en dos rondas y comprueba la antigüedad. Genera el dashboard con `python3 -B colectores/vista_rdpanel.py > "$ENTREGA_PRIVADA/rustdesk.json"` desde la entrega revisada. Instala por sustitución atómica según la [guía de despliegue](../docs/despliegue.md). El gráfico de errores necesita al menos dos lecturas. Una lectura periódica puede perder sesiones cortas y el tráfico activo no representa una transferencia acumulada.

En **Proxmox** se revierte deteniendo y deshabilitando la instancia de temporizador, esperando a que termine el lector y retirando solo `homelab_rdpanel.prom`, las dos unidades y el script creados en esta fase. Recarga systemd y restaura el JSON previo o retira la nueva vista en el LXC. Conserva las series ya almacenadas. Once series adicionales a 15 segundos equivalen aproximadamente a 5,4–10,9 MiB en 90 días a 1–2 bytes por muestra, más índices y escritura temporal. El temporizador consulta cada minuto aunque el agente vuelva a publicar la misma lectura cada 15 s.
