"""Learns what a shot, drive or pass is worth (points on the rest of the possession) and tests it on unseen games."""
import fouls,pickle,numpy as np,pandas as pd,lightgbm as lgb,re
LAM=.07
HOOP=np.array([5.25,25.])
def is3(p): 
    r=np.hypot(p[0]-5.25,p[1]-25); return (r>23.4) or (p[0]<14 and abs(p[1]-25)>21.7)
def seg(p,a,b):
    ab=b-a;t=np.clip(((p-a)@ab)/(ab@ab+1e-6),0,1);return np.linalg.norm(p-(a+t[:,None]*ab),axis=1),t
def skills(pbp,ex):
    s=pbp[pbp.EVENTMSGTYPE.isin([1,2])&~pbp.GAME_ID.isin(ex)].copy(); d=s.HOMEDESCRIPTION.where(s.PLAYER1_TEAM_ID.notna()&s.HOMEDESCRIPTION.fillna('').str.contains("Shot|Layup|Dunk|3PT"),s.VISITORDESCRIPTION).fillna('')
    s['three']=d.str.contains('3PT');s['m']=s.EVENTMSGTYPE==1;ft=d.str.extract(r"(\d+)'")[0].astype(float).fillna(0);s['rim']=(ft<8)&~s.three
    out={}
    for n,q,pr,k in(('p3',s[s.three],.34,60),('rim',s[s.rim],.55,60),('mid',s[~s.three&~s.rim],.40,60)):
        g=q.groupby('PLAYER1_ID').m.agg(['sum','count']);out[n]=((g['sum']+pr*k)/(g['count']+k)).to_dict()
    vol=s[s.three].groupby('PLAYER1_ID').size();tot=s.groupby('PLAYER1_ID').size();out['r3']=(vol/tot).fillna(0).to_dict();return out
def base(d,sk):
    P,V=d['P'],d['V'];h=int(np.where(d['ids']==d['h'])[0][0]);off=d['off'];D=np.where(~off)[0];O=[i for i in np.where(off)[0] if i!=h]
    p=P[h];dd=np.linalg.norm(P[D]-p,axis=1);r=np.linalg.norm(P-HOOP,axis=1);u=(HOOP-p)/(r[h]+1e-6)
    c=dict(r=r[h],ang=abs(p[1]-25),dd1=np.sort(dd)[0],dd2=np.sort(dd)[1],sc=np.nan_to_num(d['sc'],nan=15),held=min(d['held'],8),vh=V[h]@u,
      paint=int(((r[D]<10)).sum()),rimd=r[D].min(),bonus=int(d.get('bonus',0)),trouble=int(d['pf'].get(d['ids'][D[dd.argmin()]],0)>=min(d['per'],4)+1),rtrouble=int(d['pf'].get(d['ids'][D[r[D].argmin()]],0)>=min(d['per'],4)+1),out=sum(is3(P[i]) for i in O))
    return c,h,O,D,P,V,r
def cont(p,D,P):  # defender between player and hoop
    u=HOOP-p;dd=P[D]-p;n=np.linalg.norm(dd,axis=1)+1e-6;cos=(dd@u)/(n*np.linalg.norm(u)+1e-6);return n.min(),(n*(1.6-.6*cos)).min()
def f_shot(d,sk,c,h,O,D,P,V,r):
    t=is3(P[h]);pid=d['h'];a,b=cont(P[h],D,P);s=sk['p3'].get(pid,.33) if t else(sk['rim'] if r[h]<8 else sk['mid']).get(pid,.45)
    return dict(r=c['r'],ang=c['ang'],open=b,dd1=a,dd2=c['dd2'],sc=c['sc'],vh=c['vh'],three=int(t),ev=s*(3 if t else 2),paint=c['paint'],held=c['held'],trouble=c['trouble'],bonus=c['bonus'])
def f_drive(d,sk,c,h,O,D,P,V,r):
    a,b=cont(P[h],D,P);l,t=seg(P[D],P[h],HOOP);lane=(l<5).sum();sh=sum(sk['p3'].get(d['ids'][i],.33)*min(1,sk['r3'].get(d['ids'][i],.2)*2.5) for i in O)
    return dict(r=c['r'],ang=c['ang'],open=b,lane=int(lane),lmin=np.sort(l)[0],l2=np.sort(l)[1],rimd=c['rimd'],paint=c['paint'],sc=c['sc'],vh=c['vh'],rim=sk['rim'].get(d['h'],.55),shooters=sh,trouble=c['trouble'],rtrouble=c['rtrouble'],bonus=c['bonus'])
def f_pass(d,sk,c,h,O,D,P,V,r,j):
    pid=d['ids'][j];q=P[j];L=np.linalg.norm(q-P[h]);a,b=cont(q,D,P);l,t=seg(P[D],P[h],q);reach=np.where((t>.12)&(t<.97),l-.12*L*t,9);u=(HOOP-q)/(r[j]+1e-6)
    three=is3(q);s=sk['p3'].get(pid,.33) if three else(sk['rim'] if r[j]<8 else sk['mid']).get(pid,.45)
    after=np.linalg.norm(P[D]-(q+V[j]*.6),axis=1).min()
    return dict(rr=r[j],rang=abs(q[1]-25),ropen=b,rdd=a,rafter=after,three=int(three),corner=int(three and q[0]<14),ev=s*(3 if three else 2)*(min(1,.4+sk['r3'].get(pid,.2)*2) if three else 1),L=L,lane=reach.min(),vr=V[j]@u,r=c['r'],hdd=c['dd1'],sc=c['sc'],paint=c['paint'],drawn=c['dd2'],lane_rim=int((seg(P[D],q,HOOP)[0]<4).sum()))
MONO=dict(shot=dict(open=1,dd1=1,ev=1,bonus=1,trouble=1),drive=dict(open=1,lane=-1,lmin=1,rimd=1,paint=-1,rim=1,shooters=1,trouble=1,rtrouble=1,bonus=1),**{'pass':dict(ropen=1,rdd=1,lane=1,ev=1,paint=0,rafter=1,lane_rim=-1)})
def fit(kind,X,y,g=None,seeds=4):
    mono=[MONO[kind].get(c,0) for c in X];ms=[]
    for s in range(seeds):
        n=dict(shot=220,drive=150)
        ms.append(lgb.train(dict(objective='l2',learning_rate=.03,num_leaves=10,min_data_in_leaf=120 if kind!='pass' else 300,feature_fraction=.6,bagging_fraction=.6,bagging_freq=1,lambda_l2=20,monotone_constraints=mono,verbose=-1,seed=s,num_threads=2),lgb.Dataset(X,y),n.get(kind,300)))
    return ms
pred=lambda ms,X:np.mean([m.predict(X) for m in ms],0)
def feats(d,sk):
    b=base(d,sk);k=d['kind']
    if k=='shot':return f_shot(d,sk,*b)
    if k=='drive':return f_drive(d,sk,*b)
    return f_pass(d,sk,*b,int(np.where(d['ids']==d['tgt'])[0][0]))
def halfcourt(d): 
    h=int(np.where(d['ids']==d['h'])[0][0]);return d['P'][h][0]<36 and (d['P'][:,0]<47).sum()>=9 and d['P'][d['off'],0].max()<47
def options(d,sk,M):
    b=base(d,sk);c,h,O=b[:3];xs=pd.DataFrame([f_shot(d,sk,*b)]);sv=pred(M['shot'],xs)[0];q=pred(M['prop'],xs)[0];o=[('shot',None,sv-LAM*max(0,np.log(.35/max(q,.01))))]
    if c['r']>14:
        xd=pd.DataFrame([f_drive(d,sk,*b)]);qd=pred(M['dprop'],xd)[0]
        o.append(('drive',None,pred(M['drive'],xd)[0]-LAM*max(0,np.log(.45/max(qd,.01)))))
    for j,v in zip(O,pred(M['pass'],pd.DataFrame([f_pass(d,sk,*b,j) for j in O]))):o.append(('pass',int(d['ids'][j]),v))
    return sorted(o,key=lambda x:-x[2])
if __name__=='__main__':
    res=pickle.load(open('decisions.pkl','rb'));res.sort(key=lambda r:r['gid']);rng=np.random.RandomState(0);g=[r['gid'] for r in res];test=set(rng.permutation(g)[:len(g)//5])
    pbp=pd.read_csv('pbp.csv',dtype={'GAME_ID':str},low_memory=False);pbp['GAME_ID']=pbp.GAME_ID.str.zfill(10);sk=skills(pbp,test)
    ft=fouls.table(pbp,set(g))
    D=[d for r in res for d in r['dec'] if halfcourt(d)];M={}
    for d in D:d['pf'],d['bonus']=fouls.state(ft,d)
    for k in('shot','drive','pass'):
        for b in(0,1):q=[d['y'] for d in D if d['kind']==k and d['bonus']==b];print(k,'bonus',b,len(q),round(np.mean(q),3))
    for b in(0,1):
        q=[d['y'] for d in D if d['kind']=='drive' and base(d,sk)[0]['trouble']==b];print('drive at defender in foul trouble',b,len(q),round(np.mean(q),3))
    print('games',len(g),'test',len(test),'half-court decisions',len(D))
    for k in('shot','drive','pass'):
        K=[d for d in D if d['kind']==k];X=pd.DataFrame([feats(d,sk) for d in K]);y=np.array([d['y'] for d in K],float);te=np.array([d['game'] in test for d in K])
        M[k]=fit(k,X[~te],y[~te]);p=pred(M[k],X[te]);q=np.argsort(p);b=np.array_split(q,5)
        print(k,len(K),'mean %.3f'%y.mean(),'R2 %.4f'%(1-((y[te]-p)**2).mean()/((y[te]-y[~te].mean())**2).mean()),'pred/actual by fifth:',[(round(p[i].mean(),2),round(y[te][i].mean(),2)) for i in b])
        imp=sorted(zip(X.columns,np.mean([m.feature_importance('gain') for m in M[k]],0)),key=lambda t:-t[1])[:7];print('   ',[a for a,_ in imp])
    tr=[d for d in D if d['game'] not in test];tr=[tr[i] for i in rng.permutation(len(tr))[:60000]]
    X=pd.DataFrame([f_shot(d,sk,*base(d,sk)) for d in tr]);y=np.array([d['kind']=='shot' for d in tr],float)
    M['prop']=[lgb.train(dict(objective='binary',learning_rate=.05,num_leaves=15,min_data_in_leaf=200,verbose=-1,num_threads=2),lgb.Dataset(X,y),200)]
    X=pd.DataFrame([f_drive(d,sk,*base(d,sk)) for d in tr]);y=np.array([d['kind']=='drive' for d in tr],float)
    M['dprop']=[lgb.train(dict(objective='binary',learning_rate=.05,num_leaves=15,min_data_in_leaf=200,verbose=-1,num_threads=2),lgb.Dataset(X,y),200)]
    pickle.dump((M,sk,test),open('model.pkl','wb'))
    rows=[]
    for d in D:
        if d['game'] not in test:continue
        o=options(d,sk,M);me=[i for i,x in enumerate(o) if x[0]==d['kind'] and(x[1] is None or x[1]==d['tgt'])]
        if me:rows.append((me[0],o[0][2]-o[me[0]][2],d['y'],o[0][0],d['kind'],o[0][2]))
    R=pd.DataFrame(rows,columns=['rank','gap','y','best','did','bestv']);print('held-out decisions',len(R));print(R.groupby('rank').y.agg(['mean','count']));print(R.groupby(pd.qcut(R.gap,4,duplicates='drop')).y.agg(['mean','count']));print('best mix',R.best.value_counts(normalize=True).round(2).to_dict(),'did',R.did.value_counts(normalize=True).round(2).to_dict())

    a=R[R['rank']==0].y;b=R[R['rank']>0].y;print('#1 %.3f (n=%d) other %.3f (n=%d)'%(a.mean(),len(a),b.mean(),len(b)))
    print('passes only: best pass vs other',R[(R.did=='pass')].assign(top=lambda q:q['rank']<=1).groupby('top').y.agg(['mean','count']))
    for k in('shot','drive','pass'):print(k,R[R.did==k].assign(t=lambda q:q['rank']==0).groupby('t').y.agg(['mean','count','sem']).round(3).to_dict('index'))
