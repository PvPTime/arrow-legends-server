"""Same curve as mastery202.js, rounded up to a full expected hero match."""
ANCHORS = [(1,0),(5,1450),(10,6500),(20,27500),(30,63000),(40,112950),
           (50,177400),(75,401900),(100,716900),(200,2882050)]

def tri(n):
    return n*(n-1)//2

HERO_XP265=[0, 0, 450, 1350, 2700, 4500, 7286, 10629, 14529, 18986, 24000, 30000, 36600, 43800, 51600, 60000, 71647, 84071, 97271, 111247, 126000, 144000, 162900, 182700, 203400, 225000, 250000, 276000, 303000, 331000, 360000]
def hero_threshold(n):
    return HERO_XP265[n] if n<=30 else original_threshold(n)+297000

def original_threshold(n):
    hero=2882050+145*(tri(n)-tri(200))
    for (a,x),(b,y) in zip(ANCHORS,ANCHORS[1:]):
        if n>b: continue
        first={1:150,10:1450,20:2900,30:4350}.get(a)
        if first:
            num=(y-x-first*(b-a))*tri(n-a)
            den=tri(b-a)
            x+=first*(n-a)
        else:
            num=(y-x)*(tri(n)-tri(a))
            den=tri(b)-tri(a)
        hero=x+(2*num+den)//(2*den)
        break
    return hero

def threshold(n):
    return 750*((original_threshold(n)+74)//75)

def level(x):
    lo,hi=1,2
    while threshold(hi)<=x:hi*=2
    while hi-lo>1:
        mid=(lo+hi)//2
        if threshold(mid)<=x:lo=mid
        else:hi=mid
    return lo

def enabled(c):
    return c.execute("SELECT to_regclass('prestige203_cutover') IS NOT NULL").fetchone()[0] and bool(c.execute("SELECT 1 FROM prestige203_cutover").fetchone())

def credit(c,p,x):
    c.execute("""INSERT INTO prestige203 VALUES(%s,%s)
                 ON CONFLICT(player) DO UPDATE SET xp=prestige203.xp+excluded.xp""",(p,x))

def apply(c,p,stats):
    if enabled(c):
        row=c.execute('SELECT xp FROM prestige203 WHERE player=%s',(p,)).fetchone()
        stats['xp']=row[0] if row else 0
        stats['level']=level(stats['xp'])
        stats['prestige']=True
        old=c.execute('SELECT unlocked FROM prestige203_backup WHERE player=%s',(p,)).fetchone()
        for goal in stats['objectives']:
            if old and goal['id'] in old[0]:goal['xp']=0
    else:
        row=c.execute('SELECT reward_xp FROM arrow_royal182 WHERE player=%s',(p,)).fetchone()
        stats['xp']+=row[0] if row else 0
        stats['level']=1+stats['xp']//250
