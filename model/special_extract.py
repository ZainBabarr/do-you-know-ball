"""Inbounds, ball screens and help decisions, each labelled with points scored on the rest of the possession."""
from extract import *
import fouls
R2D=np.linalg.norm
def proc3(f):
    try:return _p(f)
    except Exception as e:
        import traceback;return (f,'ERR '+traceback.format_exc()[-400:])
def _p(f):
    td='/tmp/y_'+os.path.basename(f);shutil.rmtree(td,ignore_errors=True);py7zr.SevenZipFile(f).extractall(td)
    d=orjson.loads(open(glob.glob(td+'/*.json')[0],'rb').read());shutil.rmtree(td);gid=d['gameid']
    names={};T0=d['events'][0]
    for s in('home','visitor'):
        for p in T0[s]['players']:names[p['playerid']]=(p['firstname']+' '+p['lastname'],p['jersey'],p['position'],T0[s]['teamid'])
    teams=[T0['home']['teamid'],T0['visitor']['teamid']];home=teams[0];fr={}
    for e in d['events']:
        for m in e['moments']:
            if len(m[5])==11 and m[2] is not None:fr.setdefault((m[0],m[1]),m)
    del d
    df=PBP[PBP.GAME_ID==gid]
    if len(df)<200:return (f,'no pbp')
    ev=pbp_events(df);poss=possessions(ev);sc=[(p,c,s) for p,c,*_,s in ev if isinstance(s,str)];ks=sorted(fr);out=[]
    for per in sorted({k[0] for k in ks}):
        ms=[fr[k] for k in ks if k[0]==per];T=len(ms)
        if T<2000:continue
        ts=np.array([m[1] for m in ms],float);gc=np.array([m[2] for m in ms]);shot=np.array([m[3] if m[3] is not None else np.nan for m in ms],float)
        ball=np.array([m[5][0][2:] for m in ms],float)
        A=[sorted(m[5][1:],key=lambda q:(q[0],q[1])) for m in ms];ids=np.array([[q[1] for q in a] for a in A]);tid=np.array([[q[0] for q in a] for a in A]);xy=np.array([[q[2:4] for q in a] for a in A],float)
        side={}
        for tm in teams:
            xs=[ball[np.argmin(abs(gc-(c+.5))),0] for p,c,t,a,t2,*_ in ev if p==per and t in(1,2) and t2==tm];side[tm]=np.median(xs)>47 if xs else None
        if None in side.values() or len(set(side.values()))<2:continue
        pp=[q for q in poss if q[0]==per]
        def value(c,tm):
            q=[q for q in pp if q[3]==tm and q[1]+.5>=c>=q[2]-1.0]
            if not q:return None
            q=min(q,key=lambda q:abs(q[2]-c));return sum(p for cc,p in q[4] if cc<=c+1.0),q[5],q[2]
        def score(c):
            s='0 - 0'
            for p,cc,v in sc:
                if p<per or(p==per and cc>c):s=v
                else:break
            a,b=s.split(' - ');return int(b),int(a)
        dist=R2D(xy-ball[:,None,:2],axis=2);near=dist.argmin(1);ok=(dist[np.arange(T),near]<3.4)&(ball[:,2]<9.5)
        hid=np.where(ok,ids[np.arange(T),near],0)
        cont=np.r_[False,(np.diff(ts)<60)&(ids[1:]==ids[:-1]).all(1)]
        def steady(a,b):return a>=0 and b<T and cont[a+1:b+1].all()
        V=np.zeros_like(xy);V[8:]=(xy[8:]-xy[:-8])/.32
        touches=[];i=0
        while i<T:
            if hid[i]==0:i+=1;continue
            j=i;last=i
            while j+1<T and cont[j+1] and(hid[j+1]==hid[i] or(hid[j+1]==0 and j+1-last<18) or(hid[j+1]!=hid[i] and j+1-last<6)):
                j+=1
                if hid[j]==hid[i]:last=j
            if last-i>=6:touches.append((i,last,hid[i]))
            i=last+1
        def emit(kind,i,tm,h,y,extra,pre=62,post=150):
            flip=side[tm];P=xy[i].copy();v=V[i].copy();B=ball[i].copy()
            if flip:P=np.c_[94-P[:,0],50-P[:,1]];v=-v;B[:2]=94-B[0],50-B[1]
            a,b=score(gc[i]);D=dict(game=gid,per=per,gc=float(gc[i]),sc=float(shot[i]),kind=kind,h=int(h),team=int(tm),y=y[0],end=y[1],P=P,V=v,B=B,ids=ids[i].copy(),off=tid[i]==tm,score=(a,b) if tm==home else (b,a),**extra)
            if gid in TEST:
                lo=i
                while lo>max(0,i-112) and cont[lo]:lo-=1
                hi=i
                while hi<min(T-1,i+230) and cont[hi+1] and gc[hi]>y[2]-.9:hi+=1
                if i-lo>=pre and hi-i>=25:
                    o=[int(h)]+[int(q) for q,t in zip(ids[i],tid[i]) if t==tm and q!=h]+[int(q) for q,t in zip(ids[i],tid[i]) if t!=tm];w=[list(ids[i]).index(q) for q in o];F=[]
                    fr_=list(range(i,lo-1,-2))[::-1];ix=fr_+list(range(i+2,hi+1,2))
                    for k in ix:
                        q=np.r_[ball[k][None,:2],xy[k][w]]
                        if flip:q=np.c_[94-q[:,0],50-q[:,1]]
                        F.append([int(round(z*10)) for x_,y_ in q for z in(y_,x_)]+[int(round(ball[k][2]*10))])
                    D.update(F=F,fz=len(fr_)-1,order=o,clk=float(gc[lo]))
            out.append(D)
        pos=lambda i,pid:xy[i][list(ids[i]).index(pid)] if pid in ids[i] else None
        # inbounds
        oob=lambda q:q[0]<.4 or q[0]>93.6 or q[1]<.4 or q[1]>49.6
        for n,(a,b,pid) in enumerate(touches[:-1]):
            tm=tid[a][list(ids[a]).index(pid)] if pid in ids[a] else 0
            if tm not in teams or b-a<25:continue
            q=pos(b-5,pid)
            if q is None or not oob(q):continue
            bx=94-q[0] if side[tm] else q[0]
            if bx>44:continue
            a2,b2,p2=touches[n+1]
            if a2-b>75 or not steady(b-14,a2):continue
            y=value(gc[a2]-.05,tm);t2=tid[a2][list(ids[a2]).index(p2)]
            i=b-12
            if y is None:
                if t2!=tm:y=(0,'to',gc[a2])
                else:continue
            if t2!=tm:
                dv=ball[min(b+8,a2),:2]-ball[b,:2];M=[m for m in range(10) if tid[b][m]==tm and ids[b][m]!=pid];cs=[np.dot(xy[b][m]-ball[b,:2],dv)/(R2D(xy[b][m]-ball[b,:2])*R2D(dv)+1e-6) for m in M];p2=ids[b][M[int(np.argmax(cs))]];y=(0,'to',gc[a2]-1)
            emit('inbound',i,tm,pid,y,dict(tgt=int(p2)),pre=37)
        # screens and drives inside each touch
        lastscreen=-999
        for a,b,pid in touches:
            if pid not in ids[a]:continue
            tm=tid[a][list(ids[a]).index(pid)]
            if tm not in teams:continue
            hp=np.array([88.75 if side[tm] else 5.25,25.])
            k=a+8;done=False
            while k<b-6:
                if not cont[k] or pid not in ids[k]:k+=3;continue
                I=ids[k];h=list(I).index(pid);O=[m for m in range(10) if tid[k][m]==tm and m!=h];D=[m for m in range(10) if tid[k][m]!=tm];P=xy[k];r=R2D(P-hp,axis=1)
                if not 15<r[h]<33 or oob(P[h]):k+=3;continue
                dh=D[int(np.argmin([R2D(P[m]-P[h])+.25*r[m] for m in D]))]
                if R2D(P[dh]-P[h])<8 and k-lastscreen>75:
                    S=[m for m in O if R2D(P[m]-P[dh])<4.2 and R2D(V[k][m])<6 and R2D(P[m]-P[h])<11]
                    if S and steady(k,k+36) and np.isfinite(shot[k]):
                        s=S[0];rest=[m for m in D if m!=dh];ds=rest[int(np.argmin([R2D(P[m]-P[s]) for m in rest]))];e=k+35;Q=xy[e]
                        y=value(gc[k],tm)
                        if y is not None and R2D(P[ds]-P[s])<14:
                            dHh,dSh,dHs,dSs=R2D(Q[dh]-Q[h]),R2D(Q[ds]-Q[h]),R2D(Q[dh]-Q[s]),R2D(Q[ds]-Q[s])
                            lab='trap' if dHh<6 and dSh<6 else 'switch' if dSh+1.5<dHh and dHs<dSs+1 else 'stay' if dHh<dSh else None
                            if lab:emit('screen',k,tm,pid,y,dict(did=lab,scr=int(I[s]),dh=int(I[dh]),ds=int(I[ds])));lastscreen=k
                # drive reaching 16 ft at speed
                u=(hp-P[h])/(r[h]+1e-6)
                if not done and 14.5<r[h]<17.5 and V[k][h]@u>7 and steady(k,k+18) and np.isfinite(shot[k]):
                    done=True;dh=D[int(np.argmin([R2D(P[m]-P[h]) for m in D]))];c=[]
                    for m in D:
                        if m==dh:continue
                        man=O[int(np.argmin([R2D(P[o]-P[m])+.3*0 for o in O]))]
                        if r[man]>22 and R2D(P[m]-P[man])<12 and R2D(P[m]-P[h])<17:c.append((R2D(P[m]-P[h])+.5*R2D(P[m]-hp),m,man))
                    if c:
                        _,m,man=min(c);e=k+18;Q=xy[e];d0,d1=R2D(P[m]-P[h]),R2D(Q[m]-Q[h]);m0,m1=R2D(P[m]-P[man]),R2D(Q[m]-Q[man]);y=value(gc[k],tm)
                        lab='help' if (d1<5.5 and m1>m0) or (R2D(Q[m]-hp)<9 and m1>m0+2.5) else 'home' if m1<=m0+1.5 and d1>6 else None
                        if lab and y is not None:emit('help',k,tm,pid,y,dict(did=lab,hd=int(I[m]),man=int(I[man]),dh=int(I[dh])))
                k+=3
    return (f,dict(gid=gid,names=names,dec=out))
TEST=pickle.load(open('model.pkl','rb'))[2]
if __name__=='__main__':
    from collections import Counter
    fs=sorted(glob.glob('games/*.7z'));n=int(sys.argv[1]) if len(sys.argv)>1 else len(fs);res=[]
    with Pool(2,maxtasksperchild=8) as p:
        for f,r in p.imap_unordered(proc3,fs[:n]):
            if isinstance(r,str):print(os.path.basename(f),r,flush=True);continue
            res.append(r)
            if len(res)<4 or len(res)%40==0:print(len(res),Counter((d['kind'],d.get('did')) for d in r['dec']),flush=True)
    pickle.dump(res,open('special_decisions.pkl' if n>20 else 'special_decisionst.pkl','wb'));D=[d for r in res for d in r['dec']]
    for k in('inbound','screen','help'):
        for l in sorted({str(d.get('did')) for d in D if d['kind']==k}):
            q=[d['y'] for d in D if d['kind']==k and str(d.get('did'))==l];print(k,l,len(q),round(np.mean(q),3),'clips',sum('F' in d for d in D if d['kind']==k and str(d.get('did'))==l))
