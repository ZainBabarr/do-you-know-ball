"""Turns the inbound, screen and help clips into plays that work for any lineup."""
import sys,json,random,shutil
from simdef import *
from positions import pos16,norm
EV=np.round(np.arange(.3,1.551,.05),2);HP=[.27,.31,.35,.39,.43];SR=[.5,.58,.68];SPC=[(.28,.05),(.34,.28),(.39,.45)];DR=[.48,.54,.6,.66,.72];MP=[(.27,.02),(.31,.2),(.35,.35),(.39,.45),(.43,.5)]
r3=lambda v:round(float(v),3)
def zone(q):return 't' if is3(q) else 'r' if np.linalg.norm(q-HOOP)<8 else 'm'
def make(a):
    d,n=a
    try:return _make(d,n)
    except Exception:return None
def _make(d,n):
    k=d['kind'];I=[int(i) for i in d['ids']];o=d['order'];P=d['P'];at=[P[I.index(i)] for i in o]
    slot=lambda ids:(lambda s:[s.index(i) for i in ids])(sorted(ids,key=lambda i:pos16.get(norm(n[i][0]),{'G':.5,'F':2.5,'C':4}.get(str(n[i][2])[:1],2))))
    s=slot(o[:5])+slot(o[5:]);t=dict(id=f"{k[0]}{d['game'][-4:]}-{d['per']}-{int(d['gc'])}",t={'inbound':'in','screen':'scr','help':'help'}[k],q=d['per'],gc=round(d['gc'],1),sc=None if np.isnan(d['sc']) else round(d['sc'],1),s=list(d['score']),bonus=bool(d['bonus']),pts=int(d['y']),fz=d['fz'],slot=s,zn=[zone(q) for q in at[:5]],F=d['F'])
    if any(np.linalg.norm(at[i]-at[j])<3.2 for i in range(5) for j in range(i)):return None
    if k=='inbound':
        e=dict(d,held=2,pf={},bonus=int(d['bonus']));b=base(e,sk_);opts=[]
        for q in range(1,5):
            j=I.index(o[q]);x=f_pass(e,sk_,*b,j);X=pd.DataFrame([x]*len(EV));X['ev']=EV;f=[]
            if x['lane']<2:f.append('defender in the passing lane')
            elif x['vr']>6:f.append('cutting to the rim')
            elif x['L']>30:f.append('long pass')
            opts.append(dict(k='pass',p=q,z=t['zn'][q],v=[r3(v) for v in pred(M_['pass'],X)],d=round(float(x['rdd'])),f=f,x=int(x['lane']<2)))
        return dict(t,opts=opts)
    you=o.index(d['dh'] if k=='screen' else d['hd']);t['you']=you
    if k=='screen':
        S=o.index(d['scr']);t['scr']=S
        if s[0]>2 or s[S]<3:return None
        G={a:[] for a in('switch','stay','trap')}
        for h in HP:
            for z in SR:
                for p3,sh in SPC:
                    K=dict(p3={**{i:p3 for i in o[1:5]},d['h']:h},r3={**{i:sh for i in o[1:5]},d['h']:.35 if h>.3 else .12},rim={d['scr']:z},mid={});v=sim_screen(d,M_,K)
                    for a in G:G[a].append(r3(v[a]))
        return dict(t,opts=[dict(k='def',p=i+1,a=a,v=G[a]) for i,a in enumerate(G)])
    t['man']=o.index(d['man'])
    if s[0]>3:return None
    G={a:[] for a in('help','home')}
    for z in DR:
        for p3,sh in MP:
            v=sim_help(d,M_,dict(p3={d['man']:p3},r3={d['man']:sh},rim={d['h']:z},mid={}));[G[a].append(r3(v[a])) for a in G]
    return dict(t,opts=[dict(k='def',p=i+1,a=a,v=G[a]) for i,a in enumerate(G)])
if __name__=='__main__':
    from multiprocessing import Pool
    res=pickle.load(open('special_decisions.pkl','rb'));nm={r['gid']:r['names'] for r in res};pbp=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False);pbp['GAME_ID']=pbp.GAME_ID.str.zfill(10);ft=fouls.table(pbp,test_)
    good=lambda d:'F' in d and d['P'][d['off'],0].max()<46 and d['per']<=4 and not(d['per']==4 and d['gc']<35) and d['gc']>4 and (d['kind']=='inbound' or d['fz']>=36) and (np.isnan(d['sc']) or 3<d['sc']<=24)
    D={k:[d for r in res for d in r['dec'] if d['kind']==k and good(d)] for k in('inbound','screen','help')};rng=random.Random(5);J=[]
    for k,n in(('inbound',900),('help',9999)):
        rng.shuffle(D[k]);print(k,len(D[k]))
        for d in D[k][:n]:_,d['bonus']=fouls.state(ft,d);J.append((d,nm[d['game']]))
    with Pool(2) as p:R=[r for r in p.imap(make,J,chunksize=20) if r]
    pickle.dump(R,open('special.pkl','wb'));from collections import Counter;print(Counter(r['t'] for r in R))
