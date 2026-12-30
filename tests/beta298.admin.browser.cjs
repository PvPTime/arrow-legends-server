const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path'),assert=require('assert');
(async()=>{
 let row={player:'12',username:'Beta tester',email:'tester@example.com',device:'Samsung',status:'pending',registered_at:'2026-12-29T10:00:00Z',feedback:'Test feedback'};
 const server=http.createServer((q,r)=>{
  const p=new URL(q.url,'http://localhost').pathname;
  if(p==='/admin/api/session2781'){r.setHeader('content-type','application/json');return r.end(JSON.stringify({player:'6'}))}
  if(p==='/admin/api/beta298'){r.setHeader('content-type','application/json');return r.end(JSON.stringify({rows:row?[row]:[]}))}
  if(p==='/admin/api/beta298/csv'){r.setHeader('content-type','text/csv');r.setHeader('Content-Disposition','attachment; filename=HOTEM_Beta_Testers.csv');return r.end(row?.status==='approved'?row.email+'\r\n':'')}
  if(p==='/admin/api/beta298/reward299'){let b='';q.on('data',x=>b+=x);q.on('end',()=>{const body=JSON.parse(b);assert(body.genuine_participation);assert.equal(body.player,row.player);row.reward_granted_at='2026-12-30T00:00:00Z';r.setHeader('content-type','application/json');r.end('{"granted":true}')});return}
  if(p==='/admin/api/beta298/manage'){let b='';q.on('data',x=>b+=x);q.on('end',()=>{const body=JSON.parse(b);assert.equal(body.player,row.player);if(body.action==='delete')row=null;else row.status=body.action;r.setHeader('content-type','application/json');r.end('{"ok":true}')});return}
  const f=p==='/admin'?path.join(__dirname,'../admin187/index.html'):path.join(__dirname,'../admin187',path.basename(p));try{r.setHeader('content-type',f.endsWith('.js')?'text/javascript':f.endsWith('.css')?'text/css':'text/html');r.end(fs.readFileSync(f))}catch{r.statusCode=404;r.end()}
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));let browser;
 try{
  browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--no-sandbox']});const page=await browser.newPage({viewport:{width:400,height:850},acceptDownloads:true});
  await page.goto('http://127.0.0.1:'+server.address().port+'/admin#beta-testers');
  await page.getByRole('heading',{name:'Player #12 · Beta tester'}).waitFor();
  assert(await page.getByText('tester@example.com',{exact:true}).isVisible());
  await page.getByLabel('Status for player 12').selectOption('approved');
  await page.getByRole('button',{name:'Save status'}).click();await page.getByRole('link',{name:'Compose invitation email'}).waitFor();
  assert.equal(row.status,'approved');assert((await page.getByRole('link',{name:'Compose invitation email'}).getAttribute('href')).includes('play.google.com%2Fapps%2Ftesting'));
  const [download]=await Promise.all([page.waitForEvent('download'),page.getByRole('link',{name:'Export Google Play email CSV'}).click()]);assert.equal(download.suggestedFilename(),'HOTEM_Beta_Testers.csv');assert.equal(fs.readFileSync(await download.path(),'utf8'),'tester@example.com\r\n');
  await page.getByRole('button',{name:'Award Founding Tester pack'}).click();await page.getByRole('button',{name:'Award reward pack',exact:true}).click();await page.getByText(/Founding Tester pack awarded/).waitFor();assert(!await page.getByRole('button',{name:'Award Founding Tester pack'}).count());
  await page.getByLabel('Search beta applications').fill('none');assert(await page.getByText('No matching beta applications.').isVisible());await page.getByLabel('Search beta applications').fill('');
  await page.getByRole('button',{name:'Delete registration'}).click();await page.getByRole('button',{name:'Confirm',exact:true}).click();await page.getByText('No matching beta applications.').waitFor();assert.equal(row,null);
  console.log('PASS: Admin status, filters, email composition, CSV export, deletion (mock API).');
 }finally{if(browser)await browser.close();server.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
