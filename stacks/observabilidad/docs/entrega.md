# Estado de observabilidad · 26 de diciembre de 2026

## Disponible en Grafana

Grafana tiene 28 vistas. Se contrastaron los paneles y enlaces de 07, 07b y 07c con los archivos aprovisionados. Se evaluaron las 37 consultas nuevas del [HDD](../colectores/hdd.md) en seis periodos. Las siete reglas del disco se suman a las trece existentes.

En la entrega anterior, las 27 definiciones cargadas coincidían con los archivos en disco. [08d · Registro de actividad](servicios-activos.md) está enlazada desde 08, 08b, 08c y 14. Se comprobaron las 79 consultas de Prometheus de las vistas afectadas, los recuentos y filtros de Loki y las cinco vistas en cuatro anchos de pantalla. El laboratorio verificó el catálogo de 71 tipos de evento. La recogida mantiene la misma frecuencia y las mismas series.

En [08d](servicios-activos.md#detalle-opcional-con-ip-y-país) se activó el detalle de IP, país aproximado y motivo. Se contrastaron los recuentos con y sin filtro de componente y se probaron ambos formatos de evento en Alloy. Los nombres se consultan en la auditoría de RD Panel. El 20 de diciembre se comprobó que la IP de tres intentos coincidía con Nginx y se verificaron las consultas de 08b, 08d y 14. Se corrigió el seguimiento de archivos que aún no existen al arrancar Alloy. El [ensayo de arranque](../tests/arranque_eventos.py) comprueba las cuatro fuentes y la rotación.

En 08d se comprobaron por separado los fallos de acceso, los rechazos de hbbs y las respuestas 401 de Nginx. El intervalo de prueba mostró una denegación de RD Panel y cuatro respuestas HTTP, tres GET y un POST. El listado único conservó los 27 eventos verificados, incluidos dos avisos simultáneos. Se verificó el campo `mensaje_original` en las 27 entradas de 08d y se comprobó en el navegador que aparece al desplegar la fila. Incluye fragmentos filtrados de los registros y campos de auditoría. La prueba visual cubrió cuatro anchos de pantalla.

| Área | Verificación | Alcance |
| --- | --- | --- |
| DNS | Se validaron las 15 consultas de [06b](../colectores/envio/README.md) y el enlace desde Red. | Resúmenes de Pi-hole por minuto. El histórico empieza con la primera recogida. |
| SQL Server | Se validaron 25 consultas de la [vista 10](../colectores/sql.md) tras tres ciclos. | Actividad de la instancia, TempDB, ficheros, registro y E/S de la base de uso propio. El histórico comienza al activar el lector. |
| Energía | [Regresión](energia.md) de 14 expresiones en 13 escenarios. Coinciden los 301 pares numéricos y las 47 ausencias. [Archivo diario](archivo.md) contrastado con el corte preservado y el panel de energía. | Los días insuficientes quedan sin kWh. Sin tarifas documentadas no se atribuyen precios históricos. La tarifa y el margen del dashboard interactivo siguen funcionando como hipótesis editables. |
| Temperatura | CPU global y núcleo 3 conservaron el máximo entre muestras al pasar de 6 h a 7 d y 30 d. | La ventana larga todavía es parcial. El ensayo sintético cubre un periodo completo. |
| Invitados | Escalado IEC, memoria disponible de Debian y comparación global independiente. Ensayo de doce invitados y selección de un proxy de 44,4 MiB. | El ranking abarca todos los invitados con CPU disponible. Los huecos no se muestran como uso cero. |
| Disponibilidad | La aplicación y Prometheus coincidieron por alias. Se descartó la URL obsoleta de un monitor sin perder el destino actual. Diez recogidas correctas seguidas al verificar la fuente. | Grafana comienza en la primera lectura. Las mediciones anteriores permanecen en Kuma. Una sonda en pausa puede dejar de aparecer. La franja gris indica falta de datos, no confirma una pausa. |
| RustDesk | Nueve señales contrastadas con RD Panel 0.30.0 y dos señales del lector. En 08b se verificaron 41 consultas, la clasificación de la auditoría y la separación de avisos del contenedor y del cliente Docker. | El emisor local del LXC agrupa la lectura de RD Panel y Docker en una sola entrega. No recoge identidades. El relay informa de las sesiones observadas, no de todo el tráfico histórico. |
| Docker Compose | Se contrastaron inventario, sondas y estados de la VM y cuatro LXC. Se verificó la [lectura y escritura de los 29 contenedores iniciales](../colectores/local.md#disco-por-contenedor). Sigue excluida del detalle la [reserva de SQL Server](../colectores/local.md#comprobación-de-una-reserva-detenida). | La E/S de los LXC está disponible desde el 16 de diciembre. Se omiten las mediciones de disco y red que no se pueden atribuir a un contenedor. |
| Salud NVMe | Siete medidas del controlador contrastadas con SMART y dos señales de recogida. | Se lee cada 15 minutos. El desgaste es una estimación del controlador. La ocupación de los sistemas de archivos se consulta en Almacenamiento. |

## Canal de servicios y eventos

Se verificaron siete destinos, 38 fuentes y los 31 contenedores activos después de incorporar Loki y Alloy. El canal de Docker recoge 237 muestras y el de aplicaciones 362 por minuto. Se mantienen los cinco motores. Las trece reglas se evalúan sin entregas externas. La restauración previa al cambio reprodujo exactamente 110 111 muestras de cada contador energético.

## Piloto del 19 de diciembre

Tras diez rondas en paralelo se trasladó la lectura de Docker de Authentik al origen. Se contrastaron las 54 series, los estados y las tasas de sus tres contenedores. El cambio conservó los acumulados. Tras otras cinco rondas de comparación se migraron los dos motores restantes, los indicadores SQL y el resumen de RD Panel. Los lectores dejaron de ejecutar `pct exec`. Los temporizadores anteriores quedan deshabilitados como reserva. La [referencia energética](envio-local.md) se debe comparar con otro día de carga similar.

Se restauraron en aislamiento 109 461 muestras de cada contador energético. El canal privado pasó de 193 a 204 muestras con DNS y a 215 de 256 al trasladar RD Panel. Se dejó de consultar RD Panel a través del agente del host cada 15 s. El canal privado lo lee cada minuto. Pi-hole añade 11 series a 60 s, unos 1,4–2,8 MiB en 90 días antes de índices. Los tres últimos bloques equivalían a 34,89 MiB/día y el más reciente a 39,68 MiB/día. Con los márgenes de abajo son unos 3,73 y 4,19 GiB respectivamente. Los bloques preceden al cambio. Revisar tras compactar, porque el escenario corto supera el límite.

## Protección y recursos

- Prometheus mantiene el volumen anterior y la primera muestra recuperable de ambos contadores. El objetivo es 90 días con límite de 4 GiB. La retención efectiva se reduce si crece el volumen por encima del presupuesto. Se verificó la restauración aislada de todas las muestras del corte privado. La copia de reversión del Compose anterior a Kuma ya incorpora los 90 días. Volver a una retención corta podría caducar datos.
- La referencia de 32 MiB/día equivale a unos 2,81 GiB para 90 días de bloques. Con nueve días adicionales para compactación y 0,35 GiB para escritura se estiman 3,44 GiB. Hay que medir la tendencia durante una semana tras ampliar la recogida. No es una reserva garantizada. Tras añadir los lectores, la media de bloques fue de 31,43 MiB/día y las últimas seis horas equivalían a 39,53 MiB/día. Si se mantuviese ese ritmo, la misma estimación conservadora subiría a 4,17 GiB. La ventana corta incluye bloques sin compactar. La actualización de vistas no añadió series. Antes de activar la E/S de los LXC se midieron 34,77 MiB/día en los tres últimos bloques. Con las [18 series adicionales](pruebas.md#disco-de-docker-en-los-lxc) y el mismo margen, la proyección es de unos 3,72 GiB.
- Kuma conserva su política independiente de 180 días. Al activarla se midieron 65 series nuevas, incluidas las automáticas del trabajo, y 96 ms de duración media en las diez primeras rondas. A 60 s y 1–2 bytes por muestra, se estiman 8–17 MiB en 90 días, antes de índices. Reiniciar Prometheus cambió el contenido de su caché. Los valores puntuales de RAM antes y después no permiten atribuir el cambio a Kuma.
- El archivo privado se cierra a las 00:10 UTC. Se verificaron el temporizador, la integridad de SQLite y [15 cierres](archivo.md) de los que dos quedaron fuera de los totales por cobertura insuficiente. La prueba de cinco años con tarifas y el informe ocuparon en conjunto menos de 1 MiB.
- La activación inicial añadió 341 series en la comprobación final. Se midieron 11 de RD Panel, 285 de Docker y 9 de NVMe. El agente aporta otras 36 por archivos y unidades de systemd. En ambos equipos el agente se consulta cada 15 s. Con 1–2 bytes por muestra, se estiman 169–337 MiB adicionales en 90 días sin índices. A 31,30 MiB/día de bloques previos, el escenario superior con nueve días para compactación, 0,35 GiB de escritura y margen para Kuma ronda 3,76 GiB. La ampliación aún no se refleja en un ciclo de bloques completo. Medir de nuevo a los siete días y antes de añadir más fuentes.
- Los lectores se ejecutan por rondas. En dos arranques de RD Panel, systemd registró 0,77–0,79 s de CPU y un pico de 132 MiB en Proxmox. La lectura de Docker sin escritura consumió unos 0,13 s de CPU y SMART unos 0,06 s incluyendo procesos hijos. Se midieron máximos RSS del intérprete y del mayor proceso hijo de 21 y 38 MiB para Docker y de 21 y 21 MiB para SMART. Las cifras de procesos no equivalen a memoria simultánea ni incluyen el coste de los demonios externos.
- El [canal privado de Docker](../colectores/local.md) añadió 183 series en total a 60 s, incluidas las automáticas. Estimación de 23–45 MiB de muestras comprimidas adicionales en 90 días, antes de índices. Solo el último bloque de dos horas incluía parte de la primera hora del lector SQL. Revisar la tendencia tras compactar y a las 24 horas. El límite de tamaño podría acortar la retención del detalle.
- [Presupuesto y pruebas de Loki, Alloy, bases y aplicaciones](integraciones.md). No se habilitaron notificaciones ni se cambiaron políticas de copia. La activación actual se limita a eventos normalizados del proxy.

El lector SQL termina entre ciclos. Antes de migrarlo al emisor local, durante las primeras ejecuciones la unidad de Proxmox alcanzó cerca de 135 MiB de memoria transitoria y 1,5–1,6 s de CPU por minuto. El límite de la unidad es 192 MiB. Estas cifras incluyen el coste de ejecutar `pct`. Falta medir la tendencia a largo plazo. Se mantuvieron el volumen y la retención de Prometheus. La media de los diez últimos bloques al activar la vista fue de 31,59 MiB/día. Los tres últimos, aún cortos, equivalían a 39,79 MiB/día. Con el margen de escritura y compactación anterior el escenario corto llega a 4,20 GiB. La duración efectiva puede ser inferior a 90 días.

## Próximas fases

El [mapa actual](arquitectura.md) diferencia los componentes desplegados de las plantillas opcionales. La gestión de copias queda fuera de esta entrega.

1. Volver a medir el crecimiento de bloques tras compactar y al completar la primera semana con cinco motores. El seguimiento automático de versiones y vulnerabilidades queda aplazado hasta completar la observabilidad.
2. Revisar la continuidad del [lector de SQL Server](../colectores/sql.md) y el margen del canal privado antes de ampliarlo. Añade 15 series cada 60 s, unos 1,85–3,71 MiB de muestras en 90 días a 1–2 bytes por muestra, antes de índices.
3. Contrastar el consumo durante una jornada comparable con los siete emisores. Revisar la memoria del LXC y el crecimiento de Loki. Mantener el filtrado actual antes de incorporar otras fuentes.
4. Se propone **01 · Homelab** como inicio en Preferencias de Grafana. Elegir primero si se aplicará al usuario o a la organización. La preferencia permanece intacta hasta una decisión expresa.

## Reproducción y cambios

- [Galería y comparación con las tres vistas originales](galeria.md) · [Matriz de conservación](matriz.md) · [Pruebas reproducibles](pruebas.md).
- [Instalación, actualización y reversión](despliegue.md). El repositorio conserva las plantillas base y opcionales separadas. Genera el Resumen de Kuma y después el [lote de Docker](fase-docker.md#generar-las-siete-vistas). El JSON del archivo privado nunca forma parte de Git.
- El manifiesto de cambios se obtiene desde la raíz con los comandos siguientes. La referencia de partida precede al rediseño inicial. El segundo comando limita la comparación a la ampliación de esta fase. La letra A señala archivos nuevos y la M archivos modificados.

```bash
git diff --name-status 11138916cc05837058124a93817ec21bd6bce5bc HEAD -- README.md .gitignore stacks/observabilidad
git diff --name-status 55b7b3f HEAD -- README.md .gitignore stacks/observabilidad
```
