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
 page.player_id=int(p)
 return page
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'),args=['--no-sandbox','--disable-gpu'])
 a=make(b,0)
 a.wait_for_selector('#rcXP183 .thunder203')
 def records():
  with psycopg.connect(os.environ['DATABASE_URL']) as db:
   return [db.execute('SELECT * FROM '+table+' WHERE player=%s',(a.player_id,)).fetchall() for table in ['prestige203','arrow_xp202','arrow_rank157','arrow_awards202','arrow_performance189']]
 before=records()
 a.evaluate('openAI110()')
 a.get_by_text('You + AI vs 2 AI',exact=True).click()
 sel=a.locator('#court189 select')
 assert sel.count()==6 and not a.locator('#court189 input').count()
 for i,x in enumerate([2,0,4,7,2,2]):sel.nth(i).select_option(index=x)
 assert a.locator('#court189 .crest204 strong').all_text_contents()==['1','30','30','30']
 a.locator('#court189').get_by_text('Start battle',exact=True).click()
 a.locator('#squad189').get_by_text('Ready',exact=True).click()
 a.wait_for_function('arenaPlaying && !roundWaiting151')
 assert a.locator('.card202 .crest204').evaluate_all('els=>els.map(e=>e.dataset.family)')==['sylvara','chronos','volt','phoenix']
 assert 'AI teammate' in a.locator('.card202').last.inner_text()
 a.evaluate('tapArrow(safe()[0].id)')
 a.wait_for_function('rankApplied187===1')
 a.locator('.previews202 svg').last.click()
 a.wait_for_selector('#zoom203 svg')
 a.locator('#zoom203 button').click()
 a.evaluate('arenaDC.close()')
 a.wait_for_timeout(2600)
 assert [1,1,False]==a.evaluate('[arenaDC?.readyState,rankApplied187,roundWaiting151]')
 a.evaluate("bad().slice(0,3).forEach(x=>tapArrow(x.id))")
 a.wait_for_function("document.querySelector('#notice').textContent.includes('Spectating')")
 a.wait_for_selector('#again203',timeout=120000)
 assert a.locator('#resultTitle').inner_text() in ('Team victory','Team loss')
 print('PASS AI finish after human defeat',a.locator('#resultTitle').inner_text())
 a.locator('#again203').click()
 a.locator('#squad189').get_by_text('Ready',exact=True).click()
 a.wait_for_function('!roundWaiting151 && lives===3 && !arenaDone')
 a.evaluate('arenaExit()')
 assert records()==before
 print('PASS single vote rematch and unchanged account XP, hero XP, ranked, awards and performance records')
 print('PASS mobile AI teammate setup, fixed levels, ready, live move, ally preview, reconnect, spectating and exit')
