// Solo con tests/logs.sh --enlace y un usuario efímero en Grafana local.
const { chromium } = require('playwright');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const { URL:base, CHROME, GF_SECURITY_ADMIN_PASSWORD:pwd } = process.env;
assert(pwd);
delete process.env.GF_SECURITY_ADMIN_PASSWORD;
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
const link = JSON.parse(execFileSync('python3',['-B','propuestas/enlace_logs.py','caddy'],{encoding:'utf8'}));
(async()=>{
 const browser=await chromium.launch({executablePath:CHROME || undefined});
 try {
  const page=await browser.newPage({viewport:{width:1366,height:768},timezoneId:'UTC'});
  const request = page.request;
  const path = base + '/api/datasources/proxy/uid/homelab-loki/ready';
  assert.equal((await request.get(path)).status(),401);
  assert((await request.post(base+'/login',{data:{user:'admin',password:pwd}})).ok());
  assert((await request.get(path)).ok());
  const dashboard = {title:'Prueba de navegación',uid:'piloto-logs',schemaVersion:39,panels:[
    {type:'text',id:1,title:'Eventos',gridPos:{x:0,y:0,w:8,h:4},links:[link],options:{mode:'markdown',content:'Piloto'}}
  ]};
  const result=await request.post(base+'/api/dashboards/db',{data:{dashboard}});
  assert(result.ok());
  const to=String(Date.now()),from=String(Number(to)-600000);
  await page.goto(base+(await result.json()).url+'?from='+from+'&to='+to);
  await page.waitForSelector('[data-panelid], [data-testid^="data-testid Panel header"]');
  const button=page.getByTitle(link.title, {exact:true});
  const [tab] = await Promise.all([page.waitForEvent('popup'), button.click()]);
  await tab.waitForURL('**/explore?**',{waitUntil:'domcontentloaded'});
  const panes=JSON.parse(new URL(tab.url()).searchParams.get('panes'));
  assert.deepEqual(panes.logs.range,{from,to});
  assert.equal(panes.logs.queries[0].expr,'{aplicacion="caddy"}');
  await tab.getByText('http_5xx',{exact:true}).first().waitFor({timeout:20000});
  console.log('Grafana, enlace de panel y Explore verificados. Evento sintético y rango conservados.');
 } finally {
  await browser.close();
 }
})().catch(err=>{console.error(err);process.exitCode=1;});
