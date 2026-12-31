from defense import *
def off_values(d,P,V,M,sk,hold=1.5,force=None):
    """Value of each thing the offense can do from these positions, using the tested offense model."""
    e=dict(d,P=P,V=V,held=hold,pf={},bonus=0);b=base(e,sk);c,h,O=b[:3]
    xs=pd.DataFrame([f_shot(e,sk,*b)]);sv=pred(M['shot'],xs)[0]-LAM*max(0,np.log(.35/max(pred(M['prop'],xs)[0],.01)))
    xd=pd.DataFrame([f_drive(e,sk,*b)]);dv=pred(M['drive'],xd)[0]-LAM*max(0,np.log(.45/max(pred(M['dprop'],xd)[0],.01))) if c['r']>12 else -1
    pv=pred(M['pass'],pd.DataFrame([f_pass(e,sk,*b,j) for j in O]));return sv,dv,dict(zip(O,pv))
def best_off(x):
    a=np.sort([x[0],x[1],*x[2].values()]);return .6*a[-1]+.4*a[-2]     # offenses usually, not always, find their best option
def unit(v):return v/(np.linalg.norm(v)+1e-6)
def sim_help(d,M,sk):
    P,V,I,h,O,D,r=geo(d);b,m=I.index(d['hd']),I.index(d['man']);o={}
    P0=P+V*.35;P0[h]=P[h]+unit(HOOP-P[h])*min(5,r[h]-6)
    A=P0.copy();A[b]=P0[h]+unit(HOOP-P0[h])*3.2;o['help']=best_off(off_values(d,A,V,M,sk))
    B=P0.copy();B[b]=P0[m]+unit(HOOP-P0[m])*min(4,np.linalg.norm(P[b]-P[m]));o['home']=best_off(off_values(d,B,V,M,sk));return o
def sim_screen(d,M,sk):
    P,V,I,h,O,D,r=geo(d);s,a,b=I.index(d['scr']),I.index(d['dh']),I.index(d['ds']);o={}
    g_=HOOP-P[h];q_=P[s]-P[h];side_=np.sign(g_[0]*q_[1]-g_[1]*q_[0]) or 1;u=unit(HOOP-P[h]);w=np.array([-u[1],u[0]])*side_
    Q=P+V*.4;Q[h]=P[h]+w*7+u*2;Q[s]=P[s]+unit(HOOP-P[s])*7;VV=V.copy();VV[s]=unit(HOOP-P[s])*9
    A=Q.copy();A[b]=Q[h]+unit(HOOP-Q[h])*4.5;A[a]=Q[s]+unit(Q[h]-Q[s])*3;o['switch']=best_off(off_values(d,A,VV,M,sk))
    B=Q.copy();B[a]=Q[h]-unit(HOOP-Q[h])*2+w*-4.5;B[b]=(P[b]+Q[s]+unit(HOOP-Q[s])*3)/2;o['stay']=best_off(off_values(d,B,VV,M,sk))
    C=Q.copy();C[a]=Q[h]-w*2.5;C[b]=Q[h]+u*2.5+w*1.5;o['trap']=best_off(off_values(d,C,VV,M,sk));return o
def f_(a):
    k,d=a
    try:return k,d['did'] if k!='inbound' else d['tgt'],d['y'],(sim_help if k=='help' else sim_screen if k=='screen' else sim_in)(d,M_,sk_)
    except Exception as e:return None
def sim_in(d,M,sk):
    e=dict(d,held=2,pf={},bonus=0);b=base(e,sk);return {int(d['ids'][j]):float(pred(M['pass'],pd.DataFrame([f_pass(e,sk,*b,j)]))[0]) for j in b[2]}
M_,sk_,test_=pickle.load(open('model.pkl','rb'))
if __name__=='__main__':
    from multiprocessing import Pool
    res=pickle.load(open('special_decisions.pkl','rb'));rng=np.random.RandomState(1);S=[d for r in res for d in r['dec'] if d['kind']=='screen' and d['P'][d['off'],0].max()<47];S=[S[i] for i in rng.permutation(len(S))[:5000]]
    print(sim_screen(S[0],M_,sk_))
    with Pool(2) as p:R=[r for r in p.imap(f_,[('screen',d) for d in S],chunksize=50) if r]
    pickle.dump(R,open('sims.pkl','wb'));A=['switch','stay','trap'];y=np.array([r[2] for r in R],float);F=lambda y:(round(float(np.mean(y)),3),len(y),round(float(np.std(y)/len(y)**.5),3)) if len(y) else None
    print('mean value',{a:round(float(np.mean([r[3][a] for r in R])),3) for a in A})
    for best in A:print('  best',best,{a:F([r[2] for r in R if r[1]==a and min(r[3],key=r[3].get)==best]) for a in A})
    v=np.array([r[3][r[1]] for r in R]);print('predicted vs allowed',[(round(float(v[i].mean()),2),F(y[i])) for i in np.array_split(np.argsort(v),4)]);g=np.array([sorted(r[3].values()) for r in R]);print('gaps',(g[:,1]-g[:,0]).mean(),(g[:,2]-g[:,0]).mean())
