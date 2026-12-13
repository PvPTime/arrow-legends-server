"""Use only with an empty disposable V202 test database."""
import os,secrets,psycopg
from pathlib import Path
from fastapi.testclient import TestClient
from main import app
import mastery202,prestige203
assert os.environ['DATABASE_URL'].endswith('/test203')
sql=Path('migrations/203_prestige.sql').read_text()
with TestClient(app) as client,psycopg.connect(os.environ['DATABASE_URL'],autocommit=True) as c:
    q=c.execute
    assert not prestige203.enabled(c)
    tokens=[secrets.token_hex(32) for _ in range(3)]
    def status(t,**kw):return client.post('/royal182',json=dict(token=t,**kw)).json()
    ids=[client.post('/account/guest',json=dict(token=t)).json()['player_id'] for t in tokens]
    for t in tokens:status(t)
    p=ids[0]
    q("UPDATE arrow_royal182 SET reward_xp=75,claims=ARRAY['first_win'] WHERE player=%s",(p,))
    q("UPDATE arrow_wallet157 SET gold=700,gems=80")
    q("UPDATE arrow_rank157 SET rating=1300,wins=15")
    q("INSERT INTO arrow_owned157 VALUES(%s,'royal_dawn')",(p,))
    for i in range(20):q("INSERT INTO arrow_matches(id,host,guest,winner) VALUES (%s,%s,%s,'host')",(str(i),p,ids[1]))
    mastery202.award(c,'Solo','old',p,2,True)
    def snapshot():return [q('SELECT * FROM '+table+' ORDER BY 1').fetchall() for table in ('arrow_xp202','arrow_rank157','arrow_matches','arrow_owned157','arrow_wallet157','arrow_royal182')]
    before=snapshot()
    assert [status(t)['xp'] for t in tokens]==[1075,400,0]
    q(sql)
    assert before==snapshot()
    assert sorted(q('SELECT xp,level FROM prestige203_backup').fetchall())==[(0,1),(400,2),(1075,5)]
    for t in tokens:
        d=status(t)
        assert (d['level'],d['xp'])==(1,0)
    mastery202.award(c,'Solo','old',p,2,True)
    assert status(tokens[0],action='claim',reward='first_win')['xp']==0
    assert status(tokens[0],action='claim',reward='weekly-'+str(q("SELECT date_trunc('week',now() at time zone 'UTC')::date").fetchone()[0]))['xp']==0
    mastery202.award(c,'Team','new',p,2,False)
    q(sql)
    assert status(tokens[0])['xp']==50
    assert mastery202.read([p])[0]['xp'][2]==150
    for level,n in zip([2,5,10,20,30,50,100],[20,200,870,3670,8400,23660,95590]):
        assert prestige203.threshold(level)==75*n
        assert prestige203.level(n*75-1)==level-1 and prestige203.level(n*75)==level
    steps=[prestige203.threshold(i+1)-prestige203.threshold(i) for i in range(1,2000)]
    assert all(b>a for a,b in zip(steps,steps[1:]))
    print('PASS backup, reset, repeat, historical claims, duplicate matches, preservation, 7 milestones and increasing steps')
