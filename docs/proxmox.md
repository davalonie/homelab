# Desplegar servicios en Proxmox

Los proyectos Compose se pueden ejecutar en una máquina virtual con Docker o en un contenedor LXC compatible. Elige el entorno según los requisitos de aislamiento, almacenamiento y acceso a dispositivos de cada aplicación.

## Preparación

- Reserva una dirección libre y un identificador de invitado en tu inventario privado. Comprueba también las reservas DHCP y los invitados apagados.
- Elige el almacenamiento y define dónde persistirán los datos. Consulta [discos](discos.md) y [copias](copias.md).
- Configura la interfaz, el DNS y la puerta de enlace según tu red. Si usas un puente aislado, comprueba el encaminamiento antes de instalar servicios.
- Configura el inicio automático según las dependencias de tus aplicaciones. Prueba que se recuperan después de un reinicio programado.

Puedes consultar el inventario desde la consola del nodo. Conserva las salidas en privado.

```bash
pct list
qm list
pvesm status
ip -br address
ip route
```

## Validación

Desde el invitado, comprueba la resolución de nombres, el acceso al registro de imágenes y los permisos de escritura en los volúmenes. Valida el proyecto con `docker compose config --quiet` y sigue la guía del servicio para arrancarlo.

Si utilizas un [proxy HTTPS](tailscale.md), comprueba el acceso desde un cliente autorizado y verifica que las interfaces de administración solo estén disponibles para los orígenes previstos.
