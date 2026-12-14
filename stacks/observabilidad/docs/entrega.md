# Estado de observabilidad · 14 de diciembre de 2026

## Disponible en Grafana

Los ocho dashboards principales siguen en los UID iniciales. Se instalaron los siete JSON corregidos y la vista de Disponibilidad, con una fila adicional en Resumen. Red quedó intacta. El **Archivo energético** se genera de forma privada. Se cotejaron los diez UID y el contenido de cada vista con las especificaciones almacenadas por Grafana. No fue necesario reiniciar Grafana ni Uptime Kuma.

| Área | Verificación | Alcance |
| --- | --- | --- |
| Energía | [Regresión](energia.md) de 14 expresiones en 13 escenarios. Coinciden los 301 pares numéricos y las 47 ausencias. [Archivo diario](archivo.md) contrastado con el corte preservado y el panel de energía. | Los días insuficientes quedan sin kWh. Sin tarifas documentadas no se atribuyen precios históricos. La tarifa y el margen del dashboard interactivo siguen funcionando como hipótesis editables. |
| Temperatura | CPU global y núcleo 3 conservaron el máximo entre muestras al pasar de 6 h a 7 d y 30 d. | La ventana larga todavía es parcial. El ensayo sintético cubre un periodo completo. |
| Invitados | Escalado IEC, memoria disponible de Debian y comparación global independiente. Ensayo de doce invitados y selección de un proxy de 44,4 MiB. | El ranking abarca todos los invitados con CPU disponible. Los huecos no se muestran como uso cero. |
| Disponibilidad | La aplicación y Prometheus coincidieron por alias. Se descartó la URL obsoleta de un monitor sin perder el destino actual. Diez recogidas correctas seguidas al verificar la fuente. | Grafana comienza en la primera lectura. Las mediciones anteriores permanecen en Kuma. Una sonda en pausa puede dejar de aparecer. La franja gris indica falta de datos, no confirma una pausa. |

## Protección y recursos

- Prometheus mantiene el volumen anterior y la primera muestra recuperable de ambos contadores. El objetivo es 90 días con límite de 4 GiB. La retención efectiva se reduce si crece el volumen por encima del presupuesto. Se verificó la restauración aislada de todas las muestras del corte privado. La copia de reversión del Compose anterior a Kuma ya incorpora los 90 días. Volver a una retención corta podría caducar datos.
- La referencia de 32 MiB/día equivale a unos 2,81 GiB para 90 días de bloques. Con nueve días adicionales para compactación y 0,35 GiB para escritura se estiman 3,44 GiB. Hay que medir la tendencia durante una semana tras ampliar la recogida. No es una reserva garantizada.
- Kuma conserva su política independiente de 180 días. Al activarla se midieron 65 series nuevas, incluidas las automáticas del trabajo, y 96 ms de duración media en las diez primeras rondas. A 60 s y 1–2 bytes por muestra, se estiman 8–17 MiB en 90 días, antes de índices. Reiniciar Prometheus cambió el contenido de su caché. Los valores puntuales de RAM antes y después no permiten atribuir el cambio a Kuma.
- El archivo privado se cierra a las 00:10 UTC. Se ejecutó el cierre inicial y se verificó la programación. Comprueba el siguiente cierre automático con la [guía del archivo](archivo.md). La prueba de cinco años con tarifas y el informe ocuparon en conjunto menos de 1 MiB.
- El sondeo de prueba de Docker arrojó 285 series previstas. Sumando las 11 del lector de RD Panel y las 9 de NVMe, se estiman hasta 302 MiB de muestras comprimidas a 15 segundos en 90 días con 2 bytes por muestra, más índices. Con Kuma y el margen anterior la previsión se aproxima a 3,8 GiB. La incorporación de los motores LXC requiere volver a medir y considerar intervalos mayores antes de ampliar el presupuesto.
- [Presupuesto y pruebas de Loki, Alloy, bases y aplicaciones](integraciones.md). No se habilitaron notificaciones ni se cambiaron políticas de copia. El informe de Loki corresponde a un piloto aislado.

## Próximas fases

1. [RD Panel, Docker y salud NVMe](../colectores/README.md) deben contrastarse origen por origen. No abrir el puerto administrativo del panel para recoger métricas. La variante local de RD Panel filtra únicamente nueve campos agregados.
2. [SQL Server y bases de datos](integraciones.md) requieren permisos específicos, comprobación de carga y validación del motor real. La sintaxis y los resultados de laboratorio no garantizan los permisos de producción.
3. [Aplicaciones e identidad](aplicaciones.md) se incorporan servicio a servicio. Después se evalúa el piloto de registros y la deduplicación de avisos.
4. Se propone **01 · Homelab** como inicio en Preferencias de Grafana. Elegir primero si se aplicará al usuario o a la organización. La preferencia permanece intacta hasta una decisión expresa.

## Reproducción y cambios

- [Galería y comparación con las tres vistas originales](galeria.md) · [Matriz de conservación](matriz.md) · [Pruebas reproducibles](pruebas.md).
- [Instalación, actualización y reversión](despliegue.md). El repositorio conserva las plantillas base y opcionales separadas. Genera el Resumen de Kuma para actualizar una instalación que ya tenga esa fuente. El JSON del archivo privado nunca forma parte de Git.
- El manifiesto de cambios se obtiene desde la raíz con los comandos siguientes. La referencia de partida precede al rediseño inicial. El segundo comando limita la comparación a la ampliación de esta fase. La letra A señala archivos nuevos y la M archivos modificados.

```bash
git diff --name-status 11138916cc05837058124a93817ec21bd6bce5bc HEAD -- README.md .gitignore stacks/observabilidad
git diff --name-status 55b7b3f HEAD -- README.md .gitignore stacks/observabilidad
```
