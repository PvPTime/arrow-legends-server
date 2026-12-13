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
 a.locator('#royalOpen182').click()
 a.locator('#court189').get_by_text('Edit photo & name').click()
 import io
 from PIL import Image
 f=io.BytesIO()
 Image.new('RGB',(250,250),'navy').save(f,format='PNG')
 a.locator('#legendSocial input[type=file]').set_input_files(dict(name='avatar.png',mimeType='image/png',buffer=f.getvalue()))
 a.wait_for_selector('#legendSocial img')
 a.evaluate("document.querySelector('#legendSocial').close()")
 a.reload()
 a.wait_for_timeout(600)
 a.locator('#royalOpen182').click()
 a.wait_for_selector('#court189 img[src^="data:image/jpeg"]')
 print('PASS avatar')
 a.wait_for_timeout(500)
 print(a.locator('#court189').inner_text()[:550])

 a.locator('#court189').get_by_text('Hero Intelligence Centre').click()
 a.locator('#court189').get_by_text('Back',exact=True).click()
 a.locator('#court189 header button').click()
 a.locator('#modeScreen strong',has_text='Leaderboard').first.click()
 a.locator('#court189').get_by_text('Team Ranked',exact=True).click()
 print(a.locator('#court189').inner_text()[:200])
 a.locator('#court189 header button').click()
 pages=[a]+[make(b,i) for i in range(1,4)]
 for p in pages:
  p.locator('#modeScreen strong',has_text='Team Ranked').click()
  p.locator('#court189').get_by_text('Random teammate').click()
 a.wait_for_timeout(700)
 for p in pages:print(p.evaluate("[arenaDC?.url,arenaPlaying,document.querySelector('#court189').innerText.slice(0,100)]"))
 for p in pages:
  p.wait_for_selector("#rankCards202 .card202")
  assert p.locator("#rankCards202 .card202").count()==4
  print(p.evaluate("[innerHeight,...[...document.querySelectorAll('#rankCards202,#board,#notice+.toolbar,#squad189')].map(e=>[e.id,e.getBoundingClientRect().y,e.getBoundingClientRect().bottom])]"))
 for p in pages:p.locator('#squad189 button').first.click()
 for p in pages:
  p.wait_for_function('arenaPlaying && !roundWaiting151')
  p.evaluate('tapArrow(safe()[0].id)')
  p.wait_for_function('rankApplied187===1')
  print(p.evaluate('[arrows.filter(a=>a.alive).length,rankApplied187]'))
 a.wait_for_function('arenaOpponent && arenaOpponent.left<230')

 print('PASS live opponent')
 a.evaluate('arenaDC.close()')
 a.wait_for_timeout(2600)
 assert [1,1,False]==a.evaluate('[arenaDC?.readyState,rankApplied187,roundWaiting151]')
 a.evaluate('arenaExit()')
 pages[-1].wait_for_timeout(800)
 assert pages[-1].locator('#resultTitle').inner_text()=='Player left'
 print('PASS reconnect and leave')

 a.evaluate('arenaExit()')
 a.evaluate("openAI110(); $('ai110Hero').value=0;$('ai110Difficulty').value=2;startAI110()")
 a.locator('#ready120').click()
 print(a.evaluate('arrows.length'))
 a.evaluate("""async()=>{useSkill(2);while(!won&&safe().length){tapArrow(safe()[0].id);await new Promise(r=>setTimeout(r,105))}}""")
 a.wait_for_timeout(2400)
 print(a.evaluate('[won,arenaDone,arrows.filter(a=>a.alive).length]'))
 with psycopg.connect(os.environ['DATABASE_URL']) as c:
  result=c.execute("SELECT won,stats FROM arrow_performance189 WHERE mode='Battle AI' ORDER BY played DESC LIMIT 1").fetchone()
  assert result and result[0] and result[1]['released']==80 and result[1]['casts']==1,result
  assert c.execute('SELECT count(*) FROM arrow_xp202').fetchone()[0]==0
  print('PASS Battle AI replay, no XP for AI or forfeited matches')
 a.evaluate('arenaExit()')
 # Synthetic account records exist only in this disposable database.
 from psycopg.types.json import Jsonb
 from hashlib import sha256
 key=a.evaluate("localStorage.getItem('arrowLegendsGuestCredentialV1')")
 with psycopg.connect(os.environ['DATABASE_URL']) as c:
  owner=c.execute('SELECT player_id FROM arrow_guest_accounts WHERE credential_hash=%s',(sha256(key.encode()).hexdigest(),)).fetchone()[0]
  for i in range(101):
   stats=dict(components=[0]*6 if i==0 else [100,90,80,70,60,50],seconds=80)
   c.execute("INSERT INTO arrow_performance189(player,mode,id,hero,won,stats) VALUES(%s,'Solo',%s,5,true,%s)",(owner,str(i).zfill(4),Jsonb(stats)))
 a.evaluate('command189()')
 a.locator('#court189').get_by_text('Hero Intelligence Centre').click()
 a.wait_for_selector('#court189 svg')
 assert '81.5 · Elite Strategist · High confidence' in a.locator('#court189').inner_text(),a.locator('#court189').inner_text()[:400]
 print('PASS latest 100, weighted score and chart')
