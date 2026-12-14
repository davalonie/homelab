// Ejecutar con mongosh --quiet en la red del motor. No imprimir el documento completo.
const status = db.adminCommand({ serverStatus: 1 });
if (status.ok !== 1) quit(1);
print(JSON.stringify({
  clients: Number(status.connections.current),
  available: Number(status.connections.available),
  queries: Number(status.opcounters.query),
  inserts: Number(status.opcounters.insert),
  updates: Number(status.opcounters.update),
  primary: db.hello().isWritablePrimary
}));
