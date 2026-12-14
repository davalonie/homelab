# Copias y recuperación

Para cada servicio, anota en privado los datos que se deben recuperar, la frecuencia, la retención, el destino y el responsable de comprobar las copias.

| Tipo de dato | Qué conservar |
| --- | --- |
| Bases de datos | Una copia coherente obtenida con las herramientas del motor o con el servicio detenido. |
| Archivos y volúmenes | Contenido, propietarios, permisos y enlaces que necesite la aplicación. |
| Configuración | Versión de las imágenes, configuración local, certificados y claves necesarios para restaurar el servicio. |

Guarda una copia cifrada en un destino independiente. Incluye los secretos necesarios para la recuperación en un almacén privado. No incluyas volcados, registros de restauración ni credenciales en Git.

## Ensayo de restauración

1. Prepara un entorno aislado con volúmenes vacíos y las versiones de la copia.
2. Restaura los datos y la configuración sin sobrescribir la instancia de origen.
3. Comprueba el acceso y una operación representativa, como leer un documento o recuperar una foto.
4. Registra el resultado y la antigüedad de los datos recuperados en el inventario privado.

Consulta también los procedimientos de [música](../stacks/music/README.md#copias), [Immich](../stacks/immich/README.md), [Vaultwarden](../stacks/vaultwarden/README.md) y [SQL Server](../stacks/sqlserver/README.md).
