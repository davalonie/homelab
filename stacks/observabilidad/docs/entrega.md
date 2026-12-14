# Entrega de observabilidad

**Estado a 14 de diciembre de 2026** · Revisión local, sin despliegue. Los accesos al homelab fueron diagnósticos de lectura. Sin cambios en los servicios, secretos, persistencia, base de datos o firewall. Sin publicación ni push.

- [x] Auditar Git, los paneles, las versiones, los invitados, los exportadores y las familias realmente presentes. [Auditoría y recursos](auditoria.md).
- [x] Fijar una referencia recuperable y conservar los tres UID y los 30 ID de panel, incluida la cabecera de margen. [Matriz de equivalencias y catálogo](matriz.md).
- [x] Preparar ocho vistas principales y cuatro opcionales. [Galería y comparación visual](galeria.md).
- [x] Probar PromQL, provisioning, escenarios, enlaces, variables y cuatro tamaños de pantalla. [Informe y comandos](pruebas.md).
- [x] Comparar las fórmulas energéticas con la referencia, incluidos picos y muestras ausentes. [Regresión](energia.md).
- [x] Separar propuestas, revisar datos identificativos y ejecutar Gitleaks. [Aplicaciones, copias, SQL y registros](integraciones.md).
- [ ] Autorizar y ejecutar posteriormente el [despliegue por fases](despliegue.md). Revisar primero la tarea de copia deshabilitada, la cobertura por servicio y la última restauración demostrable.

El primer cambio propuesto en producción solo requiere los JSON. La disponibilidad funcional, la presencia en RD Panel, las consultas agregadas al motor SQL y la verificación de copias necesitan sus respectivas fuentes. La galería usa exclusivamente datos sintéticos. Los dashboards no almacenan datos de producción.

## Archivos de esta revisión

Rutas relativas a la raíz del repositorio. La lista incluye las capturas adicionales para reproducir la revisión visual.

### Modificados (5)

```text
README.md
stacks/observabilidad/README.md
stacks/observabilidad/grafana/dashboards/debian.json
stacks/observabilidad/grafana/dashboards/energia.json
stacks/observabilidad/grafana/dashboards/hosts.json
```

### Nuevos (98)

```text
stacks/observabilidad/docs/auditoria.md
stacks/observabilidad/docs/capturas/antes-debian-1366.png
stacks/observabilidad/docs/capturas/antes-energia-1366.png
stacks/observabilidad/docs/capturas/antes-hosts-1366.png
stacks/observabilidad/docs/capturas/contenedor-1366.png
stacks/observabilidad/docs/capturas/contenedor-1920.png
stacks/observabilidad/docs/capturas/contenedor-2560.png
stacks/observabilidad/docs/capturas/contenedor-390.png
stacks/observabilidad/docs/capturas/copias-1366.png
stacks/observabilidad/docs/capturas/copias-1920.png
stacks/observabilidad/docs/capturas/copias-2560.png
stacks/observabilidad/docs/capturas/copias-390.png
stacks/observabilidad/docs/capturas/debian-1366.png
stacks/observabilidad/docs/capturas/debian-1920.png
stacks/observabilidad/docs/capturas/debian-2560.png
stacks/observabilidad/docs/capturas/debian-390.png
stacks/observabilidad/docs/capturas/discos-1366.png
stacks/observabilidad/docs/capturas/discos-1920.png
stacks/observabilidad/docs/capturas/discos-2560.png
stacks/observabilidad/docs/capturas/discos-390.png
stacks/observabilidad/docs/capturas/energia-1366.png
stacks/observabilidad/docs/capturas/energia-1920.png
stacks/observabilidad/docs/capturas/energia-2560.png
stacks/observabilidad/docs/capturas/energia-390.png
stacks/observabilidad/docs/capturas/energia-insuficiente.png
stacks/observabilidad/docs/capturas/energia-sensores.png
stacks/observabilidad/docs/capturas/hosts-1366.png
stacks/observabilidad/docs/capturas/hosts-1920.png
stacks/observabilidad/docs/capturas/hosts-2560.png
stacks/observabilidad/docs/capturas/hosts-390.png
stacks/observabilidad/docs/capturas/invitado-1366.png
stacks/observabilidad/docs/capturas/invitado-1920.png
stacks/observabilidad/docs/capturas/invitado-2560.png
stacks/observabilidad/docs/capturas/invitado-390.png
stacks/observabilidad/docs/capturas/kuma-1366.png
stacks/observabilidad/docs/capturas/kuma-1920.png
stacks/observabilidad/docs/capturas/kuma-2560.png
stacks/observabilidad/docs/capturas/kuma-390.png
stacks/observabilidad/docs/capturas/kuma-caida.png
stacks/observabilidad/docs/capturas/red-1366.png
stacks/observabilidad/docs/capturas/red-1920.png
stacks/observabilidad/docs/capturas/red-2560.png
stacks/observabilidad/docs/capturas/red-390.png
stacks/observabilidad/docs/capturas/resumen-1366.png
stacks/observabilidad/docs/capturas/resumen-1920.png
stacks/observabilidad/docs/capturas/resumen-2560.png
stacks/observabilidad/docs/capturas/resumen-390.png
stacks/observabilidad/docs/capturas/resumen-caida.png
stacks/observabilidad/docs/capturas/resumen-carga.png
stacks/observabilidad/docs/capturas/resumen-claro.png
stacks/observabilidad/docs/capturas/rustdesk-1366.png
stacks/observabilidad/docs/capturas/rustdesk-1920.png
stacks/observabilidad/docs/capturas/rustdesk-2560.png
stacks/observabilidad/docs/capturas/rustdesk-390.png
stacks/observabilidad/docs/capturas/sql-1366.png
stacks/observabilidad/docs/capturas/sql-1920.png
stacks/observabilidad/docs/capturas/sql-2560.png
stacks/observabilidad/docs/capturas/sql-390.png
stacks/observabilidad/docs/despliegue.md
stacks/observabilidad/docs/energia.md
stacks/observabilidad/docs/entrega.md
stacks/observabilidad/docs/galeria.md
stacks/observabilidad/docs/integraciones.md
stacks/observabilidad/docs/matriz.md
stacks/observabilidad/docs/pruebas.md
stacks/observabilidad/grafana/dashboards/contenedor.json
stacks/observabilidad/grafana/dashboards/discos.json
stacks/observabilidad/grafana/dashboards/invitado.json
stacks/observabilidad/grafana/dashboards/red.json
stacks/observabilidad/grafana/dashboards/resumen.json
stacks/observabilidad/opcionales/copias.json
stacks/observabilidad/opcionales/kuma.json
stacks/observabilidad/opcionales/rustdesk.json
stacks/observabilidad/opcionales/sql.json
stacks/observabilidad/propuestas/alertas.test.yaml
stacks/observabilidad/propuestas/alertas.yaml
stacks/observabilidad/propuestas/copias.py
stacks/observabilidad/propuestas/eventos.alloy
stacks/observabilidad/propuestas/kuma.yaml
stacks/observabilidad/propuestas/loki.yaml
stacks/observabilidad/propuestas/mssql.sql
stacks/observabilidad/propuestas/mssql.yaml
stacks/observabilidad/propuestas/probar_logs.py
stacks/observabilidad/propuestas/rdpanel.yaml
stacks/observabilidad/propuestas/sql-exporter.yaml
stacks/observabilidad/propuestas/test_copias.py
stacks/observabilidad/propuestas/test_mssql.py
stacks/observabilidad/tests/config.sh
stacks/observabilidad/tests/consultas.py
stacks/observabilidad/tests/energia.py
stacks/observabilidad/tests/escenarios.py
stacks/observabilidad/tests/inventario.py
stacks/observabilidad/tests/laboratorio.sh
stacks/observabilidad/tests/muestras.py
stacks/observabilidad/tests/navegacion.cjs
stacks/observabilidad/tests/privacidad.sh
stacks/observabilidad/tests/provisioning.py
stacks/observabilidad/tests/visual.cjs
```
