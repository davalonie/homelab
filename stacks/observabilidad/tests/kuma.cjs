// Ejecutar en local mediante KUMA=1 tests/laboratorio.sh node tests/kuma.cjs.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { URL: base, CHROME, OUT, FIN } = process.env;
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
const from = (FIN - 21600) * 1000;
const to = FIN * 1000;
if (OUT) fs.mkdirSync(OUT, {recursive: true});

(async () => {
  const browser = await chromium.launch({executablePath: CHROME});
  try {
    const page = await browser.newPage({
      viewport: {width: 1366, height: 768}, timezoneId: 'Europe/Madrid', locale: 'es-ES',
    });
    const queries = [], errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', async response => {
      if (!response.url().includes('/api/ds/query')) return;
      if (!response.ok()) errors.push(response.status());
      queries.push(...response.request().postDataJSON().queries.map(x => x.expr));
      try {
        const { results } = await response.json();
        for (const data of Object.values(results)) if (data.error) errors.push(data.error);
      } catch {
        // Es posible abandonar la página antes de que termine de enviarse el cuerpo.
      }
    });

    async function open(key, extra = '', a = from, b = to) {
      queries.length = 0;
      const path = '/d/homelab-' + key + '/vista?kiosk&from=' + a + '&to=' + b + extra;
      await page.goto(base + path, {waitUntil: 'domcontentloaded'});
      await page.getByText('Resumen', {exact: true}).first().waitFor();
      await page.waitForTimeout(1400);
    }

    async function follow(name, next) {
      const link = page.getByRole('link', {name, exact: true});
      const url = new URL(await link.getAttribute('href'), base);
      for (const [key, expected] of Object.entries({from, to})) {
        const value = url.searchParams.get(key);
        assert.equal(/^\d+$/.test(value) ? Number(value) : Date.parse(value), expected);
      }
      await link.click();
      await page.waitForURL('**/d/homelab-' + next + '/**');
      await page.waitForTimeout(1400);
    }

    async function snapshot(name) {
      if (OUT) await page.screenshot({path: OUT + '/' + name + '.png'});
      return page.locator('body').innerText();
    }

    await open('invitado', '&var-invitado=proxy');
    const invited = await snapshot('invitado');
    assert.match(invited, /44[,.]4\s*MiB/);
    assert.match(invited, /512(?:[,.]0)?\s*MiB/);
    await open('resumen');
    await follow('Sondas', 'kuma');
    await snapshot('sondas');
    await follow('Resumen', 'resumen');
    const title = page.getByText('Estado por servicio', {exact: true}).first();
    await title.evaluate(e => {
      e.style.scrollMarginTop = '140px';
      e.scrollIntoView({block: 'start'});
    });
    await page.waitForTimeout(1400);
    // El lienzo de la cronología abre un menú con el enlace de esa franja.
    await page.mouse.click(524, 280);
    const link = page.locator('a[href*="homelab-kuma/"][href*="var-servicio="]').first();
    const detail = new URL(await link.getAttribute('href'), base);
    assert.equal(detail.searchParams.get('from'), String(from));
    assert.equal(detail.searchParams.get('to'), String(to));
    assert.match(detail.searchParams.get('var-servicio'), /^[a-zA-Z ]+$/);
    await link.click();
    await page.waitForURL('**/d/homelab-kuma/**');
    console.log('RAM IEC, navegación y enlace por servicio con rango temporal verificados');

    await open('kuma', '&var-servicio=SQL%20Server');
    const one = await snapshot('una');
    assert(queries.some(q => q.includes('SQL Server')));
    assert(!one.includes('Jellyfin'));
    await open('kuma', '&var-servicio=Immich&var-servicio=Jellyfin');
    await snapshot('dos');
    assert(queries.some(q => q.includes('Jellyfin') && q.includes('Immich')));

    await open('kuma', '', to + 3600000, to + 7200000);
    assert.match(await snapshot('vacio'), /Sin datos/);
    await open('kuma', '', to - 221 * 60000, to - 195 * 60000);
    assert.match(await snapshot('fallo'), /Error/);
    await open('kuma', '', to - 175 * 60000, to - 140 * 60000);
    assert.match(await snapshot('caida'), /Caídos\s+1/);
    assert.deepEqual(errors, []);
    console.log('Selección, ausencia, fallo de fuente y caída de sonda verificados');
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
