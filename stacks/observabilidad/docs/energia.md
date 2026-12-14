# Energía y temperaturas

Abre [Energía](../grafana/dashboards/energia.json) y elige **Hoy · UTC** para consultar los kWh y el coste desde medianoche UTC. El enlace mantiene la tarifa y el margen. Para el día civil de otra zona, fija los dos extremos del intervalo en UTC, teniendo en cuenta el horario de verano. Las primeras muestras del día pueden ser insuficientes.

- **RAPL** permite leer la energía del paquete de CPU y la DRAM. La potencia reciente es una media entre dos lecturas. El consumo en el enchufe queda fuera del alcance de estos contadores.
- **Equipo estimado** aplica un margen constante al conjunto de ambos dominios. Ajusta `margen` al 0 % para cotejar las dos filas. El valor inicial del 10 % es una hipótesis. Si dispones de un medidor de enchufe, puedes calibrarlo comparando los kWh durante el mismo periodo con carga representativa.
- **Coste** aplica la tarifa única `tarifa` en €/kWh al periodo completo. Introduce importes y márgenes no negativos con punto decimal, por ejemplo `0.20` y `10`. Los controles son cajas de texto, sin validación numérica previa. Una coma puede invalidar la consulta. La factura puede incluir franjas horarias, cuotas e impuestos adicionales.
- **Proyección anual** extrapola las 168 horas anteriores al final del intervalo a un año de 8.760 horas. Aunque selecciones 15 minutos, la base sigue siendo una semana. Un cambio reciente de carga puede tardar varios días en reflejarse.
- **Datos insuficientes** indica que falta alguna condición del cálculo. Comprueba el estado de Node Exporter, los permisos de RAPL y la cobertura antes de sacar conclusiones.

## Auditoría de las fórmulas

La fuente `homelab-prometheus` selecciona `job="node",host="proxmox"`. Las dos series de entrada son `node_rapl_package_joules_total` y `node_rapl_dram_joules_total` con `path=~".*/intel-rapl:.*"`. Se observó una serie de cada dominio. La [interfaz powercap de Linux](https://docs.kernel.org/power/powercap/powercap.html) expresa energía en µJ y Node Exporter la presenta en J. Sumar otras subzonas del paquete, por ejemplo los núcleos, puede contar la misma energía dos veces.

| Paneles | Magnitud y criterio |
| --- | --- |
| 1 y 13 | W recientes. `irate` de cada contador en 1 min antes de sumar, con dos lecturas normalmente separadas 15 s. El histórico usa `max_over_time` sobre una subconsulta de paso 15 s, mínimo de 15 s por punto y 1.440 puntos como objetivo. Un pico breve entre lecturas puede quedar atenuado. |
| 2 y 5 | W medios. Suma de `rate` en el intervalo seleccionado para el 2. El 5 desglosa las medias móviles de 5 min por dominio. |
| 3 y 4 | kWh calculados mediante la suma de `increase` de los dos contadores dividida entre 3.600.000 J/kWh. El coste en euros multiplica el resultado por la tarifa. |
| 6 | Energía por componente en ventanas de 24 h a medianoche UTC. Paso de un día y ventana de siete días en rangos relativos. [Grafana ignora la ventana relativa del panel cuando el rango es absoluto](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/query-transform-data/#relative-time). |
| 7 | Proyección de coste RAPL en euros, potencia media semanal en W × 8,76 × tarifa. El factor es 8.760 h / 1.000 W por kW. |
| 8 a 12 | El factor `1 + margen / 100` multiplica respectivamente los resultados de 2, 3, 4 y 7. La cabecera 12 muestra el porcentaje elegido. |
| 14 | Nuevo indicador de cobertura. Para los dos contadores esperados, toma el menor recuento y lo divide por el número teórico de lecturas. Muestra el porcentaje del periodo, que puede diferir de la cobertura semanal. |

Los paneles 2, 3, 4, 6, 7 y sus estimaciones exigen al menos el 95 % de las muestras previstas con una cadencia de 15 s. El cálculo usa el mínimo por serie presente en la ventana correspondiente. Las [ventanas de PromQL](https://prometheus.io/docs/prometheus/latest/querying/basics/#range-vector-selectors) excluyen el extremo inicial e incluyen el final. Para la proyección se requieren al menos 38.304 de 40.320 muestras por serie y una lectura de cada dominio en el minuto que termina exactamente una semana antes del extremo final.

**Límites de precisión**

1. Los [cálculos de Prometheus](https://prometheus.io/docs/prometheus/latest/querying/functions/#increase) compensan descensos como reinicios y extrapolan en los bordes. El 95 % permite huecos, incluso contiguos. Puede perderse un pico o quedar sesgada la media. Si cambia la cadencia real, hay que revisar en conjunto los divisores de 15 s, la ventana de `irate`, el paso de la subconsulta y las pruebas.
2. Una vuelta de contador puede perder la energía entre la última muestra y el máximo. El kernel expone `max_energy_range_uj`, pero un descenso por sí solo no distingue vuelta y reinicio. Añadir automáticamente el máximo en cada caída sobreestimaría un reinicio. Se mantiene el cálculo histórico. Para afinarlo haría falta registrar el rango y distinguir ambos fenómenos en origen.
3. Si desaparece por completo un dominio, el mínimo de recuentos solo considera el restante. La suma de potencias, los totales y sus costes quedan sin dato. El panel 6 conserva la barra del componente disponible si cumple la cobertura. Comprueba ambas leyendas antes de leer la altura apilada como consumo conjunto.
4. Si aparece otro exportador con el mismo alias de host o cambia el número de paquetes, revisa la cardinalidad. El indicador 14 supone exactamente dos series y las fórmulas heredadas suman todas las que coincidan. Antes de reutilizar esta configuración en otro equipo, verifica que haya una sola serie por dominio y que ambos dominios sean adecuados para esa plataforma.

## Diagnóstico térmico

Los estados comparan cada lectura `node_hwmon_temp_celsius` con `node_hwmon_temp_max_celsius` y `node_hwmon_temp_crit_celsius` del mismo sensor. **Normal** corresponde a una lectura inferior al máximo recomendado, **Alto** comienza en el máximo y **Crítico** en el crítico. Si falta un umbral, no se asigna estado. Los valores siguientes son límites observados del kernel en la auditoría, no umbrales universales.

| Señal comprobada | Máximo | Crítico | Interpretación |
| --- | ---: | ---: | --- |
| Paquete de CPU, `platform_coretemp_0` y `temp1` | 94 °C | 100 °C | [coretemp](https://docs.kernel.org/hwmon/coretemp.html) distingue la temperatura recomendada de control y la máxima de unión. |
| NVMe, `nvme_nvme0` y `temp1` | 81,85 °C | 84,85 °C | Sensor compuesto de [hwmon](https://docs.kernel.org/hwmon/sysfs-interface.html#temperatures). El límite de 65.261,85 °C del canal secundario resulta inverosímil y queda excluido. |

Los paneles 20 a 23 muestran los dos sensores y sus estados. Los paneles 24 a 26 resumen el paquete con el mínimo, la media de las muestras disponibles y el máximo. Solo reflejan los instantes muestreados. Los huecos en la serie térmica se evalúan por separado de RAPL.

Si la temperatura sube, compara el incremento estimado de `node_cpu_package_throttles_total` del panel 27 con las curvas de sensores, núcleos, frecuencia y uso de CPU de los paneles 28 a 31 y la potencia del panel 13. [Linux registra los eventos térmicos del paquete en todos sus procesadores lógicos](https://docs.kernel.org/admin-guide/thermal/intel_thermal_throttle.html). [Node Exporter lee una vez por paquete](https://github.com/prometheus/node_exporter/blob/master/collector/cpu_linux.go) y la consulta selecciona el mayor incremento. Un aumento indica actividad del mecanismo de protección. La [frecuencia de escalado](https://docs.kernel.org/admin-guide/pm/cpufreq.html) puede reflejar la solicitada por el controlador. Una bajada aislada también puede deberse al reposo.

Los sensores de núcleo identificados por `node_hwmon_sensor_label` corresponden a los canales `temp2` a `temp7`. Sin identificación fiable se excluye la zona ACPI genérica. No se encontraron lecturas de ventilador. Para comprobar un cambio de hardware, ejecuta en el **host Proxmox**, solo en lectura, y revisa los nombres de canal y límites antes de adaptar los selectores.

```bash
for sensor in /sys/class/hwmon/hwmon*; do
  printf '\n%s\n' "$(cat "$sensor/name")"
  for file in "$sensor"/temp*_{label,input,max,crit} "$sensor"/fan*_input; do
    if test -r "$file"; then printf '%s %s\n' "${file##*/}" "$(cat "$file")"; fi
  done
done
curl -fsS http://127.0.0.1:9100/metrics |
  grep -E '^node_(hwmon_(temp(_max|_crit)?_celsius|sensor_label)|rapl_(package|dram)_joules_total|cpu_(scaling_frequency_hertz|package_throttles_total))\{'
```

## Prueba de regresión reproducible

En un **equipo de pruebas local**, desde la raíz del repositorio, usa Python 3, Docker local y Git con acceso a la revisión `11138916cc05837058124a93817ec21bd6bce5bc`. El script también acepta `--baseline ruta/al/energia.json` si tienes el archivo original en un clon superficial. Valida su SHA-256 antes de usarlo.

```bash
imagen=$(awk '/image: prom\/prometheus:/ {print $2}' stacks/observabilidad/compose.yaml)
docker image inspect "$imagen" >/dev/null 2>&1 || docker pull "$imagen"
python3 stacks/observabilidad/tests/energia.py
```

[El ensayo](../tests/energia.py) carga únicamente contadores y sensores sintéticos con [promtool](https://prometheus.io/docs/prometheus/latest/storage/#backfilling-from-openmetrics-format) en un volumen anónimo nuevo. Arranca Prometheus sin red exterior ni puertos publicados, evalúa ambos JSON mediante la [API de consultas instantáneas](https://prometheus.io/docs/prometheus/latest/querying/api/#instant-queries) en instantes conocidos y elimina el contenedor y el volumen con `--rm`. La retención del laboratorio mantiene separados los casos. No se usan históricos reales. La imagen queda en la caché local de quien ejecute el ensayo.

**Resultado con Prometheus 3.16.0**. Las 14 expresiones heredadas conservaron el mismo resultado en 13 escenarios, con 301 pares numéricos de diferencia exacta cero y 47 pares sin dato en ambas versiones. Cada cifra también se cotejó con una referencia calculada en Python con tolerancia absoluta inferior a 10⁻¹⁰. Otras 15 comprobaciones validaron la nueva cobertura, los estados térmicos con límites sintéticos distintos a los del host, el caso sin límite crítico y el mínimo, media y máximo del paquete.

| Prueba sintética | Resultado antes y después |
| --- | --- |
| Paquete de 8 W y DRAM de 2 W durante 24 h, a 0,20 €/kWh y margen del 10 % | 0,192 + 0,048 = 0,240 kWh, coste de 0,048 €. Equipo estimado de 11 W, 0,264 kWh y 0,0528 €. |
| Semana estable a la misma tarifa | 17,52 €/año de RAPL y 19,272 €/año con margen, antes del redondeo visual. |
| Última hora al doble de potencia | 20 W y 0,020 kWh en una hora. Proyección de RAPL de 17,6243 €/año al usar la semana. |
| Pico de 92 W entre puntos | La última lectura volvió a 10 W. El máximo de los últimos 5 min conservó el pico de 92 W. |
| Cobertura de 15 min y 7 días | 57/60 y 38.304/40.320 aceptadas. Con una muestra menos se suprimió el resultado correspondiente. Sin lectura de anclaje se suprimió la proyección incluso con 40.320 muestras. |
| Reinicio y vuelta de contador | Un reinicio entre muestras conservó 10 W en el caso construido. Una vuelta sintética a 4.800 J dejó una media de 9,8644 W frente a los 10 W físicos. Es la pérdida descrita en los límites de precisión. |
| Arranque, interrupción y ausencia de DRAM | Una lectura aislada y dos minutos de interrupción impidieron los cálculos del periodo probado. Sin DRAM faltaron los totales y el desglose diario conservó 0,192 kWh del paquete. |

La prueba estable cruza 15 min, 1 h, 6 h, 24 h, 7 días y 14 días con tres parejas de tarifa y margen, respectivamente `0.20 / 10`, `0.1575 / 0` y `0.32 / 25`. Los ensayos validan el comportamiento matemático sobre esas muestras. La precisión del equipo completo requiere contraste en el enchufe.
