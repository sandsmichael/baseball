/**
 * Baseball stat glossary: maps data column keys (FanGraphs, Baseball Savant, Statcast pitch-level,
 * MLB StatsAPI, fantasy) and table display labels to a full name + short explanation for header tooltips.
 * Explicit entries come first; pattern rules in `describeStat` cover families (pitch types, z-scores, +/- indexes…).
 */

export interface StatInfo {
  /** Full name, e.g. "Weighted On-Base Average". */
  name: string
  /** One or two plain sentences: what it measures and how to read it (scale, good values, direction). Optional for self-explanatory stats. */
  description?: string
}

const s = (name: string, description?: string): StatInfo => (description ? { name, description } : { name })

const STATS: Record<string, StatInfo> = {
  FV: s("Prospect future value", "FanGraphs’ overall 20–80 scouting grade, including plus grades. Not a WAR or dollar projection."),
  overall_rank: s("Overall prospect rank", "Published FanGraphs board rank. An empty value means no overall rank is published."),
  org_rank: s("Organization prospect rank", "Rank within the player’s farm system on the selected board."),
  ETA: s("Estimated arrival", "Projected MLB debut or loss of prospect eligibility year from the selected board."),
  Risk: s("Prospect risk", "Scouting assessment of the distance between ceiling and floor outcomes."),
  StatsLevel: s("Minor-league levels played", "Levels included in these combined season totals."),

  // ── Standard batting ──────────────────────────────────────────────────────
  G: s("Games"),
  Games: s("Games"),
  GS: s("Games Started"),
  PA: s("Plate Appearances"),
  AB: s("At-Bats", "Plate appearances excluding walks, HBP, sacrifices and interference."),
  H: s("Hits"),
  "1B": s("Singles"),
  "2B": s("Doubles"),
  "3B": s("Triples"),
  HR: s("Home Runs"),
  R: s("Runs"),
  RBI: s("Runs Batted In"),
  BB: s("Walks (Bases on Balls)"),
  IBB: s("Intentional Walks"),
  SO: s("Strikeouts"),
  K: s("Strikeouts"),
  HBP: s("Hit By Pitch"),
  SF: s("Sacrifice Flies"),
  SH: s("Sacrifice Hits (Bunts)"),
  GDP: s("Grounded Into Double Play"),
  SB: s("Stolen Bases"),
  CS: s("Caught Stealing"),
  BU: s("Bunts"),
  BUH: s("Bunt Hits"),
  "BUH%": s("Bunt Hit Rate", "Share of bunts that went for hits."),
  IFH: s("Infield Hits"),
  "IFH%": s("Infield Hit Rate", "Share of ground balls that became infield hits."),
  TB: s("Total Bases", "1×1B + 2×2B + 3×3B + 4×HR."),
  XBH: s("Extra-Base Hits", "Doubles + triples + home runs."),
  NSB: s("Net Stolen Bases", "Stolen bases minus caught stealing."),
  "H/AB": s("Hits / At-Bats", "Hits and at-bats shown as a ratio (e.g. 7/25); informational in Yahoo matchups."),
  TPA: s("Total Plate Appearances"),
  TG: s("Team Games", "Games played by the player's team; used for qualification thresholds."),
  Q: s("Qualification Ratio", "PA (batters) or IP (pitchers) per team game; ≥ 3.1 PA or ≥ 1.0 IP per game qualifies for rate-stat leaderboards."),

  // ── Rate stats ─────────────────────────────────────────────────────────────
  AVG: s("Batting Average", "Hits per at-bat. League average is about .245; .300 is excellent."),
  BA: s("Batting Average", "Hits per at-bat. League average is about .245; .300 is excellent."),
  OBP: s("On-Base Percentage", "Times on base (H + BB + HBP) per PA. About .315 is average; .370+ is excellent."),
  SLG: s("Slugging Percentage", "Total bases per at-bat. About .400 is average; .500+ is excellent."),
  OPS: s("On-Base Plus Slugging", "OBP + SLG. About .710 is average; .900+ is excellent."),
  ISO: s("Isolated Power", "SLG − AVG: extra bases per at-bat. About .155 is average; .250+ is big power."),
  BABIP: s("Batting Average on Balls in Play", "Hit rate on balls in play (excludes HR, K). Around .290 is typical; extremes often regress."),
  "BB%": s("Walk Rate", "Walks per plate appearance (batters faced for pitchers). About 8% is average."),
  "K%": s("Strikeout Rate", "Strikeouts per plate appearance (batters faced for pitchers). About 22% is average."),
  "BB/K": s("Walk-to-Strikeout Ratio", "Walks per strikeout; higher is better for hitters."),
  "TTO%": s("Three True Outcomes Rate", "Share of PA ending in a walk, strikeout or home run."),
  Spd: s("Speed Score", "Bill James speed rating from SB, triples, runs and GDP; 4.5 is average, 7+ is excellent."),

  // ── Advanced batting ───────────────────────────────────────────────────────
  wOBA: s("Weighted On-Base Average", "On-base rate weighting each event by its run value, on the OBP scale. About .315 is average; .370+ is excellent."),
  wRAA: s("Weighted Runs Above Average", "Offensive runs above an average hitter, from wOBA; 0 is average."),
  wRC: s("Weighted Runs Created", "Total offensive runs created, from wOBA."),
  "wRC+": s("Weighted Runs Created Plus", "Runs created per PA, adjusted for park and league; 100 is average, 150 is 50% better."),
  wSB: s("Weighted Stolen Base Runs", "Runs added by stolen bases and caught stealing vs. average."),
  wBsR: s("Weighted Stolen Base Runs (wSB)", "Runs added by stolen bases and caught stealing vs. average."),
  UBR: s("Ultimate Base Running", "Runs added on non-steal baserunning (taking extra bases, outs on bases)."),
  XBR: s("Extra Bases Taken Runs (Statcast)", "Statcast run value of non-steal baserunning: extra bases taken vs. held or thrown out."),
  GDPRuns: s("Double Play Runs (wGDP)", "Runs saved by avoiding double plays vs. average."),
  wGDP: s("Double Play Runs", "Runs saved by avoiding double plays vs. average."),

  // ── Batted ball ────────────────────────────────────────────────────────────
  GB: s("Ground Balls"),
  FB: s("Fly Balls"),
  LD: s("Line Drives"),
  IFFB: s("Infield Fly Balls"),
  "GB%": s("Ground Ball Rate", "Share of batted balls hit on the ground. About 43% is average."),
  "FB%": s("Fly Ball Rate", "Share of batted balls hit in the air (fly balls). About 37% is average."),
  "LD%": s("Line Drive Rate", "Share of batted balls that are line drives. About 20% is average."),
  "IFFB%": s("Infield Fly Ball Rate", "Share of fly balls that stay in the infield (pop-ups) — near-automatic outs."),
  "GB/FB": s("Ground Ball to Fly Ball Ratio"),
  "HR/FB": s("Home Run to Fly Ball Rate", "Share of fly balls that leave the park. About 11–12% is average; extremes tend to regress."),
  Pull: s("Pulled Balls"),
  Cent: s("Balls Hit to Center"),
  Oppo: s("Opposite-Field Balls"),
  "Pull%": s("Pull Rate", "Share of batted balls hit to the pull side."),
  "Cent%": s("Center Rate", "Share of batted balls hit up the middle."),
  "Oppo%": s("Opposite-Field Rate", "Share of batted balls hit to the opposite field."),
  Soft: s("Soft-Hit Balls"),
  Med: s("Medium-Hit Balls"),
  Hard: s("Hard-Hit Balls"),
  "Soft%": s("Soft Contact Rate", "Share of batted balls classified as softly hit."),
  "Med%": s("Medium Contact Rate", "Share of batted balls classified as medium-hit."),
  "Hard%": s("Hard Contact Rate", "Share of batted balls classified as hard-hit (FanGraphs/BIS classification)."),
  Events: s("Batted Ball Events", "Batted balls tracked by Statcast."),
  BIP: s("Balls in Play"),
  bipCount: s("Balls in Play"),
  bip: s("Balls in Play"),

  // ── Plate discipline ──────────────────────────────────────────────────────
  "O-Swing%": s("Chase Rate (O-Swing%)", "Share of pitches outside the zone swung at. About 30% is average; lower is better for hitters."),
  "Z-Swing%": s("Zone Swing Rate", "Share of pitches in the strike zone swung at."),
  "Swing%": s("Swing Rate", "Share of all pitches swung at."),
  "O-Contact%": s("Outside Contact Rate", "Contact made on swings at pitches outside the zone."),
  "Z-Contact%": s("Zone Contact Rate", "Contact made on swings at pitches in the zone. About 85% is average."),
  "Contact%": s("Contact Rate", "Share of swings that make contact. About 76% is average; higher is better for hitters."),
  "Zone%": s("Zone Rate", "Share of pitches thrown in the strike zone."),
  "F-Strike%": s("First-Pitch Strike Rate", "Share of PA starting with a strike (0-1 count)."),
  "SwStr%": s("Swinging Strike Rate", "Swings and misses per pitch. About 11% is average; 13%+ is excellent for pitchers."),
  "CStr%": s("Called Strike Rate", "Called strikes per pitch."),
  "C+SwStr%": s("Called + Swinging Strike Rate (CSW%)", "Called strikes plus whiffs per pitch. About 27–28% is average; 30%+ is excellent for pitchers."),
  Pace: s("Pace", "Average seconds between pitches."),
  Pitches: s("Pitches"),
  Balls: s("Balls"),
  Strikes: s("Strikes"),

  // ── Value / WAR components ─────────────────────────────────────────────────
  WAR: s("Wins Above Replacement", "Total value in wins over a freely available replacement player. 2 is a solid regular, 5+ is All-Star level."),
  WAROld: s("Wins Above Replacement (previous method)", "WAR under FanGraphs' prior calculation."),
  RAR: s("Runs Above Replacement", "Total value in runs over a replacement-level player (≈ 10 runs per win)."),
  Batting: s("Batting Runs", "Park- and league-adjusted offensive runs above average (wRAA-based)."),
  BaseRunning: s("Base Running Runs (BsR)", "Runs added on the bases (steals + other baserunning) vs. average."),
  Fielding: s("Fielding Runs", "Defensive runs saved vs. an average fielder at the position."),
  Positional: s("Positional Adjustment", "Runs credited for positional difficulty: + for C/SS, − for 1B/DH."),
  // No bare "Pos": FanGraphs uses it for positional adjustment, the draft tables for player position.
  wLeague: s("League Adjustment", "Runs adjusting for differences between the AL and NL."),
  Replacement: s("Replacement Runs", "Runs a full-time player gets credit for over replacement level, based on playing time."),
  Offense: s("Offensive Runs", "Batting + base running runs above average."),
  Defense: s("Defensive Runs", "Fielding runs + positional adjustment."),
  Dollars: s("Dollar Value", "FanGraphs' WAR-based market value of the season, in millions of dollars."),
  UZR: s("Ultimate Zone Rating", "Fielding runs saved vs. average; 0 is average, +10 is very good."),
  CFraming: s("Catcher Framing Runs", "Runs saved by turning borderline pitches into called strikes."),
  Starting: s("Runs Above Replacement as Starter"),
  Relieving: s("Runs Above Replacement as Reliever"),
  "RA9-Wins": s("RA9 Wins", "WAR based on runs allowed per nine innings rather than FIP."),
  "LOB-Wins": s("LOB Wins", "Wins gained from stranding runners at a different rate than FIP predicts."),
  "BIP-Wins": s("BIP Wins", "Wins gained from results on balls in play vs. what FIP assumes."),
  "BS-Wins": s("Sequencing Wins", "Wins from the timing (sequencing) of events, the remainder of RA9-WAR vs. FIP-WAR."),

  // ── Win probability ────────────────────────────────────────────────────────
  WPA: s("Win Probability Added", "Change in team win probability credited to the player; 0 is average, +3 is excellent."),
  "+WPA": s("Positive WPA", "Sum of win probability gained on positive plays."),
  "-WPA": s("Negative WPA", "Sum of win probability lost on negative plays."),
  "WPA/LI": s("Situational Wins", "WPA with each play divided by its leverage; context-neutral win value."),
  RE24: s("Run Expectancy Based on 24 Base-Out States", "Runs added vs. average from the change in run expectancy on each play."),
  REW: s("Run Expectancy Wins", "RE24 converted to wins."),
  Clutch: s("Clutch", "How much better or worse the player did in high-leverage situations vs. normal; 0 is neutral."),
  pLI: s("Average Leverage Index", "Average pressure of situations faced; 1.0 is average."),
  gmLI: s("Game Entry Leverage Index", "Average leverage when a reliever entered the game."),
  inLI: s("Inning Start Leverage Index", "Average leverage at the start of innings pitched."),
  exLI: s("Exit Leverage Index", "Average leverage when the pitcher left the game."),
  phLI: s("Pinch-Hit Leverage Index", "Average leverage when pinch-hitting."),
  PH: s("Pinch Hitting"),

  // ── Pitching ───────────────────────────────────────────────────────────────
  W: s("Wins"),
  L: s("Losses"),
  SV: s("Saves"),
  HLD: s("Holds"),
  BS: s("Blown Saves"),
  "SV+H": s("Saves + Holds"),
  NSV: s("Net Saves", "Saves minus blown saves."),
  NSVH: s("Net Saves + Holds", "Saves plus holds minus blown saves."),
  QS: s("Quality Starts", "Starts of 6+ innings with 3 or fewer earned runs."),
  CG: s("Complete Games"),
  ShO: s("Shutouts"),
  IP: s("Innings Pitched", "Outs recorded ÷ 3; shown as innings.outs (e.g. 6.2 = 6⅔)."),
  TIP: s("Innings Pitched (decimal)", "Innings pitched as a true decimal (6⅔ = 6.67)."),
  "Start-IP": s("Innings Pitched as Starter"),
  "Relief-IP": s("Innings Pitched as Reliever"),
  TBF: s("Total Batters Faced"),
  ER: s("Earned Runs"),
  RA: s("Runs Allowed"),
  BK: s("Balks"),
  WP: s("Wild Pitches"),
  RS: s("Run Support", "Runs scored by the pitcher's team while he was in the game."),
  "RS/9": s("Run Support per 9 Innings"),
  SD: s("Shutdowns", "Relief appearances adding at least +6% win probability."),
  MD: s("Meltdowns", "Relief appearances costing at least 6% win probability."),
  ERA: s("Earned Run Average", "Earned runs per nine innings. About 4.00 is average; under 3.00 is excellent."),
  WHIP: s("Walks + Hits per Inning Pitched", "About 1.30 is average; under 1.10 is excellent."),
  "K/9": s("Strikeouts per 9 Innings", "About 8.5 is average; 10+ is elite."),
  "BB/9": s("Walks per 9 Innings", "About 3.2 is average; lower is better."),
  "H/9": s("Hits Allowed per 9 Innings"),
  "HR/9": s("Home Runs Allowed per 9 Innings", "About 1.2 is average; lower is better."),
  "K/BB": s("Strikeout-to-Walk Ratio", "About 2.7 is average; 4+ is excellent."),
  "K-BB%": s("Strikeout Minus Walk Rate", "K% − BB%; one of the best quick skill measures. About 14% is average; 20%+ is excellent."),
  "LOB%": s("Left On Base Rate", "Share of baserunners stranded. About 72% is typical; extremes tend to regress."),
  FIP: s("Fielding Independent Pitching", "ERA-scaled estimate from K, BB, HBP and HR only. Read like ERA; lower is better."),
  xFIP: s("Expected FIP", "FIP using a league-average HR/FB rate in place of actual homers. Read like ERA."),
  SIERA: s("Skill-Interactive ERA", "ERA estimator from K%, BB% and batted-ball mix. Read like ERA; lower is better."),
  tERA: s("True ERA", "ERA estimator that also credits batted-ball types (GB/LD/FB). Read like ERA."),
  kwERA: s("Strikeout-Walk ERA", "ERA estimator using only strikeouts and walks. Read like ERA."),
  "E-F": s("ERA Minus FIP", "Positive means ERA is worse than fielding-independent skills suggest (possible bad luck)."),
  "ERA-": s("ERA Minus", "Park- and league-adjusted ERA; 100 is average, lower is better (80 = 20% better)."),
  "FIP-": s("FIP Minus", "Park- and league-adjusted FIP; 100 is average, lower is better."),
  "xFIP-": s("xFIP Minus", "League-adjusted xFIP; 100 is average, lower is better."),
  "FB%1": s("Fastball Usage", "Share of pitches that were fastballs (Baseball Info Solutions classification)."),

  // ── Pitch models (FanGraphs) ───────────────────────────────────────────────
  sp_stuff: s("Stuff+", "Pitch quality from physical traits (velo, movement, release); 100 is average, higher is better."),
  sp_location: s("Location+", "Command: how well pitches are located for the count and type; 100 is average."),
  sp_pitching: s("Pitching+", "Combined Stuff+ and Location+ model; 100 is average, higher is better."),
  pb_stuff: s("PitchingBot Stuff", "PitchingBot grade of pitch physical quality on a 20–80 scale; 50 is average."),
  pb_command: s("PitchingBot Command", "PitchingBot command grade on a 20–80 scale; 50 is average."),
  pb_overall: s("PitchingBot Overall", "PitchingBot overall pitch grade on a 20–80 scale; 50 is average."),
  pb_ERA: s("PitchingBot ERA", "ERA implied by PitchingBot pitch grades. Read like ERA."),
  pb_xRV100: s("PitchingBot xRV/100", "Expected run value per 100 pitches from PitchingBot; lower (negative) is better for pitchers."),

  // ── Bat tracking / swing (FanGraphs + Savant) ─────────────────────────────
  AvgBatSpeed: s("Average Bat Speed", "Average bat speed (mph) on competitive swings. About 72 mph is average."),
  avg_bat_speed: s("Average Bat Speed", "Average bat speed (mph) on competitive swings. About 72 mph is average."),
  bat_speed: s("Bat Speed", "Speed of the sweet spot of the bat at contact (mph)."),
  "FastSwing%": s("Fast-Swing Rate", "Share of competitive swings at 75+ mph bat speed."),
  hard_swing_rate: s("Fast-Swing Rate", "Share of competitive swings at 75+ mph bat speed."),
  SwingLength: s("Swing Length", "Total distance (ft) the bat head travels from start of swing to contact; shorter = more compact."),
  swing_length: s("Swing Length", "Total distance (ft) the bat head travels from start of swing to contact; shorter = more compact."),
  AttackAngle: s("Attack Angle", "Vertical angle (°) of the bat's path at contact; roughly 5–20° is ideal for line drives/flies."),
  attack_angle: s("Attack Angle", "Vertical angle (°) of the bat's path at contact; roughly 5–20° is ideal for line drives/flies."),
  AttackDirection: s("Attack Direction", "Horizontal direction (°) of the bat's path at contact; indicates pull vs. opposite-field intent."),
  attack_direction: s("Attack Direction", "Horizontal direction (°) of the bat's path at contact; indicates pull vs. opposite-field intent."),
  Tilt: s("Swing Path Tilt", "Angle (°) of the swing plane relative to the ground; higher = steeper, more uphill path."),
  swing_path_tilt: s("Swing Path Tilt", "Angle (°) of the swing plane relative to the ground; higher = steeper, more uphill path."),
  "IdealAttackAngle%": s("Ideal Attack Angle Rate", "Share of competitive swings with an attack angle in the ideal 5–20° range."),
  "SquaredUpSwing%": s("Squared-Up Rate (per swing)", "Share of swings reaching ≥ 80% of the max exit velocity possible for that bat and pitch speed."),
  "SquaredUpContact%": s("Squared-Up Rate (per contact)", "Share of balls in contact that were squared up (≥ 80% of max possible exit velocity)."),
  squared_up_per_swing: s("Squared-Up Rate (per swing)", "Share of swings reaching ≥ 80% of the max exit velocity possible for that bat and pitch speed."),
  squared_up_per_bat_contact: s("Squared-Up Rate (per contact)", "Share of contacted pitches that were squared up (≥ 80% of max possible exit velocity)."),
  "BlastSwing%": s("Blast Rate (per swing)", "Share of swings that are both fast and squared up — the most damaging contact."),
  "BlastContact%": s("Blast Rate (per contact)", "Share of contact that is both fast-swing and squared up."),
  blast_per_swing: s("Blast Rate (per swing)", "Share of swings that are both fast and squared up — the most damaging contact."),
  blast_per_bat_contact: s("Blast Rate (per contact)", "Share of contact that is both fast-swing and squared up."),
  CompetitiveSwings: s("Competitive Swings", "Swings counted for bat tracking (excludes bunts, checked and non-competitive swings)."),
  swings_competitive: s("Competitive Swings", "Swings counted for bat tracking (excludes bunts, checked and non-competitive swings)."),
  percent_swings_competitive: s("Competitive Swing Share", "Share of swings counted as competitive."),
  Swords: s("Swords", "Non-competitive, defensive swings where the pitcher made the batter look bad (bat-tracking stat)."),
  swords: s("Swords", "Non-competitive, defensive swings where the pitcher made the batter look bad (bat-tracking stat)."),
  DepthInBox: s("Depth in Box", "How deep the batter stands in the box (inches), from Statcast stance tracking."),
  DistanceOffPlate: s("Distance Off Plate", "How far the batter stands from the plate (inches), from Statcast stance tracking."),
  batted_ball_event_per_swing: s("Batted Balls per Swing"),
  whiff_per_swing: s("Whiff Rate", "Swings and misses per swing; lower is better for hitters."),
  contact: s("Contact (swings with contact)"),
  whiffs: s("Whiffs (swinging misses)"),
  batter_run_value: s("Batter Run Value", "Run value generated by the batter on tracked swings."),
  miss_distance: s("Miss Distance"),
  intercept_ball_minus_batter_pos_x_inches: s("Contact Point Depth (in)", "Where the bat met the ball relative to the batter, front-to-back (inches)."),
  intercept_ball_minus_batter_pos_y_inches: s("Contact Point Lateral (in)", "Where the bat met the ball relative to the batter, side-to-side (inches)."),

  // ── Statcast / Savant aggregate ───────────────────────────────────────────
  EV: s("Average Exit Velocity", "Average speed (mph) of batted balls off the bat. About 89 mph is average."),
  avg_hit_speed: s("Average Exit Velocity", "Average speed (mph) of batted balls off the bat. About 89 mph is average."),
  EV90: s("90th-Percentile Exit Velocity", "Exit velocity of the hitter's top 10% hardest batted balls; a strong raw-power indicator."),
  ev50: s("EV50", "Average exit velocity of the hitter's hardest 50% of batted balls."),
  maxEV: s("Max Exit Velocity", "Hardest-hit ball (mph)."),
  max_hit_speed: s("Max Exit Velocity", "Hardest-hit ball (mph)."),
  LA: s("Average Launch Angle", "Average vertical angle (°) off the bat. About 12° is average; higher = more fly balls."),
  avg_hit_angle: s("Average Launch Angle", "Average vertical angle (°) off the bat. About 12° is average; higher = more fly balls."),
  Barrels: s("Barrels", "Batted balls with the ideal exit velocity + launch angle combo (≈ .500 AVG, 1.500 SLG)."),
  barrels: s("Barrels", "Batted balls with the ideal exit velocity + launch angle combo (≈ .500 AVG, 1.500 SLG)."),
  "Barrel%": s("Barrel Rate", "Barrels per batted ball event. About 8% is average; 15%+ is elite power."),
  brl_percent: s("Barrel Rate", "Barrels per batted ball event. About 8% is average; 15%+ is elite power."),
  brl_pa: s("Barrels per PA", "Barrels per plate appearance."),
  HardHit: s("Hard-Hit Balls", "Batted balls of 95+ mph exit velocity."),
  "HardHit%": s("Hard-Hit Rate", "Share of batted balls at 95+ mph. About 39% is average; 50%+ is elite."),
  ev95percent: s("Hard-Hit Rate", "Share of batted balls at 95+ mph. About 39% is average; 50%+ is elite."),
  hard_hit_percent: s("Hard-Hit Rate", "Share of batted balls at 95+ mph. About 39% is average; 50%+ is elite."),
  ev95plus: s("Hard-Hit Balls", "Batted balls of 95+ mph exit velocity."),
  anglesweetspotpercent: s("Sweet-Spot Rate", "Share of batted balls with an 8–32° launch angle. About 33% is average."),
  fbld: s("Exit Velocity on Fly Balls + Line Drives", "Average exit velocity (mph) on air balls."),
  gb: s("Exit Velocity on Ground Balls", "Average exit velocity (mph) on ground balls."),
  avg_distance: s("Average Batted-Ball Distance (ft)"),
  avg_hr_distance: s("Average Home Run Distance (ft)"),
  max_distance: s("Max Batted-Ball Distance (ft)"),
  batted_ball_events: s("Batted Ball Events"),
  xAVG: s("Expected Batting Average (xBA)", "Batting average expected from exit velocity, launch angle (and sprint speed); strips out defense and luck."),
  xBA: s("Expected Batting Average", "Batting average expected from exit velocity, launch angle (and sprint speed); strips out defense and luck."),
  est_ba: s("Expected Batting Average", "Batting average expected from exit velocity, launch angle (and sprint speed); strips out defense and luck."),
  xSLG: s("Expected Slugging", "Slugging expected from exit velocity and launch angle of batted balls."),
  est_slg: s("Expected Slugging", "Slugging expected from exit velocity and launch angle of batted balls."),
  xwOBA: s("Expected wOBA", "wOBA expected from quality of contact plus actual K/BB; a better predictor than wOBA. About .315 is average."),
  est_woba: s("Expected wOBA", "wOBA expected from quality of contact plus actual K/BB; a better predictor than wOBA. About .315 is average."),
  xERA: s("Expected ERA", "ERA implied by xwOBA allowed. Read like ERA; lower is better."),
  est_ba_minus_ba_diff: s("BA − xBA", "Actual minus expected average; positive suggests over-performance (possible luck)."),
  est_slg_minus_slg_diff: s("SLG − xSLG", "Actual minus expected slugging; positive suggests over-performance."),
  est_woba_minus_woba_diff: s("wOBA − xwOBA", "Actual minus expected wOBA; positive suggests over-performance (possible luck)."),
  era_minus_xera_diff: s("ERA − xERA", "Actual minus expected ERA; positive suggests the pitcher has been unlucky."),
  k_percent: s("Strikeout Rate", "Strikeouts per plate appearance."),
  whiff_percent: s("Whiff Rate", "Swings and misses per swing."),
  put_away: s("Put-Away Rate", "Share of two-strike pitches that result in a strikeout."),
  run_value: s("Run Value", "Total runs saved (pitchers) or created (hitters) on these pitches vs. average; positive is good for the player."),
  run_value_per_100: s("Run Value per 100 Pitches", "Run value per 100 pitches; positive is good for the player."),
  sprint_speed: s("Sprint Speed", "Feet per second in the fastest one-second window of max-effort runs. 27 ft/s is average; 30+ is elite."),
  hp_to_1b: s("Home to First Time", "Seconds from home plate to first base on max-effort runs."),
  bolts: s("Bolts", "Runs with sprint speed of 30+ ft/s."),
  competitive_runs: s("Competitive Runs", "Max-effort runs counted for sprint speed."),
  hyper_speed: s("Hyper Speed (adjusted exit velocity)"),
  outs_above_average: s("Outs Above Average", "Range-based defensive metric: outs made vs. an average fielder given catch probability. 0 is average."),
  outs_above_average_infront: s("OAA Moving In"),
  outs_above_average_behind: s("OAA Moving Back"),
  outs_above_average_lateral_toward3bline: s("OAA Toward 3B Line"),
  outs_above_average_lateral_toward1bline: s("OAA Toward 1B Line"),
  outs_above_average_rhh: s("OAA vs. Right-Handed Hitters"),
  outs_above_average_lhh: s("OAA vs. Left-Handed Hitters"),
  fielding_runs_prevented: s("Fielding Runs Prevented", "Outs Above Average converted to runs."),
  actual_success_rate_formatted: s("Success Rate", "Share of opportunities converted into outs."),
  adj_estimated_success_rate_formatted: s("Estimated Success Rate", "Success rate an average fielder would have on the same opportunities."),
  diff_success_rate_formatted: s("Success Rate Added", "Actual minus estimated success rate; positive is better than average."),
  attempts: s("Attempts"),
  pop_2b_sba: s("Pop Time to 2B", "Seconds from pitch reaching the glove to the throw reaching 2B on steal attempts. About 2.0 is average; lower is better."),
  pop_2b_cs: s("Pop Time to 2B (caught stealing)"),
  pop_2b_sb: s("Pop Time to 2B (stolen base)"),
  pop_2b_sba_count: s("Steal Attempts of 2B"),
  pop_3b_sba: s("Pop Time to 3B", "Seconds from pitch reaching the glove to the throw reaching 3B on steal attempts; lower is better."),
  pop_3b_cs: s("Pop Time to 3B (caught stealing)"),
  pop_3b_sb: s("Pop Time to 3B (stolen base)"),
  pop_3b_sba_count: s("Steal Attempts of 3B"),
  exchange_2b_3b_sba: s("Exchange Time", "Seconds from catching the pitch to releasing the throw on steal attempts; lower is better."),
  maxeff_arm_2b_3b_sba: s("Catcher Arm Strength", "Throw velocity (mph) on max-effort throws to 2B/3B."),
  rv_tot: s("Framing Runs", "Runs saved by catcher framing on borderline (shadow-zone) pitches."),
  pct_tot: s("Shadow-Zone Strike Rate", "Share of non-swings in the shadow zone called strikes."),
  ff_avg_speed: s("Four-Seam Velocity", "Average four-seam fastball velocity (mph)."),

  // ── Statcast pitch-level (`pitches`) ──────────────────────────────────────
  pitch_type: s("Pitch Type", "Statcast pitch classification code (FF, SI, SL, CH…)."),
  pitch_name: s("Pitch Name"),
  game_date: s("Game Date"),
  game_pk: s("Game ID"),
  game_type: s("Game Type", "R = regular season, F/D/L/W = postseason rounds, S = spring."),
  game_year: s("Season"),
  release_speed: s("Release Velocity", "Pitch speed (mph) out of the hand."),
  effective_speed: s("Effective Velocity", "Velocity adjusted for release extension — how fast the pitch plays to the hitter."),
  release_spin_rate: s("Spin Rate", "Pitch spin at release (rpm)."),
  spin_axis: s("Spin Axis", "Direction of spin in degrees (180 = pure backspin, as viewed from the catcher)."),
  release_extension: s("Extension", "How far in front of the rubber (ft) the pitcher releases the ball; more makes pitches play faster."),
  release_pos_x: s("Release Position X", "Horizontal release point (ft), catcher's view."),
  release_pos_y: s("Release Position Y", "Release distance from home plate (ft)."),
  release_pos_z: s("Release Height", "Vertical release point (ft)."),
  arm_angle: s("Arm Angle", "Pitcher's arm slot in degrees: 0 = sidearm, higher = more over-the-top."),
  pfx_x: s("Horizontal Movement", "Horizontal break (ft) vs. a spinless pitch, catcher's view."),
  pfx_z: s("Induced Vertical Movement", "Vertical break (ft) vs. a spinless pitch, gravity excluded."),
  api_break_x_arm: s("Horizontal Break (arm side)", "Horizontal movement toward the pitcher's arm side (ft)."),
  api_break_x_batter_in: s("Horizontal Break (batter in)", "Horizontal movement toward the batter (ft)."),
  api_break_z_with_gravity: s("Vertical Break (with gravity)", "Total vertical drop including gravity (ft)."),
  plate_x: s("Plate Location X", "Horizontal location crossing the plate (ft from center), catcher's view."),
  plate_z: s("Plate Location Z", "Height above the ground crossing the plate (ft)."),
  sz_top: s("Strike Zone Top (ft)"),
  sz_bot: s("Strike Zone Bottom (ft)"),
  zone: s("Zone", "Gameday zone: 1–9 inside the strike zone, 11–14 outside."),
  vx0: s("Velocity X at 50 ft"),
  vy0: s("Velocity Y at 50 ft"),
  vz0: s("Velocity Z at 50 ft"),
  ax: s("Acceleration X"),
  ay: s("Acceleration Y"),
  az: s("Acceleration Z"),
  launch_speed: s("Exit Velocity", "Speed of the ball off the bat (mph)."),
  launch_angle: s("Launch Angle", "Vertical angle (°) off the bat."),
  launch_speed_angle: s("Launch Speed/Angle Category", "1 weak, 2 topped, 3 under, 4 flare/burner, 5 solid contact, 6 barrel."),
  hit_distance_sc: s("Hit Distance (ft)"),
  hc_x: s("Hit Coordinate X"),
  hc_y: s("Hit Coordinate Y"),
  hit_location: s("Hit Location", "Position number (1–9) of the first fielder to touch the ball."),
  bb_type: s("Batted Ball Type", "ground_ball, line_drive, fly_ball or popup."),
  events: s("PA Result", "Outcome of the plate appearance (single, strikeout, field_out…)."),
  description: s("Pitch Result", "Outcome of the pitch (ball, called_strike, hit_into_play…)."),
  des: s("Play Description"),
  estimated_ba_using_speedangle: s("Expected Batting Average (xBA)", "Hit probability from exit velocity and launch angle."),
  estimated_slg_using_speedangle: s("Expected Slugging (xSLG)", "Expected slugging from exit velocity and launch angle."),
  estimated_woba_using_speedangle: s("Expected wOBA (xwOBA)", "Expected wOBA from exit velocity and launch angle."),
  woba_value: s("wOBA Value", "wOBA credit for this event."),
  woba_denom: s("wOBA Denominator", "1 if the event counts toward wOBA's denominator."),
  babip_value: s("BABIP Value"),
  iso_value: s("ISO Value"),
  delta_run_exp: s("Run Value (Δ Run Expectancy)", "Change in run expectancy from this pitch, from the batting team's view."),
  delta_pitcher_run_exp: s("Pitcher Run Value", "Change in run expectancy from this pitch, from the pitcher's view."),
  delta_home_win_exp: s("Δ Home Win Expectancy", "Change in the home team's win probability from this pitch."),
  home_win_exp: s("Home Win Expectancy"),
  bat_win_exp: s("Batting Team Win Expectancy"),
  balls: s("Balls in Count"),
  strikes: s("Strikes in Count"),
  outs_when_up: s("Outs"),
  inning: s("Inning"),
  inning_topbot: s("Top/Bottom of Inning"),
  on_1b: s("Runner on 1B"),
  on_2b: s("Runner on 2B"),
  on_3b: s("Runner on 3B"),
  at_bat_number: s("At-Bat Number"),
  pitch_number: s("Pitch Number in PA"),
  batter: s("Batter ID"),
  pitcher: s("Pitcher ID"),
  stand: s("Batter Side"),
  p_throws: s("Pitcher Hand"),
  home_team: s("Home Team"),
  away_team: s("Away Team"),
  home_score: s("Home Score"),
  away_score: s("Away Score"),
  bat_score: s("Batting Team Score"),
  fld_score: s("Fielding Team Score"),
  post_home_score: s("Home Score After Pitch"),
  post_away_score: s("Away Score After Pitch"),
  post_bat_score: s("Batting Team Score After Pitch"),
  post_fld_score: s("Fielding Team Score After Pitch"),
  bat_score_diff: s("Batting Team Run Differential"),
  home_score_diff: s("Home Team Run Differential"),
  if_fielding_alignment: s("Infield Alignment"),
  of_fielding_alignment: s("Outfield Alignment"),
  n_thruorder_pitcher: s("Times Through the Order"),
  n_priorpa_thisgame_player_at_bat: s("Batter's Prior PA This Game"),
  batter_days_since_prev_game: s("Batter Days Since Previous Game"),
  batter_days_until_next_game: s("Batter Days Until Next Game"),
  age_bat: s("Batter Age"),
  age_pit: s("Pitcher Age"),
  age_bat_legacy: s("Batter Age (legacy)"),
  age_pit_legacy: s("Pitcher Age (legacy)"),
  umpire: s("Umpire"),
  sv_id: s("Pitch Tracking ID"),
  spin_dir: s("Spin Direction (deprecated)"),
  spin_rate_deprecated: s("Spin Rate (deprecated)"),
  break_angle_deprecated: s("Break Angle (deprecated)"),
  break_length_deprecated: s("Break Length (deprecated)"),
  tfs_deprecated: s("Time Stamp (deprecated)"),
  tfs_zulu_deprecated: s("Time Stamp UTC (deprecated)"),

  // ── Rule violations & ABS challenges (FanGraphs) ──────────────────────────
  PPTV: s("Pitcher Pitch Timer Violations", "Pitch-clock violations by pitchers (each awards a ball)."),
  CPTV: s("Catcher Pitch Timer Violations"),
  BPTV: s("Batter Pitch Timer Violations", "Pitch-clock violations by batters (each awards a strike)."),
  BTV: s("Batter Timeout Violations"),
  DGV: s("Disengagement Violations", "Pickoff/step-off violations beyond the limit (each awards a balk)."),
  DSV: s("Defensive Shift Violations"),
  EBV: s("Violation Balls", "Automatic balls awarded from violations."),
  ESV: s("Violation Strikes", "Automatic strikes awarded from violations."),
  rTV: s("Violation Run Value", "Total run value of rule violations; positive helps the player's side."),
  rPPTV: s("Pitcher Pitch Timer Violation Runs"),
  rCPTV: s("Catcher Pitch Timer Violation Runs"),
  rBPTV: s("Batter Pitch Timer Violation Runs"),
  rBTV: s("Batter Timeout Violation Runs"),
  rDGV: s("Disengagement Violation Runs"),
  rDSV: s("Defensive Shift Violation Runs"),
  rBTeamV: s("Batting Team Violation Runs"),
  rFTeamV: s("Fielding Team Violation Runs"),
  BReview: s("ABS Challenges as Batter", "Ball/strike challenges the player initiated as a batter."),
  BOverturned: s("ABS Challenges Won as Batter"),
  "BCorrect%": s("ABS Challenge Success Rate as Batter"),
  wBReview: s("ABS Challenge Runs as Batter", "Run value gained from batter challenges."),
  CReview: s("ABS Challenges as Catcher", "Ball/strike challenges initiated as a catcher."),
  COverturned: s("ABS Challenges Won as Catcher"),
  "CCorrect%": s("ABS Challenge Success Rate as Catcher"),
  wCReview: s("ABS Challenge Runs as Catcher"),
  PReview: s("ABS Challenges as Pitcher", "Ball/strike challenges initiated as a pitcher."),
  POverturned: s("ABS Challenges Won as Pitcher"),
  "PCorrect%": s("ABS Challenge Success Rate as Pitcher"),
  wPReview: s("ABS Challenge Runs as Pitcher"),
  AsCReview: s("ABS Challenges While Catching", "All ball/strike challenges on pitches this player caught."),
  AsCOverturned: s("ABS Challenges Overturned While Catching"),
  "AsCCorrect%": s("ABS Overturn Rate While Catching"),
  wAsCReview: s("ABS Challenge Runs While Catching"),

  h2h_rank: s("H2H Rank", "Position when H2H value is sorted highest first within the selected top-500 pool. Best is 1. Ties share ranks (1, 1, 3); missing values are unranked. Filtering the table does not change ranks."),
  roto_rank: s("Roto Rank", "Position when Roto value is sorted highest first within the selected top-500 pool. Best is 1. Ties share ranks (1, 1, 3); missing values are unranked. Filtering the table does not change ranks."),
  points_rank: s("Points Rank", "Position when Points value is sorted highest first within the selected top-500 pool. Best is 1. Ties share ranks (1, 1, 3); missing values are unranked. Filtering the table does not change ranks."),
  h2h_value: s("Head-to-Head Category Value", "Mean category percentiles within the complete top-500 pool. Hitters: R, HR, RBI, SB, raw AVG. Pitchers: W, SV, SO, ERA and WHIP (lower rates are better). Scale 0–100; not a matchup win probability."),
  roto_value: s("Rotisserie Value", "Mean category percentiles, with AVG impact weighted by AB for hitters and ERA/WHIP impact weighted by IP for pitchers. Rate impact compares each rate with the playing-time-weighted pool average. Scale 0–100; higher is better."),
  points_value: s("Points Value", "Percentile of the weighted points total within the complete points pool for the selected player type. Scale 0–100; higher is better. Ties share ranks."),
  projected_points: s("Points", "Hitters: 2.6×1B + 5.2×2B + 7.8×3B + 10.4×HR + 1.9×R + 1.9×RBI + 2.6×BB + 4.2×SB + 2.6×HBP. Pitchers: 8×W + 8×SV + 3×SO + Outs − 1.3×H − 1.3×BB − 1.3×HBP − 3×ER."),
  percentile_R: s("Runs Percentile", "Runs ranked 0–100 within the selected dataset's complete category pool within its top 500 players. Percentile = 100 × (average rank − 1) / (pool size − 1). Ties share ranks; a singleton or all-equal pool scores 50."),
  percentile_HR: s("Home Runs Percentile", "Home runs ranked 0–100 within the selected dataset's complete category pool within its top 500 players. Higher is better; ties share ranks."),
  percentile_RBI: s("RBI Percentile", "Runs batted in ranked 0–100 within the selected dataset's complete category pool within its top 500 players. Higher is better; ties share ranks."),
  percentile_SB: s("Stolen Bases Percentile", "Stolen bases ranked 0–100 within the selected dataset's complete category pool within its top 500 players. Higher is better; ties share ranks."),
  percentile_AVG: s("Batting Average Percentile", "Raw batting average ranked 0–100 within the selected dataset's complete category pool within its top 500 players. Used in H2H value; ties share ranks."),
  percentile_AVG_impact: s("Batting Average Impact Percentile", "Excess hits = (AVG − pool's AB-weighted AVG) × AB. Ranked 0–100 within the top 500 players’ complete category pool and used in roto value, so playing time matters."),

  // ── Projections (FanGraphs) ───────────────────────────────────────────────
  FPTS: s("Fantasy Points (FanGraphs)", "Projected fantasy points under FanGraphs points scoring."),
  FPTS_G: s("Fantasy Points per Game (FanGraphs)"),
  SPTS: s("Fantasy Points (SABR)", "Projected fantasy points under SABR points scoring."),
  SPTS_G: s("Fantasy Points per Game (SABR)"),
  ADP: s("Average Draft Position", "Average pick at which the player is taken in drafts; lower = drafted earlier."),
  minpos: s("Primary Position"),

  // ── MLB StatsAPI: schedule / teams / rosters / seasons ───────────────────
  team_id: s("Team ID"),
  away_id: s("Away Team ID"),
  home_id: s("Home Team ID"),
  away: s("Away Team"),
  home: s("Home Team"),
  away_probable: s("Away Probable Starter"),
  home_probable: s("Home Probable Starter"),
  away_probable_id: s("Away Probable Starter ID"),
  home_probable_id: s("Home Probable Starter ID"),
  date: s("Date"),
  start_time: s("Start Time"),
  double_header: s("Doubleheader Flag"),
  game_number: s("Game Number", "Game 1 or 2 of a doubleheader."),
  venue: s("Venue"),
  status: s("Status"),
  active: s("Active"),
  roster_position: s("Roster Position"),
  first_year: s("First Year of Play"),
  location: s("Location"),
  seasonId: s("Season ID"),
  seasonStartDate: s("Season Start Date"),
  seasonEndDate: s("Season End Date"),
  regularSeasonStartDate: s("Regular Season Start"),
  regularSeasonEndDate: s("Regular Season End"),
  preSeasonStartDate: s("Preseason Start"),
  preSeasonEndDate: s("Preseason End"),
  springStartDate: s("Spring Training Start"),
  springEndDate: s("Spring Training End"),
  postSeasonStartDate: s("Postseason Start"),
  postSeasonEndDate: s("Postseason End"),
  offseasonStartDate: s("Offseason Start"),
  offSeasonEndDate: s("Offseason End"),
  lastDate1stHalf: s("Last Day of First Half"),
  firstDate2ndHalf: s("First Day of Second Half"),
  allStarDate: s("All-Star Game Date"),
  qualifierPlateAppearances: s("Qualifying PA per Team Game", "Plate appearances per team game needed to qualify (3.1)."),
  qualifierOutsPitched: s("Qualifying Outs per Team Game", "Outs pitched per team game needed to qualify (3 = 1 IP)."),
  hasWildcard: s("Has Wild Card"),
  gameLevelGamedayType: s("Gameday Type (game level)"),
  seasonLevelGamedayType: s("Gameday Type (season level)"),
  playerTeamId: s("Team ID"),

  // ── Chadwick register / IDs ───────────────────────────────────────────────
  IDfg: s("FanGraphs Player ID"),
  playerid: s("FanGraphs Player ID"),
  playerids: s("FanGraphs Player IDs"),
  teamid: s("FanGraphs Team ID"),
  mlbam_id: s("MLBAM Player ID"),
  xMLBAMID: s("MLBAM Player ID"),
  bbref_id: s("Baseball-Reference ID"),
  retro_id: s("Retrosheet ID"),
  first_season: s("First MLB Season"),
  last_season: s("Last MLB Season"),
  last_played: s("Last Season Played"),
  debut: s("MLB Debut"),
  birth_date: s("Birth Date"),
  birth_country: s("Birth Country"),
  height: s("Height"),
  weight: s("Weight"),

  // ── Standings ─────────────────────────────────────────────────────────────
  WCGB: s("Wild Card Games Behind", "Games behind the final wild-card spot; '+' means ahead of it."),
  pct: s("Winning Percentage", "Wins ÷ games decided."),
  run_diff: s("Run Differential", "Runs scored minus runs allowed."),
  clinched: s("Clinched", "z = best record/bye, y = division, w = wild card, x = playoff berth, e = eliminated."),
  division_rank: s("Division Rank"),
  "standings.W": s("Wins", "Team wins."),
  "standings.L": s("Losses", "Team losses."),
  "standings.T": s("Ties"),
  "standings.pct": s("Winning Percentage", "Wins ÷ games decided."),
  "standings.Pct": s("Winning Percentage", "Wins ÷ games decided."),
  "standings.GB": s("Games Behind", "Games behind the division leader."),
  "standings.WCGB": s("Wild Card Games Behind", "Games behind the final wild-card spot; '+' means ahead of it."),
  "standings.RS": s("Runs Scored"),
  "standings.RA": s("Runs Allowed"),
  "standings.run_diff": s("Run Differential", "Runs scored minus runs allowed."),
  "standings.Diff": s("Run Differential", "Runs scored minus runs allowed."),
  "standings.clinched": s("Clinched", "z = best record/bye, y = division, w = wild card, x = playoff berth, e = eliminated."),
  "standings.Clinched": s("Clinched", "z = best record/bye, y = division, w = wild card, x = playoff berth, e = eliminated."),
  "standings.division_rank": s("Division Rank"),

  // ── Fantasy ───────────────────────────────────────────────────────────────
  fantasy_score: s("Fantasy Score", "Our overall fantasy value: summed category z-scores (roto/categories) or projected points (points leagues)."),
  fantasy_rank: s("Our Rank", "Rank by our fantasy score; 1 is the most valuable."),
  adp: s("Average Draft Position", "Yahoo average pick at which the player is drafted; lower = drafted earlier."),
  adp_rank: s("ADP Rank", "Rank by average draft position."),
  avg_round: s("Average Draft Round"),
  pct_drafted: s("% Drafted", "Share of Yahoo drafts in which the player was selected."),
  percent_drafted: s("% Drafted", "Share of Yahoo drafts in which the player was selected."),
  expert_rank: s("Expert Rank", "Yahoo expert consensus rank."),
  value: s("Draft Value", "ADP rank − our rank; positive means the player is drafted later than he deserves (a bargain)."),
  pct_owned: s("% Owned", "Share of Yahoo leagues where the player is rostered."),
  avail_pct_owned: s("% Owned", "Share of Yahoo leagues where the player is rostered."),
  curr_score: s("Current Score", "Fantasy score from this season's stats."),
  proj_score: s("Projected Score", "Fantasy score from rest-of-season projections."),
  avail_curr_score: s("Current Score (add vs. drop)", "Season-to-date fantasy score of the available player vs. the rostered player to drop."),
  avail_proj_score: s("Projected Score (add vs. drop)", "Projected fantasy score of the available player vs. the rostered player to drop."),
  curr_improvement: s("Current Score Gain", "Season-to-date fantasy score gained by adding this player over the dropped one."),
  proj_improvement: s("Projected Score Gain", "Projected fantasy score gained by adding this player over the dropped one."),
  faab: s("FAAB Bid", "Free Agent Acquisition Budget dollars to bid on a waiver claim."),
}

/** Display labels used by API columns and page headers → canonical key in STATS. */
const LABELS: Record<string, string> = {
  Bat: "Batting",
  BsR: "BaseRunning",
  Fld: "Fielding",
  Lg: "wLeague",
  Rep: "Replacement",
  $: "Dollars",
  Off: "Offense",
  Def: "Defense",
  "RA9-W": "RA9-Wins",
  "LOB-W": "LOB-Wins",
  "BIP-W": "BIP-Wins",
  "BS-W": "BS-Wins",
  "Bat Speed": "AvgBatSpeed",
  "Stuff+": "sp_stuff",
  "Location+": "sp_location",
  "Pitching+": "sp_pitching",
  "SweetSpot%": "anglesweetspotpercent",
  "Brl/PA%": "brl_pa",
  Sprint: "sprint_speed",
  "Swing Len": "swing_length",
  "SqUp/Sw%": "squared_up_per_swing",
  "Blast/Sw%": "blast_per_swing",
  "Whiff%": "whiff_per_swing",
  "FF Velo": "ff_avg_speed",
  CSW: "C+SwStr%",
  "CSW%": "C+SwStr%",
  Pct: "pct",
  Diff: "run_diff",
  Clinched: "clinched",
  "ADP Rank": "adp_rank",
  "Avg Rd": "avg_round",
  "% Drafted": "pct_drafted",
  "Our Rank": "fantasy_rank",
  Score: "fantasy_score",
  Value: "value",
  "% Own": "pct_owned",
  "% Owned": "pct_owned",
  Now: "avail_curr_score",
  Proj: "avail_proj_score",
  "Δ now": "curr_improvement",
  "Δ proj": "proj_improvement",
  FAAB: "faab",
  scores: "avail_curr_score",
  proj: "avail_proj_score",
}

// ── Pitch-type families ─────────────────────────────────────────────────────
/** FanGraphs `pfx*` columns: Statcast/PITCHf/x pitch classifications. */
const PFX: Record<string, string> = {
  FA: "Four-Seam Fastball", FT: "Two-Seam Fastball", FC: "Cutter", FS: "Splitter", FO: "Forkball",
  SI: "Sinker", SL: "Slider", SLO: "Non-Sweeper Slider", ST: "Sweeper", CU: "Curveball",
  CUO: "Non-Slurve Curveball", CV: "Slurve", KC: "Knuckle Curve", EP: "Eephus Pitch", CH: "Changeup",
  SC: "Screwball", KN: "Knuckleball", UN: "Unknown Pitch Type",
}
/** FanGraphs `pi*` columns: Pitch Info classifications. */
const PI: Record<string, string> = {
  FA: "Fastball", SI: "Sinker", FC: "Cutter", FS: "Splitter", SL: "Slider", CU: "Curveball", CS: "Slow Curve",
  CH: "Changeup", KN: "Knuckleball", SB: "Slow Ball", XX: "Unclassified Pitch Type",
}
/** FanGraphs unprefixed columns: Baseball Info Solutions classifications. */
const BIS: Record<string, string> = {
  FB: "Fastball", SL: "Slider", CT: "Cutter", CB: "Curveball", CH: "Changeup", SF: "Splitter", KN: "Knuckleball",
  XX: "Unclassified Pitch Type",
}
/** Savant pitch codes (avg speed/spin, PitchingBot, Stuff+ per pitch). */
const SAVANT: Record<string, string> = {
  FF: "Four-Seam Fastball", SI: "Sinker", FC: "Cutter", SL: "Slider", ST: "Sweeper", SV: "Slurve", CU: "Curveball",
  KC: "Knuckle Curve", CH: "Changeup", FS: "Splitter", FO: "Forkball", KN: "Knuckleball", EP: "Eephus Pitch", SC: "Screwball",
}
const SOURCES = {
  pfx: { codes: PFX, src: "Statcast/PITCHf/x classification" },
  pi: { codes: PI, src: "Pitch Info classification" },
  "": { codes: BIS, src: "Baseball Info Solutions classification" },
}

function pitchFamily(key: string): StatInfo | undefined {
  const m = /^(pfx|pi)?(w|v|sp|aa)?([A-Z]{2,3})(%|v|-X|-Z|\/C)?$/.exec(key)
  if (!m) return undefined
  const [, pre = "", kind = "", code, suf = ""] = m
  const { codes, src } = SOURCES[pre as keyof typeof SOURCES]
  const pitch = codes[code]
  if (!pitch) return undefined
  const lower = pitch.toLowerCase()
  const many = lower.replace(/ch$/, "che") + "s"
  const note = ` (${src}).`
  if (kind === "" && suf === "%") return s(`${pitch} Usage`, `Share of pitches thrown (or seen, for batters) that were ${many}${note}`)
  if ((kind === "v" && suf === "" && pre) || (kind === "" && suf === "v" && !pre))
    return s(`${pitch} Velocity`, `Average ${lower} velocity in mph${note}`)
  if (kind === "" && suf === "-X" && pre) return s(`${pitch} Horizontal Movement`, `Average horizontal break of the ${lower} in inches vs. a spinless pitch${note}`)
  if (kind === "" && suf === "-Z" && pre) return s(`${pitch} Vertical Movement`, `Average induced vertical break of the ${lower} in inches (gravity removed); higher = more 'rise'${note}`)
  if (kind === "w" && suf === "") return s(`${pitch} Runs Above Average`, `Runs saved (pitchers) or created (batters) on ${many} vs. average; positive is good for the player${note}`)
  if (kind === "w" && suf === "/C") return s(`${pitch} Runs per 100 Pitches`, `Runs above average per 100 ${many}; positive is good for the player${note}`)
  if (kind === "sp" && suf === "" && pre === "pfx") return s(`${pitch} Spin Rate`, `Average ${lower} spin rate (rpm)${note}`)
  if (kind === "aa" && suf === "" && pre === "pfx") return s(`${pitch} Arm Angle`, `Average arm angle (°) on the ${lower}: 0 = sidearm, higher = more over-the-top${note}`)
  return undefined
}

const SC_ZONES: Record<string, string> = {
  H: "Heart", S: "Shadow", C: "Chase", W: "Waste", Z: "In-Zone", O: "Out-of-Zone", SI: "Shadow (in-zone)", SO: "Shadow (out-of-zone)",
}
const SC_WHAT: Record<string, string> = { Swing: "Swing Rate", Contact: "Contact Rate", Zone: "Pitch Share" }
const PB_PARTS: Record<string, string> = { s: "Stuff", c: "Command", o: "Overall" }
const SP_PARTS: Record<string, string> = { s: "Stuff+", l: "Location+", p: "Pitching+" }
const SC_ZONE_NOTE = "Statcast attack zones: heart = middle, shadow = edges, chase = just off, waste = far off."

// ── Lookup ─────────────────────────────────────────────────────────────────
const lowerIndex = new Map<string, StatInfo>()
for (const [k, v] of Object.entries(STATS)) if (!lowerIndex.has(k.toLowerCase())) lowerIndex.set(k.toLowerCase(), v)
for (const [k, v] of Object.entries(LABELS)) if (!lowerIndex.has(k.toLowerCase())) lowerIndex.set(k.toLowerCase(), STATS[v])

/** Exact key/label, then case-insensitive. */
function direct(key: string): StatInfo | undefined {
  if (Object.hasOwn(STATS, key)) return STATS[key]
  if (Object.hasOwn(LABELS, key)) return STATS[LABELS[key]]
  return lowerIndex.get(key.toLowerCase())
}

function rules(key: string): StatInfo | undefined {
  let m: RegExpExecArray | null

  if ((m = /^standings\.(.+)$/.exec(key))) return describeStat(m[1])

  // Fantasy z-scores / points per category: z_HR, "z HR", pts_HR, "pts HR"; projected stat labels "Proj HR".
  if ((m = /^z[_ ](.+)$/.exec(key))) {
    const base = describeStat(m[1])
    return s(`${base?.name ?? m[1]} z-score`, `Fantasy z-score for ${m[1]}: standard deviations above the player-pool mean; 0 is average, higher is better.`)
  }
  if ((m = /^pts[_ ](.+)$/.exec(key))) {
    const base = describeStat(m[1])
    return s(`Fantasy Points from ${base?.name ?? m[1]}`, `Fantasy points earned from ${m[1]} under the league's points scoring.`)
  }
  if ((m = /^Proj (.+)$/.exec(key))) {
    const base = describeStat(m[1])
    return s(`Projected ${base?.name ?? m[1]}`, base?.description)
  }

  const pitch = pitchFamily(key)
  if (pitch) return pitch

  // FanGraphs pfx/pi plate-discipline variants (pfxZone%, piO-Swing%, pfxPace…).
  if ((m = /^(pfx|pi)([A-Z].*)$/.exec(key))) {
    const base = direct(m[2])
    if (base) return s(`${base.name} (${m[1] === "pfx" ? "Statcast/PITCHf/x" : "Pitch Info"})`, base.description)
  }

  // Statcast attack zones: scH-Swing%, scC-Contact%, scW-Zone%…
  if ((m = /^sc([A-Z]{1,2})-(Swing|Contact|Zone)%$/.exec(key)) && SC_ZONES[m[1]]) {
    const zone = SC_ZONES[m[1]]
    const what = SC_WHAT[m[2]]
    const z = zone.toLowerCase()
    const desc = {
      Swing: `Share of ${z} pitches swung at.`,
      Contact: `Share of swings at ${z} pitches that made contact.`,
      Zone: `Share of pitches located in the ${z} region.`,
    }[m[2] as "Swing" | "Contact" | "Zone"]
    return s(`${zone} ${what}`, `${desc} ${SC_ZONE_NOTE}`)
  }

  // Savant per-pitch averages: ff_avg_speed, sl_avg_spin…; labels "FF Velo", "SL Spin".
  if ((m = /^([a-z]{2})_avg_(speed|spin)$/.exec(key)) || (m = /^([A-Z]{2}) (Velo|Spin)$/.exec(key))) {
    const pitch = SAVANT[m[1].toUpperCase()]
    if (pitch) {
      const speed = m[2] === "speed" || m[2] === "Velo"
      return speed
        ? s(`${pitch} Velocity`, `Average ${pitch.toLowerCase()} velocity (mph).`)
        : s(`${pitch} Spin Rate`, `Average ${pitch.toLowerCase()} spin rate (rpm).`)
    }
  }

  // Pitch-model grades per pitch: pb_s_SL (PitchingBot), sp_s_SL (Stuff+ model).
  if ((m = /^(pb|sp)_([a-z])_([A-Z]{2})$/.exec(key)) && SAVANT[m[3]]) {
    const pitch = SAVANT[m[3]]
    if (m[1] === "pb") {
      const part = PB_PARTS[m[2]]
      if (part) return s(`PitchingBot ${part}: ${pitch}`, `PitchingBot ${part.toLowerCase()} grade for the ${pitch.toLowerCase()} on a 20–80 scale; 50 is average.`)
    } else {
      const part = SP_PARTS[m[2]]
      if (part) return s(`${part}: ${pitch}`, `${part} for the ${pitch.toLowerCase()}; 100 is average, higher is better.`)
    }
  }

  // Savant catcher framing by shadow-zone region: pct_11, rv_14…
  if ((m = /^(pct|rv)_(\d{2})$/.exec(key))) {
    return m[1] === "pct"
      ? s(`Strike Rate, Zone ${m[2]}`, `Share of taken pitches in shadow-zone region ${m[2]} called strikes (catcher framing).`)
      : s(`Framing Runs, Zone ${m[2]}`, `Runs saved by framing in shadow-zone region ${m[2]}.`)
  }

  if ((m = /^fielder_(\d)$/.exec(key))) {
    const pos = ["", "P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"][Number(m[1])]
    return s(`Fielder ID (${pos})`)
  }

  // Indexes: X+ (100 = average, higher = more) and X- (100 = average, lower is better).
  if ((m = /^(.+)\+$/.exec(key))) {
    const raw = m[1] === "HRFB%" ? "HR/FB" : m[1]
    const base = describeStat(raw)
    if (base) return s(`${base.name}+`, `${raw} relative to league average; 100 = average, higher = more of it (110 = 10% above).`)
  }
  if ((m = /^(.+)-$/.exec(key))) {
    const base = describeStat(m[1])
    if (base) return s(`${base.name}-`, `${m[1]} relative to league average and park; 100 = average, lower is better.`)
  }

  // Savant expected stats and *_percent variants.
  if ((m = /^est_(.+)$/.exec(key))) {
    const base = describeStat(m[1])
    if (base) return s(`Expected ${base.name}`, `${base.name} expected from quality of contact (exit velocity + launch angle).`)
  }
  if ((m = /^(.+)_percent$/.exec(key))) {
    const base = describeStat(`${m[1]}%`)
    if (base) return base
  }
  return undefined
}

const cache = new Map<string, StatInfo | undefined>()

/** Look up a column key or display label (case-sensitive first, then case-insensitive). Returns undefined if unknown. */
export function describeStat(key: string): StatInfo | undefined {
  if (cache.has(key)) return cache.get(key)
  const info = direct(key) ?? rules(key)
  cache.set(key, info)
  return info
}
