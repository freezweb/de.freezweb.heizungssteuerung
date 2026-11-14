const fs = require('fs');
const WebSocket = require('./node_ws/node_modules/ws');

const mcp = JSON.parse(fs.readFileSync(`${process.env.APPDATA}/Code/User/mcp.json`, 'utf8'));
const token = mcp.servers.HomeAssistant.headers.Authorization.replace(/^Bearer\s+/i, '');
const ws = new WebSocket('ws://10.1.20.2:8123/api/websocket');
let nextId = 1;
const pending = new Map();

function call(type, extra = {}) {
  const id = nextId++;
  ws.send(JSON.stringify({ id, type, ...extra }));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}

function findCard(value) {
  if (!value || typeof value !== 'object') return null;
  if (
    value.type === 'entities' &&
    (value.title === 'Wasserzähler' || value.title === 'Stadtwasserzähler (VM-Erkennung)')
  ) return value;
  for (const child of Object.values(value)) {
    if (Array.isArray(child)) {
      for (const item of child) {
        const found = findCard(item);
        if (found) return found;
      }
    } else if (child && typeof child === 'object') {
      const found = findCard(child);
      if (found) return found;
    }
  }
  return null;
}

ws.on('message', async (buffer) => {
  const message = JSON.parse(buffer.toString());
  if (message.type === 'auth_required') {
    ws.send(JSON.stringify({ type: 'auth', access_token: token }));
    return;
  }
  if (message.type === 'auth_ok') {
    try {
      const current = await call('lovelace/config', { url_path: 'dashboard-heizung' });
      const config = current.result;
      const card = findCard(config);
      if (!card) throw new Error('Wasserzähler card not found');
      process.stdout.write(`BEFORE ${JSON.stringify(card)}\n`);
      card.title = 'Stadtwasserzähler (VM-Erkennung)';
      card.entities = [
        { entity: 'sensor.stadtwasser_vm_erkennung_stadtwasser_vm_zahlerstand', name: 'Validierter Zählerstand' },
        { entity: 'sensor.stadtwasser_vm_erkennung_stadtwasser_vm_rohwert', name: 'Letzter Bild-Rohwert' },
        { entity: 'binary_sensor.stadtwasser_vm_erkennung_stadtwasser_vm_problem', name: 'Erkennungsproblem' },
        { entity: 'binary_sensor.stadtwasser_vm_erkennung_stadtwasser_vm_veraltet', name: 'Wert veraltet' },
        { entity: 'sensor.stadtwasser_vm_erkennung_stadtwasser_vm_konfidenz', name: 'Konfidenz' },
        { entity: 'sensor.stadtwasser_vm_erkennung_stadtwasser_vm_durchfluss', name: 'Validierter Durchfluss' },
        { entity: 'sensor.watermeter_wifirssi', name: 'Kamera WLAN RSSI' },
        { entity: 'sensor.watermeter_cputemp', name: 'Kamera CPU-Temperatur' },
      ];
      const saved = await call('lovelace/config/save', { url_path: 'dashboard-heizung', config });
      if (!saved.success) throw new Error(`save failed: ${JSON.stringify(saved)}`);
      const reread = await call('lovelace/config', { url_path: 'dashboard-heizung' });
      const verified = findCard(reread.result);
      process.stdout.write(`AFTER ${JSON.stringify(verified)}\n`);
      ws.close();
    } catch (error) {
      process.stderr.write(`${error.stack || error}\n`);
      ws.close();
      process.exitCode = 1;
    }
    return;
  }
  if (message.id && pending.has(message.id)) {
    const entry = pending.get(message.id);
    pending.delete(message.id);
    if (message.success === false) entry.reject(new Error(JSON.stringify(message.error)));
    else entry.resolve(message);
  }
});

ws.on('error', (error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
});
