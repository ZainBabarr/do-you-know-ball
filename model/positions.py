import pandas as pd,re,unicodedata
norm=lambda s:re.sub(r'[^a-z ]','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()).strip()
T=pd.read_csv('history/Player Totals.csv');T=T[(T.season==2016)&~T.team.str.contains('TM')];P={'PG':0,'SG':1,'SF':2,'PF':3,'C':4}
pos16={norm(r.player):P.get(str(r.pos).split('-')[0],2)+.01*r.trb/max(r.mp,1) for r in T.itertuples()}
