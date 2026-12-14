"""Clientes de prueba sin acceso a Docker. Solo eventos sintéticos."""
import http.client
import json
import socket
import ssl
import time
from urllib.parse import urlencode

HOST = 'receptor.example.org'


def enviar(clave, datos, ruta='/eventos', metodo='POST'):
    ctx = ssl.create_default_context(cafile='/tls/ca.crt')
    if clave:
        ctx.load_cert_chain('/tls/'+clave+'.crt', '/tls/'+clave+'.key')
    conn = http.client.HTTPSConnection(HOST, 8443, context=ctx, timeout=4)
    try:
        conn.sock = ctx.wrap_socket(socket.create_connection(('127.0.0.1',8443),4), server_hostname=HOST)
        conn.request(metodo, ruta, body=datos, headers={'Content-Type':'text/plain'})
        return conn.getresponse().status
    finally:
        conn.close()


def consulta():
    q = urlencode(dict(query='{aplicacion=~"caddy|docker"}', since='15m', limit=200))
    conn = http.client.HTTPConnection('127.0.0.1',3100,timeout=20)
    try:
        conn.request('GET', '/loki/api/v1/query_range?'+q)
        r = conn.getresponse()
        if r.status != 200:
            return []
        return json.loads(r.read())['data']['result']
    finally:
        conn.close()


for _ in range(45):
    try:
        if enviar('proxy','',metodo='GET') == 403 and enviar('proxy','\n') in (200,204):
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise RuntimeError('No se pudo enviar al receptor')

try:
    enviar(None, 'error')
except (ssl.SSLError, BrokenPipeError, ConnectionResetError, http.client.RemoteDisconnected):
    pass
else:
    raise AssertionError('Se requiere certificado')
assert enviar('ajeno','error') == 403
for ruta in ('/loki/api/v1/push','/loki/api/v1/query_range','/metrics','/ready'):
    assert enviar('proxy','',ruta) == 403
assert enviar('motor','x'*5000) == 413
print('mTLS, emisor ajeno, método, rutas y tamaño verificados', flush=True)
ts = int(time.time()*1000)-120000
proxy = f'{ts} error http_5xx\n{ts} error oom\n{ts} error http_5xx extra\n{ts-720000} error http_5xx\n'
motor = f'{ts} error oom\n{ts+1} warn reinicio\n{ts} error http_5xx\n'
assert enviar('proxy',proxy) in (200,204)
assert enviar('motor',motor) in (200,204)
for _ in range(45):
    time.sleep(1)
    try:
        data = consulta()
    except (TimeoutError,ConnectionError):
        continue
    if sum(len(r['values']) for r in data) >= 3:
        break
time.sleep(2)
seen = set()
total = 0
for r in consulta():
    m = r['stream']
    assert m['service_name'] == m['aplicacion'] and m['detected_level'] == m['nivel'], m
    assert set(m) <= {'host','tipo','invitado','aplicacion','nivel','service_name','detected_level'}, m
    for t,value in r['values']:
        total += 1
        seen.add((m['aplicacion'], m['tipo'], m['nivel'], int(t)//1000000, value))
assert total == 3 and seen == {
    ('caddy','lxc','error',ts,'http_5xx'), ('docker','vm','error',ts,'oom'),
    ('docker','vm','warn',ts+1,'reinicio')}, (total,seen)
print('Tres eventos con la hora original. Verificados filtros de origen, formato y antigüedad.')

# Carga moderada y una ráfaga aislada. Una respuesta HTTP no garantiza persistencia.
start = int(time.time()*1000)-90000
for n in range(30):
    stamp = start + n*1000
    assert enviar('proxy', f'{stamp} error tiempo_agotado\n') in (200,204)
    assert enviar('motor', f'{stamp} warn reinicio\n') in (200,204)
    if n%5 == 0:
        consulta()
    time.sleep(1)
time.sleep(3)
series = consulta()
assert sum(len(r['values']) for r in series) == 63
print('60 eventos adicionales recibidos, 1 por segundo y origen.', flush=True)

# Tras recargar el presupuesto, aceptar un lote completo de un minuto.
time.sleep(2)
batch = ''.join(f'{start+40000+i} error http_5xx\n' for i in range(60))
assert enviar('proxy',batch) in (200,204)
time.sleep(4)
assert sum(len(r['values']) for r in consulta()) == 123
print('Lote de 60 completo.', flush=True)
# Sobrecarga de otro origen. El cliente que ya envió 60 conserva su cupo renovado.
batch = ''.join(f'{start+50000+i} error oom\n' for i in range(96))
assert enviar('motor',batch) in (200,204)
assert enviar('proxy',f'{start+51000} error http_5xx\n') in (200,204)
time.sleep(4)
series = consulta()
counts = {app:sum(len(r['values']) for r in series if r['stream']['aplicacion']==app)
          for app in ('caddy','docker')}
assert counts['caddy'] == 92 and 32 < counts['docker'] < 128, counts
print('Ráfaga de 96, recibidos', counts['docker']-32,'sin pérdida en el otro emisor.')
conn = http.client.HTTPConnection('127.0.0.1',12345,timeout=4)
conn.request('GET', '/metrics')
metrics = conn.getresponse().read().decode()
conn.close()
drops = [s for s in metrics.splitlines() if s.startswith('loki_process_dropped_lines_by_label_total{')
         and 'label_name="aplicacion"' in s and 'label_value="docker"' in s]
assert len(drops) == 1 and float(drops[0].split()[-1]) == 128-counts['docker'], drops
print('Descartes verificados contra el contador de Alloy',128-counts['docker'])
