// How often each inbounds and help play has a clear answer, over 300 random matchups.
const fs=require('fs'),P=__dirname+'/../',X=require(P+'plays.js'),T=require(P+'teams.js'),R=JSON.parse(fs.readFileSync(P+'rosters.json'));
const S=JSON.parse(fs.readFileSync('special_all.json')),r=X.random(9),pk=()=>{const c=T.POOL[r()*T.POOL.length|0],y=+c.slice(3)>=80?1900+ +c.slice(3):2000+ +c.slice(3);return R[y][c.slice(0,3)][1]};
const M=Array.from({length:300},()=>[pk(),pk()]);
fs.writeFileSync('special_use.json',JSON.stringify(S.map(p=>{let n=0,h=0;for(const [a,b] of M){const v=X.value(p,a,b);if(v){n++;h+=v.opts[0].a==='help'}}return [p.id,p.t,n/300,h/300]})));
