const { chromium } = require('playwright');
const fs = require('node:fs');
const { URL: base, CHROME, FIN=1797184800, OUT='docs/capturas' }=process.env;
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base)) throw Error('Se requiere Grafana de pruebas en loopback');
const sizes=[[1366,768],[1920,1080],[2560,1440],[390,844]];
(async()=>{
 const browser=await chromium.launch({executablePath:CHROME || undefined});
 try {
 const dashboards=await (await fetch(base+'/api/search?type=dash-db')).json();
 for (const [width,height] of sizes) {
  if(process.env.W && !process.env.W.split(',').includes(String(width))) continue;
  const page=await browser.newPage({viewport:{width,height},locale:'es-ES',timezoneId:'UTC',isMobile:width<500,hasTouch:width<500});
  await page.addInitScript(now=>{const Original=Date;window.Date=class extends Original{constructor(...a){super(...(a.length?a:[now]))}static now(){return now}}},Number(FIN)*1000);
  const errors=new Set();
  page.on('pageerror',e=>errors.add(e.message));
  page.on('console',m=>{if(m.type()==='error')errors.add(m.text().slice(0,200))});
  page.on('response',async r=>{
    if(r.status()>=400) errors.add(r.status()+' '+r.url().split('?')[0]);
    if(r.url().includes('/api/ds/query')) {
     try{ for(const data of Object.values((await r.json()).results)) if(data.error) errors.add(data.error); }catch{}
    }
  });
  for (const {uid,url} of dashboards) {
   if(process.argv.length>2 && !process.argv.slice(2).includes(uid))continue;
   if(uid.startsWith('antes-') && width!==1366)continue;
   errors.clear();
   const name=uid.replace('homelab-','');
   const file=OUT+'/'+name+'-'+width;
   fs.mkdirSync(OUT,{recursive:true});
   const target=base+url+'?from='+encodeURIComponent(process.env.FROM||'now-6h')+'&to=now&theme='+(process.env.THEME||'dark')+'&kiosk'+(process.env.ARGS||'');
   const start=Date.now();
   await page.goto(target,{waitUntil:'domcontentloaded'});
   await page.waitForSelector('[data-panelid], [data-testid^="data-testid Panel header"]',{timeout:30000});
   const initialMs=Date.now()-start;
   await page.waitForTimeout(1400);
   const report=async()=>page.evaluate(()=>({
    text:document.body.innerText.slice(0,12000),
    scroll:[...document.querySelectorAll('div,main')].filter(e=>e.scrollHeight>e.clientHeight+30 && e.clientHeight>200 && /auto|scroll/.test(getComputedStyle(e).overflowY)).map(e=>[e.className,e.scrollHeight,e.clientHeight]),
    clipped:[...document.querySelectorAll('h2,h3,[data-testid*="Panel title"]')].filter(e=>e.scrollWidth>e.clientWidth+3 && e.clientWidth).map(e=>e.innerText)
   }));
   const first=await report();
   await page.screenshot({path:file+'.png'});
   const clipped=new Set(first.clipped);
   const texts=new Set([first.text]);
   for(let j=0;j<36;j++){
    const moved=await page.evaluate(()=>{
     const el=document.scrollingElement.scrollHeight>innerHeight+30?document.scrollingElement:[...document.querySelectorAll('div,main')].find(e=>e.scrollHeight>e.clientHeight+30 && e.clientHeight>200 && /auto|scroll/.test(getComputedStyle(e).overflowY));
     if(!el)return false;
     const before=el.scrollTop;
     el.scrollTop+=el.clientHeight*.82;
     return el.scrollTop>before;
    });
    if(!moved)break;
    await page.waitForTimeout(420);
    const next=await report(); next.clipped.forEach(x=>clipped.add(x)); texts.add(next.text);
    if(process.env.EXTRA)await page.screenshot({path:process.env.EXTRA+'/'+name+'-'+width+'-'+j+'.png'});
   }
   console.log(JSON.stringify({name,width,initialMs,errors:[...errors],clipped:[...clipped],scroll:first.scroll,texts:[...texts]}));
   const locale=[...errors].some(e=>e==='404 '+base+'/public/plugins/prometheus/locales/es-ES/prometheus.json');
   const remaining=[...errors].filter(e=>!(locale && (e==='404 '+base+'/public/plugins/prometheus/locales/es-ES/prometheus.json'||e==='Failed to load resource: the server responded with a status of 404 (Not Found)')));
   if(remaining.length||clipped.size)process.exitCode=1;
  }
  await page.close();
 }
 } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
