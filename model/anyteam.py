"""Builds rosters.json (starting fives since 1979-80) and bank/ (plays valued for any shooter)."""
import sys,json,pickle,re,unicodedata
from collections import defaultdict
from plays import *
def load_decisions(): return pickle.load(open('decisions.pkl','rb'))
OUT=sys.argv[1] if len(sys.argv)>1 else '..'
H=sys.argv[2] if len(sys.argv)>2 else 'history'
norm=lambda s:re.sub(r'[^a-z ]','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()).strip()
SUF={'jr.','jr','sr.','ii','iii','iv','v'}
def last(n):
    w=n.split();
    while len(w)>2 and w[-1].lower() in SUF:w=w[:-1]
    return ' '.join(w[1:]) or w[0]
T=pd.read_csv(f'{H}/Player Totals.csv');S=pd.read_csv(f'{H}/Player Shooting.csv');A=pd.read_csv(f'{H}/Team Abbrev.csv')
T=T[(T.lg=='NBA')&(T.season>=1980)&~T.team.str.contains('TM|TOT')].copy()
k=['season','player_id','team'];Z=S[S.lg=='NBA'].drop_duplicates(k).set_index(k)
for c in('x3p','x3pa','x2p','x2pa','fga','ft','fta'):T[c]=T[c].fillna(0)
T['r3']=(T.x3pa/T.fga.clip(lower=1))
# threes: pull small samples toward what players who shoot that rarely usually make
T['p3']=(T.x3p+60*(.27+np.minimum(.07,T.r3*.35)))/(T.x3pa+60)
z=T.join(Z[['percent_fga_from_x0_3_range','percent_fga_from_x3_10_range','percent_fga_from_x10_16_range','percent_fga_from_x16_3p_range','fg_percent_from_x0_3_range','fg_percent_from_x3_10_range','fg_percent_from_x10_16_range','fg_percent_from_x16_3p_range']],on=k)
g=lambda c:z[c].fillna(0)
def zone(a,b,pr):
    na,nb=g(f'percent_fga_from_{a}_range')*z.fga,g(f'percent_fga_from_{b}_range')*z.fga
    return (na*g(f'fg_percent_from_{a}_range')+nb*g(f'fg_percent_from_{b}_range')+60*pr)/(na+nb+60),na+nb
T['rim'],nr=zone('x0_3','x3_10',.55);T['mid'],nm_=zone('x10_16','x16_3p',.40)
# shot locations start in 1996-97; before that, estimate them from two-point and free throw percentages
p2=(T.x2p+60*.48)/(T.x2pa+60);ft=(T.ft+20*.75)/(T.fta+20);X=np.c_[np.ones(len(T)),p2,ft];hv=(T.season>=1997)&(nr>150)&(nm_>100)
for c in('rim','mid'):
    w=np.linalg.lstsq(X[hv],T[c][hv],rcond=None)[0];e=X@w;print(c,'estimate error',round(float(np.abs(e[hv]-T[c][hv]).mean()),3));T.loc[T.season<1997,c]=e[T.season<1997]
P={'PG':0,'SG':1,'SF':2,'PF':3,'C':4};T['po']=T.pos.fillna('SF').str.split('-').str[0].map(P).fillna(2)
full={(r.season,r.abbreviation):r.team for r in A.itertuples()}
out=defaultdict(dict)
for (y,t),q in T.groupby(['season','team']):
    q=q[(q.g>=q.g.max()*.3)&(q.mp>0)].copy();q['mpg']=q.mp/q.g+12*(q.gs.fillna(0)/q.g);q=q.sort_values('mpg',ascending=False)
    five=[]
    for r in q.itertuples():
        if sum(f.po==r.po for f in five)<(1 if r.po==4 and len(five)<4 else 2):five.append(r)
        if len(five)==5:break
    if len(five)<5:continue
    if not any(f.po>=3 for f in five):
        big=q[q.po>=3];
        if len(big):five[-1]=next(big.itertuples())
    five.sort(key=lambda r:(r.po,r.trb/max(r.mp,1)));ln=[last(r.player) for r in five]
    nm=[(r.player[0]+'. '+l if ln.count(l)>1 else l) for r,l in zip(five,ln)]
    out[str(y)][t]=[full.get((y,t),t),[[n,r.player[0]+l[0],round(r.p3,3),round(r.rim,3),round(r.mid,3),round(r.r3,2)] for n,l,r in zip(nm,ln,five)]]
json.dump(out,open(f'{OUT}/rosters.json','w'),separators=(',',':'),ensure_ascii=False)
print(len(out),'seasons',sum(map(len,out.values())),'teams')
for y,t in(('1996','CHI'),('2016','GSW'),('1987','LAL'),('2001','LAL'),('2008','BOS'),('2026','OKC')):print(y,t,out[y].get(t))
# ---- plays
M,sk,test=pickle.load(open('model.pkl','rb'));R={r['gid']:r for r in load_decisions()}
pos16={norm(r.player):r.po+.01*r.trb/max(r.mp,1) for r in T[T.season==2016].itertuples()}
EV=np.round(np.arange(.3,1.551,.05),2);RIM=np.round(np.arange(.42,.781,.06),2);SH=np.round(np.arange(0,1.81,.3),2)
def shotv(X):v=pred(M['shot'],X);q=pred(M['prop'],X);return v-LAM*np.maximum(0,np.log(.35/np.maximum(q,.01)))
def drivev(X):v=pred(M['drive'],X);q=pred(M['dprop'],X);return v-LAM*np.maximum(0,np.log(.45/np.maximum(q,.01)))
r2=lambda a:[round(float(v),3) for v in a]
def table(picked,source):
    """Each play's movement, plus what every option is worth at a range of shooters."""
    ds=pickle.load(open(picked,'rb'));plays={p['id']:p for p in json.load(open(source))};res=[];err=[]
    for d in ds:
        pid=f"{d['gid'][-4:]}-{d['per']}-{int(d['gc'])}"
        if pid not in plays:continue
        p=plays[pid];b=base(d,sk);D=d['order'];n=R[d['gid']]['names'];o=[]
        slot=lambda ids:(lambda order:[order.index(i) for i in ids])(sorted(ids,key=lambda i:pos16.get(norm(n[i][0]),{'G':.5,'F':2.5,'C':4}.get(str(n[i][2])[:1],2))))
        for q in p['opts']:
            f=[]   # short facts that don't depend on who the player is
            if q['k']=='shot':
                x=f_shot(d,sk,*b);X=pd.DataFrame([x]*len(EV));X['ev']=EV;zn='t' if x['three'] else 'r' if x['r']<8 else 'm';v=r2(shotv(X));bad=x['dd1']<4 or x['r']<9
                err.append(abs(np.interp(x['ev'],EV,v)-q['v']));sp=x['dd1']
                if x['three'] and x['r']>=26:f.append(f"{x['r']:.0f} ft out")
            elif q['k']=='drive':
                x=f_drive(d,sk,*b);X=pd.DataFrame([dict(x,rim=a_,shooters=s) for a_ in RIM for s in SH]);v=r2(drivev(X));zn='r';bad=x['lane']>1 or x['paint']>2;sp=None
                f.append(['nobody in the way','1 defender in the way'][int(x['lane'])] if x['lane']<2 else f"{int(x['lane'])} defenders in the way")
                if x['paint']==0:f.append('empty paint')
                elif x['paint']>=3:f.append('crowded paint')
            else:
                i=list(d['ids']).index(D[q['p']]);x=f_pass(d,sk,*b,i);X=pd.DataFrame([x]*len(EV));X['ev']=EV;zn='t' if x['three'] else 'r' if x['rr']<8 else 'm';v=r2(pred(M['pass'],X));bad=x['rdd']<4.5 or x['lane']<2.5
                err.append(abs(np.interp(x['ev'],EV,v)-q['v']));sp=x['rdd']
                if x['lane']<2:f.append('defender in the passing lane')
                elif x['vr']>6:f.append('cutting to the rim')
                elif x['L']>30:f.append('long pass')
                elif x['three'] and x['rr']>=27:f.append(f"{x['rr']:.0f} ft out")
            o.append(dict(k=q['k'],p=q['p'],z=zn,v=v,d=None if sp is None else round(float(sp)),f=f,x=int(bad)))
        res.append(dict(id=pid,q=p['q'],gc=p['gc'],sc=p['sc'],s=p['s'],bonus=p['bonus'],pts=p['pts'],fz=p['fz'],slot=slot(D[:5])+slot(D[5:]),opts=o,F=p['F']))
    print(len(res),'plays, error against the real lineups',np.mean(err),np.max(err));return res
print('scales',EV.tolist(),RIM.tolist(),SH.tolist())
bank=table('ds.pkl','plays.json')+table('ds_daily.pkl','daily_plays.json')
import random,shutil
random.Random(3).shuffle(bank);shutil.rmtree(f'{OUT}/bank',ignore_errors=True);os.makedirs(f'{OUT}/bank');n=47
for i in range(n):json.dump(bank[i*23:i*23+23],open(f'{OUT}/bank/{i+1}.json','w'),separators=(',',':'))
print(n,'files of 23 plays (BANK in plays.js)')
