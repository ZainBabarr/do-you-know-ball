// Picks matchups and plays, and works out the best play. Shared by the page and the tests.
// Each play in bank/ is real player movement. For every option it holds the model's value at a range of shooters,
// so any lineup can be dropped in and valued with its own shooting, without running the model here.
const BANK=47, SPECIAL=8, PER_DAY=5;
const EV=Array.from({length:26},(_,i)=>.3+i*.05), RIM=[.42,.48,.54,.6,.66,.72,.78], SH=[0,.3,.6,.9,1.2,1.5,1.8];
const lookUp=(xs,vs,x)=>{const n=xs.length-1;if(x<=xs[0])return vs[0];if(x>=xs[n])return vs[n];let i=0;while(xs[i+1]<x)i++;return vs[i]+(vs[i+1]-vs[i])*(x-xs[i])/(xs[i+1]-xs[i])};
const random=seed=>()=>{seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return ((t^t>>>14)>>>0)/4294967296};
const mix=(a,rnd)=>{a=[...a];for(let i=a.length-1;i>0;i--){const j=rnd()*(i+1)|0;[a[i],a[j]]=[a[j],a[i]]}return a};

// two teammates standing on top of each other when the play freezes: too hard to tap or read
const crowded=p=>{const r=p.F[p.fz],q=i=>[r[2+2*i]/10,r[3+2*i]/10];for(let i=0;i<5;i++)for(let j=0;j<i;j++)if(Math.hypot(q(i)[0]-q(j)[0],q(i)[1]-q(j)[1])<3.2)return true;return false};
const RIMS=[.48,.54,.6,.66,.72], THREES=[.27,.31,.35,.39,.43];   // the grid for help defense: the driver's finishing by his man's shooting
const pc=x=>Math.round(x*100);
// Help defense: you guard a shooter while someone else's man drives. Fewer points allowed is better.
function valueHelp(play,a,b){
  const d=a[0],m=a[play.man],cold=m[5]<.05,three=cold?THREES[0]:m[2];
  if(play.slot[0]===4)return null;
  const at=o=>lookUp(THREES,THREES.map((_,j)=>lookUp(RIMS,RIMS.map((_,i)=>o.v[i*5+j]),d[3])),three);
  const rim=`${d[0]} makes ${pc(d[3])}% at the rim`,shot=cold?`${m[0]} doesn't shoot threes`:`${m[0]} makes ${pc(m[2])}% from three`;
  const say=names(a,b),opts=play.opts.map(o=>({k:'def',p:o.p,a:o.a,v:at(o),f:[o.a==='help'?rim:shot]})).sort((q,r)=>q.v-r.v);
  if(opts[1].v-opts[0].v<.05)return null;
  // only keep answers a coach would agree with: help when the driver is past his man, stay when he isn't or your man can really shoot
  if(opts[0].a==='help'?!play.beat||three>=.4:play.beat&&three<.36)return null;
  const spot=say(play.hw[0]).slice(0,-1),note=opts[0].a==='help'?`${spot}, and ${cold||three>=.36?shot:`${m[0]} only makes ${pc(m[2])}% from three`}.`:`${spot}${play.beat?', but don':'. Don'}'t leave ${m[0]}, ${cold?'':`a ${pc(m[2])}% three-point shooter`}.`.replace(', .','.');
  if(a.some(x=>b.some(y=>x[0]===y[0])&&note.split(x[0]).length>2))return null;   // two players with the same last name
  for(const o of opts)o.w=o===opts[0]?note:`${o.a==='help'?shot:rim}.`;
  return {...play,opts,pl:[...a,...b].map(s=>[s[0],s[1]]),pct:a.map((s,i)=>i?(s[5]<.05?null:pc(s[2])):pc(s[3]))};
}

const names=(a,b)=>t=>t.replace(/\{(\d)\}/g,(_,i)=>[...a,...b][i][0]);   // fills player names into a scouting note
// The quick read: a shot's value from the shooter's percentage alone. Used to throw out answers that would look wrong to a fan.
const quick=o=>(o.pct||0)/100*o.pts;
const silly=(b,all,sc)=>b.k!=='drive'&&(b.pct===null||b.pts===3&&b.pct<33||b.mid&&b.pct<44&&sc>=6||all.some(o=>o!==b&&o.k!=='drive'&&!o.x&&o.d>=b.d&&(quick(o)>quick(b)+.05||quick(o)>=quick(b)-.02&&o.d>=b.d+3)))
  ||b.k==='drive'&&all.some(o=>o.k==='shot'&&o.pts===3&&o.d>=8&&o.pct>=38);

// A shoots against B. Players are [name, initials, 3P%, rim%, midrange%, share of shots that are threes]
function value(play,A,B){
  const a=play.slot.slice(0,5).map(i=>A[i]),b=play.slot.slice(5).map(i=>B[i]);
  if(crowded(play))return null;
  if(play.t==='help')return valueHelp(play,a,b);
  if(play.slot[0]===4&&play.opts.some(o=>o.k==='shot'&&o.z==='t'))return null;   // no centers running the point
  const say=names(a,b),opts=play.opts.map(o=>{
    const s=a[o.p],three=o.z==='t',pct=three?s[2]:o.z==='r'?s[3]:s[4],cold=three&&s[5]<.05;let v,f;
    if(o.k==='drive'){
      const spacing=[1,2,3,4].reduce((n,i)=>n+a[i][2]*Math.min(1,a[i][5]*2.5),0);
      v=lookUp(SH,SH.map((_,j)=>lookUp(RIM,RIM.map((_,i)=>o.v[i*SH.length+j]),s[3])),spacing);
      f=[`${Math.round(pct*100)}% at the rim`,...o.f];
    }else{
      v=lookUp(EV,o.v,pct*(three?3:2)*(o.k==='pass'&&three?Math.min(1,.4+s[5]*2):1));
      f=[...(cold?[]:[`${Math.round(pct*100)}% from ${three?'three':o.z==='r'?'close':'midrange'}`]),o.d<=3?`defender ${o.d} ft away`:`${o.d} ft of space`,...o.f];
    }
    if(play.sc<6)f.push(`${Math.max(1,Math.round(play.sc))}s on the shot clock`);
    if(cold)f.push("doesn't shoot threes");
    const fact=cold?`${s[0]} doesn't shoot threes.`:`${s[0]} makes ${Math.round(pct*100)}% ${three?'from three':o.z==='r'?'at the rim':'from midrange'}.`;
    return {k:o.k,p:o.p,v,f,mid:o.z==='m'&&!play.t&&!(o.k==='pass'&&/the rim|cutting/.test(o.w)),w:o.w&&`${say(o.w)} ${o.k==='pass'&&/the rim|cutting/.test(o.w)?`${s[0]} makes ${pc(s[3])}% at the rim.`:fact}`,b:cold&&o.k!=='drive'?fact:o.b&&say(o.b),pct:cold?null:Math.round(pct*100),x:o.x,d:o.d,pts:three?3:2,rim:pct,lane:o.k==='drive'?parseInt(o.f[0])||0:0};
  }).sort((q,r)=>r.v-q.v);
  if(opts[0].x||opts[0].v-opts[1].v<.04||(opts[0].k==='drive'&&play.slot[0]===4))return null;   // skip plays without a clear answer
  if(!opts[0].w||silly(opts[0],opts,play.sc))return null;   // and answers you couldn't explain to someone watching
  return {...play,opts,pl:[...a,...b].map(s=>[s[0],s[1]])};
}
const flip=p=>({...p,F:p.F.map(r=>r.map((v,i)=>i<22&&i%2===0?500-v:v))});   // mirror image, left to right

// How tempting an option looks at a glance: a good shooter with space, or an open lane.
const looks=o=>o.k==='drive'?o.rim*2+(o.lane===0?.35:o.lane===1?.1:-.2):(o.pct===null?.5:o.pct/100*o.pts)+.03*Math.min(12,o.d);
// How hard a play is to read: how much better some worse option looks than the real best play, and how close second place is.
const trap=p=>{if(p.t==='help')return p.opts[0].v-p.opts[1].v;const b=p.opts[0],w=p.opts.filter(o=>b.v-o.v>=.08);return (w.length?Math.max(...w.map(looks))-looks(b):-1)-.5*(b.v-p.opts[1].v)};
const LEVELS=[.04,.2,.36,.62,1];   // where each of the five plays sits between the easiest and the hardest

// Five plays between two lineups, getting harder: one team gets three, the other two.
// One of the middle three is on defense, and some days another is an inbounds play.
function pickFive(plays,five,rnd,loose){
  const first=rnd()<.5?0:1,got=[],kinds=[undefined,...mix([rnd()<.5?'in':undefined,'help',undefined],rnd),undefined],answer=rnd()<.5?'help':'home';   // half the time helping is right
  const side=[0,1].map(s=>plays.map(p=>value(p,five[s],five[1-s])).filter(Boolean).map(p=>({...p,hard:trap(p)})).sort((a,b)=>a.hard-b.hard||(a.id<b.id?-1:1)));
  for(const [i,level] of LEVELS.entries()){
    const s=(first+i)%2;if(kinds[i]==='in'&&!side[s].some(p=>p.t==='in'))kinds[i]=undefined;
    const seen=k=>got.filter(g=>g.opts[0].k===k).length,same=p=>got.filter(g=>g.n===p.n).length,min=kinds[i]?-9:Math.max(-9,...got.filter(g=>!g.t).map(g=>g.hard));
    const list=side[s].filter(p=>p.t===kinds[i]&&(p.t!=='help'||loose||p.opts[0].a===answer)&&!got.some(g=>g.id===p.id)),at=Math.round(level*(list.length-1));
    // the closest few to the right difficulty, taking the kind of play we've had least
    const near=list.map((p,n)=>[p,Math.abs(n-at)]).sort((a,b)=>(a[0].hard<min)-(b[0].hard<min)||a[1]-b[1]).slice(0,i===0||i===4?3:5).map(x=>x[0]);
    if(!near.length)return null;
    const p=mix(near,rnd).sort((a,b)=>same(a)-same(b)||seen(a.opts[0].k)-seen(b.opts[0].k))[0];
    got.push({...(rnd()<.5?flip(p):p),side:s});
  }
  return got;
}
const parseTeam=c=>[String(+c.slice(3)>=80?1900+ +c.slice(3):2000+ +c.slice(3)),c.slice(0,3)];
// day n: two random teams (never the same franchise nickname) and which files its plays come from
function dayPlan(n,pool,names){
  const rnd=random(n*7919+17),a=pool[rnd()*pool.length|0];let b;do b=pool[rnd()*pool.length|0];while(names(a)===names(b));
  const order=mix(Array.from({length:BANK},(_,i)=>i+1),random(Math.floor(n/BANK)+1)),k=n*2%BANK,more=mix(Array.from({length:SPECIAL},(_,i)=>i+1),random(Math.floor(n/SPECIAL)+99)),m=n%SPECIAL;
  return {sides:[parseTeam(a),parseTeam(b)],files:[...order.slice(k),...order.slice(0,k)],more:[...more.slice(m),...more.slice(0,m)],rnd};
}
if(typeof module!=='undefined')module.exports={SPECIAL,looks,value,pickFive,dayPlan,random,BANK};
