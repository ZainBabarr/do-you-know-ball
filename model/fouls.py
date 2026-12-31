from collections import defaultdict
TECH={11,12,13,16,17,18,19,25,30};OFF={4,26}
def clock(s): m,s=s.split(':');return int(m)*60+float(s)
def table(pbp,games):
    f=pbp[(pbp.EVENTMSGTYPE==6)&pbp.GAME_ID.isin(games)];out=defaultdict(list)
    for r in f.itertuples():
        if r.EVENTMSGACTIONTYPE in TECH:continue
        out[r.GAME_ID].append((r.PERIOD,clock(r.PCTIMESTRING),int(r.PLAYER1_ID),int(r.PLAYER1_TEAM_ID) if r.PLAYER1_TEAM_ID==r.PLAYER1_TEAM_ID else 0,r.EVENTMSGACTIONTYPE not in OFF))
    return out
def state(tab,d):
    """fouls per player, and whether the defense is over the limit (offense in the bonus)"""
    pf=defaultdict(int);tf=l2=0
    for p,c,pl,tm,team in tab.get(d['game'],[]):
        if (p,-c)>=(d['per'],-d['gc']):continue
        pf[pl]+=1
        if p==d['per'] and tm!=d['team'] and team:
            tf+=1;l2+=c<=120
    return pf,(tf>=(5 if d['per']<=4 else 4)-1+0 and tf>=(4 if d['per']<=4 else 3)) or l2>=1
