# SQL Server por el canal privado

La vista **10 · Bases de datos** reúne la actividad de la instancia de uso propio y el almacenamiento de su única base de usuario. Para la RAM y CPU del contenedor usa 04c. Las bases internas de aplicaciones se mantienen fuera de 10.

Cada minuto, [el temporizador](homelab-sql.timer) de Proxmox ejecuta [el lector](sql_canal.py) una vez. Aprovecha la configuración de origen y destino del [puente de Docker](puente.py) para el alias `sql`. El [programa de origen](sql_local.py) ejecuta una sola conexión con el cliente instalado en el contenedor. Utiliza el loopback del propio contenedor. El parámetro de confianza del certificado se limita a ese contexto. No usarlo para conexiones de red.

Solo regresan dos filas numéricas, de cinco y nueve campos. Si un procedimiento falla se devuelve una marca fija en su lugar. El puente valida la forma y el contenido y sustituye atómicamente `homelab_lxc_mssql.prom` en la carpeta privada del LXC de observabilidad. Prometheus ya recoge el prefijo `homelab_docker_` mediante el socket de Node Exporter. El lector publica 14 agregados y la hora de lectura bajo `homelab_docker_mssql_`. No añade etiquetas de usuario, consultas, bases, ficheros ni conexiones.

La vista [se genera](vista_sql.py) desde la plantilla de SQL Exporter. Conserva su UID. Si la hora vale cero, está en el futuro o lleva 150 segundos sin actualizarse, la lectura aparece fallida y la vista oculta sus valores. Si falta la marca de tiempo, falta la fuente. Las tasas de E/S requieren dos muestras. La espera media por operación se omite si no hubo operaciones.

## Instalación en otra instancia

El alta modifica el catálogo SQL. Requiere autorización administrativa y una base de usuario única, en línea y con escritura. Comprueba primero la versión, espacio, clientes, copia recuperable y permisos. Los nombres de los dos procedimientos deben estar libres. Verifica también el presupuesto de Prometheus y el límite de 256 muestras del canal existente. En el repositorio las rutas parten de `stacks/observabilidad`.

1. En el LXC de SQL prepara los archivos `propuestas/{sql_privado.py,ensayo_mssql.py,mssql.sql,mssql-recursos.sql}` y `colectores/sql_local.py` en un directorio privado, conservando la estructura. Ejecuta `python3 -IB propuestas/sql_privado.py alta` como administrador. El instalador localiza el servicio `database` del proyecto `sqlserver`. Usa la cuenta administrativa del contenedor solo para el alta y la retirada. Crea la credencial privada en `/etc/homelab-sql/lector` con modo 0600. Se requiere para revertir. Una interrupción puede dejar ese fichero. Revisa el catálogo antes de reintentar.
2. El alta firma los dos procedimientos, elimina la clave privada de firma y concede el permiso de estado del servidor al login de certificado. La cuenta de lectura recibe ejecución sobre los dos módulos. Tras cambiar los procedimientos hay que volver a firmarlos. El piloto requiere una nueva clave de firma para ello.
3. En Proxmox comprueba que la configuración del puente `/etc/homelab-docker-lxc/sql.json` apunta al origen y al destino correctos. Junto a `puente.py` y `recolectar.py` instala los dos módulos del lector. Asegúrate de que no existe otro productor del mismo archivo.

```bash
install -m 0644 colectores/sql_{canal,local}.py /usr/local/lib/observabilidad/docker-lxc/
python3 -IB /usr/local/lib/observabilidad/docker-lxc/sql_canal.py --comprobar
```

Si aparecen 14 indicadores, instala las unidades.

```bash
install -m 0644 colectores/homelab-sql.{service,timer} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now homelab-sql.timer
```

4. Comprueba tres marcas de tiempo distintas, 15 series recientes sin etiquetas adicionales, cero errores de textfile y salud de los demás destinos. Genera el JSON con `python3 -B colectores/vista_sql.py` en una carpeta temporal privada. Publica el resultado como `sql.json` en el directorio de provisioning del LXC de observabilidad. Comprueba UID, consultas y navegación. La plantilla opcional sin transformar requiere otro origen y comparte UID.

## Retirada

Retira únicamente el JSON generado de SQL tras comprobar su identidad. En Proxmox deshabilita y detén `homelab-sql.timer`, espera a que acabe `homelab-sql.service` y retira sus dos unidades y los dos módulos privados de SQL. Recarga systemd. En observabilidad retira solo `/var/lib/homelab-docker-textfile/homelab_lxc_mssql.prom`. Conserva el puente de Docker, su socket y el histórico. En el LXC SQL ejecuta `python3 -IB propuestas/sql_privado.py baja` con la estructura del alta. La retirada verifica la identidad y las firmas antes de borrar objetos. Si falla, conserva la credencial y revisa el catálogo. Confirma la ausencia de los dos procedimientos y de los principales y certificados de la instalación.
