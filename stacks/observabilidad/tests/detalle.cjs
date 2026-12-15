// Navegación con el lote sintético de fase 1 en Grafana local.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const { URL: base, CHROME, FIN } = process.env;
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
const from = (Number(FIN) - 3600) * 1000;
const to = Number(FIN) * 1000;
assert(Number.isInteger(to));

(async () => {
  const browser = await chromium.launch({executablePath:CHROME || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:768}, timezoneId:'UTC'});
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.url().includes('/api/ds/query') && !r.ok()) errors.push(r.status());
    });
    const text = s => page.getByText(s, {exact:true}).first();
    const open = async (id, args) => {
      await page.goto(base + '/d/homelab-' + id + '/vista?kiosk&from=' + from + '&to=' + to + args,
                      {waitUntil:'domcontentloaded'});
    };
    async function check(id, vars) {
      await page.waitForURL('**/d/homelab-' + id + '/**');
      const params = new URL(page.url()).searchParams;
      for (const [k,v] of Object.entries({from,to})) {
        assert.equal(Number(params.get(k)) || Date.parse(params.get(k)), v);
      }
      for (const [k,v] of Object.entries(vars)) assert.equal(params.get('var-' + k), v);
    }

    await open('invitado', '&var-invitado=dns');
    await text('Activo').waitFor();
    assert.equal(await page.locator('a[href*="var-motor="]').count(), 0);
    await open('invitado', '&var-invitado=docker');
    await text('Activo').click();
    await text('Docker Compose · aplicaciones').waitFor();
    await page.locator('a[href*="homelab-debian"][href*="from='+from+'"]').click();
    await check('debian', {});
    await text('RAM disponible').waitFor();
    await open('invitado', '&var-invitado=sql');
    await text('Activo').click();
    await check('motores', {motor:'datos'});
    await text('Réplica · desarrollo / motor').waitFor();
    await text('Contenedor').click();
    const contenedor = 'datos/desarrollo/motor';
    await check('contenedor', {contenedor});
    await text('Consumo · ' + contenedor).waitFor();
    await text('Activo').click();
    await check('motores', {motor:'datos',proyecto:'desarrollo',servicio:'motor'});
    await text('Réplica · desarrollo / motor').waitFor();
    await open('docker', '&var-motor=datos');
    await text('2.1 GiB').click();
    await text('Abrir Contenedor').click();
    await check('contenedor', {contenedor});
    await text('Activo').waitFor();
    await page.getByRole('combobox').last().click();
    await page.getByRole('combobox').last().fill('media-jellyfin-1');
    await page.getByRole('option', {name:'media-jellyfin-1', exact:true}).click();
    await text('Consumo · media-jellyfin-1').waitFor();
    await text('Visible').click();
    await check('docker', {contenedor:'media-jellyfin-1',servidor:'vm.example.org:8085'});
    // Grafana no ejecuta las consultas fuera del área visible hasta hacer scroll.
    await text("Visibles en la VM").scrollIntoViewIfNeeded();
    await page.locator('a[title="Analizar contenedor"]').filter({hasText:'media-jellyfin-1'}).first().click();
    await check('contenedor', {contenedor:'media-jellyfin-1',servidor:'vm.example.org:8085'});
    await text('Visible').waitFor();
    assert.deepEqual(errors, []);
    console.log('Invitado, VM Debian, Docker, Compose y cAdvisor conservan selección y periodo');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
