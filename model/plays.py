"""Picks clear plays from the unseen games and saves them for anyteam.py."""
import pickle,json,glob,os,shutil,sys,py7zr,orjson,random
from model import *
from multiprocessing import Pool
def contrib(ms,X): return dict(zip(X.columns,np.mean([m.predict(X,pred_contrib=True)[0][:-1] for m in ms],0)))
def why(kind,x,c,nm):
    """Turn the model's biggest reasons (feature contributions) into words. Only states what is true in the numbers."""
    out=[]
    def add(k,txt,good): out.append((abs(sum(c.get(q,0) for q in k)),good,txt)) if (sum(c.get(q,0) for q in k)>0)==good and abs(sum(c.get(q,0) for q in k))>.008 else None
    if kind=='shot':
        dd=x['dd1']
        if dd>=5: add(['open','dd1'],f"the closest defender is {dd:.0f} ft away",True)
        if dd<3.6: add(['open','dd1'],f"a defender is only {dd:.0f} ft away",False)
        pct=x['ev']/(3 if x['three'] else 2)
        z='from three' if x['three'] else('at the rim' if x['r']<8 else 'from midrange')
        lo,hi=((.33,.355) if x['three'] else (.52,.6) if x['r']<8 else (.38,.42))
        if pct>=hi: add(['ev'],f"{nm} hits about {pct*100:.0f}% {z}",True)
        if pct<lo: add(['ev'],f"{nm} only hits about {pct*100:.0f}% {z}",False)
        if x['r']<9: add(['r','ang'],"it's right by the basket",True)
        if x['three']==0 and x['r']>12: add(['r','ang'],"it's a long two",False)
        if x['three'] and x['r']>26: add(['r'],f"it's from {x['r']:.0f} ft",False)
        if x['vh']>5: add(['vh'],f"{nm} is already moving toward the rim",True)
    if kind=='drive':
        if x['lane']<=1 and x['lmin']>=0: add(['lane','lmin','l2'],"only one defender in the way" if x['lane']==1 else "nobody in the way",True)
        if x['lane']>=2: add(['lane','lmin','l2'],f"{x['lane']} defenders are in the driving lane",False)
        if x['paint']==0: add(['paint','rimd'],"the paint is empty",True)
        if x['rimd']>9: add(['rimd','paint'],"nobody is protecting the rim",True)
        if x['paint']>=2: add(['paint','rimd'],f"{x['paint']} defenders are already in the paint",False)
        if x['vh']>5: add(['vh'],f"{nm} already has a step going downhill",True)
        
        if x['rim']>=.57: add(['rim'],f"{nm} finishes about {x['rim']*100:.0f}% at the rim",True)
        if x['rim']<.55: add(['rim'],f"{nm} only finishes about {x['rim']*100:.0f}% at the rim",False)
        if x['shooters']>1: add(['shooters'],"shooters are keeping the help honest",True)
        if x['open']>6: add(['open'],f"{nm} has room to attack",True)
    if kind=='pass':
        dd=x['rdd']
        if dd>=6: add(['ropen','rdd','rafter'],f"{nm} has {dd:.0f} ft of space",True)
        if dd<3.6: add(['ropen','rdd','rafter'],f"{nm} is covered, with a defender {dd:.0f} ft away",False)
        if x['lane']<2: add(['lane'],"a defender is sitting in the passing lane",False)
        if x['vr']>6: add(['vr'],f"{nm} is cutting to the rim",True)
        if x['rr']<9: add(['rr','rang'],f"{nm} is right by the basket",True)
        if x['corner']: add(['corner','rr','rang'],"it's a corner three",True)
        if x['three'] and x['ev']>1: add(['ev'],f"{nm} is a good shooter",True)
        if x['three'] and x['rr']>27: add(['rr'],f"{nm} is a long way from the basket",False)
        if x['drawn']<6: add(['drawn','hdd'],"two defenders are on the ball, so someone is open",True)
        if x['hdd']<3.5: add(['hdd'],"you're being pressured",True)
        if x['L']>30: add(['L'],"it's a long pass that gives the defense time",False)
        if x['lane_rim']==0: add(['lane_rim'],f"{nm} would have a clear path to the rim",True)
    if x['sc']<6: add(['sc'],"the shot clock is almost out",False)
    if x.get('bonus'): add(['bonus'],"any foul means free throws",True)
    out.sort(key=lambda t:-t[0]);return [t[2] for t in out if t[1]][:2],[t[2] for t in out if not t[1]][:2]
def murky(d,b,o,sk):
    # skip plays where the top choice is one a coach would argue with
    if o[0]=='pass':x=f_pass(d,sk,*b,list(d['ids']).index(o[1]));return x['rdd']<4.5 or x['lane']<2.5
    if o[0]=='drive':x=f_drive(d,sk,*b);return x['lane']>1 or x['paint']>2
    x=f_shot(d,sk,*b);return x['dd1']<4
def build(args):
    f,ds=args
    try:
        td='/tmp/s_'+os.path.basename(f);shutil.rmtree(td,ignore_errors=True);py7zr.SevenZipFile(f).extractall(td);d0=orjson.loads(open(glob.glob(td+'/*.json')[0],'rb').read());shutil.rmtree(td)
        fr={}
        for e in d0['events']:
            for m in e['moments']:
                if len(m[5])==11 and m[2] is not None:fr.setdefault((m[0],-m[2]),m)
        ks=sorted(fr);out=[]
        for d in ds:
            ms=[fr[k] for k in ks if k[0]==d['per']];i=d['frame'];gc=np.array([m[2] for m in ms]);ids=[tuple(sorted(q[1] for q in m[5][1:])) for m in ms[max(0,i-130):i+260]];b=i-max(0,i-130)
            lo=i;
            while lo>max(0,i-112) and gc[lo-1]-gc[lo]<.09 and ids[lo-1-(i-b)]==ids[b]:lo-=1
            if i-lo<75:continue
            hi=i;end=d['endc']
            while hi<min(len(ms)-1,i+230) and gc[hi]-gc[hi+1]<.09 and ids[hi+1-(i-b)]==ids[b] and gc[hi]>end-.9:hi+=1
            if hi-i<25:continue
            flip=d['flip'];order=[int(d['h'])]+[int(q) for q,o in zip(d['ids'],d['off']) if o and q!=d['h']]+[int(q) for q,o in zip(d['ids'],d['off']) if not o]
            F=[]
            for k in list(range(i,lo-1,-2))[::-1]+list(range(i+2,hi+1,2)):
                m=ms[k];pos={q[1]:q for q in m[5]};row=[]
                for q in[-1]+order:
                    x,y=pos[q][2:4]
                    if flip:x,y=94-x,50-y
                    row+=[round(y*10),round(x*10)]
                row.append(round(m[5][0][4]*10));F.append(row)
            d['F']=F;d['fz']=len(range(i,lo-1,-2))-1;d['order']=order;out.append(d)
        return out
    except Exception as e:
        import traceback;traceback.print_exc();return []
DAILY=sys.argv[1:]==['daily']   # two sets that don't overlap: plays.json first, then 'daily' for daily_plays.json
def choose():
    res=pickle.load(open('decisions.pkl','rb'));M,sk,test=pickle.load(open('model.pkl','rb'))
    pbp=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False);pbp['GAME_ID']=pbp.GAME_ID.str.zfill(10);ft=fouls.table(pbp,test)
    import extract as X
    files={}
    for l in sorted(glob.glob('games/*.7z')):
        dt,_=os.path.basename(l)[:10],0;files[(dt,os.path.basename(l)[11:14],os.path.basename(l)[18:21])]=l
    # game id -> file through a quick peek at names is slow, so match by date and teams from pbp ids
    cand=[]
    rng=random.Random(7)
    R={r['gid']:r for r in res}
    for r in res:
        if r['gid'] not in test:continue
        poss=X.possessions(X.pbp_events(pbp[pbp.GAME_ID==r['gid']]))
        for d in r['dec']:
            if not halfcourt(d) or d['held']<.35 or not(2.5<d['sc']<21.5) or (d['per']>=4 and d['gc']<35) or d['gc']<4:continue
            if d['per']>4:continue
            d['pf'],d['bonus']=fouls.state(ft,d);o=options(d,sk,M);b=base(d,sk)
            if o[0][0]=='shot' and b[0]['r']<9:continue
            if o[0][2]-o[1][2]<.05 or murky(d,b,o[0],sk) or o[0][2]-np.median([x[2] for x in o])<.1:continue
            q=[q for q in poss if q[0]==d['per'] and q[3]==d['team'] and q[1]+.5>=d['gc']>=q[2]-1]
            if not q:continue
            d['endc']=min(q,key=lambda q:abs(q[2]-d['gc']))[2];d['o']=o;d['gid']=r['gid'];cand.append(d)
    print('candidates',len(cand),pd.Series([d['o'][0][0] for d in cand]).value_counts().to_dict())
    pick=[];seen={};up=set();used={s['id'] for s in json.load(open('plays.json'))} if DAILY else set()
    want=dict(**{'pass':430},shot=330,drive=300) if DAILY else dict(**{'pass':95},shot=55,drive=55);rng.shuffle(cand)
    for d in cand:
        k=d['o'][0][0];g=d['gid']
        if want[k]<=0 or seen.get(g,0)>=(24 if DAILY else 5):continue
        if DAILY and ((g,d['per'],d['endc']) in up or f"{g[-4:]}-{d['per']}-{int(d['gc'])}" in used):continue
        up.add((g,d['per'],d['endc']))
        seen[g]=seen.get(g,0)+1;want[k]-=1;pick.append(d)
    # map games to files
    fl={}
    for g in {d['gid'] for d in pick}:
        r=R[g];h=r['teams'][r['home']];v=[a for t,a in r['teams'].items() if t!=r['home']][0]
        c=[f for (dt,vv,hh),f in files.items() if vv==v and hh==h]
        fl[g]=c
    ids=pickle.load(open('fmap.pkl','rb')) if os.path.exists('fmap.pkl') else {}
    jobs=[]
    for g,c in fl.items():
        for f in c:
            if f not in ids:
                z=py7zr.SevenZipFile(f);ids[f]=z.getnames()[0][:10]
            if ids[f]==g:jobs.append((f,[d for d in pick if d['gid']==g]))
    pickle.dump(ids,open('fmap.pkl','wb'));print('games',len(jobs))
    # attacking side
    for f,ds in jobs:
        for d in ds:d['flip']=None
    pickle.dump(jobs,open('jobs.pkl','wb'))

def job(a):
    f,ds=a
    # work out which way each team was attacking by comparing with the stored positions
    td='/tmp/q_'+os.path.basename(f);shutil.rmtree(td,ignore_errors=True);py7zr.SevenZipFile(f).extractall(td);d0=orjson.loads(open(glob.glob(td+'/*.json')[0],'rb').read());shutil.rmtree(td)
    fr={}
    for e in d0['events']:
        for m in e['moments']:
            if len(m[5])==11 and m[2] is not None:fr.setdefault((m[0],-m[2]),m)
    ks=sorted(fr);good=[]
    for d in ds:
        ms=[k for k in ks if k[0]==d['per']];m=fr[ms[d['frame']]];x={q[1]:q[2] for q in m[5]}[d['h']];px=d['P'][list(d['ids']).index(d['h'])][0]
        if abs(m[2]-d['gc'])>.02:print('misaligned');continue
        d['flip']=bool(abs(94-x-px)<abs(x-px));good.append(d)
    return build((f,good))
if __name__=='__main__':
    choose()
    jobs=pickle.load(open('jobs.pkl','rb'));M,sk,test=pickle.load(open('model.pkl','rb'));R={r['gid']:r for r in pickle.load(open('decisions.pkl','rb'))}
    with Pool(2) as p:ds=[d for l in p.imap(job,jobs) for d in l]
    pickle.dump(ds,open(('ds_daily.pkl' if DAILY else 'ds.pkl'),'wb'));out=[]
    for d in ds:
        r=R[d['gid']];nm=lambda i:r['names'][i][0].split(' ',1)[1] if ' ' in r['names'][i][0] else r['names'][i][0]
        b=base(d,sk);D=d['order'];opts=[]
        for k,t,v in d['o']:
            if k=='shot':x=f_shot(d,sk,*b);ms=M['shot']
            elif k=='drive':x=f_drive(d,sk,*b);ms=M['drive']
            else:x=f_pass(d,sk,*b,list(d['ids']).index(t));ms=M['pass']
            g,bad=why(k,x,contrib(ms,pd.DataFrame([x])),nm(t if t else d['h']))
            if k=='shot' and x['dd1']<4 and not bad:bad=[f"a defender is only {x['dd1']:.0f} ft away"]
            opts.append(dict(k=k,p=D.index(t) if t else 0,v=round(float(v),2),good=g,bad=bad))
        home=r['teams'][r['home']];ot=[t for t in r['teams'] if t!=d['team']][0]
        pts=0
        # score at this moment comes from the margin; rebuild both totals
        out.append(dict(id=f"{d['gid'][-4:]}-{d['per']}-{int(d['gc'])}",o=r['teams'][d['team']],d=r['teams'][ot],gid=d['gid'],team=int(d['team']),home=bool(d['team']==r['home']),q=int(d['per']),gc=round(float(d['gc']),1),sc=round(float(d['sc']),1),m=int(d['margin']),bonus=bool(d['bonus']),
            pl=[[nm(i),r['names'][i][1],int(d['pf'].get(i,0))] for i in D],opts=opts,did=[d['kind'],D.index(d['tgt']) if d['kind']=='pass' else 0],pts=int(d['y']),end=d['end'],fz=d['fz'],F=d['F']))
    # totals
    pbp=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False,usecols=['GAME_ID','PERIOD','PCTIMESTRING','SCORE']);pbp['GAME_ID']=pbp.GAME_ID.str.zfill(10)
    for s in out:
        q=pbp[(pbp.GAME_ID==s['gid'])&pbp.SCORE.notna()];t=[(p,-fouls.clock(c),v) for p,c,v in zip(q.PERIOD,q.PCTIMESTRING,q.SCORE)];t=[v for p,c,v in t if(p,c)<(s['q'],-s['gc'])]
        a,h=map(int,(t[-1] if t else '0 - 0').split(' - '));s['s']=[h,a] if s['home'] else [a,h]
        for k in('gid','team','home','m'):s.pop(k)
    out=[s for s in out if s['opts'][0]['good']]
    print(len(out),pd.Series([s['opts'][0]['k'] for s in out]).value_counts().to_dict(),'no reason for #1:',sum(not s['opts'][0]['good'] for s in out),pd.Series([s['end'] for s in out]).value_counts().to_dict())
    json.dump(out,open('daily_plays.json' if DAILY else 'plays.json','w'),separators=(',',':'))
    for s in out[:6]:print(s['o'],s['s'],s['d'],'Q',s['q'],s['gc'],s['sc'],s['pl'][0],[(o['k'],s['pl'][o['p']][0],o['v'],o['good'],o['bad']) for o in s['opts'][:3]],s['did'],s['pts'],s['end'],s['fz'],len(s['F']))
