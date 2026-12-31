"""Values for inbounds, ball screens and help decisions, tested on unseen games."""
from model import *
from collections import Counter
def near(P,D,p):return np.sort(np.linalg.norm(P[D]-p,axis=1))
def geo(d):
    P,V,off,I=d['P'],d['V'],d['off'],list(d['ids']);h=I.index(d['h']);O=[i for i in range(10) if off[i] and i!=h];D=[i for i in range(10) if not off[i]];r=np.linalg.norm(P-HOOP,axis=1);return P,V,I,h,O,D,r
sc_=lambda d:float(np.nan_to_num(d['sc'],nan=14))
def f_in(d,sk,j):
    P,V,I,h,O,D,r=geo(d);q=P[j];n=near(P,D,q);l,t=seg(P[D],P[h],q);reach=np.where((t>.08)&(t<.97),l-.1*np.linalg.norm(q-P[h])*t,9);three=is3(q);pid=I[j];s=sk['p3'].get(pid,.33) if three else(sk['rim'] if r[j]<8 else sk['mid']).get(pid,.45)
    a,b=cont(q,D,P);u=(HOOP-q)/(r[j]+1e-6)
    return dict(rr=r[j],open=b,rdd=n[0],lane=reach.min(),L=np.linalg.norm(q-P[h]),vr=V[j]@u,ev=s*(3 if three else 2)*(min(1,.4+sk['r3'].get(pid,.2)*2) if three else 1),three=int(three),sc=sc_(d),base=int(P[h][0]<1),paint=int((r[D]<10).sum()))
def f_scr(d,sk):
    P,V,I,h,O,D,r=geo(d);s,a,b=I.index(d['scr']),I.index(d['dh']),I.index(d['ds']);u=(HOOP-P[h])/r[h]
    oth=[i for i in O if i!=s];sh=sum(sk['p3'].get(I[i],.33)*min(1,sk['r3'].get(I[i],.2)*2.5) for i in oth)
    return dict(hp3=sk['p3'].get(d['h'],.33),srim=sk['rim'].get(d['scr'],.55),r=r[h],dd=np.linalg.norm(P[a]-P[h]),sd=np.linalg.norm(P[b]-P[s]),drop=np.linalg.norm(P[b]-HOOP),sr=r[s],sc=sc_(d),paint=int((r[D]<10).sum()),shooters=sh,spop=int(sk['r3'].get(d['scr'],.1)>.25),vh=V[h]@u)
def f_help(d,sk):
    P,V,I,h,O,D,r=geo(d);a,b,m=I.index(d['dh']),I.index(d['hd']),I.index(d['man']);u=(HOOP-P[h])/r[h]
    oth=[i for i in D if i not in(a,b)]
    return dict(rim=sk['rim'].get(d['h'],.55),mp3=sk['p3'].get(d['man'],.33)*min(1,.4+sk['r3'].get(d['man'],.2)*2),beat=np.linalg.norm(P[a]-HOOP)-r[h],dd=np.linalg.norm(P[a]-P[h]),rimd=r[oth].min(),paint=int((r[oth]<9).sum()),hd=np.linalg.norm(P[b]-P[h]),md=np.linalg.norm(P[b]-P[m]),corner=int(P[m][0]<14),sc=sc_(d),vh=V[h]@u)
MN=dict(inb=dict(open=1,rdd=1,lane=1,ev=1,vr=1),switch=dict(hp3=1,srim=1,shooters=1),stay=dict(hp3=1,srim=1,dd=1,shooters=1),trap=dict(srim=1,shooters=1),help=dict(rim=1,mp3=1),home=dict(rim=1,mp3=0,beat=1,rimd=1,paint=-1))
def fit2(name,X,y,n,leaves,mind):
    return [lgb.train(dict(objective='l2',learning_rate=.03,num_leaves=leaves,min_data_in_leaf=mind,feature_fraction=.6,bagging_fraction=.6,bagging_freq=1,lambda_l2=30,monotone_constraints=[MN[name].get(c,0) for c in X],verbose=-1,seed=s,num_threads=2),lgb.Dataset(X,y),n) for s in range(5)]
if __name__=='__main__':
    res=pickle.load(open('special_decisions.pkl','rb'));M,sk,test=pickle.load(open('model.pkl','rb'));D=[d for r in res for d in r['dec']];G={}
    ok=lambda d:d['P'][d['off'],0].max()<47
    def grp(k,f,key):
        K=[d for d in D if d['kind']==k and ok(d)];X=pd.DataFrame([f(d) for d in K]);return K,X,np.array([d['y'] for d in K],float),np.array([d['game'] in test for d in K]),np.array([key(d) for d in K])
    K,X,y,te,_=grp('inbound',lambda d:f_in(d,sk,list(d['ids']).index(d['tgt'])) if d['tgt'] in d['ids'] else None,lambda d:0) if False else (None,)*5
    K=[d for d in D if d['kind']=='inbound' and ok(d) and d['tgt'] in d['ids']];X=pd.DataFrame([f_in(d,sk,list(d['ids']).index(d['tgt'])) for d in K]);y=np.array([d['y'] for d in K],float);te=np.array([d['game'] in test for d in K])
    G['inb']=fit2('inb',X[~te],y[~te],120,5,120);p=pred(G['inb'],X[te]);b=np.array_split(np.argsort(p),4);print('inbound',len(K),'mean',y.mean().round(3),[(p[i].mean().round(2),y[te][i].mean().round(2)) for i in b],'target share',Counter(X.three.round()))
    # is the model's best inbound target worth more?
    r=[]
    for d in [d for d in K if d['game'] in test]:
        O=[i for i in range(10) if d['off'][i] and d['ids'][i]!=d['h']];v=pred(G['inb'],pd.DataFrame([f_in(d,sk,j) for j in O]));r.append((d['ids'][O[int(np.argmax(v))]]==d['tgt'],d['y'],v.max()-np.sort(v)[-2]))
    r=np.array(r,float);print('  passed to #1:',r[r[:,0]==1,1].mean().round(3),int(r[:,0].sum()),'| other:',r[r[:,0]==0,1].mean().round(3),'| gap',r[:,2].mean().round(3))
    for k,f,labs in(('screen',lambda d:f_scr(d,sk),('switch','stay','trap')),('help',lambda d:f_help(d,sk),('help','home'))):
        K=[d for d in D if d['kind']==k and ok(d)];X=pd.DataFrame([f(d) for d in K]);y=np.array([d['y'] for d in K],float);te=np.array([d['game'] in test for d in K]);l=np.array([d['did'] for d in K])
        for a in labs:
            w=(l==a)&~te;G[a]=fit2(a,X[w],y[w],150,5,60 if w.sum()<3000 else 200);print(k,a,'n',int((l==a).sum()),'allowed',y[l==a].mean().round(3),[c for c,_ in sorted(zip(X,np.mean([m.feature_importance('gain') for m in G[a]],0)),key=lambda t:-t[1])[:6]])
        Q=np.array([pred(G[a],X[te]) for a in labs]).T;best=Q.argmin(1);act=np.array([labs.index(z) for z in l[te]]);yt=y[te]
        print('  spread',(Q.max(1)-Q.min(1)).mean().round(3),'best mix',{labs[i]:round(float((best==i).mean()),2) for i in range(len(labs))},'| made the best call: allowed',yt[act==best].mean().round(3),'n',int((act==best).sum()),'| other',yt[act!=best].mean().round(3),'n',int((act!=best).sum()))
        for i,a in enumerate(labs):print('   when they chose',a,'| it was best',yt[(act==i)&(best==i)].mean().round(3),int(((act==i)&(best==i)).sum()),'| not best',yt[(act==i)&(best!=i)].mean().round(3),int(((act==i)&(best!=i)).sum()))
    pickle.dump(G,open('defense.pkl','wb'))
