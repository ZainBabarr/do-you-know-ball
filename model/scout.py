"""Scouts every clip the way a coach would: names the action, says what the defense gave up for each option,
and drops clips with no recognisable action. An option with no visible basketball reason gets no "w",
and the page never uses a play whose best option has none."""
import json,glob,sys,pickle,re,datetime
import numpy as np
from collections import Counter,defaultdict
from scipy.optimize import linear_sum_assignment
HOOP=np.array([25,5.25]);FPS=12.5;N=np.linalg.norm
def three(q):return N(q-HOOP)>23.6 or (abs(q[0]-25)>=21.9 and q[1]<14.2)
def spot(q):
    R=N(q-HOOP);dx=abs(q[0]-25)
    if three(q):return 'in the corner' if q[1]<15 else 'at the top' if dx<9 else 'on the wing'
    if R<6.5:return 'at the rim'
    if R<12:return 'on the block' if dx>5 and q[1]<13 else 'in the paint'
    if dx<9 and 15<q[1]<23:return 'at the free throw line'
    return 'on the baseline' if q[1]<11 else 'in the midrange'
def seg(p,a,b):
    u=b-a;t=np.clip(np.dot(p-a,u)/max(np.dot(u,u),1e-6),0,1);return N(p-a-t*u),t
class Clip:
    def __init__(s,p):
        F=np.array(p['F'],float)/10;s.p=p;s.fz=p['fz'];s.X=F[:,2:22].reshape(len(F),10,2);s.B=F[:,:2];s.z=F[:,22];s.T=s.X[:s.fz+1];k=min(4,s.fz)
        s.P=s.X[s.fz];s.V=(s.X[s.fz]-s.X[s.fz-k])*FPS/k;s.R=N(s.P-HOOP,axis=1)
        a=max(0,s.fz-31);C=np.zeros((5,5))
        for i in range(5):
            g=s.T[a:,i]+(HOOP-s.T[a:,i])*np.minimum(1,2.5/np.maximum(N(s.T[a:,i]-HOOP,axis=1),1))[:,None]
            for j in range(5):C[i,j]=N(s.T[a:,5+j]-g,axis=1).mean()
        r,c=linear_sum_assignment(C);s.m={int(i):int(j)+5 for i,j in zip(r,c)}
        # who has the ball, frame by frame
        h=[];cur=None
        for t in range(s.fz+1):
            d=N(s.T[t,:5]-s.B[t],axis=1);i=int(d.argmin())
            if d[i]<3 and s.z[t]<9:cur=i
            h.append(cur)
        s.h=h;t=s.fz
        while t>0 and h[t-1] in(0,None):t-=1
        s.got=t if t>0 else 0;s.prev=h[t-1] if t>0 else None;s.held=(s.fz-s.got)/FPS
        s.toward=lambda i:float(np.dot(s.V[i],(HOOP-s.P[i])/max(s.R[i],1)))
        # ball screen: a teammate standing in the way of the ball handler's defender
        s.scr=None;s.scrt=None;g=s.m[0]
        for j in range(1,5):
            n=0
            for t in range(max(1,s.fz-34),s.fz+1):
                sp=N(s.T[t,j]-s.T[t-1,j])*FPS
                if h[t]==0 and N(s.T[t,j]-s.T[t,g])<3.8 and N(s.T[t,j]-s.T[t,0])<7.5 and sp<7 and N(s.T[t,j]-HOOP)>12:n+=1;last=t
            if n>=4 and (s.scrt is None or last>s.scrt):s.scr=j;s.scrt=last
def bad_tracking(c):
    sp=N(np.diff(c.T,axis=0),axis=2)*FPS
    return (sp>34).any() or N(c.B[c.fz]-c.P[0])>4.5 or N(c.T[-1,:5]-c.T[0,:5],axis=1).mean()<4
def action(c):
    p=c.p;P,R=c.P,c.R
    if p.get('t')=='in':return 'Baseline inbound' if P[0][1]<1.5 and 2<P[0][0]<48 else 'Sideline inbound'
    if p.get('t')=='help':return 'Help defense'
    if c.scr is not None:
        j=c.scr;d0=N(c.T[c.scrt,j]-HOOP)
        if three(P[j]) and c.fz-c.scrt>3 and c.toward(j)<4:return 'Pick-and-pop'
        return 'Pick-and-roll'
    if c.prev is not None and c.held<2.2:
        t=c.got-1;q=c.T[t,c.prev];back=c.T[max(0,t-14),c.prev];closer=N(back-HOOP)-N(q-HOOP)
        if N(c.T[c.got,0]-c.T[c.got,c.prev])<5 and R[0]>14:return 'Handoff'
        if N(q-HOOP)<17 and closer>4 and R[0]>15:return 'Drive and kick'
        if N(q-HOOP)<15 and c.R[0]>15:return 'Kick-out from the post'
    sp=N(c.V[0])
    far=N(c.T[max(0,c.fz-16):,0]-P[0],axis=1).max();deep=c.T[:,0,1].max()>37
    if 4<R[0]<16 and c.held>1.2 and far<7 and N(P[0]-P[c.m[0]])<6:return 'Post-up'
    if c.toward(0)>7 and R[0]<25 or R[0]<14 and far>8:return 'Drive'
    if p['sc']<=6:return 'Late clock'
    if p['sc']>=17 and deep and c.held>.6:return 'Early offense'
    if c.prev is not None and c.held<1.5 and three(P[0]):return 'Ball swing'
    if c.held>2.2 and p['sc']<17 and N(P[0]-P[c.m[0]])<8 and R[0]<30 and far<14 and min(N(P[j]-P[0]) for j in range(1,5))>11:return 'Isolation'
    return None
def why(c,o):
    """(good, bad): what the defense gave up, or what makes it a poor choice. {n} is a player by number."""
    P,R,V,m=c.P,c.R,c.V,c.m;k=o['k'];D=range(5,10);p=c.p;late=p['sc']<5
    between=lambda q,skip=():[d for d in D if d not in skip and seg(P[d],q,HOOP)[0]<3.6 and R[d]<N(q-HOOP)-.5]
    near=lambda q:min(D,key=lambda d:N(P[d]-q))
    if k=='pass':
        r=o['p'];q=P[r];g=m[r];nd=near(q);dm=N(P[nd]-q);dg=N(P[g]-q);sp=spot(q);lane=[(seg(P[d],c.B[c.fz],q)[0],d) for d in D if .12<seg(P[d],c.B[c.fz],q)[1]<.92]
        block=min(lane) if lane else (9,None);front=between(q)
        bad=f'{{{block[1]}}} is sitting in that passing lane.' if block[0]<2 else 'The passing lane is covered.' if o['x'] and dm>=4 else f'{{{nd}}} is right on him.' if dm<4 else f"{{{r}}} is too far out to hurt them." if three(q) and R[r]>27.5 else f'{{{front[0]}}} is between him and the rim.' if R[r]<16 and front else None
        good=None
        if block[0]<1.6 or o['x'] or R[r]>29:return None,bad
        rolled=c.scr==r
        if R[r]<17 and c.toward(r)>5 and not front:good=f"{{{r}}} set the screen and rolled. Nobody's between him and the rim." if rolled else f"{{{r}}} is cutting with {{{g}}} behind him. Nobody's between him and the rim." if R[g]>R[r]-1 and dg<12 else f"{{{r}}} is cutting and nobody picked him up."
        elif R[r]<7 and dm>=4:good=f'{{{r}}} is alone at the rim.'
        elif dm>=5.5 and not(three(q)==False and R[r]>14 and dm<7):
            ball=N(P[g]-P[0])
            if rolled and three(q) and ball<9:good=f'{{{r}}} set the screen and popped. {{{g}}} stayed with the ball.'
            elif ball<7.5 and dg>7:good=f'{{{g}}} went to the ball, so {{{r}}} is open {sp}.'
            elif R[g]<15 and dg>7.5 and three(q):good=f'{{{g}}} sank into the paint, so {{{r}}} is open {sp}.'
            elif dm>=6.5 and (three(q) or sp=='at the free throw line' or R[r]<12):good=f'Nobody is within {int(dm)} feet of {{{r}}} {sp}.'
        if p.get('t')=='in' and not good:
            sep={i:min(N(P[d]-P[i]) for d in D) for i in range(1,5)};oth=max(v for i,v in sep.items() if i!=r)
            if dm>=3.5 and dm-oth>=1.2:good=f'{{{r}}} has the most space of anyone, and the passing lane is clear.'
            elif c.toward(r)>6 and R[g]>R[r]-1 and dm>=3:good=f'{{{r}}} has a step on {{{g}}} going to the rim.'
        return good,bad
    g=near(P[0]);dm=N(P[g]-P[0]);clos=float(np.dot(V[g]-V[0],(P[0]-P[g])/max(dm,1)))
    if k=='shot':
        bad=f'{{{g}}} is right there to contest.' if dm<4.5 else "That's too deep." if R[0]>27 else None
        if R[0]>28:return None,bad
        if R[0]<6:return ('You\'re at the rim with no one in the way.' if not between(P[0]) else None),bad
        if c.scr is not None and dm>=4.5 and three(P[0]):return f"The screen took {{{m[0]}}} out of it. You have room to shoot.",bad
        if dm>=6:return f'Nobody is within {int(dm)} feet of you.',bad
        if late and dm>=4:return 'The clock is almost out and you have room.',bad
        if dm>=5 and c.held<1.2:return f"You're set, and {{{g}}} is late getting out to you.",bad
        return None,bad
    if k=='drive':
        fr=between(P[0]);rim=[d for d in D if R[d]<8];bad=f'{{{min(rim,key=lambda d:R[d])}}} is waiting at the rim.' if rim else f'{len(fr)} defenders are in your way.' if len(fr)>1 else None
        if R[0]>29:return None,bad
        if not fr:return (f"You're past {{{g}}} and nobody's in front of you." if R[g]>R[0]-1 else "Nobody's in front of you."),bad
        if len(fr)==1:
            d=fr[0]
            if d==g and clos>7 and dm<12:return f'{{{d}}} is flying out at you. Go by him.',bad
            if not rim:return f"Only {{{d}}} is in front of you, and nobody's home at the rim.",bad
            if d!=g and R[g]>R[0]-1:return f"You're past {{{g}}}. Only {{{d}}} is left.",bad
        return None,bad
def help_why(c,o):
    p=c.p;y,man=p['you'],p['man'];P=c.P;on=c.m[0] if c.m[0]!=y else min((d for d in range(5,10) if d!=y),key=lambda d:N(P[d]-P[0]))
    beat=c.R[on]>c.R[0]-1
    a=f"{{0}} is past {{{on}}}." if beat else f'{{{on}}} is still in front of {{0}}.'
    return a,f'{{{man}}} is {int(round(N(P[man]-P[y])))} feet from you, {spot(P[man])}.',beat
def scout(p):
    c=Clip(p)
    if p.get('t') is None and bad_tracking(c):return None,'tracking or nobody moving'
    a=action(c)
    if a is None:return None,'no clear action'
    q={**p,'n':a};q['opts']=[]
    if p.get('t')=='help':
        x,y_,beat=help_why(c,None);q['hw']=[x,y_];q['beat']=int(beat);q['opts']=p['opts'];return q,a
    for o in p['opts']:
        g,b=why(c,o);o={**o};o.pop('w',None);o.pop('b',None)
        if g:o['w']=g
        if b:o['b']=b
        q['opts'].append(o)
    if not any('w' in o for o in q['opts']):return None,'no visible reason for any option'
    return q,a
def games():
    """game id -> (away, home, date), from the play-by-play and the dates in the tracking file names"""
    import pandas as pd
    b=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False);b['GAME_ID']=b.GAME_ID.str.zfill(10)
    t=b[b.PLAYER1_TEAM_ABBREVIATION.notna()];g={}
    hm=t[t.HOMEDESCRIPTION.notna()&t.VISITORDESCRIPTION.isna()].groupby('GAME_ID').PLAYER1_TEAM_ABBREVIATION.agg(lambda x:x.mode()[0]);aw=t[t.VISITORDESCRIPTION.notna()&t.HOMEDESCRIPTION.isna()].groupby('GAME_ID').PLAYER1_TEAM_ABBREVIATION.agg(lambda x:x.mode()[0])
    fs=glob.glob('games/*.7z');D=defaultdict(list)
    for f in fs:
        m=re.search(r'(\d\d)\.(\d\d)\.(\d{4})\.(\w{3})\.at\.(\w{3})',f)
        if m:D[m[4],m[5]].append(datetime.date(int(m[3]),int(m[1]),int(m[2])))
    G=defaultdict(list)
    for i in hm.index:
        if i in aw.index:G[aw[i],hm[i]].append(i)
    sure={};rest=[]
    for k,v in G.items():
        d=sorted(D.get(k,[]));v=sorted(v)
        if len(d)==len(v):sure.update(zip(v,d))
        elif d:rest.append((k,v,d))
    xs=sorted(sure);xn=np.array([int(x) for x in xs]);yn=np.array([sure[x].toordinal() for x in xs]);miss=[]
    for k,v,d in rest:
        for i in v:
            e=float(np.median(yn[np.argsort(abs(xn-int(i)))[:9]]));b_=min(d,key=lambda q:abs(q.toordinal()-e))
            if abs(b_.toordinal()-e)<9:sure[i]=b_
    out={i:(aw[i],hm[i],sure.get(i)) for i in hm.index if i in aw.index};res=np.array([abs(sure[x].toordinal()-np.median(yn[np.argsort(abs(xn-int(x)))[:9]])) for x in xs]);print('dates',len(sure),'median off neighbours',np.median(res),'max',res.max());return out
NICK=dict(ATL='Hawks',BOS='Celtics',BKN='Nets',CHA='Hornets',CHI='Bulls',CLE='Cavaliers',DAL='Mavericks',DEN='Nuggets',DET='Pistons',GSW='Warriors',HOU='Rockets',IND='Pacers',LAC='Clippers',LAL='Lakers',MEM='Grizzlies',MIA='Heat',MIL='Bucks',MIN='Timberwolves',NOP='Pelicans',NYK='Knicks',OKC='Thunder',ORL='Magic',PHI='76ers',PHX='Suns',POR='Trail Blazers',SAC='Kings',SAS='Spurs',TOR='Raptors',UTA='Jazz',WAS='Wizards')
def source():
    """play id -> the real player with the ball and his game"""
    G=games();names={};who={}
    for f in('decisions.pkl',):
        for r in pickle.load(open(f,'rb')):
            names[r['gid']]=r['names']
            for d in r['dec']:who[f"{r['gid'][-4:]}-{d['per']}-{int(d['gc'])}"]=(r['gid'],int(d['h']))
    for r in pickle.load(open('special_decisions.pkl','rb')):
        names.setdefault(r['gid'],r['names'])
        for d in r['dec']:
            if 'order' in d:who[f"{d['kind'][0]}{d['game'][-4:]}-{d['per']}-{int(d['gc'])}"]=(r['gid'],int(d['order'][0]))
    def get(i):
        if i not in who:return None
        g,h=who[i];a,b,d=G.get(g,(None,None,None))
        if not a or not d or h not in names[g] or a not in NICK or b not in NICK:return None
        return f"{names[g][h][0]}, {NICK[a]} at {NICK[b]}, {d.strftime('%b')} {d.day}, {d.year}"
    return get
if __name__=='__main__':
    B=[p for f in sorted(glob.glob('../bank/*.json')) for p in json.load(open(f))];S=[p for f in sorted(glob.glob('../special/*.json')) for p in json.load(open(f))]
    src=source()
    for nm,Q in(('bank',B),('special',S)):
        R=[scout(p) for p in Q];K=[r[0] for r in R if r[0]];[k.__setitem__('src',src(k['id'])) for k in K];print('with a source',sum(bool(k['src']) for k in K));print([k['src'] for k in K[:6]]);print(nm,len(Q),'kept',len(K));print(Counter(r[1] for r in R).most_common());print('options with a reason',np.mean([np.mean(['w' in o for o in p['opts']]) for p in K]).round(2));json.dump(K,open(f'sc_{nm}.json','w'))
        print(Counter(re.sub(r'\{\d\}','X',re.sub(r'\d+ feet','N feet',o['w'])) for p in K for o in p['opts'] if 'w' in o).most_common(30))

    import random
    B=json.load(open('sc_bank.json'));S=json.load(open('sc_special.json'));r=random.Random(11);r.shuffle(B);r.shuffle(S);S.sort(key=lambda p:p['n'])
    B=[p for p in B if p['src']];S=[p for p in S if p['src']];O='..'
    for d,K,n in(('bank',B,47),('special',S,8)):
        for k in range(n):json.dump(K[k::n],open(f'{O}/{d}/{k+1}.json','w'),separators=(',',':'),ensure_ascii=False)
        print(d,len(K))
