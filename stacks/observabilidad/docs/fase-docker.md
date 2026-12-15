# Fase 1 · Docker e inventario

**Estado del 15 de diciembre de 2026.** La auditoría de solo lectura cubrió cinco motores. Se probó la separación de vistas en Grafana local. La [galería activa](galeria.md) y el aprovisionamiento siguen con la distribución anterior. Las capturas de esta página son sintéticas.

| Vista de laboratorio | Alcance | Capturas por ancho |
| --- | --- | --- |
| 03b · VM Debian | Conserva `homelab-debian`, los montajes, el cálculo de RAM y el histórico del sistema. Añade MemAvailable en bytes. | [1366](capturas/fase1/debian-1366.png) · [1920](capturas/fase1/debian-1920.png) · [2560](capturas/fase1/debian-2560.png) · [390](capturas/fase1/debian-390.png) |
| 04 · Docker | Nuevo UID `homelab-docker`. Inventario global, detalle por motor, CPU y RAM por réplica y sección de cAdvisor en Debian. | [1366](capturas/fase1/docker-1366.png) · [1920](capturas/fase1/docker-1920.png) · [2560](capturas/fase1/docker-2560.png) · [390](capturas/fase1/docker-390.png) |
| 04b · Docker Compose | Desde las barras se llega al motor o servicio. El selector activo incluye Debian, observabilidad, Authentik y RustDesk. SQL Server se simula en el laboratorio. | [Barras en móvil](capturas/fase1/motores-390.png) |
| 04c · Contenedor | Conserva el detalle de cAdvisor en Debian. El enlace de vuelta apunta a 04 con el contenedor y el periodo. | Pendiente ampliar el detalle individual a LXC. |

[![Inventario global y detalle de Docker en Grafana](capturas/fase1/docker-1920.png)](capturas/fase1/docker-1920.png)

## Cómo interpretar las cifras

- La cabecera suma todos los motores declarados al generar la vista. El selector Motor filtra las barras y la cronología. Si falta un lector, falla, se duplica o su marca de tiempo queda fuera del intervalo de 0 a menos de 180 segundos, la cabecera muestra [Sin total](capturas/fase1/fallo-1366.png). Las barras válidas siguen disponibles.
- «Detenidos» cuenta el estado Docker `exited`, incluidas tareas finalizadas con éxito. La salud solo cubre contenedores en marcha. Los que carecen de alias cuentan en el inventario y quedan fuera de las clasificaciones por réplica.
- En Docker se calcula la CPU sobre cinco minutos y se muestra la RAM con caché. cAdvisor usa memoria de trabajo. Los filtros con prefijo VM se aplican al bloque de cAdvisor. En 03b se conserva la ventana adaptativa de CPU de la vista original, que puede variar al cambiar el ancho o intervalo.
- La [tabla de imágenes](capturas/fase1/imagenes-1920.png) es una instantánea fechada. En móvil admite desplazamiento horizontal. La edad mide días desde la creación de la imagen. Se actualiza al regenerar la vista con otro CSV y es independiente del periodo y los filtros. Los nombres, las versiones y los identificadores reales se mantienen en el ámbito privado.

## Reproducir el inventario privado

Generar el [CSV de Git](arquitectura.md#lista-de-imágenes-declaradas) en la raíz del repositorio. Requiere Python 3.11 o posterior y PyYAML para el conjunto de pruebas. Para cada motor autorizado, ejecutar [imagenes.py](../colectores/imagenes.py) con Python por el canal administrativo y guardar su salida estándar localmente en un directorio privado nuevo, un JSON por alias. El lector usa el socket local, no abre puertos y devuelve metadatos seleccionados. Evitar importar volcados de Docker o archivos de entorno. El acceso al socket requiere privilegios elevados.

Con las lecturas verificadas dentro de `private/lecturas/`, ejecutar en la raíz del clon el contraste sin conexión. Usar la revisión con la que se generó el inventario.

```bash
umask 077
revision=$(git rev-parse --short HEAD)
python3 -B stacks/observabilidad/tests/contrastar_imagenes.py \
  "private/inventario-compose-$revision.csv" private/lecturas/*.json > "private/contraste-$revision.csv"
```

El contraste compara proyecto y servicio, y exige una referencia de repositorio y digest coincidente. En contenedores independientes busca una única imagen coincidente. Esto no acredita una instalación con Compose. Una diferencia entre el índice multiplataforma y el manifiesto local puede requerir comprobación manual. En compilaciones locales hay que verificar la imagen final por separado. La etiqueta OCI puede describir la distribución base. El inventario aún no identifica todos los paquetes internos ni evalúa vulnerabilidades.

## Validación reproducible

Desde `stacks/observabilidad`, con Docker local y [Playwright y Chromium](pruebas.md) disponibles, ejecutar cada prueba en una red desechable. El generador trabaja sobre copias temporales. El laboratorio solo usa el [ejemplo sintético](../tests/imagenes.example.csv). Reservar los JSON generados a partir de CSV reales para una ubicación privada.

```bash
python3 -B tests/test_imagenes.py
export OUT="$(mktemp -d)" FASE_DOCKER=1 KUMA=1
bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  node tests/pilotos.cjs
  node tests/visual.cjs homelab-docker homelab-debian
'
ESCENARIO=caida W=1366 OUT="$OUT/fallo" bash tests/laboratorio.sh bash -ec '
  python3 -B tests/fase_docker.py
  node tests/visual.cjs homelab-docker
'
```

Grafana 13.3.2 y Prometheus 3.16.0 devolvieron 13 activos y dos detenidos en el escenario normal. Se probaron selectores, pérdida de fuente, vencimiento, fecha futura, navegación con periodo fijo y los cuatro anchos. Se observó el 404 conocido del recurso de traducción es-ES del complemento Prometheus. Las consultas se completaron sin errores. La prueba privada de la tabla sustituyó solo el contenido de ejemplo en el navegador. El resto de los gráficos de laboratorio representa datos simulados.

## Estado del piloto y pasos para ampliar

1. Se activó el [canal privado por socket Unix](../colectores/local.md) del LXC central a 60 segundos. Prometheus incorporó 59 series del lector, una de textfile y cinco propias de recogida. Se conservaron el volumen y la retención. Las lecturas de energía mantuvieron su cadencia de 15 segundos en el cambio. Comparar durante 24 horas series, memoria, errores, CPU, tráfico y crecimiento de bloques. Confirmar de nuevo la proyección tras compactar.
2. Se incorporaron [dos lectores desde Proxmox](../colectores/local.md#lectura-de-otros-lxc-desde-proxmox). El selector de 04b distingue los cuatro motores. Los tres contenedores detenidos del proyecto anterior de RustDesk permanecen en el inventario. Omitir E/S donde el motor no permita atribuirla. Probar 04b y 04c con las fuentes reales y acordar la navegación desde Invitado. Repetir las capturas y la regresión energética antes de sustituir ningún JSON.
3. Se completó la [migración de SQL Server](../../sqlserver/README.md) a Compose. Se comprobaron la restauración aislada con `DBCC CHECKDB`, la copia en frío por SHA-256, la identidad, el volumen y la escucha. El contenedor anterior se conserva detenido y sin reinicio automático. El lector en prueba identifica una réplica activa y cuenta la reserva en «Sin catálogo». Mantenerla visible en los totales y evitar que arranque sobre el volumen en uso.
4. Mantener el lote anterior fuera de la carpeta que vigila Grafana. Para revertir, restaurar ese lote, retirar únicamente la nueva vista y desactivar solo la recogida añadida. Conservar los volúmenes y los históricos.
