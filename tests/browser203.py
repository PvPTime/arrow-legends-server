import os,secrets,requests,psycopg
from playwright.sync_api import sync_playwright
from pathlib import Path
base='http://127.0.0.1:8765'
g=Path(os.environ['G']).resolve()
def make(b,i):
 t=secrets.token_hex(32)
 p=requests.post(base+'/account/guest',json=dict(token=t)).json()['player_id']
 with psycopg.connect(os.environ['DATABASE_URL']) as c:c.execute('UPDATE arrow_guest_accounts SET google_sub=%s WHERE player_id=%s',(t,p))
 page=b.new_page(viewport=dict(width=390 if i%2==0 else 1250,height=850))
 page.on('console',lambda m:print(m.text[:150]) if m.type=='error' else None)
 page.on('websocket',lambda w:print('ws',w.url))
 page.context.grant_permissions(['local-network-access'],origin=base)
 page.on('pageerror',lambda e:print('JS',e))
 page.on('response',lambda r:print(r.status,r.url) if r.status>=400 else None)
 page.add_init_script("localStorage.setItem('arrowLegendsGuestCredentialV1','"+t+"')")
 def route(r):
  path=r.request.url.split('?',1)[0].split('/',3)
  if path[2]!='127.0.0.1:8765':return r.abort()
  f=g/(path[3] or 'index.html')
  if f.resolve().is_relative_to(g) and f.is_file():
   if f.suffix=='.js':return r.fulfill(body=f.read_text().replace('https://arrow-legends-server.onrender.com',base).replace("api.replace('https','wss')","api.replace('http','ws')"),content_type='application/javascript')
   return r.fulfill(path=f)
  return r.continue_()
 page.route('**/*',route)
 page.set_default_timeout(5000)
 page.goto(base+'/')
 page.wait_for_timeout(450)
 return page
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'),args=['--no-sandbox','--disable-gpu'])
 a=make(b,0)
 z=make(b,1)
 for p in (a,z):
  p.wait_for_selector('#rcXP183 .thunder203')
  assert p.evaluate("getComputedStyle(document.querySelector('.thunder203')).backgroundImage.includes('/assets/thunder/0.webp')")
  if os.getenv('CAPTURE'):p.screenshot(path=os.environ['CAPTURE']+str(p.viewport_size['width'])+'.png')
  print('header',p.locator('#rcXP183').inner_text())
  assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
  assert p.evaluate("""async()=>{
   const m=mastery202,el=document.createElement('div');document.body.append(el);
   let i=0;
   for(const l of [1,5,10,20,30,40,50,75,100,150]){
    const img=new Image();img.src='assets/thunder/'+i+'.webp';await img.decode();
    if(img.width!==200||m.tier(l)!==i||l>1&&m.tier(l-1)!==i-1)return false;
    m.prestige(el,{player:'test',prestige:true,xp:m.accountThreshold(l)});
    if(el.querySelector('b').textContent!==String(l))return false;i++;
   }
   for(const l of [999,1000,12345]){
    m.prestige(el,{player:'test',prestige:true,xp:m.accountThreshold(l)+45});
    if(el.querySelector('b').textContent!==String(l))return false
   }
   const t=m.accountThreshold(10),need=m.accountThreshold(11)-t;
   for(const x of [0,1,10,500,999]){
    m.prestige(el,{player:'test',prestige:true,xp:t+Math.round(need*x/1000)});
    if(!el.innerText.includes((x/10).toFixed(1)+'%'))return false;
   }
   m.prestige(el,{player:'test',prestige:true,xp:t+need+20});
   const pass=el.getAnimations({subtree:true}).some(x=>x.effect.getTiming().duration===1400);
   el.remove();
   return pass&&m.info(1530,m.accountThreshold).got===30&&m.info(160).got===10&&
   [0,1,10,500,999].every(x=>m.pct({pct:x/10})===(x/10).toFixed(1)+'%')
  }""")
  p.emulate_media(reduced_motion='reduce')
  assert p.evaluate("document.querySelector('.thunder203').getAnimations({subtree:true}).length===0")
  p.emulate_media(reduced_motion='no-preference')
  if p==a:
   from PIL import Image
   import io
   last=''
   for colour in ('navy','orange'):
    p.locator('#royalOpen182').click()
    p.wait_for_selector('#court189 .thunder203')
    p.locator('#court189').get_by_text('Edit photo & name').click()
    f=io.BytesIO()
    Image.new('RGB',(250,250),colour).save(f,format='PNG')
    with p.expect_response(lambda r:r.url.endswith('/social') and 'avatar' in (r.request.post_data or '')) as response:
     p.locator('#legendSocial input[type=file]').set_input_files(dict(name='avatar.png',mimeType='image/png',buffer=f.getvalue()))
    assert response.value.ok
    p.reload()
    p.wait_for_selector('#rcHero183 img[src^="data:image/jpeg"]')
    now=p.locator('#rcHero183 img').get_attribute('src')
    assert now!=last
    last=now
   print('PASS upload, replace, reload and profile crystal')
  p.evaluate('openAI110()')
  p.get_by_text('Team Battle AI · 2v2',exact=True).click()
  p.locator('#court189 select').first.select_option('2')
 a.get_by_text('Create party',exact=True).click()
 a.wait_for_function("document.querySelector('#court189').innerText.includes('Invite a teammate')")
 code=a.locator('#court189 p').inner_text().split(' · ')[1]
 z.locator('#court189 input').fill(code)
 z.get_by_text('Join party',exact=True).click()
 for p in (a,z):
  p.locator('#squad189').get_by_text('Ready',exact=True).click()
 for p in (a,z):
  p.wait_for_function('arenaPlaying && !roundWaiting151')
  assert p.evaluate("document.querySelectorAll('.card202').length===4")
  assert p.evaluate("document.querySelector('#board').getBoundingClientRect().height>50")
  p.evaluate('tapArrow(safe()[0].id)')
  p.wait_for_function('rankApplied187===1')
  p.locator('.previews202 svg').first.click()
  p.wait_for_selector('#zoom203 svg')
  p.locator('#zoom203 button').click()
 assert a.evaluate('arenaPuzzle.paths')==z.evaluate('arenaPuzzle.paths')
 a.evaluate('arenaDC.close()')
 a.wait_for_timeout(2600)
 assert [1,1,False]==a.evaluate('[arenaDC?.readyState,rankApplied187,roundWaiting151]')
 for p in (a,z):
  p.evaluate("bad().slice(0,3).forEach(x=>tapArrow(x.id))")
  p.wait_for_function('lives===0')
  if p==a:
   p.wait_for_function("document.querySelector('#notice').textContent.includes('Spectating')")
 for p in (a,z):
  p.wait_for_selector('#again203')
  assert p.locator('#resultTitle').inner_text()=='Team loss'
  p.locator('#again203').click()
 for p in (a,z):
  p.locator('#squad189').get_by_text('Ready',exact=True).click()
 for p in (a,z):p.wait_for_function('!roundWaiting151 && lives===3 && !arenaDone')
 print('PASS spectating, identical loss, two votes, team rematch')
 a.evaluate('arenaExit()')
 print('PASS desktop/mobile, tiers, numbers, animations, reduced motion, 2 clients, ready, live moves, previews and reconnect')
