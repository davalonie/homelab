# Métricas de servicios y eventos de Caddy

## Navegación

En **06 · Red** están DNS, Proxy inverso y VPN. Desde **Explorar** se accede a todas las vistas. Las tres vistas de multimedia se enlazan entre sí. Las curvas de peticiones y errores de 06c abren 14 con el servicio y el periodo seleccionados.

| Vista | Qué mide | Cómo interpretarla |
| --- | --- | --- |
| 06c · Proxy inverso | Respuestas por servicio y familia, tasas a cinco minutos, tráfico, media y percentiles globales, certificados de Kuma | Se cuenta una sola capa HTTP de Caddy. Los percentiles proceden de los buckets acumulados. La clasificación solo incluye servicios con respuestas 4xx o 5xx. Un 5xx puede venir del servicio de destino. |
| 06d · VPN | Tailscale, pares visibles, rutas, avisos, descartes, bits/s directos y por relé | El router solo ve el tráfico que lo atraviesa. La experiencia entre otros pares requiere medición en los clientes. |
| 11 · Multimedia | Catálogo de Jellyfin y Navidrome, lectura, CPU y RAM de los cuatro servicios, monitores de Kuma | Los recuentos proceden de SQLite. La lectura de Requiem y Aurral comprueba HTTP. Las sesiones de reproducción requieren una fuente autorizada adicional. |
| 11b · Gestión multimedia | Solicitudes de Seerr, colas, alertas y faltantes de Radarr y Sonarr, estados de Prowlarr y subtítulos pendientes de Bazarr | Los avisos y errores de cola son indicadores binarios. Los estados de indexadores cuentan las entradas que devuelve la API. |
| 11c · Descargas | Estado y red compartida de Gluetun, reanudaciones persistidas, acceso a la API de qBittorrent, FlareSolverr y contadores de Docker | La red compartida por sí sola no acredita la salida por VPN. Las reanudaciones incluyen elementos detenidos. El tráfico y la E/S corresponden al contenedor entero. |
| 12 · Aplicaciones | Immich, Overleaf y Vaultwarden. PostgreSQL, MongoDB, Redis y Valkey se observan junto a su aplicación | Los recuentos excluyen nombres y contenido. Las conexiones incluyen al lector. Cada caché se identifica por su proyecto. |
| 13 · Identidad y seguridad | Accesos y fallos en 24 horas, cola, workers, tiempo HTTP y PostgreSQL de Authentik | Ventana móvil sobre eventos conservados. No se exportan identidades ni se infiere que todas las aplicaciones usen SSO. |
| 14 · Logs y diagnóstico | Reglas pendientes y activas, recogida por trabajo y eventos resumidos del proxy | El filtro de servicio afecta al registro de Caddy. Un incremento cuenta un intervalo con errores, aunque haya varios en ese minuto. Prometheus conserva las cifras. |

El estado del lector describe la última lectura. Un fallo marca cero y retira los valores de la fuente afectada. Las vistas descartan lecturas de 150 s o más. Un monitor sin muestras en Kuma puede estar pausado o ausente. Comprobarlo en 09 antes de interpretar una caída. El tiempo de lectura de la VM incluye las consultas locales, también a las bases.

## Preparación

1. Partir del [canal privado](../colectores/envio/README.md) y guardar copias del Compose, las vistas, las reglas y los lectores. Comprobar histórico y presupuesto antes de incorporar series.
2. Instalar [aplicaciones.py](../colectores/envio/aplicaciones.py) junto a lotes.py y [fuentes.py](../colectores/envio/fuentes.py) junto a origen.py en cada emisor nuevo. El receptor solo necesita el contrato. Asignar un certificado a cada origen y asociar la huella al motor en el catálogo privado. Conservar las claves de Docker de Authentik.
3. En Caddy habilitar [métricas por host](https://caddyserver.com/docs/metrics) tras validar el Caddyfile. Mantener la lectura de la API de administración en loopback. Configurar el mapa privado `hosts` entre nombres y alias de PROXY. Verificar el manejador `subroute`, los cortes y el recuento frente al histograma después de actualizar Caddy. No sumar varias capas de manejadores.
4. En la VM definir `proyectos` con los proyectos Compose autorizados. El lector asume los nombres de servicio y destinos de montaje indicados en fuentes.py. Dar acceso de lectura al grupo local de las configuraciones con una unidad complementaria. Conservar el aislamiento del servicio. El lector usa las claves de las API locales sin enviarlas al receptor. Las consultas SQL son de lectura, con plazo local. Para MongoDB se usó PyMongo 4.10.1 y BSON de la distribución en un directorio de dependencias privado del lector. Sin el controlador solo falla esa fuente.
5. Enlazar los ficheros de salida de caddy, vpn y apps desde el directorio privado de textfile. Authentik conserva su fichero. Añadir [apps-local](../colectores/apps-local.yaml) a scrape_configs y montar las [reglas](../propuestas/alertas.yaml) en lectura mediante rule_files. Revisar la regla de inventario cuando cambie el número de fuentes. Validar con promtool y conservar la imagen, retención y volumen. El receptor valida etiquetas y campos con listas cerradas. El segundo trabajo comparte el socket local y tiene su propio límite.
6. Para los eventos usar el [fragmento de Compose](../colectores/eventos/compose.yaml) y la [configuración de Loki](../propuestas/loki.yaml). Instalar los binarios verificados del [laboratorio](centralizacion.md) fuera del repositorio. Preparar directorios persistentes para los dos UID del fragmento y configurar GRUPO_EVENTOS con el grupo del receptor. Crear el directorio eventos bajo su carpeta de datos con propietario y grupo del receptor y modo 2750. El emisor de Caddy transmite cifras por mTLS. El receptor calcula las transiciones y escribe un fichero limitado a unos 512 KiB más una rotación. Un único [Alloy](../colectores/eventos/proxy.alloy) filtra de nuevo la línea, descarta mensajes de más de diez minutos y conserva servicio, nivel, fecha y tipo de evento. Hay una señal de lectura cada cuarto de hora. El fichero de tránsito tiene rotación por tamaño independiente de la retención de Loki.
7. Conectar Grafana a su red habitual y a la red interna eventos. Montar la [fuente de Loki](../colectores/eventos/datasource.yaml) en el directorio de provisioning de fuentes de datos. No publicar puertos. Añadir los dos servicios al catálogo del motor central. El límite de memoria es de 320 MiB por proceso. La retención de Loki es de 72 horas. Vigilar el disco por separado, pues el plazo no limita el volumen en bytes.
8. Generar los JSON sobre una copia de las vistas actuales y comprobar los enlaces antes de sustituir la copia activa. El generador añade ocho ficheros y amplía los enlaces de Red si ya existe. Mantiene el inicio de Grafana y sus preferencias.

```bash
python3 -B colectores/vistas_servicios.py "$DIRECTORIO_PRIVADO"
python3 -B tests/test_envio.py
python3 -B tests/test_aplicaciones.py
bash tests/config.sh
bash tests/logs.sh
```

El ensayo de registros requiere LOKI y ALLOY con las rutas locales de los binarios. Se comprobó el borrado físico del bloque sintético de 96 h y la conservación del de 1 h. Se evaluaron diez reglas sin configurar entregas externas. Los avisos de disponibilidad siguen en Kuma.

## Presupuesto y reversión

La comprobación con 33 fuentes dio 256 muestras por minuto sobre 288 en apps-local y 237 sobre 256 en docker-local. El incremento conjunto de 278 muestras por minuto equivale a unos 34–69 MiB de datos comprimidos en 90 días a 1–2 bytes por muestra, antes de índices, series automáticas y registro de escritura. Los últimos bloques previos rondaban 40 MiB/día. Reservando nueve días de compactación y 0,35 GiB de escritura se superaría el objetivo de 4 GiB si se mantuviese ese ritmo. Revisar al cerrar bloques y comparar una semana completa. El límite de tamaño puede reducir el periodo efectivo.

Para revertir, restaurar Red y retirar solo las ocho vistas de esta entrega. Devolver Grafana a sus redes y fuentes anteriores. Parar Alloy y Loki conservando sus directorios. Restaurar los catálogos y las definiciones de Prometheus, recargar las reglas y verificar DNS, Docker, SQL y RD Panel. Detener solo los tres emisores nuevos y devolver Authentik a su versión anterior. Restituir la lista de orígenes, el receptor y la configuración previa de Caddy. Mantener las copias privadas y los volúmenes durante todo el proceso.
