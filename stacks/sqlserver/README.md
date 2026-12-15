# SQL Server para desarrollo

La vista [10 · Bases de datos](../observabilidad/colectores/sql.md) usa un lector local de agregados con dos procedimientos firmados. El alta es independiente de Compose. La comprobación de disponibilidad de Kuma solo prueba la conexión TCP.

La [plantilla de Compose](compose.yaml) usa SQL Server 2025 Developer. Publica el puerto TCP 1433 en loopback por defecto y utiliza un volumen externo en `/var/opt/mssql`.

## Instalación

1. Ejecuta `test -e .env || install -m 600 .env.example .env`. Revisa la licencia y completa [las variables](.env.example) en privado. Utiliza una contraseña única para `sa`.
2. Define `SQLSERVER_VOLUME` con el nombre del volumen elegido. Para una instalación nueva, crea un volumen vacío con `docker volume create sqlserver-data` si usas el nombre del ejemplo. Para una restauración, comprueba el nombre del volumen recuperado. Evita que dos instancias abran los mismos datos.
3. Si necesitas clientes remotos, ajusta `SQLSERVER_BIND` a una interfaz adecuada y limita las conexiones a los orígenes autorizados.
4. Ejecuta `docker compose config --quiet`, `docker compose up -d` y `docker compose ps`. Con un cliente SQL autorizado, verifica la conexión con `SELECT @@VERSION`.

## Copias y monitorización

Guarda copias nativas de las bases de datos fuera del volumen de la instancia y comprueba su restauración en un entorno aislado. [Guía de recuperación](../../docs/copias.md)

Un monitor TCP comprueba que el puerto acepta conexiones. Para verificar también la ejecución de consultas, utiliza una cuenta de monitorización con permisos mínimos.

## Migración desde Docker independiente

La plantilla base mantiene la escucha en loopback para instalaciones nuevas. Para una instancia existente, [migrar.py](migrar.py) conserva el nombre del contenedor, el nombre interno del servidor, el volumen, la imagen local por digest, la red bridge y la publicación TCP original. Genera un directorio privado nuevo con la plantilla, un `.env` de modo 0600 y un `compose.override.yaml` local. El fichero de variables replica el secreto de arranque que ya usa el contenedor. No pegar la salida de `docker inspect` ni de `docker compose config` en tickets o registros.

### Alcance y requisitos

El procedimiento se diseñó para una única instancia Developer autorizada con una base de usuario en línea, sin cifrado TDE, sin tareas de SQL Agent activas y con todos los archivos de datos y log en la ubicación predeterminada. Requiere Python 3.11 o posterior, Docker local, Compose con soporte de `!override`, la misma imagen ya instalada, SQLCMD en la imagen y acceso administrativo local. Comprobar de antemano el tamaño del volumen, la memoria, el espacio libre para las dos copias y una restauración completa, y que no hay procesos de despliegue concurrentes.

Verificar manualmente el inventario de clientes y acordar la ventana. La comprobación de sesiones detecta clientes y transacciones en el momento del corte. Un cliente podría reconectarse después. Pausar tareas externas que escriban durante la operación. Confirmar expresamente la escucha, ya que el procedimiento conserva también una publicación previa en todas las interfaces.

### Ensayo local

En un equipo de pruebas, desde este directorio y con Docker Compose disponible, ejecutar las comprobaciones del modelo. Solo si se ha aceptado la licencia Developer, ejecutar también la prueba con datos sintéticos.

```bash
python3 -B test_migrar.py
docker pull "$(awk '/image: /{print $2}' compose.yaml)"
python3 -B ensayo.py --acepto-licencia-developer
```

[El ensayo](ensayo.py) crea una base de 10 000 filas en un volumen nuevo, publica un puerto efímero en loopback y comprueba que una transacción abierta impide continuar. Una vez libre la instancia, ejecuta la migración y fuerza la vuelta al contenedor inicial. Comprueba el identificador original, la política de reinicio y las 10 000 filas. Después extrae la copia en frío en un volumen vacío de otra instancia aislada y repite la verificación de contenido y de integridad. Exigir `CLIENTE_PROTEGIDO`, `REVERSION_OK`, `COPIA_FRIA_OK` y la salida correcta del proceso. Evitar ejecutarlo en el servidor real.

### Apagado con la imagen fijada

En el laboratorio, el lanzador `launch_sqlservr.sh` de la imagen fijada inició el motor en segundo plano. Con `docker stop` se agotó el plazo de 60 segundos y el motor terminó a la fuerza. Hay un [antecedente en el proyecto de Microsoft](https://github.com/microsoft/mssql-docker/issues/968). Ampliar el plazo de Compose por sí solo no corrige el reenvío de señales.

Durante la migración, `apagar` deshabilita el reinicio automático del contenedor que se retira, comprueba que el lanzador tiene un único hijo llamado `sqlservr`, le envía SIGTERM y espera una salida con código cero. El sustituto usa `unless-stopped`. El contenedor previo queda sin reinicio automático para que un arranque del host no provoque dos escritores. Si hay reversión, se repone su política original.

Para futuros mantenimientos con esta misma imagen, revisar de nuevo los clientes y usar el cierre verificado en lugar de confiar en el plazo de Docker. Desde la carpeta privada que contiene el script revisado y con el ID exacto de la instancia ya comprobado, ejecutar la siguiente orden durante la ventana.

```bash
python3 -B -c 'import migrar, sys; migrar.apagar(sys.argv[1], comprobar_clientes=True)' "$id"
```

Si el cierre se interrumpe, comprobar la política de reinicio antes de dejar la instancia en uso. Para recuperar el servicio tras el mantenimiento, confirmar que ningún otro contenedor usa el volumen, reponer la política con `docker update --restart=unless-stopped "$id"` y arrancar exclusivamente la instancia elegida.

### Ventana autorizada

1. Transferir únicamente el script y la plantilla verificados al equipo de destino. Ejecutar con entorno limpio desde una sesión local duradera. El directorio de instalación y la reserva deben ser rutas nuevas en ubicaciones privadas. Mantener el acceso a la consola si se corta la conexión.
2. Usar `python3 -IB migrar.py --aplicar "$contenedor" "$volumen" "$instalacion" "$reserva"` solo tras revisar esos cuatro parámetros y la autorización. Si falla antes del corte, revisar el motivo y conservar cualquier copia generada. No reutilizar directorios de otro intento.
3. El script contrasta la configuración y realiza una [copia completa COPY_ONLY](https://learn.microsoft.com/es-es/sql/relational-databases/backup-restore/copy-only-backups-sql-server) con checksum. Verifica la copia y su transferencia local. Comprueba de nuevo las sesiones, detiene el origen y guarda el volumen en frío mediante un montaje de solo lectura.
4. Una instancia temporal aislada con red desactivada [restaura la copia](https://learn.microsoft.com/es-es/sql/linux/migrate/tutorial-restore-backup-sql-server-container) y ejecuta `DBCC CHECKDB`. Se cotejan la versión, el nombre de la base, el número de tablas y el recuento agregado de filas según los metadatos. La instancia temporal se retira antes de iniciar el nuevo servicio.
5. Compose crea el sustituto con el proyecto `sqlserver` y el servicio `database`. Antes de arrancar se comparan las etiquetas, la imagen, el volumen, el entorno y la identidad. El original permanece detenido y renombrado para la reversión. No arrancar ambos sobre el mismo volumen.
6. Confirmar `MIGRACION_OK`, revisar `docker compose ps` desde la instalación, verificar el acceso SQL desde un cliente habitual y comprobar la sonda TCP. Validar `sha256sum -c SHA256SUMS` dentro de la reserva. Conservarla en privado. Contiene datos y secretos de la instancia y comparte el dominio de fallo del servidor.

### Reversión

Si se produce una excepción durante el corte, el script intenta detener y apartar el sustituto, recuperar el nombre original y arrancar la instancia inicial. Comprobar `REVERSION_OK`. Un apagado del host o la pérdida del proceso requiere revisión manual.

Para volver manualmente, identificar ambos contenedores por sus ID y montajes. Detener solo el nuevo con el cierre anterior, verificar que ningún contenedor activo monta el volumen y apartar el nuevo con `docker rename`. Restituir el nombre original al contenedor previo, reponer su política de reinicio, arrancarlo y comprobar bases, versión, identidad y clientes. Dejar en cuarentena la carpeta de Compose hasta resolver el incidente. El volumen permanece en su sitio. Si se sospecha daño en los datos, restaurar la reserva en un destino separado y verificarlo antes de cualquier sustitución. Evitar `down -v`, limpieza de volúmenes o restauraciones sobre el único original.
