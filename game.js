{
const $=s=>document.querySelector(s), NS='http://www.w3.org/2000/svg', SECONDS=15, FPS=12.5;
const START=Date.UTC(2026,11,29)/864e5;   // the first day, so today is number 1 + days since
const panel=$('#panel'), men=$('#men'), lines=$('#lines');
const esc=s=>String(s).replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
const el=(n,a={},p)=>{const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);p&&p.append(e);return e};
const store={get(k,d){try{return JSON.parse(localStorage.getItem('dykb2.'+k))??d}catch{return d}},set(k,v){try{localStorage.setItem('dykb2.'+k,JSON.stringify(v))}catch{}}};
const load=u=>fetch(u).then(r=>{if(!r.ok)throw 0;return r.json()});
const sum=a=>a.reduce((x,y)=>x+y,0);

/* ---------- days: a new matchup at midnight Eastern (UTC-5) ---------- */
const dayNow=()=>Math.floor((Date.now()-18e6)/864e5);
const dateOf=d=>new Date(d*864e5).toLocaleDateString('en-US',{month:'long',day:'numeric',timeZone:'UTC'});
const untilNext=()=>{const m=Math.ceil(((dayNow()+1)*864e5+18e6-Date.now())/6e4);return `${m/60|0}h ${m%60}m`};
let today=dayNow(), daily=null, rosters=null;   // daily: {teams, five, plays}
// the saved round: picks so far, one letter each (s shoot, d drive, 1-4 pass, x too slow), seconds used, and when the current play froze
const saved=()=>{const s=store.get('round2',null);return s&&s.d===today?s:{d:today,p:'',t:0,posted:false}};

/* ---------- teams ---------- */
const season=y=>`${y-1}-${String(y).slice(2)}`;
const club=(y,t)=>t==='CHA'&&y<2015?BOBCATS:TEAMS[t];
const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)), far=(a,b)=>Math.hypot(...rgb(a).map((v,i)=>v-rgb(b)[i]));
const inkOn=h=>{const [r,g,b]=rgb(h);return .299*r+.587*g+.114*b>150?'#141414':'#ffffff'};
// name, scoreboard label, full name and colour; the second team changes colour if the two look alike
function dress(sides){
  const t=sides.map(([y,k])=>({name:club(y,k)[0],tag:`${k} '${y.slice(2)}`,full:`${season(+y)} ${club(y,k)[0]}`,c:club(y,k)[1],alt:club(y,k)[2]}));
  if(far(t[0].c,t[1].c)<130&&far(t[0].c,t[1].alt)>far(t[0].c,t[1].c))t[1].c=t[1].alt;return t;
}
async function deal(sides,files,more,rnd){
  rosters=rosters||await load('rosters.json');
  const five=sides.map(([y,t])=>rosters[y][t][1]);let plays=[],got=null;
  for(let i=0;i<SPECIAL&&!got;i++){
    const got3=await Promise.all([load(`bank/${files[i*2]}.json`),load(`bank/${files[i*2+1]}.json`),load(`special/${more[i]}.json`)]);plays=plays.concat(...got3);
    got=pickFive(plays,five,rnd)||(i>1?pickFive(plays,five,rnd,true):null);
  }
  if(!got)throw 0;
  return {teams:dress(sides),five:five.map(f=>f.map(p=>p[0])),plays:got};
}

/* ---------- grading ---------- */
// 100 for the best play (or one too close to call), falling to 0 when it gives up 0.4 points
// (inbounds and defense options sit closer together, so they fall off faster)
const LOSS={in:.2,help:.12};
const grade=(p,o)=>{if(!o)return 0;const gap=Math.abs(p.opts[0].v-o.v);return gap<.03?100:Math.max(0,Math.round(100*(1-gap/(LOSS[p.t]||.4))))};
const find=(p,k,i)=>p.opts.find(o=>o.k===k&&o.p===(k==='pass'||k==='def'?i:0));
const fromCode=(p,c)=>c==='s'?find(p,'shot'):c==='d'?find(p,'drive'):c==='x'?null:find(p,p.t==='help'?'def':'pass',+c);
const code=o=>!o?'x':o.k==='shot'?'s':o.k==='drive'?'d':String(o.p);
const total=(ps,picks)=>sum(ps.map((p,i)=>grade(p,fromCode(p,picks[i]))));
const label=(p,o)=>!o?'Too slow':o.k==='shot'?'Shoot':o.k==='drive'?'Drive':o.k==='def'?(o.a==='help'?'Help on the drive':'Stay on '+p.pl[p.man][0]):'Pass to '+p.pl[o.p][0];
const color=g=>g>=85?'#58d68d':g>=55?'#f2c14e':'#ff7b6b';

/* ---------- court ---------- */
let play=null, track=[], raf=0, timer=0, demo=true, dots=[];
function setup(p,teams){
  play=p;men.replaceChildren();lines.replaceChildren();const co=teams[p.side].c,cd=teams[1-p.side].c;
  // take the jitter out of the ball
  track=p.F.map((r,i,F)=>{const a=F[Math.max(0,i-1)],b=F[Math.min(F.length-1,i+1)],o=[...r];for(const k of [0,1,22])o[k]=(a[k]+2*r[k]+b[k])/4;return o});
  dots=p.pl.map(([,no],i)=>{
    const off=i<5,c=off?co:cd,g=el('g');
    el('circle',{r:off?1.5:1.3,fill:c,stroke:off?'#fff':'#141414','stroke-width':off?.42:.14,class:'dot'},g);
    const t=el('text',{y:.5,'font-size':off?1.4:1.25,'font-weight':600,fill:inkOn(c)},g);t.textContent=no;return g});
  [...dots.slice(5),...dots.slice(0,5)].forEach(g=>men.append(g));
}
function draw(t){
  // a smooth curve through four frames instead of straight lines between two
  const n=track.length-1,i=Math.min(n,Math.floor(t)),f=t-i,A=track[Math.max(0,i-1)],B=track[i],C=track[Math.min(n,i+1)],D=track[Math.min(n,i+2)];
  const v=k=>{const a=A[k],b=B[k],c=C[k],d=D[k];return (b+.5*f*(c-a+f*(2*a-5*b+4*c-d+f*(3*(b-c)+d-a))))/10};
  dots.forEach((g,i)=>g.setAttribute('transform',`translate(${v(2+2*i)} ${v(3+2*i)})`));
  const x=v(0),y=v(1),z=Math.max(0,v(22)),h=Math.min(1,Math.max(0,(9-z)/4)),near=h*h*(3-2*h);   // held low: sit beside the player
  $('#shade').setAttribute('transform',`translate(${x+near*1.1} ${y+near*.3})`);
  $('#rock').setAttribute('transform',`translate(${x+near*1.1} ${y-z*.12-near*.4}) scale(${1+z*.035})`);
}
let stopAt=1e9;
function run(from,to,done,each){
  cancelAnimationFrame(raf);const t0=performance.now();
  const step=n=>{const t=Math.min(to,from+Math.max(0,n-t0)/1000*FPS);draw(t);if(!demo)tick(Math.min(t,stopAt));each&&each((t-from)/(to-from));t<to?raf=requestAnimationFrame(step):done&&done()};
  raf=requestAnimationFrame(step);
}
function tick(t){
  const s=Math.min(play.t==='in'?0:99,(play.fz-t)/FPS),sc=Math.max(0,play.sc+s),g=Math.max(0,play.gc+s);
  $('#sc').textContent=sc<5?sc.toFixed(1):Math.floor(sc);$('#clock').textContent=`${Math.floor(g/60)}:${String(Math.floor(g%60)).padStart(2,'0')}`;
}
function hud(){
  $('#hud').hidden=false;
  [['#tO',play.side,play.s[0]],['#tD',1-play.side,play.s[1]]].forEach(([q,i,n])=>{const e=$(q),t=game.teams[i],s=e.querySelector('strong');e.style.background=t.c;e.style.color=inkOn(t.c);e.title=t.full;e.querySelector('b').textContent=t.tag;s.textContent=n;s.className='';stopAt=1e9});
  $('#qtr').textContent=['1st','2nd','3rd','4th'][play.q-1]+(play.bonus?', bonus':'');tick(0);
}
const pos=i=>[play.F[play.fz][2+2*i]/10,play.F[play.fz][3+2*i]/10];
// the name and shooting percentage go under a player, or above when a teammate is right below
function side(i){const [x,y]=pos(i);if(y>39)return -1;for(let j=0;j<5;j++)if(j!==i){const [a,b]=pos(j);if(Math.abs(a-x)<8.5&&b>y&&b-y<6.5)return -1}return 1}
function tag(i,fill){
  const [x]=pos(i),up=side(i)<0,o=play.pct?{pct:play.pct[i]}:i?find(play,'pass',i):find(play,'shot'),n=play.pl[i][0],pct=!o||o.pct===undefined?'':o.pct===null?'no threes':o.pct+'%'+(play.pct&&!i?' at rim':''),w=Math.max(n.length*.52,pct.length*.6),dx=x-w<-2.6?-2.6-x+w:x+w>52.6?52.6-x-w:0;
  [[n,1.55,up&&pct?-3.75:up?-2.1:3.4],[pct,1.7,up?-2.1:5.1]].forEach(([s,z,y],k)=>{const t=el('text',{x:dx,y,'font-size':z,class:'halo'},dots[i]);t.textContent=s;t.style.fill=fill||(k?'#ffe08a':'');t.dataset.n=1});
}
const clearTags=()=>men.querySelectorAll('[data-n],.ring,.hit').forEach(e=>e.remove());
function arrow(o,c,w){
  if(!o)return;const [x,y]=pos(o.k==='def'?play.you:0),[a,b]=o.k==='pass'?pos(o.p):o.k==='def'?pos(o.a==='help'?0:play.man):[25,5.25],L=Math.hypot(a-x,b-y)||1,u=(a-x)/L,v=(b-y)/L,e=L-(o.k==='pass'||o.k==='def'?2.2:1.4);if(e<2.4)return;
  const X=x+u*e,Y=y+v*e;
  el('path',{d:`M${x+u*2} ${y+v*2}L${X-u*.9} ${Y-v*.9}`,stroke:c,'stroke-width':w,'stroke-dasharray':o.k==='pass'?'1 .7':o.k==='shot'?'.3 .7':'none','stroke-linecap':'round',fill:'none'},lines);
  el('path',{d:`M${X} ${Y}L${X-u*1.5-v*.8} ${Y-v*1.5+u*.8}L${X-u*1.5+v*.8} ${Y-v*1.5-u*.8}Z`,fill:c},lines);
}

/* ---------- home ---------- */
let mode='daily', game=null, turn=0, picks='', secs=0, demoAt=0;
function stop(){clearTimeout(timer);clearInterval(timer);cancelAnimationFrame(raf)}
// while playing, the page is exactly one screen tall and nothing scrolls
function page(playing,bare){demo=!playing;$('#hud').hidden=true;$('#more').hidden=playing||!!bare;$('#home').hidden=!playing&&!bare;$('#hw').hidden=playing||!!bare;if(playing||bare)$('#lb').hidden=true;$('#top').className=playing?'play':'';document.documentElement.classList.toggle('fit',playing)}
let show=null;
function loop(){if(!demo||!show)return;const p=show.plays[demoAt++%show.plays.length];setup(p,show.teams);run(0,p.F.length-1,()=>{timer=setTimeout(loop,700)})}
const card=g=>`<div class="match">${g.teams.map((t,i)=>`<div style="background:${t.c};color:${inkOn(t.c)}"><b>${esc(t.full)}</b><span>${esc(g.five[i].join(', '))}</span></div>`).join('')}</div>`;
function home(){
  stop();mode='daily';page(false);loop();const s=saved(),done=daily&&s.p.length>=PER_DAY;
  panel.innerHTML=`<h1>Do You Know Ball?</h1><p class="lead">Two random teams from any era. Five plays. Make the right call on each one.</p>
  ${daily?card(daily):''}
  ${done?`<button class="go" id="again">You scored ${total(daily.plays,s.p)}. See results</button>${countdown()}`:`<button class="go" id="go" ${daily?'':'disabled'}>${s.p||s.ask?'Continue':`Play today's matchup`}</button>`}
  <button class="alt" id="any">Pick your own teams</button>`;
  if(done)$('#again').onclick=results;else $('#go').onclick=()=>{if(dayNow()!==today)return newDay();const s=saved();game=daily;picks=s.p;secs=s.t;turn=picks.length;begin()};
  $('#any').onclick=teams;showBoard();
}
const countdown=()=>`<div class="next"><span>Next matchup in</span><b data-left>${untilNext()}</b></div>`;
setInterval(()=>{const e=$('[data-left]');if(e)e.textContent=untilNext()},2e4);

/* ---------- playing ---------- */
function begin(){stop();page(true);scrollTo({top:0,behavior:'instant'});watch()}
const where=()=>`<div class="where"><b>Play ${turn+1} of ${PER_DAY}</b><span>${mode==='daily'?dateOf(today):'Your matchup'}</span><div class="pips">${Array.from({length:PER_DAY},(_,i)=>`<i style="${i<picks.length?'background:'+color(grade(game.plays[i],fromCode(game.plays[i],picks[i]))):i===turn?'background:var(--ink)':''}"></i>`).join('')}</div></div>`;
function watch(){
  setup(game.plays[turn],game.teams);hud();
  const a=mode==='daily'&&saved().ask;
  if(a&&a.turn===turn)return ask(a.at);   // the play already froze once: no second look
  panel.innerHTML=where()+`<h2>${play.t==='help'?`You're on defense`:esc(play.n)}</h2><p class="lead">${play.t==='help'?'':esc(game.teams[play.side].name)+(play.t==='in'?' inbound it.':' have the ball.')}</p>`;
  draw(0);timer=setTimeout(()=>run(0,play.fz,()=>ask()),turn?350:900);
}
function ask(since){
  if(demo)return;draw(play.fz);tick(play.fz);
  if(mode==='daily'&&!since)store.set('round2',{...saved(),ask:{turn,at:Date.now()}});
  const me=play.t==='help'?play.you:0;
  el('circle',{r:2.25,class:'ring'},dots[me]);tag(me);if(me){tag(0);dots[me].querySelector('.ring').style.cssText='stroke:#fff;stroke-width:.6'}
  for(let i=1;i<5;i++){
    const g=dots[i];tag(i);if(me)continue;el('circle',{r:3,fill:'transparent',class:'hit'},g);
    g.setAttribute('class','tap');g.setAttribute('role','button');g.setAttribute('tabindex',0);g.setAttribute('aria-label','Pass to '+play.pl[i][0]);
    g.onclick=()=>choose(find(play,'pass',i));g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(find(play,'pass',i))}};
  }
  const drive=find(play,'drive'),you=esc(play.pl[me][0]),bar='<div class="time"><i></i></div>';
  if(me){
    panel.innerHTML=where()+`<h2>You're ${you}, guarding ${esc(play.pl[play.man][0])}. ${esc(play.pl[0][0])} is driving.</h2>${bar}<div class="two" id="defs">${[...play.opts].sort((a,b)=>a.p-b.p).map(o=>`<button data-d="${o.p}">${esc(label(play,o))}</button>`).join('')}</div>`;
    panel.querySelectorAll('[data-d]').forEach(b=>b.onclick=()=>choose(find(play,'def',+b.dataset.d)));
  }else if(play.t==='in')panel.innerHTML=where()+`<h2>You're ${you}, inbounding. Who gets the ball?</h2>${bar}<p class="lead">Tap a teammate.</p>`;
  else{
    panel.innerHTML=where()+`<h2>You're ${you}. What's the best play?</h2>${bar}
  <div class="${drive?'two':'one'}"><button id="shoot">Shoot</button>${drive?'<button id="drive">Drive</button>':''}</div><p class="lead">Or tap a teammate to pass.</p>`;
    $('#shoot').onclick=()=>choose(find(play,'shot'));if(drive)$('#drive').onclick=()=>choose(drive);
  }
  const t0=since||Date.now();used=()=>Math.min(SECONDS,(Date.now()-t0)/1000);
  const count=()=>{const left=1-used()/SECONDS,b=$('.time i');if(b)b.style.transform=`scaleX(${left})`;if(left<=0)choose(null)};
  timer=setInterval(count,60);count();
}
let used=()=>0;
function choose(mine){
  clearInterval(timer);cancelAnimationFrame(raf);
  const p=play,top=p.opts[0],g=grade(p,mine),same=mine===top;
  picks+=code(mine);secs+=used();
  if(mode==='daily')store.set('round2',{d:today,p:picks,t:Math.round(secs*10)/10,posted:false});
  clearTags();dots.forEach(d=>{['class','tabindex','role','aria-label'].forEach(a=>d.removeAttribute(a));d.onclick=d.onkeydown=null});
  for(let i=0;i<5;i++)tag(i,top.k==='pass'&&top.p===i?'#8dffbd':'');if(p.t==='help')tag(p.you);
  if(mine&&!same)arrow(mine,'#ffffffe0',.35);arrow(top,'#1fae62',.6);
  const verdict=!mine?"Time's up":same?'Best play':g===100?'Just as good':g>=70?'Close':g>=40?'There was better':'Not that one';
  const bar=(c,t,o)=>`<div class="${c}"><span>${t}</span><b>${esc(label(p,o))}</b><em>${o?o.v.toFixed(2):''}</em>${o?`<p>${esc(o===top||g===100&&o.w?o.w:o.b||o.w||o.f.join(', '))}</p>`:''}</div>`;
  const max=Math.max(...p.opts.map(o=>o.v));
  panel.innerHTML=where()+`<div class="grade"><strong style="color:${color(g)}">${g}</strong><h2>${verdict}</h2></div>
  <div class="bars">${same?bar('best','Best play, your pick',top):bar('best','Best play',top)+bar('','Your pick',mine)}</div>
  <div class="two"><button class="alt" id="real"><i></i><span>See the play</span></button><button class="go" id="next">${turn+1<PER_DAY?'Next play':'See results'}</button></div>
  <p class="src">Real play: ${esc(p.src)}</p>
  <div class="more"><h3>${p.t==='help'?'Points allowed (estimate, lower is better)':'Expected points'}</h3><ol class="opts">${p.opts.map(o=>`<li class="${o===top?'top':''}"><span>${esc(label(p,o))}</span><u><i style="width:${Math.max(4,(o.v-.4)/(max-.4)*100)}%"></i></u><em>${o.v.toFixed(2)}</em></li>`).join('')}</ol></div>`;
  $('#next').onclick=()=>{cancelAnimationFrame(raf);turn++;turn<PER_DAY?watch():results()};$('#real').onclick=rest;
}
// Acts out the best play from the freeze, through to a make or a stop. This part is drawn, not real tracking.
// The ending follows the model's odds: a shot worth 1.2 points goes in 40% of the time from three, 60% from two.
// It is picked from the play itself, so everyone sees the same ending. Returns the frames, the points and when they score.
function actOut(p,o){
  const F=p.F,A=F[p.fz],B=F[Math.max(0,p.fz-4)],out=[],hoop=[25,5.25],def=o.k==='def',rnd=random([...p.id].reduce((a,c)=>a*31+c.charCodeAt(0)|0,p.side+7));
  const ease=x=>x<=0?0:x>=1?1:x*x*(3-2*x),lerp=(a,b,x)=>[a[0]+(b[0]-a[0])*x,a[1]+(b[1]-a[1])*x],dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const at=(r,i)=>[r[2+2*i]/10,r[3+2*i]/10],toward=(a,b,d)=>{const L=dist(a,b)||1;return lerp(a,b,Math.min(1,d/L))};
  // everyone who isn't in the play coasts to a stop
  const coast=(i,t)=>{const a=at(A,i),b=at(B,i),v=dist(a,b)*FPS/4,k=(1-Math.exp(-t/.35))*.35/(4/FPS)*Math.min(1,20/(v||1));return [a[0]+(a[0]-b[0])*k,a[1]+(a[1]-b[1])*k]};
  let now=0,off=Array.from({length:10},()=>[0,0]),P=Array.from({length:10},(_,i)=>at(A,i)),ball=[A[0]/10,A[1]/10,A[22]/10],moved=new Set();
  const D=[5,6,7,8,9],near=(q,skip=[])=>D.filter(i=>!skip.includes(i)).sort((i,j)=>dist(P[i],q)-dist(P[j],q))[0];
  // one piece of the play: step(positions, seconds, positions at the start) moves people and returns the ball
  const phase=(T,step)=>{
    const S=P.map(q=>[...q]),t0=now,n=Math.max(1,Math.ceil(T*FPS));
    for(let k=1;k<=n;k++){const t=k/FPS,Q=S.map((q,i)=>{if(moved.has(i))return [...q];const a=coast(i,t0),b=coast(i,t0+t);return [q[0]+b[0]-a[0],q[1]+b[1]-a[1]]});ball=step(Q,t,S);P=Q;out.push([ball[0]*10,ball[1]*10,...Q.flatMap(q=>[q[0]*10,q[1]*10]),ball[2]*10])}
    now+=n/FPS;
  };
  const pass=to=>{
    const from=[...ball],fly=Math.max(.35,dist(from,P[to])/34),g=near(P[to]);
    phase(.15+fly,(Q,t,S)=>{moved.add(g);const x=Math.min(1,Math.max(0,(t-.15)/fly)),spot=toward(Q[to],hoop,3.2),L=dist(S[g],spot);
      Q[g]=lerp(S[g],spot,ease(t/(fly+.7))*Math.min(1,9/(L||1)));return [...lerp(from,Q[to],x),from[2]+(5-from[2])*x+Math.sin(Math.PI*x)*dist(from,Q[to])*.09]});
    moved.add(to);
  };
  // run at the rim, bending around the defender; "stop" is how far from it he ends up
  const drive=(who,stop,help)=>{
    const a=[...P[who]],L=dist(a,hoop)||1,far=Math.max(0,1-stop/L),u=[(hoop[0]-a[0])/L,(hoop[1]-a[1])/L],g=near(a,def?[p.you]:[]),d=P[g],bend=(u[0]*(d[1]-a[1])-u[1]*(d[0]-a[0])>0?1:-1)*Math.min(3,L*.2),go=.35+L*far/15;
    const path=x=>{const q=lerp(a,hoop,x),b=bend*Math.sin(Math.PI*Math.min(1,x*1.1));return [q[0]+u[1]*b,q[1]-u[0]*b]};
    [who,g].forEach(i=>moved.add(i));if(def)moved.add(p.you);
    phase(go,(Q,t,S)=>{Q[who]=path(ease(t/go)*far);Q[g]=lerp(S[g],toward(path(ease((t-.25)/go)*far),a,def?1.8:2.6),ease(t/go));
      if(def)Q[p.you]=lerp(S[p.you],help?toward(path(far),hoop,3):toward(Q[p.man],hoop,3),ease(t/go));return [...Q[who],1.2+2*Math.abs(Math.cos(t*7))]});
  };
  const shoot=(who,odds)=>{
    const L=dist(P[who],hoop),three=L>23.7||Math.abs(P[who][0]-25)>=21.9&&P[who][1]<14.2,pts=three?3:2,made=odds===undefined?rnd()<Math.min(.92,o.v/pts):odds,h=L<6?5:7.5,fly=L<6?.35:.7+L*.016,z0=ball[2],from=[...ball];
    phase(.3,(Q,t)=>[...lerp(from,Q[who],Math.min(1,t/.3)),z0+(h-z0)*Math.min(1,t/.3)]);
    const release=out.length,s=[...ball];
    phase(fly,(Q,t)=>{const x=Math.min(1,t/fly);return [...lerp(s,hoop,x),h+(10-h)*x+Math.sin(Math.PI*x)*(L<6?2:7)]});
    const hit=out.length;
    if(made)phase(.9,(Q,t)=>[...hoop,Math.max(1,10-t*16)]);
    else{   // off the rim to the closest defender
      const w=rnd()*Math.PI,land=[25+Math.cos(w)*5,7+Math.sin(w)*4],g=near(land);moved.add(g);
      phase(.7,(Q,t,S)=>{const x=Math.min(1,t/.7);Q[g]=lerp(S[g],land,ease(x)*Math.min(1,14/(dist(S[g],land)||1)));return [...lerp(hoop,Q[g],x),10-4*x+Math.sin(Math.PI*x)*3]});
      phase(.5,(Q,t)=>[...Q[g],6-Math.min(1,t/.3)*3]);
    }
    return {pts:made?pts:0,release,hit};
  };
  let end;
  if(o.k==='shot')end=shoot(0);
  else if(o.k==='drive'){drive(0,2.2);end=shoot(0)}
  else if(o.k==='pass'){
    pass(o.p);const L=dist(P[o.p],hoop);
    if(L>29||L>16&&o.pct===null)drive(o.p,2.2);
    end=shoot(o.p);
  }else{   // help: he shoots over two or kicks it to the man you left. Stay: he has to finish over his own defender
    const L=dist(P[0],hoop),stop=Math.max(3.5,L*.45);drive(0,stop,o.a==='help');
    if(o.a==='help'&&rnd()<.5){pass(p.man);end=shoot(p.man)}else end=shoot(0);
  }
  return {F:[...F.slice(0,p.fz+1),...out],...end};
}
function rest(){
  const p=play,b=$('#real'),fill=b.firstChild,score=$('#tO strong'),from=p.fz,a=actOut(p,p.opts[0]);let over=false;
  clearTags();lines.replaceChildren();b.disabled=true;score.textContent=p.s[0];score.className='';track=a.F;
  stopAt=from+Math.min(a.release,(p.sc-.1)*FPS);   // the clock stops once the shot is up
  run(from,track.length-1,()=>{if(play!==p||demo)return;b.disabled=false;b.lastChild.textContent='Watch again'},x=>{
    fill.style.transform=`scaleX(${x})`;
    if(over||x*(track.length-1-from)<a.hit)return;over=true;
    if(a.pts){score.textContent=p.s[0]+a.pts;score.className='up'}
    const t=el('text',{x:25,y:42,'font-size':5,class:'halo end'},lines);t.textContent=a.pts?`+${a.pts}`:p.t==='help'?'Stop!':'Missed';if(a.pts)t.style.fill='#ffe08a';
  });
}

/* ---------- results ---------- */
function results(){
  if(mode==='daily'){game=daily;picks=saved().p}
  stop();page(false,mode!=='daily');loop();scrollTo({top:0,behavior:'instant'});
  const g=game.plays.map((p,i)=>grade(p,fromCode(p,picks[i]))),me=sum(g),vs=game.teams.map(t=>t.full).join(' vs ');
  panel.innerHTML=`<div class="grade"><strong style="color:${color(me/PER_DAY)}">${me}<small> / 500</small></strong></div><h2>${esc(vs)}</h2>
  <div class="dots">${g.map(v=>`<span style="background:${color(v)}">${v}</span>`).join('')}</div>
  ${mode==='daily'?`<div id="post"></div>${countdown()}<div class="two"><button class="alt" id="copy">Copy score</button><button class="alt" id="back">Home</button></div>`
  :`<button class="go" id="again">Play again</button><div class="two"><button class="alt" id="change">Change teams</button><button class="alt" id="back">Home</button></div>`}`;
  $('#back').onclick=home;
  if(mode!=='daily'){$('#again').onclick=playOwn;$('#change').onclick=teams;return}
  const link=/^https?:/.test(location.protocol)&&!/claude|localhost/.test(location.hostname)?'\n'+location.host+location.pathname.replace(/\/$/,''):'';
  $('#copy').onclick=async e=>{const b=e.target;try{await navigator.clipboard.writeText(`DYKB? #${today-START+1} ${me}/500\n${g.map(v=>v>=85?'🟩':v>=55?'🟨':'🟥').join('')}${link}`);b.textContent='Copied'}catch{b.textContent="Couldn't copy"}};
  form(saved());showBoard();
}

/* ---------- pick your own teams ---------- */
let sides=store.get('sides',[['1996','CHI'],['2016','GSW']]);
function teams(){
  stop();mode='own';page(false,true);loop();scrollTo({top:0,behavior:'instant'});
  const years=Object.keys(rosters).sort((a,b)=>b-a);
  const list=(y,t)=>Object.entries(rosters[y]).sort((a,b)=>a[1][0]<b[1][0]?-1:1).map(([k,v])=>`<option value="${k}" ${k===t?'selected':''}>${esc(v[0])}</option>`).join('');
  const block=i=>`<fieldset><legend>Team ${i+1}</legend><div class="pick"><label for="y${i}">Season<select id="y${i}">${years.map(y=>`<option value="${y}">${season(+y)}</option>`).join('')}</select></label><label for="t${i}">Team<select id="t${i}"></select></label></div><p class="five" id="f${i}"></p></fieldset>`;
  const fill=()=>{[0,1].forEach(i=>{$('#y'+i).value=sides[i][0];$('#t'+i).innerHTML=list(...sides[i]);$('#f'+i).textContent=rosters[sides[i][0]][sides[i][1]][1].map(p=>p[0]).join(', ')});store.set('sides',sides)};
  panel.innerHTML=`<h2>Pick your own teams</h2><form id="teams">${block(0)}${block(1)}<div class="two"><button type="button" class="alt" id="rand">Random</button><button class="go" id="start">Play</button></div></form>`;
  fill();
  [0,1].forEach(i=>{
    $('#y'+i).onchange=e=>{const y=e.target.value,name=rosters[sides[i][0]][sides[i][1]][0],r=rosters[y],same=r[sides[i][1]]?sides[i][1]:Object.keys(r).find(k=>r[k][0].split(' ').pop()===name.split(' ').pop());sides[i]=[y,same||Object.keys(r)[0]];fill()};
    $('#t'+i).onchange=e=>{sides[i]=[sides[i][0],e.target.value];fill()}});
  $('#rand').onclick=()=>{const one=()=>{const y=years[Math.random()*years.length|0],k=Object.keys(rosters[y]);return [y,k[Math.random()*k.length|0]]};sides=[one(),one()];fill()};
  $('#teams').onsubmit=e=>{e.preventDefault();playOwn()};
}
const shuffled=n=>mix(Array.from({length:n},(_,i)=>i+1),Math.random);
async function playOwn(){
  const b=$('#start')||$('#again');b.disabled=true;
  try{const g=await deal(sides,shuffled(BANK),shuffled(SPECIAL),Math.random);if(!b.isConnected)return;game=g;mode='own';picks='';secs=0;turn=0;begin()}
  catch{b.disabled=false;b.textContent="Couldn't load. Try again"}
}

/* ---------- leaderboard ---------- */
const myId=()=>{let i=store.get('id',null);if(!i){i=[...crypto.getRandomValues(new Uint8Array(12))].map(b=>b.toString(16).padStart(2,'0')).join('');store.set('id',i)}return i};
const url=d=>`${DATABASE.replace(/\/+$/,'')}/ball/daily/d${d}`;
function form(s){
  const box=$('#post');if(!box)return;
  if(s.posted||!DATABASE){box.remove();return}
  box.innerHTML=`<form><label for="who">Join today's leaderboard</label><input id="who" name="who" maxlength="16" autocomplete="nickname" placeholder="Your name" required><button class="go">Post</button><p id="err" hidden style="grid-column:1/-1"></p></form>`;
  $('#who').value=store.get('name','');
  box.firstChild.onsubmit=async e=>{
    e.preventDefault();const n=$('#who').value.trim().replace(/\s+/g,' ').slice(0,16),b=box.querySelector('button'),err=$('#err');if(!n)return;
    store.set('name',n);b.disabled=true;b.textContent='Posting…';err.hidden=true;
    try{
      const r=await fetch(`${url(s.d)}/${myId()}.json`,{method:'PUT',body:JSON.stringify({n,s:total(daily.plays,s.p),p:s.p,t:Math.min(60,s.t),d:s.d,at:{'.sv':'timestamp'}})});
      if(!r.ok)throw 0;store.set('round2',{...s,posted:true});box.remove();await showBoard();$('#leaderboard').scrollIntoView();
    }catch{b.disabled=false;b.textContent='Post';err.hidden=false;err.textContent=dayNow()!==s.d?"That day's leaderboard has closed.":"Couldn't post your score. Try again in a minute."}
  };
}
// the whole section stays hidden until someone has posted a score today
async function showBoard(){
  let rows=[];
  if(DATABASE&&daily)try{
    const all=await load(`${url(today)}.json?orderBy="s"&limitToLast=100`)||{};
    // scores are worked out again from each player's picks, so an edited score never shows
    rows=Object.entries(all).filter(([,r])=>r&&typeof r.p==='string'&&r.p.length===PER_DAY&&total(daily.plays,r.p)===r.s).map(([id,r])=>({...r,me:id===myId()})).sort((a,b)=>b.s-a.s||a.t-b.t||a.at-b.at);
  }catch{}
  const row=(r,i)=>`<li class="${r.me?'me':''}"><span>${i+1}</span><b>${esc(r.n)}${r.me?' (you)':''}</b><em>${r.s}</em><small>${r.t.toFixed(1)}s</small></li>`,mine=rows.findIndex(r=>r.me);
  $('#leaderboard').hidden=$('#lb').hidden=!rows.length;
  $('[data-board]').innerHTML=`<ol>${rows.slice(0,5).map(row).join('')}${mine>4?row(rows[mine],mine):''}</ol>`;
}

/* ---------- start ---------- */
async function newDay(){
  today=dayNow();daily=null;home();const n=today-START;
  try{const d=dayPlan(n,POOL,c=>TEAMS[c.slice(0,3)][0]);daily=await deal(d.sides,d.files,d.more,d.rnd);if(mode==='daily'&&demo)home()}
  catch{stop();panel.innerHTML="<h1>Do You Know Ball?</h1><p>Today's matchup didn't load. Refresh to try again.</p>"}
}
$('#brand').onclick=$('#home').onclick=e=>{e.preventDefault();scrollTo({top:0});home()};
// the court on the home page runs plays from a different file than today's, so nothing is given away
const quiet=dayPlan(today-START,POOL,c=>TEAMS[c.slice(0,3)][0]);
newDay().then(async()=>{const s=[['1996','CHI'],['2016','GSW']],d=await deal(s,quiet.files.slice(30).concat(quiet.files),quiet.more.slice(5).concat(quiet.more),Math.random);show=d;if(demo){clearTimeout(timer);loop()}}).catch(()=>{});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&demo&&mode==='daily'&&dayNow()!==today)newDay()});
}
