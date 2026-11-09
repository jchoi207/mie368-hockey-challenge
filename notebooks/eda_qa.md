# ****EDA questions and answers

Q&A from exploring `my_own_eda.ipynb`. All seasons (2021-22 to 2026-27, through 2026-10-26), 12:00 AM pool only. Hit rate = share of pool days the player scored; a day in the pool without playing counts as a miss.

## Matthew Knies, 2023-24

**Q:** So in the rookies example, for example in 2023, it's saying that Matthew Knies was in the pool for 53 days of the NHL season, and he had a 17% hit rate? And was placed in tier 1?

**A:** Mostly yes, with two details:

- **Season "2023" means 2023-24.** The `season` column is the year the season starts.
- **53 days** is the number of days Knies was in the 12:00 AM pool. That includes 7 playoff days, and it isn't every game he played that year (he played about 80 regular-season games).
- **17% hit rate:** he scored on 9 of those 53 days. A day he was in the pool but didn't play counts as a miss, and that happened once.
- **Tier 1 for most of it, but not all.** His tier changed over the season:


| when             | type     | tier | days | scored |
| ---------------- | -------- | ---- | ---- | ------ |
| Oct 14 to Nov 19 | regular  | 3    | 7    | 2      |
| Nov 24           | regular  | 2    | 1    | 0      |
| Nov 30 to Apr 9  | regular  | 1    | 38   | 5      |
| Apr 20 to May 4  | playoffs | 2    | 7    | 2      |

The challenge moved him from tier 3 to tier 1 at the end of November. He then scored on only 5 of 38 tier-1 days (13%), well below the roughly 27% tier-1 average. He's one of the rookies placed in tier 1, and he underperformed there.

## Do any rookies not underperform when moved into higher tiers?

**Q:** Do any rookies not underperform when they are moved into higher tiers?

**A:** Yes, but only a handful, and only one clearly. There are 32 rookie-seasons where a rookie moved up a tier during the season. For each one, the comparison is their days after the move against the veteran hit rate for the tier they moved into.

**Rookies who held up or beat their new tier:**


| rookie           | season           | after move up                  | hit rate  | tier average |                                |
| ---------------- | ---------------- | ------------------------------ | --------- | ------------ | ------------------------------ |
| Cole Caufield    | 2021-22          | 17 days, tier 2 (1 day tier 1) | **65%**   | 16%          | p < 0.001, the only clear case |
| Logan Stankoven  | 2024-25          | 7 days, tier 2 (playoffs)      | 43%       | 13%          | p = 0.05                       |
| Beckett Sennecke | 2025-26          | 9 days, tier 1                 | 33%       | 26%          |                                |
| Zegras, Voronkov | 2021-22, 2023-24 | 6 days each, tier 1            | 33%       | 27%          |                                |
| Logan Cooley     | 2023-24          | 8 days, tiers 1 and 2          | 25%       | 17%          |                                |
| Podkolzin, Greig | 2021-22, 2023-24 | 23 and 11 days, tier 2         | 17 to 18% | 15.5%        | about average                  |

Apart from Caufield, these are too few days to be more than suggestive.

**Clear underperformers:**

- Marco Rossi: 0 for 12 in tier 1 (p = 0.045).
- Ryan McLeod: 0 for 18 in tier 2.
- Matthew Knies: 15% vs 25%.
- Wyatt Johnston: 8% vs 24%.

**Overall:**

- Before moving up, these rookies were beating their lower tier (16% vs an 11% average). The promotions were earned.
- After moving to **tier 1**, they score 17% against a 27% average (147 days). Promoted rookies underperform in tier 1.
- After moving to **tier 2**, they score 19% against 15%. But that's almost all Caufield. Without him it's 14%, slightly below average.

Rookies who reach tier 1 tend to be poor picks there, even when they earned the move. A rookie's recent hot streak is part of why they got moved up, and it tends to cool off afterwards.

**By move** (counted per rookie-season; 22 reached tier 2 and 17 reached tier 1, some making more than one move):


| move                        | rookie-seasons | days after move | hit rate, pooled               | hit rate, mean of rookies | veteran average | whole tier average |
| --------------------------- | -------------- | --------------- | ------------------------------ | ------------------------- | --------------- | ------------------ |
| tier 3 → tier 2            | 22             | 139             | 19.4% (13.8% without Caufield) | 16.9%                     | 15.1%           | 15.2%              |
| tier 2 → tier 1            | 7              | 54              | 25.9%                          | 27.1%                     | 27.2%           | 27.0%              |
| tier 3 → tier 1 (any path) | 10             | 93              | 11.8%                          | 14.4%                     | 27.0%           | 27.0%              |

- **Pooled** = all days after the move together (rookies with more days count more). **Mean of rookies** = each rookie's own hit rate, averaged, so one-day rookies count as much as Knies's 38 days.
- **Veteran average** = non-rookies in that tier, weighted to the same mix of regular-season and playoff days. **Whole tier** = everyone in that tier, rookies included.
- **"3 → 1" means any rookie who appeared in tier 3 that season before reaching tier 1**, whether or not he passed through tier 2. The tier-1 underperformance is almost entirely this group: Knies (5 of 38), Beniers (4 of 18), Rossi (0 of 12), Johnston (1 of 11), Kapanen (0 of 6). They score less than half the tier-1 average.
- Rookies who were **never below tier 2 (2 → 1)** score at the tier-1 average: Bunting (5 of 25), Sennecke (3 of 9), Zegras and Voronkov (2 of 6 each), Kent Johnson (1 of 5).

**The 3 → 1 group split by path:**


| path to tier 1          | rookies | tier-1 days | hit rate (pooled / mean of rookies) | veteran average |
| ----------------------- | ------- | ----------- | ----------------------------------- | --------------- |
| via tier 2              | 7       | 77          | 14.3% / 20.6%                       | 26.9%           |
| direct, never in tier 2 | 3       | 16          | 0% / 0%                             | 27.5%           |

The "via tier 2" sequences: Knies 3 → 2 (1 day) → 1 → 2. Johnston 3 → 2 → 3 → 2 → 1. Kapanen 3 → 2 → 1 → 2 → 3. Cooley and Evangelista 3 → 2 → 1. Beniers 2 → 3 → 1 (straight from tier 3 to tier 1). Caufield 2 → 3 → 2 → 1. The direct jumps are Rossi (0 of 12), Carlsson (0 of 3) and Yakemchuk (0 of 1): too few days to judge.

- **3 → 2** is about average once Caufield is set aside: 13.8% vs 15%. McLeod (0 of 18) and Hughes (1 of 12) offset Podkolzin (4 of 23) and Stankoven 2024-25 (3 of 7).

So the rule is sharper than "rookies flop in tier 1", and it isn't about direct jumps vs one step at a time. It's about whether the rookie was ever in tier 3 that season. Rookies the challenge never put below tier 2 hold up in tier 1. Rookies who started out as depth options and got bumped up to tier 1, through tier 2 or not, hit about half the tier-1 average.

**Follow-up Q:** When you say tier 3 → tier 1, do you mean tier 3 → 2 → 1, or a direct jump to 1?

**A:** Both. It means any rookie who appeared in tier 3 that season before reaching tier 1. 7 of the 10 passed through tier 2 first, often briefly (Knies: one day). Only 3 jumped straight from 3 to 1, and they total just 16 days. See the path split above.

**Follow-up Q:** So there are 93 instances of rookies in tier 1 (path agnostic)?

**A:** No. 93 is the number of tier-1 days for the 10 rookies who had been in tier 3 earlier that season. It's not the number of rookies, and it's not all rookie appearances in tier 1. The full count:


| rookies in tier 1                                                                       | rookie-seasons | tier-1 days | hit rate  | veteran average |
| --------------------------------------------------------------------------------------- | -------------- | ----------- | --------- | --------------- |
| had been in tier 3 earlier that season (any path)                                       | 10             | 93          | 11.8%     | 27.0%           |
| had been in tier 2 only                                                                 | 7              | 54          | 25.9%     | 27.2%           |
| no earlier lower tier (started the season in tier 1, or tier-1 days before a move down) | 11             | 55          | 14.5%     | 27.3%           |
| **all rookies in tier 1**                                                               | **27**         | **202**     | **16.3%** | **27.1%**       |

Some rookie-seasons show up in two rows (Kent Johnson had 2 tier-1 days before his move to tier 2 and 5 after it), so the rows add to 28 but the total is 27. The 202 days match the "rookie vs not" table in the notebook.

The "no earlier lower tier" group is mostly high-profile rookies put straight into tier 1: Bedard (1 of 12), Jeannot (3 of 11), Stankoven 2024-25 (0 of 10), Raymond (2 of 7), Demidov (1 of 5). They also come in well below the tier-1 average.

Data problem (checked): this group also includes "Sebastian Aho" (2021-22) and "Elias Pettersson" (2023-24, 2024-25), each in tier 1 for one day. Both names belong to two players, a star forward and a rookie defenceman. These rows are the stars: HCH's own data sent the defenceman's ID under the star's name, and `clean.py` keeps any ID that belongs to a real player. Across all 10 shared names there are 7 such rows (Aho 2022-02-25 and 2022-04-16; Colin White 2022-10-13; Pettersson 2023-10-11, 2024-04-21, 2024-10-09, and a duplicate entry on 2025-10-09). On two of them the star scored but the row counts as a miss. Without them, rookie tier-1 days drop from 202 to 199. Proposed fix: in `clean.py` `pool()`, switch a row whose ID didn't play that day to the same-named player who played for the listed team.

Method: "after the move" means pool days after the rookie had already appeared in a lower tier that season. The move is from the lowest tier he'd appeared in so far to the tier he's in that day. Tier average is the non-rookie hit rate for that tier and game type. p is a two-sided binomial test against the tier average.

## Heuristic strategies beyond eda.ipynb

**Q:** Explore potential strategies to choosing players, beyond the statistics and features done in eda.ipynb, for example heuristic stuff.

**A:** Tested 11 heuristics on the 12:00 AM pool (regular season, all seasons). Each is judged on what it adds beyond tier and recent skill (expected goals over the last 20 games, scoring rate over the last 82). Full tables are in `my_own_eda.ipynb` section 2.

**Worth using**


| heuristic                                 | effect                                                                                        | how often                  | known when                               |
| ----------------------------------------- | --------------------------------------------------------------------------------------------- | -------------------------- | ---------------------------------------- |
| Player missed his team's last game        | scratched again 62% of the time (vs 3%); hits 12.5 / 5.6 / 2.0% by tier vs 27.5 / 16.1 / 8.4% | 4.5% of rows, 8% in tier 3 | days ahead; lineups confirmed at warmups |
| Opponent starts a backup goalie           | about +1 to 1.3 points per tier (p < 0.001, 4/5 seasons)                                      | 38% of games               | a few hours before puck drop             |
| Opponent on a back-to-back                | +0.09 logit (p = 0.016, 5/5 seasons); backup starts 58% of the time vs 34%                    | 18% of rows                | days ahead                               |
| Opponent goals against per game (last 20) | tier 1: 25.0% vs the stingiest quarter, 28.7% vs the leakiest (5/5 seasons)                   | continuous                 | days ahead                               |

**Myths, or no effect**

- **"Due" for a goal:** no. Longer droughts mean a slightly *lower* chance, even after skill controls (p < 0.001, 5/5 seasons).
- **Revenge game vs former team:** none (p = 0.98).
- **Own team on a back-to-back:** none (p = 0.40).
- **Afternoon games, birthdays:** none.
- **Head-to-head history vs the opponent:** no reliable effect (p = 0.10).
- **Players added later in the day:** same rate as 12:00 AM players (p = 0.70).
- **Stacking teammates:** scoring is nearly independent (correlation about 0.01), so it doesn't change expected hits.

**Backtest** (hits per day out of 3):


| rule                                | hits per day |
| ----------------------------------- | ------------ |
| random pool player                  | 0.51         |
| top expected-goals pick             | 0.71         |
| with the lineup filter              | 0.71         |
| with lineup and matchup multipliers | 0.73         |

Skill does most of the work. The heuristics add about 0.025 hits per day (roughly 4 more correct picks per season), and the matchup multipliers were set by hand on the same data, so that gain is optimistic. The practical rule: pick late in the day, after lineups and starting goalies are confirmed, and favour players facing a backup goalie or a leaky defence.

Method notes: skill stats are read from each player's last game before the day, so scratched players stay in as misses. An earlier version joined stats by game, which silently dropped scratched players and made pick rules look slightly better than a real pre-game rule could be. The fix also lowered the part c top-pick rates by about 0.5 to 1 point. "Opponent backup" means the opponent's starter isn't the goalie with the most team starts so far that season.

## How often was Knies in the pool as a rookie?

**Q:** So Matthew Knies was featured 7 times in 36 days from October 14 to November 19 when he was a rookie? How many games did the Leafs play? Is that not a high number of participations?

**A:** Yes, it's high, especially for a rookie. But in that window, being in the pool often was normal for a Leaf.

**The window (Oct 14 to Nov 19, 2023):** the Leafs played 16 games and Knies played all 16. He was in the 12:00 AM pool for 7 of them (44%), always in tier 3. Counting players added later in the day, it's 9 of 16. He scored in 2 of the 7 games he was listed for at 12:00 AM (Nov 6 and Nov 19).

**Whole season:** he was in the 12:00 AM pool for 45 of his 80 regular-season games (56%). Compared with every skater who played 40+ games from 2021-22 to 2025-26:


| group                    | typical share of games in the pool                        |
| ------------------------ | --------------------------------------------------------- |
| rookies, median          | 0%                                                        |
| rookies, 90th percentile | 16%                                                       |
| all skaters, average     | 16%                                                       |
| **Knies 2023-24**        | **56%, the highest of any rookie, top 1% of all skaters** |

Next were Shane Pinto (48%) and Lane Hutson (46%).

**Within the Leafs, though, 7 of 16 was middle of the pack:**


| player                       | in pool, of 16 games |
| ---------------------------- | -------------------- |
| Marner                       | 13                   |
| Nylander                     | 12                   |
| Kampf                        | 12                   |
| Tavares, Domi, Giordano      | 10                   |
| Bertuzzi, Gregor             | 8                    |
| **Knies**, Järnkrok, Brodie | **7**                |
| Matthews                     | 6                    |

So the challenge was listing lots of Leafs, including depth players like Kampf and Giordano. Oddly, Matthews was listed only 6 times despite playing all 16. Possibly the Leafs (or Canadian teams generally) show up in the pool more than other teams, since it's a Tim Hortons game. Not yet tested.

Method: "share of games in the pool" = regular-season games a player played where he was in the 12:00 AM pool, divided by games played, for player-seasons with 40+ games.

## Are the Leafs, or Canadian teams, listed more in the pool?

**Q:** By team, are the Leafs just historically listed more in pools? Like is there a bias towards Canadian teams or something?

**A:** Yes, strongly, for all 7 Canadian teams and most of all for the Leafs.

**Size of the bias** (12:00 AM pool, regular season, 2021-22 to 2026-27):

- Canadian teams play 22% of team-games but fill **46% of pool spots**, about equally in every tier. Based on player quality alone, they'd fill 22%.
- A Canadian team gets 6.7 pool spots per game on average, vs 3.2 for a US team.
- For two skaters of equal quality, the one on a Canadian team is about **5 times as likely** to be listed. This holds in every season (4.3x to 6.3x). It controls for recent expected goals, recent scoring rate, recent ice time and the number of games that day.

**By team** (pool spots actually filled ÷ spots expected from player quality):


| team          | spots per game | expected   | ratio        |
| ------------- | -------------- | ---------- | ------------ |
| **TOR**       | 8.2            | 3.0        | **2.7x**     |
| MTL           | 5.6            | 2.6        | 2.2x         |
| CGY           | 5.6            | 2.7        | 2.1x         |
| OTT           | 5.8            | 2.8        | 2.1x         |
| VAN           | 5.7            | 2.8        | 2.0x         |
| WPG           | 5.6            | 2.9        | 1.9x         |
| EDM           | 5.7            | 3.1        | 1.9x         |
| every US team | 1.5 to 2.3     | 2.4 to 3.2 | 0.6x to 0.8x |

All 7 Canadian teams are listed about twice as often as their players' quality would suggest. The Leafs are higher again, at 2.6x to 2.9x in every season. Every US team is under-listed. Nashville, San Jose and Tampa Bay are the least represented (0.6x).

**This explains the rookie results.** All 10 rookies listed most often from 2021-22 to 2025-26 played for Canadian teams: Knies (TOR), Pinto (OTT), Hutson (MTL), Bunting (TOR), Greig (OTT), Perfetti (WPG), Podkolzin (VAN), McLeod (EDM), Caufield (MTL), Heineman (MTL). Knies being listed in 56% of his games is mostly the Leafs effect, not something special about him.

**Does it cost you?** No. Once a player is in the pool, Canadian and US players score at the same rate after accounting for skill (p = 0.90). Canadian players also aren't placed in tier 1 more than their skill suggests (p = 0.12). The extra Canadian players are padding, not bad picks. The real effect is crowding: on days with several Canadian games, US players get fewer spots, so the best US options may not be listed at all.

**Caveat:** 2026-27 so far is lower (32% of spots, 2.5x per-player odds), but that's only 26 days.

Method: player-level logit on every skater-game played on a pool day, `listed ~ ixg20 + gr82 + toi10 + toi10² + log(teams playing) + canadian`. The per-team expected spots come from the same model without the team term.

## Did Knies (and other rookies moved to tier 1) hit a rookie wall?

**Q:** When Knies was moved to tier 1, was he on a hot streak and did his scoring slow down (like he hit a rookie wall)? Is this a thing seen with other rookies moved to tier 1 where they hit a rookie wall in the season?

**A:** Knies was on a hot streak, but it was a lucky scoring run, not a rookie wall. Other rookies moved to tier 1 show the same pattern. League-wide, there's no rookie wall in the data: rookies who stay in the lineup get *better* in the second half.

**Knies, 2023-24 regular season** (moved to tier 1 on Nov 30):


| period                    | games | goals per game | expected goals per game | shots per game | ice time (min) | power-play time (min) |
| ------------------------- | ----- | -------------- | ----------------------- | -------------- | -------------- | --------------------- |
| before tier 1 (to Nov 28) | 20    | 0.30           | 0.19                    | 1.35           | 14.3           | 0.5                   |
| tier 1 era (Nov 30 on)    | 60    | 0.15           | 0.18                    | 1.47           | 13.5           | 0.6                   |

- Before the move he scored 6 goals on 3.8 expected, and 4 goals on 2.5 expected in his last 10 games. That's a hot streak driven by finishing above his chances.
- After the move his chances barely changed (0.19 to 0.18 expected per game, slightly more shots), but his goals halved. His season total was 15 goals on 14.7 expected: the early surplus and the later shortfall cancel out.
- He had one real dip: January had 0 goals in 13 games and expected goals fell to 0.09 per game. February recovered (3 goals, 0.23 expected per game). His ice time fell late in the season (11.7 min in April), but that came well after the move.

By month:


| month | games | goals | goals per game | expected per game | ice time |
| ----- | ----- | ----- | -------------- | ----------------- | -------- |
| Oct   | 9     | 2     | 0.22           | 0.15              | 13.2     |
| Nov   | 12    | 4     | 0.33           | 0.22              | 15.1     |
| Dec   | 11    | 2     | 0.18           | 0.22              | 14.9     |
| Jan   | 13    | 0     | 0.00           | 0.09              | 13.6     |
| Feb   | 12    | 3     | 0.25           | 0.23              | 14.4     |
| Mar   | 14    | 1     | 0.07           | 0.22              | 12.5     |
| Apr   | 9     | 3     | 0.33           | 0.14              | 11.7     |

**Everyone moved up to tier 1 during a season** (first tier-1 day after a tier-2 or tier-3 day that season; no game minimums, regular season and playoffs; totals across all games):


| group    | players | games before / after | goals per game, last 10 before → after | expected per game, before → after | finishing (goals ÷ expected), before → after | ice time, before → after |
| -------- | ------- | -------------------- | --------------------------------------- | ---------------------------------- | ---------------------------------------------- | ------------------------- |
| rookies  | 17      | 169 / 414            | 0.30 → 0.22                            | 0.25 → 0.22                       | 1.20 → 0.98                                   | 16.0 → 16.1              |
| veterans | 376     | 3,578 / 9,731        | 0.31 → 0.26                            | 0.27 → 0.26                       | 1.13 → 1.01                                   | 17.6 → 17.3              |

- Both groups get moved up after scoring more than their chances suggested, and both fall back to scoring at about expected afterwards.
- If rookies had kept their pre-move scoring rate, they'd have scored 136 goals after the move. They scored 90, almost exactly their 91.5 expected. Veterans: 2,541 scored vs 3,067 at the old rate and 2,526 expected.
- Rookies drop a bit more than veterans (0.085 vs 0.046 fewer goals per game, games-weighted). Their chances also dip slightly more (0.25 → 0.22). Ice time holds steady, so it isn't a demotion in role. The rookie vs veteran difference isn't significant (p = 0.57 on per-player changes).
- Averaging each rookie's own rate instead (mean of players), rookies go *up*, from 0.30 to 0.35. That's one game: Caufield scored 3 goals in his only game after the move. Games-weighted totals are the fair comparison.

Each rookie (last 10 games before the move, then all games after; playoff games included):


| rookie       | season  | goals / expected before | games after (playoff) | goals / expected after |
| ------------ | ------- | ----------------------- | --------------------- | ---------------------- |
| Caufield     | 2021-22 | 3 / 2.2                 | 1 (0)                 | 3 / 0.7                |
| Mercer       | 2021-22 | 0 / 2.5                 | 37 (0)                | 8 / 7.3                |
| Bunting      | 2021-22 | 6 / 3.5                 | 42 (6)                | 11 / 12.6              |
| Zegras       | 2021-22 | 3 / 1.9                 | 32 (0)                | 11 / 7.8               |
| Kent Johnson | 2022-23 | 3 / 1.4                 | 21 (0)                | 3 / 3.2                |
| Beniers      | 2022-23 | 2 / 2.8                 | 35 (14)               | 8 / 6.7                |
| Johnston     | 2022-23 | 4 / 3.5                 | 13 (13)               | 3 / 3.2                |
| Voronkov     | 2023-24 | 5 / 3.8                 | 27 (0)                | 4 / 7.7                |
| Carlsson     | 2023-24 | 4 / 1.5                 | 41 (0)                | 6 / 7.8                |
| Cooley       | 2023-24 | 7 / 3.2                 | 1 (0)                 | 0 / 0.0                |
| Evangelista  | 2023-24 | 1 / 4.7                 | 5 (5)                 | 1 / 0.5                |
| Rossi        | 2023-24 | 3 / 2.3                 | 64 (0)                | 15 / 15.5              |
| Knies        | 2023-24 | 4 / 2.5                 | 67 (7)                | 11 / 12.4              |
| Sennecke     | 2025-26 | 3 / 3.4                 | 15 (12)               | 5 / 4.6                |
| Yurov        | 2025-26 | 2 / 1.6                 | 3 (3)                 | 1 / 0.4                |
| Kapanen      | 2025-26 | 0 / 1.2                 | 7 (7)                 | 0 / 0.5                |
| Yakemchuk    | 2026-27 | 1 / 0.6                 | 3 (0)                 | 0 / 0.5                |

Most rookies were finishing above expected before the move (Cooley 7 on 3.2, Carlsson 4 on 1.5, Bunting 6 on 3.5) and scored about at expected afterwards. The exceptions moved up after a cold stretch (Mercer 0 on 2.5, Evangelista 1 on 4.7, Kapanen 0 on 1.2).

**Rookie wall, league-wide** (regular season 2021-22 to 2025-26, players with 60+ games; first half of each player's games vs second half):


| measure                 | rookies, 1st half | rookies, 2nd half | rookie change | veteran change | rookie vs veteran p |
| ----------------------- | ----------------- | ----------------- | ------------- | -------------- | ------------------- |
| goals per game          | 0.150             | 0.166             | +0.016        | +0.000         | 0.08                |
| expected goals per game | 0.152             | 0.170             | +0.018        | -0.000         | < 0.001             |
| shots per game          | 1.48              | 1.57              | +0.08         | -0.03          | < 0.001             |
| ice time (min)          | 15.0              | 15.8              | +0.7          | -0.1           | < 0.001             |

Rookies who stay in the lineup earn more ice time and create more chances as the season goes on. One caveat: this only counts rookies who reached 60 games. Rookies who struggled and were sent down drop out.

**For picking:** a rookie moved to tier 1 after a goal streak is usually riding finishing luck that won't last. Expected goals is a better guide than recent goals. Over a full season, rookies tend to improve, not hit a wall.

Method: expected goals is MoneyPuck individual xG. Promotion date = first 12:00 AM tier-1 day of the season after an earlier tier-2 or tier-3 day. "Before" = the player's last 10 games before that date (fewer if he had fewer); "after" = all games from that date on, regular season and playoffs. No minimum games on either side; a player needs at least 1 game on each side (1 veteran dropped).

**Follow-up Q:** So only 8 players were moved to tier 1 as a rookie in our dataset?

**A:** No. 17 rookies were moved up to tier 1 during a season, and 27 rookies appeared in tier 1 at some point (counted per rookie-season). The 8 are the ones the before/after comparison could use, because it needs regular-season games on both sides of the move.


| status                                         | rookies                                                            | why                                                                                                                                        |
| ---------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| used                                           | Bunting, Zegras, Mercer, Beniers, Voronkov, Rossi, Knies, Carlsson | at least 5 regular-season games before the move and 10 after                                                                               |
| not counted as moved up here                   | Kent Johnson                                                       | his first tier-1 day (2 days) came before his first tier-2 day. Counting his later tier-1 stint, he'd qualify (58 games before, 21 after). |
| moved up at the very end of the regular season | Caufield, Cooley (1 game left), Sennecke, Yakemchuk (3 left)       | too few games after. Yakemchuk is in the current season, so he has 3 games so far.                                                         |
| moved up during the playoffs                   | Johnston, Evangelista, Kapanen, Yurov                              | no regular-season games after                                                                                                              |

A lot of rookie moves to tier 1 happen late in the season or in the playoffs, which leaves no regular-season games after the move to measure. That small sample is why the rookie vs veteran difference isn't statistically meaningful.

**Update:** the game minimums have since been removed, and playoff games count, so the comparison above now covers all 17 rookies (and 376 veterans). The conclusion didn't change.

## Sophomores: same analysis as rookies

**Q:** Do the same analysis, more concise, in a section, but for sophomores.

**A:** Sophomores (second-year players) behave much more like veterans than rookies do. They're slightly weaker in tier 1, better than average in tier 3, and there's no sophomore slump.

**Who counts:** a player in the season after his rookie season (rookie-eligible the year before, played 25+ games, so lost rookie status). About 50 to 70 sophomores play each season. 12:00 AM pool, all seasons.

**Pool placement** (regular season):


|                                     | rookies          | sophomores       | veterans      |
| ----------------------------------- | ---------------- | ---------------- | ------------- |
| share of skater-games               | 9.4%             | 6.6%             | 84%           |
| share of goals                      | 6.6%             | 5.9%             | 88%           |
| share of tier 1 / 2 / 3             | 1.2 / 3.4 / 4.3% | 2.7 / 6.3 / 6.7% | 96 / 90 / 89% |
| first tier of the season: 1 / 2 / 3 | 6 / 34 / 60%     | 12 / 33 / 55%    | 29 / 31 / 40% |

Sophomores are still under-listed in tier 1, but in tiers 2 and 3 their share matches how much they score. Most still start the season in tier 3.

**Hit rate by tier vs veterans:**


| tier | sophomore days | sophomores | veterans | p    |
| ---- | -------------- | ---------- | -------- | ---- |
| 1    | 417            | 24.9%      | 27.2%    | 0.32 |
| 2    | 920            | 16.3%      | 15.1%    |      |
| 3    | 964            | 9.8%       | 7.7%     | 0.02 |

- Sophomores are good value in **tier 3**. They score about 2 points more often than veterans there.
- In tier 1 they're close to the veteran average. The shortfall comes from sophomores who moved up during the season:


| sophomores in tier 1              | player-seasons | days | hit rate | veteran average |
| --------------------------------- | -------------- | ---- | -------- | --------------- |
| no earlier lower tier that season | 26             | 232  | 27.6%    | 27.5%           |
| moved up from tier 2 only         | 18             | 130  | 21.5%    | 26.9%           |
| moved up after being in tier 3    | 11             | 55   | 21.8%    | 27.1%           |

Moved-up sophomores together: 21.6% vs 27.0% (p = 0.12). That's a smaller gap than for rookies (11.8% after tier 3, 25.9% from tier 2 only). Example: Knies as a sophomore (2024-25) was in tier 1 for 43 days and hit 12 (28%), right at the tier average.

**Before and after moving up to tier 1** (last 10 games before, all games after; no minimums, playoffs included):


| group      | players | goals per game | expected per game | finishing (goals ÷ expected) | ice time     |
| ---------- | ------- | -------------- | ----------------- | ----------------------------- | ------------ |
| rookies    | 17      | 0.30 → 0.22   | 0.25 → 0.22      | 1.20 → 0.98                  | 16.0 → 16.1 |
| sophomores | 29      | 0.32 → 0.27   | 0.31 → 0.25      | 1.02 → 1.09                  | 16.4 → 16.0 |
| veterans   | 347     | 0.31 → 0.26   | 0.27 → 0.26      | 1.14 → 1.00                  | 17.6 → 17.4 |

The reason differs from rookies. Sophomores weren't on a lucky scoring run before the move (finishing 1.02). They were genuinely getting more chances (0.31 expected per game), and the chances fell back afterwards (0.25). After the move they scored 192 goals: below the 244 their pre-move rate implied, but above their 176 expected.

**Sophomore slump?** No. Players with 40+ games in both their rookie and sophomore seasons (regular season):


| group                               | players | goals per game, last season → this | expected per game | ice time     |
| ----------------------------------- | ------- | ----------------------------------- | ----------------- | ------------ |
| sophomores (vs their rookie season) | 151     | 0.149 → 0.171                      | 0.147 → 0.171    | 15.1 → 15.9 |
| young veterans, 21 to 25            | 566     | 0.198 → 0.205                      | 0.188 → 0.199    | 17.2 → 17.5 |
| veterans, 26+                       | 1,698   | 0.189 → 0.182                      | 0.187 → 0.185    | 17.5 → 17.3 |

Sophomores improve on their rookie season (goals p = 0.003, expected goals p < 0.001), more than young veterans do (expected goals p = 0.01). As with the rookie wall, this only counts players who stuck in the lineup both years.

**For picking:** sophomores are fine picks. They're a good tier-3 option, and sophomores who start the season in tier 1 hit at the tier average. Be a little cautious with sophomores moved up to tier 1 mid-season, but much less so than with rookies.

Method: same as the rookie sections (veteran average weighted to the same mix of regular-season and playoff days; p from a two-sided binomial test vs the veteran average). "Veterans" here excludes rookies and sophomores.

## Goal droughts: what's the real chance of scoring next game?

**Q:** If a player hasn't scored in his past x games, what does the data say is his actual chance of scoring in the next game? Like a survival analysis type of thing.

**A:** A player is never "due". His chance next game is about his normal scoring rate, whatever his drought. For good scorers, a long drought is a mild warning sign, not a reason to pick him.

**Data:** every skater-game, 2021-22 to 2026-27, regular season and playoffs (240k games). The drought is the number of games since his last goal, carried across seasons. "Normal rate" is the share of his previous 82 games with a goal (at least 30 games of history).

**1. Raw chance of scoring next game, by drought length:**


| games without a goal | games  | scored next game | his normal rate | actual ÷ normal | actual ÷ chance from recent xG |
| -------------------- | ------ | ---------------- | --------------- | ---------------- | ------------------------------- |
| 0 (scored last game) | 37,645 | 22.4%            | 22.9%           | 0.98             | 1.02                            |
| 1                    | 29,198 | 21.2%            | 21.3%           | 0.99             | 1.02                            |
| 2                    | 23,031 | 19.2%            | 19.8%           | 0.97             | 0.99                            |
| 3 to 5               | 46,812 | 16.8%            | 17.4%           | 0.97             | 0.97                            |
| 6 to 10              | 40,536 | 13.7%            | 13.7%           | 1.00             | 0.97                            |
| 11 to 20             | 33,856 | 9.9%             | 9.7%            | 1.02             | 0.97                            |
| 21 to 30             | 14,032 | 7.0%             | 6.5%            | 1.08             | 1.00                            |
| 31+                  | 15,631 | 5.2%             | 3.5%            | 1.50             | 1.02                            |

The raw chance falls steeply, from 22% to 5%. But the "actual ÷ normal" column shows why: players on long droughts are mostly players who rarely score anyway (defencemen, fourth-liners). Against their own normal rate, the next-game chance is about the same at every drought length. The chance implied by recent expected goals (`1 − e^(−ixG)`, from the average ixG over his last 20 games) also matches at every length, within 4%.

The 1.50 at 31+ games doesn't mean those players are due. Their 82-game rate (3.5%) is so low it understates how often they actually score. Measured by expected goals instead, the ratio is 1.02.

**2. Same thing within skill level** (quartiles of normal rate; Q4 = best scorers, normal rate 22% or higher):


| skill          | 0     | 1 to 2 | 3 to 5 | 6 to 10 | 11 to 20 | 21+        |
| -------------- | ----- | ------ | ------ | ------- | -------- | ---------- |
| Q1 (under 7%)  | 6.6%  | 7.0%   | 6.5%   | 6.6%    | 6.2%     | 5.2%       |
| Q2 (7 to 13%)  | 12.0% | 11.3%  | 11.1%  | 11.4%   | 10.5%    | 9.6%       |
| Q3 (13 to 22%) | 19.0% | 18.2%  | 17.5%  | 16.8%   | 15.8%    | 14.1%      |
| Q4 (22%+)      | 30.5% | 30.0%  | 27.3%  | 26.1%   | 24.5%    | (21 games) |

Within a skill level, the chance never goes *up* with a longer drought. For low scorers it's flat. For good scorers it slowly drifts down: a top-quartile scorer goes from 30.5% after scoring to 24.5% after 11 to 20 games without one. A long drought for a good player often means something has changed (injury, lost power-play spot, new linemates) that his longer-run numbers haven't caught yet.

**3. Model view.** Logit of scoring next game on normal rate + recent ixG + log(1 + drought). The drought term is negative and significant (p < 0.001), but small. Predicted chance for a typical player in each quartile:


| skill | drought 0 | 5     | 10    | 20    |
| ----- | --------- | ----- | ----- | ----- |
| Q1    | 8.7%      | 7.8%  | 7.5%  | 7.2%  |
| Q2    | 11.9%     | 10.7% | 10.3% | 9.9%  |
| Q3    | 17.0%     | 15.3% | 14.8% | 14.2% |
| Q4    | 30.0%     | 27.5% | 26.7% | 25.8% |

Most of the drop comes in the first 5 games, then it flattens out. Controlling for recent ice time doesn't change this.

**4. Survival view: chance the drought ends within the next 5 games:**


| skill                   | 0     | 1 to 2 | 3 to 5 | 6 to 10 | 11 to 20 | 21+   |
| ----------------------- | ----- | ------ | ------ | ------- | -------- | ----- |
| Q3, actual              | 62.2% | 61.4%  | 60.4%  | 58.2%   | 55.5%    | 54.4% |
| Q3, if normal rate held | 63.1% | 62.9%  | 62.5%  | 61.9%   | 60.8%    | 59.3% |
| Q4, actual              | 81.7% | 80.3%  | 78.3%  | 76.8%   | 74.3%    | 71.4% |
| Q4, if normal rate held | 84.5% | 83.5%  | 82.1%  | 80.3%   | 78.5%    | 74.7% |

For good scorers, longer droughts last a bit longer than their normal rate predicts (about 3 to 5 points short over 5 games). Nothing in the data shows droughts "snapping" sooner than expected.

**For picking:**

- Ignore droughts as a reason to pick someone. "He's due" is the gambler's fallacy.
- Judge a player by his longer-run scoring rate and recent expected goals. Those already explain the next-game chance at every drought length.
- For a star on a 10+ game drought, knock a couple of points off his usual chance. Check whether his ice time or power-play role has changed.

## Stacking teammates, and what if they're on the same line?

**Q:** Is picking players from the same team in different pools sub-optimal ("only so many goals to go around")? As an extension, what if they're on the same line?

**A:** Teammates in general score about independently, so stacking them doesn't cost anything. Linemates score together *more* often than chance: if one scores, the other is more likely to as well. Expected correct picks don't change either way, but stacking linemates makes the day more all-or-nothing.

**Linemates:** two teammates count as linemates when they spent at least 40% of the less-used player's 5-on-5 time on the same forward line or defence pair that season. This comes from MoneyPuck's season line files (`seasonSummary/{year}/regular/lines.csv`, downloaded separately for this analysis, not part of `data/raw`). It's season-level, so it describes typical linemates, not who played together that night.

**Pool pairs** (12:00 AM pool, all seasons; two teammates in different tiers on the same day, both played):

| pair | pairs | both scored | if independent | ratio | neither scored | if independent |
| --- | --- | --- | --- | --- | --- | --- |
| linemates (40%+ shared) | 4,255 | 4.37% | 3.79% | **1.15** | 64.6% | 64.0% |
| sometimes together (10 to 40%) | 13,152 | 3.65% | 3.48% | 1.05 | 65.6% | 65.4% |
| rarely together (under 10%) | 79,668 | 2.30% | 2.21% | 1.04 | 69.4% | 69.3% |

The linemate ratio's 95% interval is about 1.02 to 1.29. Most linemate pairs in the pool are tier 1 + tier 2 (2,346 pairs), then tier 2 + tier 3 (1,380) and tier 1 + tier 3 (529).

**All teammate pairs in all games** (2.2 million pairs, 2021-22 to 2026-27), by how much ice time the pair shared:

| shared 5-on-5 time | pairs | both-score ratio |
| --- | --- | --- |
| never on a line together | 1,378,970 | 0.84 |
| under 10% | 355,157 | 1.10 |
| 10 to 25% | 237,656 | 1.13 |
| 25 to 40% | 105,431 | 1.20 |
| 40 to 60% | 71,814 | 1.23 |
| 60%+ | 46,847 | 1.29 |

The more time two players spend together, the more their scoring moves together. Their good nights and bad nights coincide: when a line is going, both get chances, and one's goal often comes off the other's set-up. Teammates who never share a line show a mild "only so many goals" effect (0.84). Those pairs are rare in the pool, and there the effect washes out (1.04).

**For picking:**
- Expected correct picks are the sum of each player's own chance, so stacking teammates or linemates neither adds nor subtracts. Pick the best player in each tier.
- Stacking linemates makes the outcome more all-or-nothing: slightly higher chance both hit (4.4% vs 3.8%), and slightly higher chance neither does (64.6% vs 64.0%). That helps only if the scoring rewards multiple hits on the same day. For maximizing total correct picks over a season, it doesn't matter.

Method: the ratio is P(both score) ÷ (P(first scores) × P(second scores)), so 1.0 means independent. The pool interval is a row bootstrap (500 resamples).

## Can you check for this current season, what pools is Sidney Crosby placed in?

In the 2026-27 season so far (clean data covers Oct 1 to Oct 27, 27 pool days), Crosby has appeared in the pool on 5 days (counting any listing time):

| Date | Tier | Opp | Listed at | Goals |
|---|---|---|---|---|
| Oct 5 | 1 | WPG | 7:00 PM | 0 |
| Oct 7 | 1 | WSH | 12:00 AM | 0 |
| Oct 16 | 2 | COL | 12:00 AM | 0 |
| Oct 19 | 1 | UTA | 7:00 PM, 7:30 PM | 0 |
| Oct 24 | 1 | NSH | 12:00 AM, 1:00 PM, 3:30 PM | 0 |

Mostly tier 1 (4 of 5), with one tier 2 day. Only 3 of the 5 were in the start-of-day (12:00 AM) pool. He played all 5 games and scored in none. For comparison, he was listed 18 to 29 days in each full prior season.

Data after Oct 27 needs `cache.py refresh` and `clean.py`.
