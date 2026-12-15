// Exclusivo del laboratorio sintético. Revisa las selecciones encadenadas en Grafana.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const { URL:base, CHROME, FIN } = process.env;
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
assert(Number.isInteger(Number(FIN)));

(async () => {
  const browser = await chromium.launch({executablePath: CHROME || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:768}, timezoneId:'UTC'});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.url().includes('/api/ds/query') && !r.ok()) errors.push(r.status());
    });
    for (const [motor, proyecto, servicio] of [
      ['aplicaciones','multimedia','video'],
      ['aplicaciones','musica','audio'],
      ['identidad','acceso','directorio'],
      ...(process.env.FASE_DOCKER === '1' ? [
        ['metricas','observacion','paneles'],
        ['remoto','escritorio','panel']
      ] : [])
    ]) {
      const params = new URLSearchParams({
        from:String((FIN-21600)*1000), to:String(FIN*1000),
        'var-motor':motor, 'var-proyecto':proyecto, 'var-servicio':servicio
      });
      const request = page.waitForRequest(r => r.url().includes('/api/ds/query') &&
        r.method()==='POST' && r.postDataJSON().queries.some(q =>
          q.expr?.includes('homelab_docker_state{') &&
          [motor,proyecto,servicio].every(v => q.expr.includes(v))));
      await page.goto(base+'/d/homelab-motores/vista?kiosk&'+params,{waitUntil:'domcontentloaded'});
      const response = await (await request).response();
      assert(response.ok());
      const data = await response.json();
      assert(Object.values(data.results).every(r => !r.error));
      for (const label of ['Inventario · '+motor, 'Réplica · '+proyecto+' / '+servicio, 'Activo', 'Correcta']) {
        await page.getByText(label,{exact:true}).first().waitFor();
      }
      console.log('Selección comprobada', motor, proyecto, servicio);
    }
    if (process.env.FASE_DOCKER === '1' && process.env.ESCENARIO !== 'caida') {
      // Cambiar de motor desde la interfaz también debe renovar proyecto y servicio.
      await page.getByRole('combobox').first().click();
      const opciones = page.getByRole('option');
      await opciones.first().waitFor();
      assert.deepEqual((await opciones.allTextContents()).sort(),
        ['aplicaciones','datos','identidad','metricas','remoto']);
      await page.getByRole('option',{name:'datos',exact:true}).click();
      for (const texto of ['Inventario · datos','Réplica · desarrollo / motor','Activo']) {
        await page.getByText(texto,{exact:true}).first().waitFor();
      }
      console.log('Selector de cinco motores y cambio de proyecto y servicio correctos');
      const params = new URLSearchParams({
        from:String((FIN-21600)*1000), to:String(FIN*1000), 'var-motor':'datos'
      });
      const detalle = page.waitForRequest(r => r.url().includes('/api/ds/query') &&
        r.method()==='POST' && r.postDataJSON().queries.some(q =>
          q.expr?.includes('homelab_docker_memory_bytes{motor=~"datos"}')));
      await page.goto(base+'/d/homelab-docker/vista?kiosk&'+params,{waitUntil:'domcontentloaded'});
      const data = await (await (await detalle).response()).json();
      assert(Object.values(data.results).every(r => !r.error));
      await page.getByText('13',{exact:true}).first().waitFor();
      await page.getByText('2.1 GiB',{exact:true}).first().waitFor();
      await page.getByText('VM Debian',{exact:true}).first().click();
      await page.getByText('RAM disponible',{exact:true}).waitFor();
      const url = new URL(page.url());
      assert.match(url.pathname, /^\/d\/homelab-debian\//);
      for (const key of ['from','to']) {
        const value = url.searchParams.get(key);
        assert.equal(Number(value) || Date.parse(value), Number(params.get(key)));
      }
      console.log('Inventario global, detalle por motor y navegación a VM Debian correctos');
    }
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
