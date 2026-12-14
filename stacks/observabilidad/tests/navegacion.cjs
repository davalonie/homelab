const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const {URL:base,CHROME,FIN=1797184800}=process.env;
assert.match(base,/^http:\/\/127\.0\.0\.1:\d+$/);
(async()=>{
 const browser=await chromium.launch({executablePath:CHROME || undefined});
 try{
  const page=await browser.newPage({viewport:{width:1366,height:768},timezoneId:'Europe/Madrid'});
  const queries=[], errors=[];
  page.on('response',async r=>{
    if(r.url().includes('/api/ds/query')){
      if(!r.ok()) errors.push(r.status());
      queries.push(...r.request().postDataJSON().queries.map(x=>x.expr));
    }
  });
  const from=(FIN-21600)*1000, to=FIN*1000;
  async function open(key,extra=''){
    queries.length=0;
    await page.goto(base+'/d/homelab-'+key+'/vista?kiosk&from='+from+'&to='+to+extra,{waitUntil:'domcontentloaded'});
    await page.getByText('Resumen',{exact:true}).first().waitFor();
    await page.waitForTimeout(1400);
  }
  async function seguir(link, destino, vars){
    const href=await link.getAttribute('href');
    const url=new URL(href,base);
    assert.equal(url.searchParams.get('from'),String(from));
    assert.equal(url.searchParams.get('to'),String(to));
    for(const [k,v] of Object.entries(vars))assert.equal(url.searchParams.get('var-'+k),v);
    await link.click();
    await page.waitForURL('**/d/homelab-'+destino+'/**');
    await page.waitForTimeout(1000);
  }
  for(const name of ['proxy','docker']){
    await open('hosts');
    await seguir(page.getByRole('link',{name,exact:true}),'invitado',{invitado:name});
    await page.getByText(name==='docker'?'VM':'LXC',{exact:true}).first().waitFor();
    console.log('Invitado',name);
  }
  await open('debian','&var-proyecto=media&var-contenedor=media-sonarr-1&var-contenedor=media-jellyfin-1');
  const jellyfin='media-jellyfin-1';
  await page.locator('a[title="Analizar contenedor"]').first().waitFor();
  assert(queries.some(q=>q.includes('media-sonarr-1') && q.includes(jellyfin)));
  assert(queries.some(q=>q.includes('(media)')));
  await seguir(page.locator('a[title="Analizar contenedor"]').filter({hasText:jellyfin}).first(),'contenedor',{servidor:'vm.example.org:8085',contenedor:jellyfin});
  await page.getByText('Consumo · '+jellyfin,{exact:true}).waitFor();
  console.log('Grupo, multiselección y detalle de Docker');
  await open('energia','&var-tarifa=0.32&var-margen=25');
  const today=new URL(await page.getByRole('link',{name:'Hoy · UTC'}).getAttribute('href'),base);
  for(const [k,v] of Object.entries({from:'now/d',to:'now','var-tarifa':'0.32','var-margen':'25'}))assert.equal(today.searchParams.get(k),v);
  assert(queries.some(q=>q.includes('0.32')&&q.includes('25 / 100')));
  await page.getByText('Explorar',{exact:true}).click();
  await page.getByText('06 · Red',{exact:true}).first().waitFor();
  assert.deepEqual(errors,[]);
  console.log('Tarifa, margen, rango y navegación correctos');
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
