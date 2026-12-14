# Pruebas y estado de la entrega

## Resultados

| Comprobación | Resultado |
| --- | --- |
| Referencia y estructura | 30 ID originales conservados, incluidas las 14 expresiones de energía. Se verifican UID, variables anteriores, fuente, enlaces internos, separación de opcionales y solapamientos en 24 columnas. [Matriz completa](matriz.md). |
| Producción en lectura | 170 destinos PromQL de las ocho vistas principales, 359 peticiones distintas tras reutilizar expresiones idénticas. Sin errores ni valores no finitos. Máximo de 20 series en las consultas de panel. Dos predicciones vacías por aumento del espacio libre. Se contrastaron además los ocho invitados y los seis grupos por prefijo de nombre. |
| Laboratorio | Misma imagen y versión para Grafana y Prometheus. 210 destinos en doce vistas y 414 peticiones distintas sin errores. A 14 días faltan los totales protegidos porque el escenario normal solo contiene ocho días de RAPL. |
| Energía | [348 pares en 13 escenarios](energia.md), 301 resultados idénticos y 47 ausencias coincidentes. Quince verificaciones extra de cobertura, límites y temperaturas. |
| Provisioning | Se cotejaron la fuente, los UID, los títulos, los ID de panel y el indicador de aprovisionamiento por API. Ocho vistas con la carpeta de producción y doce con las opcionales copiadas solo en el laboratorio. |
| Playwright | 48 combinaciones de las doce vistas y cuatro tamaños, además de tres originales. Se cargaron y desplazaron las páginas. Revisión visual de capturas, controles, formularios, leyendas y muestras de secciones interiores. Sin recorte detectado en títulos de panel en la pasada final. [Galería](galeria.md). |
| Navegación | Clic en dos nombres de Proxmox, uno LXC y otro VM, y en una barra Docker. Se comprobaron UID, rango, servidor y contenedor, grupo, selección múltiple, tarifa, margen, URL de Hoy y apertura de Explorar. No se abrió la ruta de Caddy real desde el laboratorio. |
| Integraciones | Compose y configuración generada de Prometheus, sintaxis de tres trabajos, cuatro reglas de alerta y pruebas de umbrales y recuperación con promtool. Siete pruebas de adaptador de copias y SQL simulado. [Ensayos independientes de SQL Exporter, Alloy y Loki](integraciones.md). |
| Privacidad | Gitleaks 8.30.1 sobre 24 commits locales y la copia del árbol publicable. Sin hallazgos. Revisión adicional de IPv4, correos, dominios, ejemplos, enlaces, diagrama y capturas. No cubre ramas remotas no descargadas, archivos ignorados ni los valores que alguien introduzca después. |

La prueba real empleó llamadas GET secuenciales, una pausa de 90 ms entre expresiones distintas y un límite de consulta de 5 s. Se evaluaron 15 min, 1 h, 6 h, 24 h, 7 y 14 días. Para 6 h se usó `query_range` en series con paso reducido a una muestra cada cinco minutos y siete puntos diarios más el extremo inicial en el gráfico diario. Para el resto se comprobó el punto final interpolando el rango y los pasos. Los resultados idénticos se reutilizaron en el lote. No se descargó el histórico completo. Las pruebas de navegador y los cálculos de referencia utilizaron datos sintéticos. Ninguna incidencia se indujo en producción.

### Iteraciones y límites visuales

1. La primera consulta al laboratorio detectó que el servidor leía una TSDB vacía. Se fijó la ruta de los bloques importados. Una primera simulación de reloj alteraba la API de rendimiento del navegador. Se sustituyó por una fecha fija sin modificar esa API.
2. El selector de servidor escapaba los puntos como expresión regular. Se verificó el error HTTP 400 y se pasó a coincidencia literal en ese selector de valor único. La tabla enlaza por nombre y los rankings transmiten servidor y nombre.
3. En móvil se acortaron encabezados y el título diario que competía con el rango de siete días. Los nombres de los rankings con enlace van sobre la barra. Se fijó el origen visual de las barras diarias a cero y se revisó el contraste del cian en claro. La tabla móvil requiere desplazamiento horizontal y una interrupción muy breve puede no admitir su texto completo en la franja. Usa el tooltip o amplía la ventana.
4. La imagen oficial devuelve **HTTP 404** para `/public/plugins/prometheus/locales/es-ES/prometheus.json` también en los originales. Queda registrado junto con el mensaje de recurso de Chromium. El script tolera solo ese caso conocido. Las consultas y las visualizaciones funcionan. Grafana puede conservar textos internos en inglés. No se alteró la imagen. Se comprobó el [tema claro](capturas/resumen-claro.png) en Resumen, Energía y Debian, y el oscuro en todas las vistas. Móvil es una emulación de Chromium de 390 × 844, sin pruebas en otros motores ni teléfono físico.

[Alta presión de recursos](capturas/resumen-carga.png) · [Fallo de cAdvisor](capturas/resumen-caida.png) · [Monitor de Kuma caído](capturas/kuma-caida.png) · [Rango con cobertura insuficiente](capturas/energia-insuficiente.png) · [Detalle térmico](capturas/energia-sensores.png)

Las verificaciones de escenarios cubren funcionamiento normal, CPU y RAM altas, raíz y pool casi llenos, temperatura crítica, bloqueo SQL, caída de un invitado, monitor, relay y exportador, copia fallida, desaparición de muestras, ausencia de DRAM y arranque con poco histórico. La recreación de contenedor se simula cambiando la identidad de la serie y reiniciando el contador. Esto verifica el cálculo de tasas y la agrupación posterior. No proporciona un recuento real de reinicios. Los escenarios sintéticos no evalúan la carga de operación sostenida.

## Repetir en local

Desde `stacks/observabilidad` en un equipo de pruebas con Docker local, Compose, Bash, curl, OpenSSL, Git, Python 3.10+, Node.js 20+ y Gitleaks. Conserva acceso a la referencia de la matriz. Los scripts de Compose toman valores del ejemplo. El laboratorio no ejecuta el Compose del homelab. Usa una red nueva, contenedores temporales, almacenamiento desechable y puerto aleatorio de Grafana solo en loopback. La fuente y el proveedor se montan en lectura. No conectes el laboratorio a datos reales.

```bash
python3 -B tests/inventario.py
tests/config.sh
python3 -B tests/energia.py
tests/privacidad.sh
tests/laboratorio.sh bash -ec 'python3 -B tests/provisioning.py; python3 -B tests/consultas.py'
for escenario in normal carga caida hueco reinicio sin-dram corto; do
  ESCENARIO="$escenario" OPCIONALES=1 tests/laboratorio.sh python3 -B tests/escenarios.py || break
done
```

Para regenerar las capturas en una carpeta nueva y ejecutar las interacciones usa el bloque siguiente. Para revisar el laboratorio manualmente, ejecuta `OPCIONALES=1 tests/laboratorio.sh` y selecciona las seis horas anteriores al instante final de las muestras, 13 de diciembre de 2026 a las 18:00 UTC. El navegador automatizado fija ese instante. Pulsa Intro al terminar. El script elimina solo los contenedores y la red que ha creado y su carpeta temporal. Las imágenes descargadas pueden permanecer en la caché del equipo que repita la prueba.

```bash
(
  set -euo pipefail
  deps=$(mktemp -d)
  trap 'rm -rf -- "$deps"' EXIT
  export PLAYWRIGHT_BROWSERS_PATH="$deps/navegadores"
  npm install --prefix "$deps" --no-audit --no-fund playwright@1.58.2
  "$deps/node_modules/.bin/playwright" install chromium
  export NODE_PATH="$deps/node_modules" OPCIONALES=1 ANTES=1
  export OUT="$(mktemp -d)"
  echo "Capturas de revisión en $OUT"
  tests/laboratorio.sh bash -ec '
    python3 -B tests/provisioning.py
    python3 -B tests/consultas.py --opcionales
    node tests/navegacion.cjs
    node tests/visual.cjs
    THEME=light OUT="$OUT/claro" W=1366 node tests/visual.cjs homelab-energia homelab-resumen homelab-debian
  '
)
```

En la revisión original se usó Playwright 1.58.2 con Chrome for Testing 156.0.8078.4 disponible localmente mediante `CHROME`. Para comparar píxeles usa el mismo navegador y fuentes. La galería conserva las PNG sin datos de producción. Define `EXTRA` como directorio existente para guardar encuadres interiores, `W=390` para un solo ancho y `FROM=now-14d` para probar cobertura. `ESCENARIO=carga` y `ESCENARIO=caida` reproducen las otras capturas de diagnóstico.

## Consultas de lectura en una revisión posterior

Desde el **equipo de administración**, con autorización para el entorno real, prepara el lote de vistas A. No ejecutes expresiones de una revisión que no hayas inspeccionado. En el **LXC de observabilidad** el modo `--stdin` usa solo el Prometheus de loopback y devuelve recuentos, sin etiquetas. No repitas el lote si la instancia está bajo presión.

```bash
python3 -B tests/consultas.py --exportar > "${LOTE_PRIVADO:?Ruta privada para el lote}"
```

Una vez disponible el lote en una ruta privada del LXC y el script en el clon aprobado, ejecuta desde el stack del **LXC**.

```bash
python3 -B tests/consultas.py --stdin < "${LOTE_PRIVADO:?Ruta del lote en el LXC}"
```

## Pendiente en producción

- Confirmar el aspecto tras el proxy, la ruta a Kuma, la zona temporal de navegación, los permisos de cada perfil y el rendimiento con pestañas concurrentes.
- Acordar el tratamiento de la tarea de copia inactiva y contrastar el último resultado con un ensayo de restauración. Probar una fuente a la vez con los [pasos de despliegue](despliegue.md).
- Verificar autenticación y cobertura de Kuma, señales agregadas de RD Panel, visibilidad del procedimiento en SQL Server, proyecto Docker real, salud, límites, red y errores de aplicaciones.
- Validar retención efectiva de Loki, privacidad y alertas antes de habilitar registros o notificaciones. El piloto local no prueba rotación de 72 h.
