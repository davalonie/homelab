// Verifica las tres vistas en un laboratorio aislado con su catálogo de alias.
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

    const catalog = JSON.parse(require('node:fs').readFileSync(process.argv[2] || 'tests/proyectos.example.json'));
    const projects = Object.assign({}, ...Object.values(catalog));
    const selected = page.getByRole('combobox');
    const options = page.getByRole('option');
    const links = uid => page.locator('a[href*="/d/homelab-'+uid+'/"][href*="var-proyecto="]');
    const names = Object.keys(projects).sort();
    await open('docker', '');
    await text('Estado y consumo').scrollIntoViewIfNeeded();
    const first = links('motores').first();
    await first.waitFor();
    assert.equal(await selected.count(), 3);
    const proyecto = await first.innerText();
    await first.click();
    await check('motores', {proyecto});
    await text('Proyecto · '+proyecto).waitFor();
    assert.equal(await selected.count(), 1);
    await selected.first().click();
    await options.first().waitFor();
    assert.deepEqual((await options.allTextContents()).sort(), names);
    await page.keyboard.press('Escape');
    const row = links('contenedor').first();
    await row.waitFor();
    const contenedor = new URL(await row.getAttribute('href'),base).searchParams.get('var-contenedor');
    const service = await row.innerText();
    assert.equal(contenedor.split('/').slice(1).join('/'), proyecto+'/'+service);
    await row.click();
    await check('contenedor',{proyecto,contenedor});
    await text('Consumo · '+service).waitFor();
    assert.equal(await selected.count(), 2);
    // El mismo alias de servicio en dos proyectos debe cambiar de clave al cambiar de proyecto.
    const repeated = names.flatMap(k => projects[k]).find(x => names.filter(k => projects[k].includes(x)).length > 1);
    assert(repeated);
    for(const key of names.filter(k => projects[k].includes(repeated))) {
      await selected.first().click();
      await page.getByRole('option',{name:key,exact:true}).click();
      await page.waitForURL(u => u.searchParams.get('var-contenedor')?.split('/')[1] === key);
      await selected.last().click();
      await options.first().waitFor();
      assert.deepEqual((await options.allTextContents()).sort(), [...projects[key]].sort());
      await page.getByRole('option',{name:repeated,exact:true}).click();
      await text('Consumo · '+repeated).waitFor();
      const motor = Object.keys(catalog).find(k => key in catalog[k]);
      await check('contenedor',{proyecto:key,contenedor:[motor,key,repeated].join('/')});
    }
    await text('Ver proyecto').click();
    await check('motores',{proyecto:names.filter(k => projects[k].includes(repeated)).at(-1)});
    assert.deepEqual(errors, []);
    console.log('04 → 04b → 04c → 04b con periodo, selectores y réplicas homónimas verificados');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
