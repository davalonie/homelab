# SQL Server para desarrollo

La [plantilla de Compose](compose.yaml) usa SQL Server 2025 Developer. Publica el puerto TCP 1433 en loopback por defecto y utiliza un volumen externo en `/var/opt/mssql`.

## Instalación

1. Ejecuta `test -e .env || install -m 600 .env.example .env`. Revisa la licencia y completa [las variables](.env.example) en privado. Utiliza una contraseña única para `sa`.
2. Define `SQLSERVER_VOLUME` con el nombre del volumen elegido. Para una instalación nueva, crea un volumen vacío con `docker volume create sqlserver-data` si usas el nombre del ejemplo. Para una restauración, comprueba el nombre del volumen recuperado. Evita que dos instancias abran los mismos datos.
3. Si necesitas clientes remotos, ajusta `SQLSERVER_BIND` a una interfaz adecuada y limita las conexiones a los orígenes autorizados.
4. Ejecuta `docker compose config --quiet`, `docker compose up -d` y `docker compose ps`. Con un cliente SQL autorizado, verifica la conexión con `SELECT @@VERSION`.

## Copias y monitorización

Guarda copias nativas de las bases de datos fuera del volumen de la instancia y comprueba su restauración en un entorno aislado. [Guía de recuperación](../../docs/copias.md)

Un monitor TCP comprueba que el puerto acepta conexiones. Para verificar también la ejecución de consultas, utiliza una cuenta de monitorización con permisos mínimos.
