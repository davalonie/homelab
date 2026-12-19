# Opción 3 · Recogida en origen y envío al LXC central

**Despliegue del 19 de diciembre de 2026.** El [receptor de producción](../colectores/envio/README.md) procesa Docker de Authentik, RustDesk y SQL Server, los resúmenes de Pi-hole y RD Panel y las cifras internas de SQL. Los temporizadores antiguos quedan deshabilitados como reserva. Los lectores pasan de nueve a cero llamadas periódicas a `pct exec` por minuto, unas 12 960 menos al día.

Antes del piloto, 5 760 intervalos de 15 s en 24 horas dieron 11,89 W de media y 16,07 W en el percentil 95 de CPU y DRAM con RAPL. Una ejecución del lector anterior de Authentik consumió 1,57 s de CPU frente a 0,14 s del emisor local. El de Pi-hole consumió 0,15 s. Caddy y el receptor ocuparon juntos entre 71 y 74 MiB de memoria proporcional. El coste de los servicios compartidos se mide aparte. Queda comparar otro día completo de carga similar y separar el tiempo del despliegue.

## Primeras lecturas después del cambio

El 19 de diciembre se compararon dos ventanas de siete minutos, fuera del despliegue. Cada una contiene 28 intervalos de 15 segundos. Se usaron las diferencias de los contadores RAPL de CPU y DRAM, antes de agrupar los máximos para la gráfica de picos.

| Hora de Madrid | Potencia media | Mediana | Intervalos por encima de 13 W |
| --- | ---: | ---: | ---: |
| 19:14–19:21 · antes del piloto | 11,94 W | 10,87 W | 8 de 28 |
| 20:03–20:10 · tras migrar todos los lectores | 11,00 W | 10,82 W | 2 de 28 |

La media bajó unos 0,95 W (7,9 % con los valores sin redondear) y la mediana apenas varió. Desapareció el patrón de picos cada minuto, aunque hubo picos aislados. La carga de las aplicaciones varió entre ventanas. Para estimar el efecto sostenido queda comparar 24 horas con actividad similar y comprobar la cobertura. RAPL mide aquí CPU y DRAM. El consumo del equipo completo requiere una medición aparte.

## Coste de los lectores

Antes del piloto, Proxmox entraba en tres LXC para leer Docker y volvía a entrar en observabilidad por cada entrega. El lector interno de SQL requería otros dos accesos y RD Panel uno más. En total, nueve ejecuciones de `pct exec` por minuto, unas 12 960 al día. El [puente](../colectores/puente.py) ya serializa los tres motores mediante un bloqueo. Varios trabajos consecutivos pueden caer en la misma ventana de energía de 15 s.

Las mediciones de las unidades de [Docker](../colectores/local.md), [SQL y RD Panel](entrega.md) suman aproximadamente 6,8–7,3 segundos de CPU por minuto en Proxmox. Se tomaron por separado. La lectura real del servicio seguirá teniendo un coste en el invitado. El histórico previo al alta del lector interno SQL muestra una asociación entre el trabajo de los tres motores y los picos de CPU y DRAM. Un exceso de 4,19 W durante 15 s de cada minuto equivaldría a unos 1,05 W de media si fuese constante y enteramente atribuible a ese trabajo. Esta referencia no permite predecir el ahorro ni el consumo en el enchufe.

En la ampliación, las dos unidades de Docker, la de SQL y la de RD Panel sumaron 5,61 s de CPU por ronda según systemd. En una ronda tras el cambio se midieron 0,16 s para RustDesk y 0,21 s para SQL Server, incluyendo Docker en ambos casos. Son medidas puntuales de las unidades. La actividad interna de los contenedores, los demonios compartidos y la potencia del equipo requieren una comparación aparte.

## Recogida de Docker y de los servicios asociados

```text
LXC Authentik    Docker               ─┐
LXC RustDesk     Docker + RD Panel    ─┼─ HTTPS con mTLS → Caddy interno
LXC SQL Server   Docker + SQL Server  ─┘                    ↓
                                               receptor sin acceso a Docker
                                                            ↓
                                               archivos privados por origen
                                                            ↓
                                          Node Exporter local → Prometheus
```

- Una unidad breve por origen cada minuto. Usar [temporizadores de systemd](https://man7.org/linux/man-pages/man5/systemd.timer.5.html) con segundos de calendario distintos, por ejemplo 05, 25 y 45, y precisión de 1 s. Ajustar los segundos tras comparar los demás temporizadores y la consulta de Prometheus. Medir también las activaciones del procesador. Repartir los picos puede aumentar el consumo medio si interrumpe el reposo.
- Reutilizar la proyección local de Docker, los dos procedimientos firmados de SQL y las métricas agregadas de RD Panel. Un envío por LXC, sin trasladar contraseñas ni abrir accesos entrantes en los orígenes. Mantener sin cambios la VM, el lector del propio LXC central, SMART, RAPL, cAdvisor y Kuma.
- En observabilidad, compartir el futuro [Caddy interno de eventos](centralizacion.md) con una ruta específica de métricas. El [certificado de cliente verificado](https://caddyserver.com/docs/caddyfile/directives/tls) determina el origen. El receptor solo debe escuchar detrás del proxy en un canal privado. Resolver etiquetas y destinos a partir de un catálogo central. Separar permisos de métricas y logs. No hacen falta Alloy ni Loki para el envío de métricas.
- Publicar mediante sustitución atómica de [archivos de texto para Node Exporter](https://github.com/prometheus/node_exporter#textfile-collector) en el canal privado existente. Mantener el scrape de 60 s. El caso real conserva el socket Unix. El laboratorio usa loopback sin red exterior y un scrape de 1 s para probar rápidamente la integración.

## Ensayo reproducible

Desde `stacks/observabilidad`, con Docker local en Linux, OpenSSL, Bash y Python 3, ejecutar en un equipo de pruebas.

```bash
bash tests/envio/laboratorio.sh
SIN_CACHE=1 REPOSO=0 bash tests/envio/laboratorio.sh
```

El [ensayo](../tests/envio/laboratorio.sh) usa imágenes fijadas, certificados efímeros y contenedores desechables sin puertos publicados. El [simulador](../tests/envio/prueba.py) sustituye inventario, estadísticas de Docker y respuestas SQL y RD por ejemplos. Ejecuta los cálculos de los lectores con cinco réplicas, validación, TLS, escritura atómica y lectura mediante Node Exporter. Cada ronda arranca tres intérpretes sucesivos. Se repiten 21 rondas aceleradas, 63 procesos. El coste del cliente se mide con el tiempo de CPU de los hijos. Para Caddy y el receptor se mide el proceso principal. La PSS es la memoria proporcional observada tras la carga.

| Medida | Resultado de referencia |
| --- | ---: |
| Tres emisores con caché de módulos, mediana de 20 rondas | 246 ms de CPU por ronda |
| Tres emisores sin caché de módulos en la imagen de prueba | 850 ms de CPU por ronda |
| Caddy y receptor, media de 21 rondas | 8,1 y 4,3 ms de CPU por ronda |
| PSS de Caddy y receptor después de la carga | 48,8 y 27,6 MiB |
| Mayor RSS de un emisor transitorio | 27,2 MiB |
| Cuerpos JSON de los tres envíos, sin cabeceras ni TLS | 1 578 bytes por ronda |

Durante un minuto en reposo ninguno de los dos procesos centrales registró un incremento apreciable de CPU con la resolución de 10 ms de la prueba. Esto no implica consumo eléctrico nulo.

La caché de módulos evita repetir la compilación de Python. Cada emisor termina al enviar. El ensayo usa una caché privada temporal. En los LXC habrá que comprobar qué módulos ya están compilados. Las cifras dependen de la imagen, el procesador y la carga. No incluyen las llamadas reales a Docker, SQL ni RD Panel, el coste del enlace de red ni los demás procesos del host. En el LXC de 2 GiB hay que medir el margen conjunto con Grafana y Prometheus. Si se comparte Caddy con logs, contar el proxy una sola vez.

## Compatibilidad y riesgos

- El [filtro privado](../colectores/docker-local.yaml) admite las señales de RD Panel bajo el prefijo del canal Docker. La [vista 08](../colectores/vista_rdpanel.py) conserva el histórico anterior mediante un instante de transición. El [filtro de laboratorio](../tests/envio/prometheus.yaml) del prototipo es distinto. El ensayo del prototipo comprueba por separado la caducidad tras 151 s.
- El canal pasó de 204 a 215 muestras de un máximo de 256. Queda margen para 41 con el mismo inventario. Revisar la cifra real antes de ampliar.
- El ensayo rechaza clientes sin certificado, certificados firmados no autorizados, cambios de identidad por cabecera, rutas ajenas, cuerpos excesivos, campos de otro origen, lecturas antiguas, adelantadas o repetidas y valores SQL inválidos. Comprueba que una petición inválida conserva las últimas métricas. El límite de 16 KiB y la tolerancia de 30 s son valores de prueba.
- El servidor Python de prueba es monohilo y usa un estado temporal. No instalarlo en producción. El [receptor operativo](../colectores/envio/README.md) añade separación de permisos, estado persistente, versión del catálogo, intervalo mínimo por emisor y gestión manual de certificados. No se ha ensayado un reinicio de los LXC en producción. Si SQL falla, publicar el estado de SQL por separado y conservar una lectura Docker válida. Admitir como máximo una instantánea pendiente por emisor. Los relojes deben estar sincronizados. Ocultar lecturas vencidas a los 150 s en SQL y RD y a los 180 s en Docker.
- Los permisos de acceso a Docker son elevados. Separar la lectura local privilegiada del envío sin privilegios. El receptor solo debe poder escribir métricas validadas en su directorio. Evitar que el cliente decida etiquetas, nombres de archivo o comandos.

## Protocolo de comparación

1. Medir 24 h de referencia con la cadencia actual. Registrar la potencia media y el percentil 95 de CPU y DRAM, energía acumulada, segundos de CPU por unidad, memoria activa del LXC, swap, presión de memoria y fallos de recogida. Comparar después franjas equivalentes de actividad, en particular sin transcodificaciones ni copias. Un medidor en el enchufe permitiría comprobar el equipo completo.
2. Con autorización, probar solo Authentik en paralelo durante diez rondas. Escribir en un directorio de contraste fuera de Prometheus. Comprobar inventario, estados, tasas y caducidad. Excluir esta duplicación temporal del cálculo de ahorro.
3. Tras validar, parar el lector anterior de ese motor, esperar a que termine, conservar su estado y migrar los acumulados al receptor. Mantener un solo escritor. Medir otras 24 h y repetir el contraste en orden inverso si hay dudas. La ampliación a SQL y RustDesk se adelantó a esa medición. La comparación posterior refleja el conjunto de emisores, incluida la nueva integración DNS.
4. Si hay pérdida de datos, duplicados o presión de memoria, detener el nuevo envío y esperar a que termine. Recuperar el estado compatible más reciente, reactivar el temporizador original y comprobar las tasas tras dos muestras. Para RD, restaurar también el archivo del agente del host y la vista correspondiente. El filtro de Prometheus no cambió al ampliar el envío. Conservar el histórico.
