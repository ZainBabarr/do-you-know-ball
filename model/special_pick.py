"""Keeps the clips that work for many lineups and writes special/."""
import os
import pickle,json,subprocess,random,numpy as np
R=pickle.load(open('special.pkl','rb'));P=lambda r,i:np.array(r['F'][r['fz']][2+2*i:4+2*i])/10;hoop=np.array([25,5.25])
def okh(r):
    me,man,b=P(r,r['you']),P(r,r['man']),P(r,0)
    return 4<np.linalg.norm(me-man)<18 and 4<np.linalg.norm(me-b)<20 and 7<np.linalg.norm(b-hoop)<24 and r['zn'][r['man']]=='t'
def oki(r):return (P(r,0)[0]<.8 or P(r,0)[0]>49.2 or P(r,0)[1]<.8) and all(-.5<P(r,i)[0]<50.5 and -.5<P(r,i)[1]<44 for i in range(1,10))
S=[r for r in R if r['sc'] is not None and r['t']!='scr' and (okh if r['t']=='help' else oki)(r)]
json.dump(S,open('special_all.json','w'));subprocess.run(['node','special_use.js'],check=True);U=json.load(open('special_use.json'));u={x[0]:x for x in U}
I=sorted([r for r in S if r['t']=='in' and u[r['id']][2]>.15],key=lambda r:-u[r['id']][2]);H=sorted([r for r in S if r['t']=='help' and u[r['id']][3]>.1],key=lambda r:-u[r['id']][3]);A=sorted([r for r in S if r['t']=='help' and u[r['id']][2]-u[r['id']][3]>.4 and u[r['id']][3]<=.1],key=lambda r:-u[r['id']][2])
A=A[:120];os.makedirs('../special',exist_ok=True)
for k in range(8):json.dump(I[k::8]+H[k::8]+A[k::8],open(f'../special/{k+1}.json','w'),separators=(',',':'))
