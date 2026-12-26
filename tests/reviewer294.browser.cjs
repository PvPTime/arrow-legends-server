// Local, mocked-admin mobile UI test. Never contacts the production server.
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'../admin187');
(async()=>{
 let rotations=0,created=0;
 const server=http.createServer((q,r)=>{
  const req=new URL(q.url,'http://localhost'),p=req.pathname;
  if(p.startsWith('/admin/api/')){
    const send=data=>{r.setHeader('Content-Type','application/json');r.end(JSON.stringify(data));};
    if(p.endsWith('/session2781'))return send({player:'6'});
    if(p.endsWith('/players')){
      const rows=[['6','Owner',true,275,99,null,null,null,null],['86',null,false,0,0,'hotemtest','test@example.com',false,false],['89',null,false,0,0,'google_reviewer',null,true,false],['90',null,false,0,0,null,null,null,null]];
      const filter=req.searchParams.get('q')||'';return send(rows.filter(row=>!filter||[row[0],row[5],row[6]].some(v=>v?.includes(filter))));
    }
    if(p.endsWith('/hotem291'))return send([{username:'google_reviewer',player_id:'89',reviewer:true,disabled:false}]);
    if(p.endsWith('/hotem291/manage')||p.endsWith('/hotem291/reviewer')){
      let data='';q.on('data',x=>data+=x);q.on('end',()=>{
        const b=JSON.parse(data);
        if(p.endsWith('/manage')){assert.equal(b.player_id,'89');assert.equal(b.action,'rotate_reviewer');rotations++;send({password:'Ab23xY7'});}
        else{created++;send({password:'Cd45rZ8',player_id:'90',username:b.username});}
      });return;
    }
    return send({});
  }
  try{
    const f=p==='/admin'?path.join(root,'index.html'):path.join(root,path.basename(p));
    r.setHeader('Content-Type',p.endsWith('.js')?'text/javascript':p.endsWith('.css')?'text/css':'text/html');r.end(fs.readFileSync(f));
  }catch{r.statusCode=404;r.end();}
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));let browser;
 try{
  browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',args:['--no-sandbox']});
  const context=await browser.newContext({viewport:{width:400,height:850},isMobile:true,hasTouch:true,permissions:['clipboard-read','clipboard-write']});
  const page=await context.newPage();
  await page.addInitScript(()=>sessionStorage.setItem('hotemAdminNavigation260','HOTEM accounts'));
  await page.goto('http://127.0.0.1:'+server.address().port+'/admin');
  const generate=page.getByRole('button',{name:'Generate new password'});
  await generate.click();await page.locator('#royalDialog293').getByRole('button',{name:'Cancel'}).click();assert.equal(rotations,0);
  await generate.click();await page.locator('#royalDialog293 [data-accept]').click();
  const popup=page.locator('#reviewerPassword294');
  await popup.getByRole('heading',{name:'Reviewer password ready'}).waitFor();
  assert.equal(await popup.getByLabel('New password').inputValue(),'Ab23xY7');
  assert.equal(await popup.getByLabel('Username').inputValue(),'google_reviewer');
  await popup.getByRole('button',{name:'Copy password',exact:true}).click();await popup.getByText('Copied to clipboard.').waitFor();
  assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),'Ab23xY7');
  await popup.getByRole('button',{name:'Copy sign-in details'}).click();
  await page.waitForFunction(async()=> (await navigator.clipboard.readText()).includes('Username: google_reviewer'));
  await popup.getByRole('button',{name:'Done — clear password'}).click();await popup.waitFor({state:'detached'});
  assert.equal(rotations,1);
  await page.getByLabel('Username',{exact:true}).fill('new_review');
  await page.getByRole('button',{name:'Create Play reviewer'}).click();
  await popup.getByRole('heading',{name:'Reviewer password ready'}).waitFor();
  assert.equal(await popup.getByLabel('New password').inputValue(),'Cd45rZ8');
  await popup.getByRole('button',{name:'Done — clear password'}).click();await popup.waitFor({state:'detached'});
  assert.equal(created,1);
  await page.getByRole('button',{name:'Player accounts',exact:true}).click();
  await page.getByRole('heading',{name:'google_reviewer · Player #89'}).waitFor();
  await page.getByText('Google Play reviewer · 0 Gold · 0 Gems').waitFor();
  await page.getByText('HOTEM account · 0 Gold · 0 Gems').waitFor();
  const search=page.getByRole('searchbox');await search.fill('test@example.com');
  await page.getByRole('button',{name:'Search',exact:true}).click();
  await page.getByRole('heading',{name:'hotemtest · Player #86'}).waitFor();
  assert.equal(await page.getByRole('heading',{name:'google_reviewer · Player #89'}).count(),0);
  console.log('Reviewer confirmation, cancellation, copy controls, secret removal and creation passed.');
 }finally{if(browser)await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
