# Infraestructura y red de Proxmox

La instalación reconstruida usa Proxmox VE 9.3.1 sobre Debian 13 (amd64). El miniPC llega al router físico por un adaptador Wi-Fi USB que obtiene su dirección por DHCP. Los invitados tienen direcciones **estáticas** en una subred privada `/24`. Su puerta de enlace es la IP de Proxmox en `vmbr0`.

| Invitado | Función |
| --- | --- |
| LXC Tailscale | Anuncia la subred privada a los clientes autorizados. |
| LXC Pi-hole | Resuelve los nombres de aplicaciones a la IP privada de Caddy. |
| LXC Caddy | Termina HTTPS y reenvía cada petición al servicio correspondiente. |
| LXC Authentik | Ejecuta Authentik y PostgreSQL con Docker Compose en un CT no privilegiado. Atiende la autenticación de las aplicaciones que tienen OIDC configurado. |
| VM Debian | Ejecuta los stacks de Música, Media, Vaultwarden, Immich y Overleaf. |
| LXC de observabilidad y gestión | En el CT `observabilidad` se trabaja con `stacks/observabilidad` y `stacks/gestion`. Se han comprobado la resolución DNS privada y pública y el arranque de un contenedor Docker. El siguiente despliegue es el de Kuma, Prometheus y Grafana. [Guía del stack](../stacks/observabilidad/README.md) |

## Cómo sale un invitado a Internet

`Invitado (eth0) → vmbr0 → Proxmox (reenvío IPv4 y NAT) → Wi-Fi USB → router físico → Internet`

En `/etc/network/interfaces`, el bridge se configura con `bridge-ports none` y la IP estática de Proxmox. El host tiene `net.ipv4.ip_forward=1` y una regla `POSTROUTING` de tipo `MASQUERADE` para la subred completa en la interfaz Wi-Fi. Esta es también la ruta que usan APT y Docker en un CT nuevo. Dar de alta otro invitado solo requiere asignarle una IP libre, la puerta de enlace y su DNS. El LXC de Authentik ya utiliza el modelo no privilegiado con `nesting=1,keyctl=1` para Docker.

La IP del host en el Wi-Fi y su IP en `vmbr0` pertenecen a redes diferentes. Si cae el Wi-Fi del miniPC, también caen la salida a Internet y el acceso remoto por Tailscale. Los invitados que sigan en marcha pueden comunicarse por `vmbr0`. El acceso de recuperación mediante Ethernet requiere configurar y probar previamente una interfaz física para administración.

## Comprobaciones en el nodo

Como `root@proxmox`, estos comandos muestran el inventario, la plantilla almacenada, la red y la regla de salida.

```bash
pct list
qm list
pveam list local
pvesm status
ip -4 -br address show dev vmbr0
ip -4 route show default
sysctl net.ipv4.ip_forward
iptables -t nat -S POSTROUTING
```

Para elegir una IP comprueba el inventario privado, incluidos los invitados apagados y las IP configuradas dentro de las VM. Puedes ver las IP asignadas por Proxmox a los LXC y los vecinos vistos recientemente con los siguientes comandos.

```bash
for id in $(pct list | awk 'NR > 1 {print $1}'); do
  printf '\nCT %s\n' "$id"
  pct config "$id" | grep -E '^(hostname|net[0-9]+|startup):'
done
ip -4 neigh show dev vmbr0
```

La ausencia en la tabla de vecinos no acredita que una IP esté libre. Las plantillas se guardan en `local` y los discos raíz de los CT en `local-lvm` (LVM-thin). Antes de crear un CT comprueba el espacio disponible y el ID con `pvesh get /cluster/nextid`. La plantilla Debian utilizada fue `local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst`.

Se comprobó la conectividad NAT durante la instalación. Quedan por verificar el archivo que persiste el reenvío en el host, la política efectiva de firewall y el arranque de extremo a extremo después de reiniciar todos los servicios. El inventario reconstruido sitúa Tailscale, Pi-hole, Caddy y Authentik en los órdenes de inicio 1 a 4. Consulta los valores actuales de CT y VM antes de elegir el orden del nuevo invitado. Guarda las salidas reales de estos comandos en el inventario privado. [Acceso remoto, DNS y HTTPS](tailscale.md)
