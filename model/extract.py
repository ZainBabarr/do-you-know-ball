"""Raw tracking + play-by-play -> decisions (shot / pass / drive) with points scored on the rest of the possession."""
import py7zr,glob,orjson,os,sys,re,pickle,io,shutil
import numpy as np,pandas as pd
from multiprocessing import Pool
DT=.04
def clock(s): m,s=s.split(':');return int(m)*60+float(s)
def pbp_events(df):
    ev=[]
    for r in df.itertuples():
        t=r.EVENTMSGTYPE; d=str(r.HOMEDESCRIPTION if isinstance(r.HOMEDESCRIPTION,str) else '')+' '+str(r.VISITORDESCRIPTION if isinstance(r.VISITORDESCRIPTION,str) else '')
        team=r.PLAYER1_TEAM_ID
        if np.isnan(team) if isinstance(team,float) else False: team=r.PLAYER1_ID if t in(4,5) else 0
        ev.append((r.PERIOD,clock(r.PCTIMESTRING),t,r.EVENTMSGACTIONTYPE,int(team or 0),int(r.PLAYER1_ID),d,r.SCORE))
    return ev
def possessions(ev):
    """List of (period,start,end,team,[(clock,pts)]) by walking the play-by-play."""
    out=[];i=0;cur=[];per=None;start=720;last_shot_team=0;n=len(ev);used=0
    def close(clk,team,end):
        nonlocal cur,start
        if team: out.append((per,start,clk,team,cur,end))
        cur=[];start=clk
    score={}
    for k,(p,c,t,a,tm,pl,d,_) in enumerate(ev):
        if p!=per: per=p;start=720 if p<=4 else 300;cur=[];last_shot_team=0
        if t==1:
            pts=3 if '3PT' in d else 2; cur.append((c,pts)); last_shot_team=tm
            and1=any(e[2]==3 and e[1]==c and e[4]==tm and '1 of 1' in e[6] for e in ev[k+1:k+8] if e[0]==p)
            if not and1: close(c,tm,'make')
        elif t==2: last_shot_team=tm
        elif t==3:
            made='MISS' not in d; last_shot_team=tm
            if made: cur.append((c,1))
            m=re.search(r'(\d) of (\d)',d)
            tech='Technical' in d or 'Flagrant' in d or 'Clear' in d
            if m and m[1]==m[2] and made and not tech: close(c,tm,'ft')
        elif t==4:
            if last_shot_team and tm and tm!=last_shot_team: close(c,last_shot_team,'dreb')
        elif t==5: close(c,tm,'to')
        elif t==13: close(0,last_shot_team,'eop')
    return out
def proc(args):
    f,=args
    try: return _proc(f)
    except Exception as e:
        import traceback; return (f,'ERR '+repr(e)+traceback.format_exc()[-300:])
def _proc(f):
    td='/tmp/x_'+os.path.basename(f); shutil.rmtree(td,ignore_errors=True); py7zr.SevenZipFile(f).extractall(td)
    d=orjson.loads(open(glob.glob(td+'/*.json')[0],'rb').read()); shutil.rmtree(td)
    gid=d['gameid']; names={}
    for s in('home','visitor'):
        for p in d['events'][0][s]['players']: names[p['playerid']]=(p['firstname']+' '+p['lastname'],p['jersey'],p['position'],d['events'][0][s]['teamid'])
    teams={d['events'][0][s]['teamid']:d['events'][0][s]['abbreviation'] for s in('home','visitor')}; home=d['events'][0]['home']['teamid']
    fr={}
    for e in d['events']:
        for m in e['moments']:
            if len(m[5])==11 and m[2] is not None: fr.setdefault((m[0],-m[2]),m)
    del d
    df=PBP[PBP.GAME_ID==gid]
    if len(df)<200: return (f,'no pbp')
    ev=pbp_events(df); poss=possessions(ev)
    # running score (visitor - home string)
    sc=[(p,c,s) for p,c,*_,s in ev if isinstance(s,str)]
    ks=sorted(fr); out=[]
    for per in sorted({k[0] for k in ks}):
        ms=[fr[k] for k in ks if k[0]==per]
        gc=np.array([m[2] for m in ms]); shot=np.array([m[3] if m[3] is not None else np.nan for m in ms],float)
        ball=np.array([m[5][0][2:] for m in ms],float)
        # keep team order fixed; ids change with subs
        ids=np.array([[q[1] for q in m[5][1:]] for m in ms]); tid=np.array([[q[0] for q in m[5][1:]] for m in ms]); xy=np.array([[q[2:4] for q in m[5][1:]] for m in ms],float)
        T=len(ms)
        if T<2000: continue
        # attacking side for each team from shots
        side={}
        for tm in teams:
            xs=[ball[np.argmin(abs(gc-(c+.5))),0] for p,c,t,a,t2,*_ in ev if p==per and t in(1,2) and t2==tm]
            side[tm]=np.median(xs)>47 if xs else None
        if None in side.values() or len(set(side.values()))<2: continue
        dist=np.linalg.norm(xy-ball[:,None,:2],axis=2); near=dist.argmin(1); ok=(dist[np.arange(T),near]<3.2)&(ball[:,2]<9.5)
        hid=np.where(ok,ids[np.arange(T),near],0)
        # touches: same handler, allowing short gaps (dribble)
        touches=[];i=0
        while i<T:
            if hid[i]==0: i+=1;continue
            j=i;last=i
            while j+1<T and gc[j]-gc[j+1]<.5 and (hid[j+1]==hid[i] or (hid[j+1]==0 and (j+1-last)<18) or (hid[j+1]!=hid[i] and (j+1-last)<6)):
                j+=1
                if hid[j]==hid[i]: last=j
            if last-i>=6: touches.append([i,last,hid[i]])
            i=last+1
        # merge
        mt=[]
        for t in touches:
            if mt and mt[-1][2]==t[2] and gc[mt[-1][1]]-gc[t[0]]<1.2: mt[-1][1]=t[1]
            else: mt.append(t)
        pp=[q for q in poss if q[0]==per]
        shots=[(c,t,tm,pl,'3PT' in ds) for p,c,t,a,tm,pl,ds,_ in ev if p==per and t in(1,2)]
        def team_at(i,pid): 
            w=np.where(ids[i]==pid)[0]; return tid[i][w[0]] if len(w) else 0
        def value(i,tm):
            c=gc[i]
            q=[q for q in pp if q[3]==tm and q[1]+.5>=c>=q[2]-1.0]
            if not q: return None
            q=min(q,key=lambda q:abs(q[2]-c) if q[2]<=c else 99) if len(q)>1 else q[0]
            return sum(p for cc,p in q[4] if cc<=c+1.0),q[5],q[2]
        def score(c):
            s='0 - 0'
            for p,cc,v in sc:
                if p<per or (p==per and cc>c): s=v
                else: break
            a,b=s.split(' - ');return int(b),int(a) # home, visitor
        def snap(i): return i
        for n,(a,b,pid) in enumerate(mt):
            tm=team_at(a,pid)
            if tm not in teams: continue
            v=value(b,tm)
            if v is None: continue
            y,end,endc=v
            flip=side[tm]
            acts=[]
            # shot? release near b by this player
            sh=[s for s in shots if s[3]==pid and -3.0<=s[0]-gc[b]<=1.2]
            post=slice(b,min(T,b+50)); rise=ball[post,2].max() if b+5<T else 0
            if sh and rise>9.5: acts.append(('shot',b,sh[0][4]))
            elif n+1<len(mt) and gc[b]-gc[mt[n+1][0]]<2.2 and gc[b]-gc[mt[n+1][0]]>=0:
                q=mt[n+1]; t2=team_at(q[0],q[2])
                if t2==tm and q[2]!=pid: acts.append(('pass',b,q[2]))
                elif t2!=tm and end=='to' and abs(endc-gc[b])<3:
                    # intended target: teammate best aligned with ball flight
                    k=min(q[0],b+8); dv=ball[k,:2]-ball[b,:2]
                    if np.linalg.norm(dv)>2:
                        mates=[m for m in range(10) if tid[b][m]==tm and ids[b][m]!=pid]
                        cs=[np.dot(xy[b][m]-ball[b,:2],dv)/(np.linalg.norm(xy[b][m]-ball[b,:2])*np.linalg.norm(dv)+1e-6) for m in mates]
                        if cs and max(cs)>.8: acts.append(('pass',b,ids[b][mates[int(np.argmax(cs))]]))
            # drive: starts >18ft, gets <11ft within the touch
            hp=np.array([88.75 if flip else 5.25,25.]); 
            pidx=[np.where(ids[t]==pid)[0] for t in range(a,b+1)]
            if all(len(w) for w in pidx) and b-a>12:
                path=np.array([xy[a+k][w[0]] for k,w in enumerate(pidx)]); r=np.linalg.norm(path-hp,axis=1)
                inn=np.where(r<11)[0]
                if len(inn) and r[:inn[0]+1].max()>18:
                    k=inn[0]; far=np.where(r[:k]>18)[0][-1]
                    if (k-far)*DT<2.2:
                        # back up to where the burst starts
                        s=far
                        while s>0 and r[s-1]>r[s]+.05 and far-s<20: s-=1
                        acts.append(('drive',a+s,None))
            for kind,i,x in acts:
                lead={'shot':18,'pass':8,'drive':4}[kind]
                j=max(a,i-lead)
                if len(set(ids[j]))<10: continue
                vv=value(j,tm)
                if vv is None or pid not in ids[j] or (kind=='pass' and x not in ids[j]): continue
                P=xy[j].copy();B=ball[j].copy();V=(xy[min(T-1,j)]-xy[max(0,j-8)])/(8*DT) if j>=8 and (ids[j-8]==ids[j]).all() else np.zeros((10,2))
                if flip: P=np.c_[94-P[:,0],50-P[:,1]];B[:2]=94-B[0],50-B[1];V=-V
                h,vis=score(gc[j]); mar=(h-vis) if tm==home else (vis-h)
                out.append(dict(game=gid,per=per,gc=gc[j],sc=shot[j],frame=j,kind=kind,tgt=x,h=pid,team=tm,y=vv[0],end=vv[1],P=P,V=V,B=B,ids=ids[j].copy(),off=(tid[j]==tm),margin=mar,held=(j-a)*DT))
    # compact tracking for animation
    return (f,dict(gid=gid,names=names,teams=teams,home=home,dec=out,poss=len(poss)))
PBP=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False); PBP['GAME_ID']=PBP.GAME_ID.str.zfill(10)
if __name__=='__main__':
    fs=sorted(glob.glob('games/*.7z')); n=int(sys.argv[1]) if len(sys.argv)>1 else len(fs)
    from collections import Counter
    res=[]
    with Pool(2,maxtasksperchild=8) as p:
        for f,r in p.imap_unordered(proc,[(f,) for f in fs[:n]]):
            if isinstance(r,str): print(os.path.basename(f),r); continue
            res.append(r)
            if len(res)<4 or len(res)%20==0: print(os.path.basename(f),r['poss'],Counter(d['kind'] for d in r['dec']),flush=True)
    pickle.dump(res,open('decisions.pkl','wb'))
    D=[d for r in res for d in r['dec']]
    print(len(res),len(D)); 
    for k in('shot','pass','drive'):
        q=[d['y'] for d in D if d['kind']==k]; print(k,len(q),np.mean(q))
