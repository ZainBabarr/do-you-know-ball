# Do You Know Ball?

A daily basketball IQ game. Every day picks two random NBA teams from any era, like the '03 Lakers and the '16 Warriors. Five plays run from above and freeze, and you have 15 seconds to pick the best option. One is on defense, and some days one is an inbounds pass. A trained model decides the best play for whoever has the ball, and your score goes on the day's leaderboard. You can also pick any two teams since 1979-80.

## Run it

```
python -m http.server
```

Then open http://localhost:8000. It has to run from a server because the page loads its plays from files. There is no build step, so it also works on GitHub Pages or Vercel as it is.

## Leaderboard

Scores are stored in a Firebase Realtime Database through its REST API, with no library. The address is in `config.js`, and `database.rules.json` holds the rules: one score per device per day, only for the current day, with no edits or deletes. The page also works out every score again from the player's picks, so an edited score never shows. The answers ship with the page, so a determined player can still look them up.

A new matchup starts at midnight Eastern Standard Time. The date is the random seed, so every browser builds the same matchup without a server.

## How the model works

1. `extract.py` turns player tracking (every player and the ball, 25 times a second) and play-by-play into about 142,000 half-court decisions: shots, drives and passes. Each is labelled with the points scored on the rest of the possession.
2. `model.py` trains gradient-boosted trees (LightGBM), one model per type of choice, on things like defender distance, passing lanes, help defense, shooter skill, shot clock and the bonus.
3. `plays.py` picks 1,128 clear plays from games the model never trained on.

4. `anyteam.py` makes them work for any team. The movement stays real, but the players are swapped by position for another team's starters. Each option is stored with its value for a range of shooters, so the page can work out the best play for any lineup without running the model. With the real 2015-16 players put back in, it matches the model to within 0.006 points on average.
5. `plays.js` runs in the browser: it picks the day's teams and plays, mirrors some of them, and finds the best play. It also orders the five from easy to hard. A play is hard when a worse option looks better at a glance (a good shooter with space, or an open lane) and second place is close.
6. `special_extract.py`, `special.py` and `special_pick.py` build the inbounds and defense plays in `special/`. Inbounds options use the same passing model. On defense you either help on a drive or stay on your man: the script moves you to each spot and asks the offense model what the best option is worth from there.
7. "See the play" is drawn by the page: it acts out the best play from the freeze, then a make or a miss. The ending is simulated from the model's odds, not what happened in the real game. Everything before the freeze is real tracking.
8. `scout.py` goes over every clip the way a coach would. It names the action (pick-and-roll, drive and kick, post-up), works out what the defense gave up for each option, and attaches the real player, game and date. Clips with no recognisable action are dropped, which leaves 658 offense plays, 174 defense plays and 21 inbounds.
9. The page only uses a play if the model's best option also has a visible basketball reason. It skips answers a fan would laugh at, like passing to a non-shooter, settling for a weak midrange shot, or missing a better shooter with more space.

## Results

Trained on 254 games, tested on 63 it never saw (28,692 decisions). Average points scored on the possession:

| What the player did | Model's #1 choice | Another choice |
|---|---|---|
| Any choice | 1.16 | 1.03 |
| Shot | 1.25 | 1.09 |
| Drive | 1.18 | 1.07 |
| Pass | 1.07 | 1.01 |

This shows the rankings carry real information. It does not prove the #1 choice causes the extra points.

## Limits

- The play names and explanations come from rules about positions and movement, not from people watching film. Some will be off.
- **Defense answers are not proven.** On 7,867 real help decisions, teams did not reliably give up fewer points when they made the pick. The page calls these numbers an estimate. The same test on switching, fighting through or trapping a screen found nothing useful, so those are not in the game.
- Inbounds answers are weaker than the rest. Passes the model valued higher did lead to more points on 4,331 real inbounds, but its top choice did about as well as the others within the same play.
- Contests and pump fakes are not possible: the data has no jumps or arms, only where players stand.
- One possession is mostly luck, so the model explains only about 1 to 2% of the variation in single shots, and less for passes and drives. It is useful for ranking choices, not predicting one play.
- The tracking data is from the 2015-16 season, the last one made public.
- Tracking only shows what players did. Shots and drives that players rarely try from a spot are marked down, because the few that were tried were the good ones.
- Foul trouble and timeouts are not part of the grade. Only 138 drives went at a defender in foul trouble, which is too few to learn from.
- Swapping teams only changes the shooting. It does not know about ball handling, passing or defense, and shot locations before 1996-97 are estimated from two-point and free throw percentages.

## Retrain it

From `model/`: `pip install -r requirements.txt`, put the 2015-16 SportVU `.7z` files in `games/` (from github.com/linouk23/NBA-Player-Movements) and the 2015-16 play-by-play as `pbp.csv` (from github.com/sumitrodatta/nba-alt-awards), and the `Data` folder from github.com/sumitrodatta/bball-reference-datasets as `history/`. Then run `extract.py`, `model.py`, `plays.py`, `plays.py daily`, `anyteam.py`, `special_extract.py`, `special.py`, `special_pick.py` and `scout.py` in that order.

Not affiliated with the NBA. Check the terms of the tracking data before using this commercially.
