#!/usr/bin/env python3
"""Generate the NBA 65-game rule analysis notebook."""
import nbformat as nbf

nb = nbf.v4.new_notebook()
nb.metadata = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.0"},
}
c = nb.cells = []
def md(src): c.append(nbf.v4.new_markdown_cell(src.strip()))
def code(src): c.append(nbf.v4.new_code_cell(src.strip()))

# ── CELL 0: Intro ──────────────────────────────────────────────────────────
md("""
# NBA 65-Game Rule Analysis: Is It Working?

The NBA introduced the **65-game rule** in the 2023-24 season as part of the new CBA. Players must play at least **65 regular-season games** (with 20+ minutes each) to be eligible for:
- **MVP, DPOY, MIP**
- **All-NBA Teams**
- **All-Defensive Teams**

The rule was designed to combat **load management** and incentivize star players to play more games.

### How We Define "Star Players"
The NBA's **Player Participation Policy (PPP)** officially defines a star player as:
> Any player selected to an **All-Star team** or **All-NBA team** in any of the **prior 3 seasons**.

This analysis uses that exact definition. Data sources:
- **Regular season stats**: NBA API (`LeagueDashPlayerStats`)
- **All-Star selections**: NBA API + manual supplement for injured players who didn't play
- **All-NBA teams**: Official selections (2012-13 through 2024-25)
""")

# ── CELL 1: Setup ──────────────────────────────────────────────────────────
code("""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import matplotlib.patches as mpatches
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap
from scipy.stats import gaussian_kde
from nba_api.stats.endpoints import LeagueDashPlayerStats
import unicodedata, time, os, warnings

warnings.filterwarnings("ignore")

# Twitter-friendly chart style
plt.rcParams.update({
    "figure.figsize": (12, 6.75), "figure.dpi": 200,
    "font.size": 13, "font.family": "sans-serif",
    "axes.titlesize": 18, "axes.titleweight": "bold", "axes.labelsize": 13,
    "xtick.labelsize": 11, "ytick.labelsize": 11, "legend.fontsize": 11,
    "figure.facecolor": "white", "axes.facecolor": "white",
    "axes.grid": True, "grid.alpha": 0.2, "grid.linestyle": "--",
})

CHART_DIR = "charts"
os.makedirs(CHART_DIR, exist_ok=True)

# Color palette
C_PRE = "#4A90D9"      # steel blue
C_POST = "#E74C3C"     # coral red
C_COVID = "#D5D5D5"    # light gray
C_THRESH = "#F5A623"   # amber

def save_chart(fig, name):
    path = os.path.join(CHART_DIR, f"{name}.png")
    fig.savefig(path, bbox_inches="tight", dpi=200, facecolor="white")
    print(f"  Saved: {path}")

def bar_color(season):
    if season >= RULE_START_SEASON: return C_POST
    if season in SEASON_MAX_GAMES: return C_COVID
    return C_PRE

def normalize_name(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()

def add_source(ax, y=-0.18):
    ax.text(0.5, y, "Source: NBA API  |  Star = All-Star or All-NBA in prior 3 seasons (NBA PPP definition)",
            transform=ax.transAxes, ha="center", fontsize=8, color="#999", style="italic")

print("Setup complete.")
""")

# ── CELL 2: Config + reference data ────────────────────────────────────────
code(r"""
SEASONS = [
    "2000-01", "2001-02", "2002-03", "2003-04", "2004-05",
    "2005-06", "2006-07", "2007-08", "2008-09", "2009-10",
    "2010-11", "2011-12", "2012-13", "2013-14",
    "2014-15", "2015-16", "2016-17", "2017-18", "2018-19",
    "2019-20", "2020-21", "2021-22", "2022-23",
    "2023-24", "2024-25", "2025-26",
]
SEASON_MAX_GAMES = {"2011-12": 66, "2019-20": 73, "2020-21": 72}
DEFAULT_MAX_GAMES = 82
RULE_START_SEASON = "2023-24"
ALLSTAR_MIN_PPG = 12.0

def get_threshold(season):
    max_g = SEASON_MAX_GAMES.get(season, DEFAULT_MAX_GAMES)
    return int(round(65 * max_g / 82))

# ── All-NBA teams (compact: comma-separated) ──
_ALL_NBA_RAW = {
    "1998-99": "Karl Malone,Tim Duncan,Alonzo Mourning,Allen Iverson,Jason Kidd,Chris Webber,Kevin Garnett,Shaquille O'Neal,Gary Payton,Tim Hardaway,Grant Hill,Scottie Pippen,Dikembe Mutombo,Kobe Bryant,John Stockton",
    "1999-00": "Kevin Garnett,Tim Duncan,Shaquille O'Neal,Gary Payton,Jason Kidd,Karl Malone,Chris Webber,Alonzo Mourning,Kobe Bryant,Allen Iverson,Grant Hill,Dirk Nowitzki,David Robinson,Eddie Jones,Tracy McGrady",
    "2000-01": "Tim Duncan,Chris Webber,Shaquille O'Neal,Allen Iverson,Jason Kidd,Kevin Garnett,Vince Carter,Dikembe Mutombo,Kobe Bryant,Tracy McGrady,Karl Malone,Dirk Nowitzki,David Robinson,Ray Allen,Gary Payton",
    "2001-02": "Tim Duncan,Tracy McGrady,Shaquille O'Neal,Kobe Bryant,Jason Kidd,Kevin Garnett,Chris Webber,Dirk Nowitzki,Allen Iverson,Gary Payton,Jermaine O'Neal,Ben Wallace,Dikembe Mutombo,Steve Nash,Paul Pierce",
    "2002-03": "Tim Duncan,Kevin Garnett,Shaquille O'Neal,Kobe Bryant,Tracy McGrady,Dirk Nowitzki,Chris Webber,Ben Wallace,Allen Iverson,Jason Kidd,Jamal Mashburn,Paul Pierce,Jermaine O'Neal,Stephon Marbury,Steve Nash",
    "2003-04": "Tim Duncan,Kevin Garnett,Shaquille O'Neal,Kobe Bryant,Jason Kidd,Tracy McGrady,Peja Stojakovic,Jermaine O'Neal,Ben Wallace,Sam Cassell,Ron Artest,Dirk Nowitzki,Yao Ming,Baron Davis,Michael Redd",
    "2004-05": "Tim Duncan,Dirk Nowitzki,Shaquille O'Neal,Allen Iverson,Steve Nash,Kevin Garnett,LeBron James,Amare Stoudemire,Ray Allen,Dwyane Wade,Shawn Marion,Tracy McGrady,Ben Wallace,Gilbert Arenas,Kobe Bryant",
    "2005-06": "LeBron James,Dirk Nowitzki,Shaquille O'Neal,Kobe Bryant,Steve Nash,Elton Brand,Tim Duncan,Ben Wallace,Chauncey Billups,Dwyane Wade,Carmelo Anthony,Shawn Marion,Yao Ming,Gilbert Arenas,Allen Iverson",
    "2006-07": "Tim Duncan,Dirk Nowitzki,Amare Stoudemire,Kobe Bryant,Steve Nash,Chris Bosh,LeBron James,Yao Ming,Gilbert Arenas,Tracy McGrady,Carmelo Anthony,Kevin Garnett,Dwight Howard,Chauncey Billups,Dwyane Wade",
    "2007-08": "Kevin Garnett,LeBron James,Dwight Howard,Kobe Bryant,Chris Paul,Tim Duncan,Dirk Nowitzki,Amare Stoudemire,Steve Nash,Deron Williams,Carlos Boozer,Paul Pierce,Yao Ming,Manu Ginobili,Tracy McGrady",
    "2008-09": "Dirk Nowitzki,LeBron James,Dwight Howard,Kobe Bryant,Dwyane Wade,Tim Duncan,Paul Pierce,Yao Ming,Chris Paul,Brandon Roy,Carmelo Anthony,Pau Gasol,Shaquille O'Neal,Chauncey Billups,Tony Parker",
    "2009-10": "Kevin Durant,LeBron James,Dwight Howard,Kobe Bryant,Dwyane Wade,Carmelo Anthony,Dirk Nowitzki,Amare Stoudemire,Steve Nash,Deron Williams,Tim Duncan,Pau Gasol,Andrew Bogut,Joe Johnson,Brandon Roy",
    "2010-11": "Kevin Durant,LeBron James,Dwight Howard,Kobe Bryant,Derrick Rose,Dirk Nowitzki,Pau Gasol,Amare Stoudemire,Dwyane Wade,Russell Westbrook,LaMarcus Aldridge,Zach Randolph,Al Horford,Manu Ginobili,Chris Paul",
    "2011-12": "Kevin Durant,LeBron James,Dwight Howard,Kobe Bryant,Chris Paul,Blake Griffin,Kevin Love,Andrew Bynum,Tony Parker,Russell Westbrook,Carmelo Anthony,Dirk Nowitzki,Tyson Chandler,Dwyane Wade,Rajon Rondo",
    "2012-13": "LeBron James,Kevin Durant,Tim Duncan,Chris Paul,Kobe Bryant,Carmelo Anthony,Blake Griffin,Marc Gasol,Tony Parker,Russell Westbrook,Paul George,David Lee,Dwight Howard,Dwyane Wade,James Harden",
    "2013-14": "Kevin Durant,LeBron James,Joakim Noah,Chris Paul,James Harden,Blake Griffin,Kevin Love,Dwight Howard,Stephen Curry,Tony Parker,LaMarcus Aldridge,Paul George,Al Jefferson,Goran Dragic,Damian Lillard",
    "2014-15": "LeBron James,Anthony Davis,Marc Gasol,Stephen Curry,James Harden,LaMarcus Aldridge,Pau Gasol,DeMarcus Cousins,Chris Paul,Russell Westbrook,Blake Griffin,Tim Duncan,DeAndre Jordan,Klay Thompson,Kyrie Irving",
    "2015-16": "LeBron James,Kawhi Leonard,DeAndre Jordan,Stephen Curry,Russell Westbrook,Kevin Durant,Draymond Green,DeMarcus Cousins,Chris Paul,Damian Lillard,Paul George,LaMarcus Aldridge,Andre Drummond,Klay Thompson,Kyle Lowry",
    "2016-17": "LeBron James,Kawhi Leonard,Anthony Davis,James Harden,Russell Westbrook,Giannis Antetokounmpo,Kevin Durant,Rudy Gobert,Stephen Curry,Isaiah Thomas,Jimmy Butler,Draymond Green,DeAndre Jordan,DeMar DeRozan,John Wall",
    "2017-18": "LeBron James,Kevin Durant,Anthony Davis,James Harden,Damian Lillard,Giannis Antetokounmpo,LaMarcus Aldridge,Joel Embiid,DeMar DeRozan,Russell Westbrook,Jimmy Butler,Paul George,Karl-Anthony Towns,Stephen Curry,Victor Oladipo",
    "2018-19": "Giannis Antetokounmpo,Paul George,Nikola Jokic,James Harden,Stephen Curry,Kawhi Leonard,Kevin Durant,Joel Embiid,Damian Lillard,Kyrie Irving,LeBron James,Blake Griffin,Rudy Gobert,Russell Westbrook,Kemba Walker",
    "2019-20": "Giannis Antetokounmpo,LeBron James,Anthony Davis,James Harden,Luka Doncic,Kawhi Leonard,Pascal Siakam,Nikola Jokic,Chris Paul,Damian Lillard,Jayson Tatum,Jimmy Butler,Rudy Gobert,Ben Simmons,Russell Westbrook",
    "2020-21": "Giannis Antetokounmpo,Kawhi Leonard,Nikola Jokic,Stephen Curry,Luka Doncic,LeBron James,Julius Randle,Joel Embiid,Chris Paul,Damian Lillard,Jimmy Butler,Paul George,Rudy Gobert,Bradley Beal,Kyrie Irving",
    "2021-22": "Giannis Antetokounmpo,Jayson Tatum,Nikola Jokic,Luka Doncic,Devin Booker,Kevin Durant,DeMar DeRozan,Joel Embiid,Stephen Curry,Ja Morant,LeBron James,Pascal Siakam,Karl-Anthony Towns,Chris Paul,Trae Young",
    "2022-23": "Giannis Antetokounmpo,Jayson Tatum,Joel Embiid,Shai Gilgeous-Alexander,Luka Doncic,Jimmy Butler,Jaylen Brown,Nikola Jokic,Donovan Mitchell,Stephen Curry,Julius Randle,LeBron James,Domantas Sabonis,De'Aaron Fox,Damian Lillard",
    "2023-24": "Giannis Antetokounmpo,Jayson Tatum,Nikola Jokic,Shai Gilgeous-Alexander,Luka Doncic,Anthony Davis,Kawhi Leonard,Kevin Durant,Jalen Brunson,Anthony Edwards,LeBron James,Devin Booker,Domantas Sabonis,Stephen Curry,Tyrese Haliburton",
    "2024-25": "Giannis Antetokounmpo,Jayson Tatum,Nikola Jokic,Shai Gilgeous-Alexander,Donovan Mitchell,LeBron James,Anthony Edwards,Evan Mobley,Jalen Brunson,Stephen Curry,Cade Cunningham,Jalen Williams,Karl-Anthony Towns,James Harden,Tyrese Haliburton",
}
ALL_NBA = {k: [x.strip() for x in v.split(",")] for k, v in _ALL_NBA_RAW.items()}

# ── All-Stars who were selected but didn't play (injury) — API misses these ──
_DNP_RAW = {
    "2000-01": "Grant Hill,Alonzo Mourning,Theo Ratliff,Shaquille O'Neal",
    "2001-02": "Vince Carter,Shaquille O'Neal,Karl Malone",
    "2002-03": "Chris Webber",
    "2004-05": "Jason Kidd,Baron Davis",
    "2005-06": "Jermaine O'Neal",
    "2006-07": "Jason Kidd,Yao Ming,Steve Nash,Carlos Boozer,Allen Iverson",
    "2007-08": "Kevin Garnett,Caron Butler",
    "2008-09": "Chris Bosh,Jameer Nelson",
    "2009-10": "Kobe Bryant,Chris Paul,Brandon Roy",
    "2010-11": "Yao Ming",
    "2011-12": "Joe Johnson",
    "2012-13": "Rajon Rondo",
    "2013-14": "Kobe Bryant",
    "2014-15": "Kobe Bryant,Anthony Davis,Blake Griffin,Dwyane Wade",
    "2015-16": "Jimmy Butler,Chris Bosh",
    "2016-17": "Kevin Love",
    "2017-18": "DeMarcus Cousins,John Wall,Kevin Love,Kristaps Porzingis",
    "2018-19": "Victor Oladipo",
    "2019-20": "Damian Lillard",
    "2020-21": "Anthony Davis,Kevin Durant,Devin Booker,Joel Embiid,Ben Simmons",
    "2021-22": "Kevin Durant,Draymond Green,James Harden",
    "2022-23": "Stephen Curry,Kevin Durant,Zion Williamson",
    "2023-24": "Joel Embiid,Julius Randle",
    "2024-25": "Giannis Antetokounmpo,Anthony Davis,LeBron James,Anthony Edwards",
    "2025-26": "Giannis Antetokounmpo,Stephen Curry,Shai Gilgeous-Alexander",
}
ALLSTAR_INJURED_DNP = {k: [x.strip() for x in v.split(",")] for k, v in _DNP_RAW.items()}

print("Configuration loaded.")
print(f"  {len(ALL_NBA)} seasons of All-NBA data")
print(f"  {len(ALLSTAR_INJURED_DNP)} seasons with injured All-Star DNPs")
print(f"\nThresholds:")
for s in SEASONS:
    print(f"  {s}: {get_threshold(s)} games (of {SEASON_MAX_GAMES.get(s, 82)})")
""")

# ── CELL 3: Fetch regular season data ──────────────────────────────────────
code("""
def fetch_with_retry(endpoint_fn, retries=5, base_delay=3):
    for attempt in range(retries):
        try:
            result = endpoint_fn()
            return result.get_data_frames()[0]
        except Exception as e:
            if attempt < retries - 1:
                wait = base_delay * (attempt + 1)
                print(f"retry in {wait}s...", end=" ")
                time.sleep(wait)
            else:
                raise e
    return None

all_season_data = {}
for season in SEASONS:
    print(f"Fetching regular season {season}...", end=" ")
    try:
        df = fetch_with_retry(lambda s=season: LeagueDashPlayerStats(
            season=s, per_mode_detailed="PerGame",
            season_type_all_star="Regular Season",
        ))
        df["SEASON"] = season
        all_season_data[season] = df
        print(f"{len(df)} players")
    except Exception as e:
        print(f"FAILED: {e}")
    time.sleep(3)

all_players_df = pd.concat(all_season_data.values(), ignore_index=True)
print(f"\\nTotal records: {len(all_players_df)} across {len(all_season_data)} seasons")
assert len(all_season_data) == len(SEASONS), f"Missing seasons! Only got {list(all_season_data.keys())}"
""")

# ── CELL 4: Build star pool ───────────────────────────────────────────────
code("""
# Build name -> player_id lookup (normalized for diacritics)
name_to_id = {}
for df in all_season_data.values():
    for _, r in df.iterrows():
        name_to_id[normalize_name(r["PLAYER_NAME"])] = r["PLAYER_ID"]
        name_to_id[r["PLAYER_NAME"]] = r["PLAYER_ID"]

def resolve_name(name):
    pid = name_to_id.get(name) or name_to_id.get(normalize_name(name))
    return pid

# 1) Fetch All-Star game participants from API + filter Rising Stars
allstar_ids = {}
for season in SEASONS:
    print(f"All-Stars {season}: ", end="")
    try:
        df = fetch_with_retry(lambda s=season: LeagueDashPlayerStats(
            season=s, season_type_all_star="All Star"))
        raw_ids = set(df["PLAYER_ID"].tolist())
    except:
        raw_ids = set()
    time.sleep(3)

    # Filter out Rising Stars (PPG < 12)
    if season in all_season_data:
        reg = all_season_data[season]
        qualified = reg[reg["PLAYER_ID"].isin(raw_ids)]
        filtered = set(qualified[qualified["PTS"] >= ALLSTAR_MIN_PPG]["PLAYER_ID"].tolist())
        removed = raw_ids - filtered
        if removed:
            names = reg[reg["PLAYER_ID"].isin(removed)]["PLAYER_NAME"].tolist()
            print(f"{len(raw_ids)} raw -> {len(filtered)} filtered (removed: {', '.join(names)})", end="")
        else:
            print(f"{len(filtered)} players", end="")
        raw_ids = filtered

    # 2) Add injured DNPs the API misses
    dnp_names = ALLSTAR_INJURED_DNP.get(season, [])
    added = []
    for name in dnp_names:
        pid = resolve_name(name)
        if pid and pid not in raw_ids:
            raw_ids.add(pid)
            added.append(name)
    if added:
        print(f" + {len(added)} DNPs: {', '.join(added)}", end="")
    print()

    allstar_ids[season] = raw_ids

# 3) Build per-season "distinction" sets (All-Star OR All-NBA that season)
distinction = {}
for season in SEASONS:
    ids = set(allstar_ids.get(season, set()))
    # Add All-NBA
    for name in ALL_NBA.get(season, []):
        pid = resolve_name(name)
        if pid: ids.add(pid)
    distinction[season] = ids

# Also add pre-window All-NBA for lookback
for season in ["1998-99", "1999-00"]:
    ids = set()
    for name in ALL_NBA.get(season, []):
        pid = resolve_name(name)
        if pid: ids.add(pid)
    distinction[season] = ids

# 4) Apply 3-year rolling window: star if in distinction for S, S-1, or S-2
ALL_SEASONS_ORDERED = ["1998-99", "1999-00"] + SEASONS
star_pool = {}
for season in SEASONS:
    idx = ALL_SEASONS_ORDERED.index(season)
    lookback = [ALL_SEASONS_ORDERED[i] for i in range(max(0, idx - 2), idx + 1)]
    pool = set()
    for s in lookback:
        pool.update(distinction.get(s, set()))
    star_pool[season] = pool

print(f"\\nStar pool sizes (3-year rolling window):")
for s in SEASONS:
    print(f"  {s}: {len(star_pool[s])} stars")
""")

# ── CELL 5: Classify players ──────────────────────────────────────────────
code("""
classified_df = all_players_df.copy()
classified_df["IS_STAR"] = classified_df.apply(
    lambda r: r["PLAYER_ID"] in star_pool.get(r["SEASON"], set()), axis=1
)
classified_df["TIER"] = classified_df["IS_STAR"].map({True: "Star", False: "Non-Star"})

# Show star counts and sample
print("Stars per season:")
star_counts = classified_df.groupby("SEASON")["IS_STAR"].sum()
print(star_counts.to_string())

latest = SEASONS[-1]
print(f"\\n{latest} Stars ({int(star_counts[latest])} players):")
stars_latest = classified_df[
    (classified_df["SEASON"] == latest) & classified_df["IS_STAR"]
][["PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "PTS"]].sort_values("PTS", ascending=False)
print(stars_latest.to_string(index=False))
""")

# ── CELL 6–7: Chart 1 — Average GP: Stars vs Non-Stars ────────────────────
md("## 1. Average Games Played: Stars vs Non-Stars")
code("""
avg_gp = classified_df.groupby(["SEASON", "TIER"])["GP"].mean().reset_index()

fig, ax = plt.subplots(figsize=(12, 6.75))
for tier, color, marker, lw in [("Star", C_POST, "o", 3), ("Non-Star", "#AAAAAA", "s", 2)]:
    d = avg_gp[avg_gp["TIER"] == tier]
    ax.plot(d["SEASON"], d["GP"], marker=marker, linewidth=lw, markersize=8, label=tier, color=color, zorder=5)

ax.axhline(y=65, color=C_THRESH, linestyle="--", linewidth=2, alpha=0.8, label="65-Game Threshold")
rule_idx = SEASONS.index(RULE_START_SEASON)
ax.axvspan(rule_idx - 0.5, len(SEASONS) - 0.5, alpha=0.06, color=C_POST)
ax.axvline(x=rule_idx - 0.5, color=C_POST, linestyle="-", linewidth=1.5, alpha=0.5)
ax.text(rule_idx + 0.1, ax.get_ylim()[1] - 1 if ax.get_ylim()[1] > 70 else 77,
        "65-Game Rule Era", fontsize=12, fontweight="bold", color=C_POST, va="top")

for cs in ["2019-20", "2020-21"]:
    ax.axvspan(SEASONS.index(cs) - 0.4, SEASONS.index(cs) + 0.4, alpha=0.08, color="gray")

ax.set_xlabel("Season")
ax.set_ylabel("Average Games Played")
ax.set_title("Average Games Played: Stars vs Non-Stars")
ax.legend(loc="lower left", framealpha=0.9)
plt.xticks(rotation=45, ha="right")
add_source(ax)
plt.tight_layout()
save_chart(fig, "01_avg_gp_stars_vs_non")
plt.show()
""")

# ── CELL 8–9: Chart 2 — % Meeting Threshold ───────────────────────────────
md("## 2. Percentage of Stars Meeting the 65-Game Threshold")
code("""
pct_data = []
for season in SEASONS:
    stars = classified_df[(classified_df["SEASON"] == season) & classified_df["IS_STAR"]]
    threshold = get_threshold(season)
    pct = (stars["GP"] >= threshold).mean() * 100
    pct_data.append({"SEASON": season, "PCT": pct, "N": len(stars)})
pct_df = pd.DataFrame(pct_data)

fig, ax = plt.subplots(figsize=(12, 6.75))
colors = [bar_color(s) for s in pct_df["SEASON"]]
bars = ax.bar(pct_df["SEASON"], pct_df["PCT"], color=colors, edgecolor="white", linewidth=0.5)
for bar, val, n in zip(bars, pct_df["PCT"], pct_df["N"]):
    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5,
            f"{val:.0f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
    ax.text(bar.get_x() + bar.get_width() / 2, -4.5,
            f"({n})", ha="center", va="top", fontsize=7, color="#666")

ax.set_ylabel("% of Stars Meeting Threshold")
ax.set_title("Percentage of Stars Meeting 65-Game Threshold")
ax.set_ylim(0, 110)
ax.yaxis.set_major_formatter(mtick.PercentFormatter())
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, label="Post-Rule (65-Game Era)"),
    mpatches.Patch(facecolor=C_COVID, label="COVID Shortened"),
], loc="upper right", framealpha=0.9)
plt.xticks(rotation=45, ha="right")
add_source(ax)
plt.tight_layout()
save_chart(fig, "02_pct_stars_meeting_threshold")
plt.show()
""")

# ── CELL 10–11: Chart 3 — Violin Pre vs Post ──────────────────────────────
md("## 3. Star GP Distribution: Pre-Rule vs Post-Rule")
code("""
stars_non_covid = classified_df[
    classified_df["IS_STAR"] & ~classified_df["SEASON"].isin(["2019-20", "2020-21"])
].copy()
stars_non_covid["ERA"] = stars_non_covid["SEASON"].apply(
    lambda s: "Post-Rule" if s >= RULE_START_SEASON else "Pre-Rule"
)

fig, ax = plt.subplots(figsize=(10, 7))
sns.violinplot(data=stars_non_covid, x="ERA", y="GP", ax=ax,
               palette=[C_PRE, C_POST], inner="box", cut=0, order=["Pre-Rule", "Post-Rule"])
sns.stripplot(data=stars_non_covid, x="ERA", y="GP", ax=ax,
              color="black", alpha=0.2, size=4, jitter=True, order=["Pre-Rule", "Post-Rule"])
ax.axhline(y=65, color=C_THRESH, linestyle="--", linewidth=2.5, alpha=0.9, label="65-Game Threshold")

for i, era in enumerate(["Pre-Rule", "Post-Rule"]):
    d = stars_non_covid[stars_non_covid["ERA"] == era]["GP"]
    ax.text(i, 5, f"Mean: {d.mean():.1f}  |  Median: {d.median():.0f}  |  n={len(d)}",
            ha="center", fontsize=10, fontweight="bold", color="#333")

ax.set_ylabel("Games Played")
ax.set_xlabel("")
ax.set_ylim(0, 87)
ax.set_title("Star Player GP Distribution: Pre-Rule vs Post-Rule\\n(COVID seasons excluded)")
ax.legend(fontsize=12, loc="upper left")
add_source(ax, y=-0.1)
plt.tight_layout()
save_chart(fig, "03_violin_pre_vs_post")
plt.show()
""")

# ── CELL 12–13: Chart 4 — Heatmap ─────────────────────────────────────────
md("## 4. Star Player Games Played Heatmap (Active Stars)")
code("""
# Only show players who are in the star pool during at least one post-rule season
post_rule_star_ids = set()
for s in [s for s in SEASONS if s >= RULE_START_SEASON]:
    post_rule_star_ids.update(star_pool[s])

# Further filter: must have played in at least one post-rule season
post_rule_active = classified_df[
    (classified_df["SEASON"] >= RULE_START_SEASON) &
    (classified_df["PLAYER_ID"].isin(post_rule_star_ids))
]["PLAYER_ID"].unique()

gp_matrix = classified_df[
    classified_df["PLAYER_ID"].isin(post_rule_active)
].pivot_table(index="PLAYER_NAME", columns="SEASON", values="GP", aggfunc="first")
gp_matrix = gp_matrix.reindex(columns=SEASONS)

# Sort by average GP in post-rule seasons
post_cols = [s for s in SEASONS if s >= RULE_START_SEASON]
gp_matrix["_sort"] = gp_matrix[post_cols].mean(axis=1)
gp_matrix = gp_matrix.sort_values("_sort", ascending=True)
gp_matrix = gp_matrix.drop(columns=["_sort"])

print(f"Active post-rule stars: {len(gp_matrix)} players")

# Annotations: mark star seasons with ★
annot = gp_matrix.copy().astype(str)
for player in gp_matrix.index:
    pid = classified_df[classified_df["PLAYER_NAME"] == player]["PLAYER_ID"].iloc[0]
    for season in SEASONS:
        val = gp_matrix.loc[player, season]
        if pd.isna(val):
            annot.loc[player, season] = ""
        elif pid in star_pool.get(season, set()):
            annot.loc[player, season] = f"{val:.0f}"
        else:
            annot.loc[player, season] = f"{val:.0f}"

fig, ax = plt.subplots(figsize=(18, max(12, len(gp_matrix) * 0.45)))
cmap = LinearSegmentedColormap.from_list("gp", ["#E74C3C", "#F39C12", "#F1C40F", "#2ECC71", "#27AE60"], N=256)
sns.heatmap(gp_matrix, annot=annot.values, fmt="", cmap=cmap,
            vmin=30, vmax=82, ax=ax, linewidths=0.5, linecolor="white",
            cbar_kws={"label": "Games Played", "shrink": 0.6}, annot_kws={"fontsize": 7})

rule_col = list(gp_matrix.columns).index(RULE_START_SEASON)
ax.axvline(x=rule_col, color="black", linewidth=3)
ax.text(rule_col + 0.1, -0.8, "65-Game Rule Starts →", fontsize=11, fontweight="bold", va="bottom", ha="left")

ax.set_title("Games Played by Active Star Players\\nRed = below 65 games | Sorted by post-rule avg GP",
             fontsize=16, fontweight="bold", pad=20)
ax.set_xlabel("Season", fontsize=12)
ax.set_ylabel("")
plt.yticks(fontsize=9)
plt.xticks(rotation=45, fontsize=10)
plt.tight_layout()
save_chart(fig, "04_heatmap_active_stars")
plt.show()
""")

# ── CELL 14–15: Chart 5 — Gap from threshold ──────────────────────────────
md("## 5. How Far Are Stars From the 65-Game Threshold?")
code("""
stars_only = classified_df[classified_df["IS_STAR"]].copy()
stars_only["GAP"] = stars_only.apply(lambda r: r["GP"] - get_threshold(r["SEASON"]), axis=1)

fig, ax = plt.subplots(figsize=(13, 6.75))
box_data = [stars_only[stars_only["SEASON"] == s]["GAP"].values for s in SEASONS]
bp = ax.boxplot(box_data, positions=range(len(SEASONS)), widths=0.6, patch_artist=True,
                showfliers=True, flierprops={"marker": "o", "markersize": 5, "alpha": 0.5})
for i, (patch, s) in enumerate(zip(bp["boxes"], SEASONS)):
    patch.set_facecolor(bar_color(s))
    patch.set_alpha(0.7 if s >= RULE_START_SEASON else 0.5)

ax.axhline(y=0, color=C_THRESH, linestyle="--", linewidth=2.5, alpha=0.9, label="65-Game Threshold")

ax.set_xticks(range(len(SEASONS)))
ax.set_xticklabels(SEASONS, rotation=45, ha="right")
ax.set_ylabel("Games Above/Below Threshold")
ax.set_title("Star Players: Distance from 65-Game Threshold")
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, alpha=0.5, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, alpha=0.7, label="Post-Rule"),
    mpatches.Patch(facecolor=C_COVID, alpha=0.5, label="COVID Shortened"),
], loc="lower left", framealpha=0.9)
add_source(ax)
plt.tight_layout()
save_chart(fig, "05_gap_from_threshold")
plt.show()
""")

# ── CELL 16–17: Chart 6 — Who missed (post-rule) ──────────────────────────
md("## 6. Stars Who Missed the 65-Game Threshold (Post-Rule)")
code("""
post = classified_df[
    (classified_df["SEASON"] >= RULE_START_SEASON) & classified_df["IS_STAR"]
].copy()
post["THRESHOLD"] = post["SEASON"].apply(get_threshold)
post["MEETS"] = post["GP"] >= post["THRESHOLD"]
missed = post[~post["MEETS"]].sort_values(["SEASON", "PTS"], ascending=[True, False])

print("=" * 80)
print("STARS WHO MISSED THE 65-GAME THRESHOLD (POST-RULE ERA)")
print("Star = All-Star or All-NBA in prior 3 seasons (NBA PPP definition)")
print("=" * 80)
for season in sorted(missed["SEASON"].unique()):
    sm = missed[missed["SEASON"] == season]
    total = len(post[post["SEASON"] == season])
    pct = len(sm) / total * 100
    print(f"\\n{'─'*60}")
    print(f"  {season}: {len(sm)} of {total} stars missed ({pct:.0f}%)")
    print(f"{'─'*60}")
    print(f"  {'Player':<26} {'Team':>5} {'GP':>4} {'PPG':>6} {'Short':>6}")
    for _, r in sm.iterrows():
        short = get_threshold(season) - r["GP"]
        flag = " *" if season == SEASONS[-1] and short <= 3 else ""
        print(f"  {r['PLAYER_NAME']:<26} {r['TEAM_ABBREVIATION']:>5} {r['GP']:>4.0f} {r['PTS']:>6.1f} {short:>6.0f}{flag}")

total_missed = len(missed)
total_star_seasons = len(post)
print(f"\\n{'='*80}")
print(f"TOTAL: {total_missed} of {total_star_seasons} star player-seasons missed ({total_missed/total_star_seasons*100:.0f}%)")
print(f"{'='*80}")

# Cusp report for current (in-progress) season
current = SEASONS[-1]
curr_stars = post[post["SEASON"] == current].copy()
curr_stars["SHORT"] = curr_stars["THRESHOLD"] - curr_stars["GP"]
cusp = curr_stars[(curr_stars["SHORT"] > 0) & (curr_stars["SHORT"] <= 3)].sort_values("SHORT")
deep_miss = curr_stars[curr_stars["SHORT"] > 3].sort_values("SHORT", ascending=False)

print(f"\\n{'━'*80}")
print(f"  {current} SEASON STILL IN PROGRESS — CUSP REPORT")
print(f"{'━'*80}")
print(f"\\n  ON THE CUSP (1-3 games short, could still make it):")
if len(cusp):
    for _, r in cusp.iterrows():
        print(f"    {r['PLAYER_NAME']:<26} {r['GP']:.0f} GP — needs {r['SHORT']:.0f} more game{'s' if r['SHORT']>1 else ''}")
else:
    print(f"    (none)")
print(f"\\n  WILL NOT MAKE IT (4+ games short):")
if len(deep_miss):
    for _, r in deep_miss.iterrows():
        print(f"    {r['PLAYER_NAME']:<26} {r['GP']:.0f} GP — {r['SHORT']:.0f} games short")
else:
    print(f"    (none)")
""")

# ── CELL 18–19: Chart 7 — KDE as percentage ───────────────────────────────
md("## 7. Games Played Distribution Shift (Pre vs Post Rule)")
code("""
fig, ax = plt.subplots(figsize=(12, 6.75))

for era, color, label in [("Pre-Rule", C_PRE, "Pre-Rule (2000-2023)"), ("Post-Rule", C_POST, "Post-Rule (2023-2026)")]:
    gp = stars_non_covid[stars_non_covid["ERA"] == era]["GP"].values
    kde = gaussian_kde(gp, bw_method=0.3)
    xr = np.linspace(15, 85, 300)
    density = kde(xr)
    # Convert to percentage (integrate to 100%)
    density_pct = density / density.sum() * 100 * (xr[1] - xr[0]) / 0.234  # scale so area ~100%
    # Simpler: just multiply by 100 for display
    density_pct = density * 100
    ax.plot(xr, density_pct, label=label, color=color, linewidth=3)
    ax.fill_between(xr, density_pct, alpha=0.12, color=color)

ax.axvline(x=65, color=C_THRESH, linestyle="--", linewidth=2.5, alpha=0.9, label="65-Game Threshold")

ax.set_xlabel("Games Played")
ax.set_ylabel("Density (%)")
ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
ax.set_title("Star Player GP Distribution Shift\\n(COVID seasons excluded)")
ax.legend(fontsize=12, loc="upper left")
ax.set_xlim(15, 85)
add_source(ax)
plt.tight_layout()
save_chart(fig, "06_kde_distribution_pct")
plt.show()
""")

# ── CELL 20–21: Chart 8 — Availability % ──────────────────────────────────
md("## 8. Star Availability: % of Season Games Played")
code("""
star_pct = classified_df[classified_df["IS_STAR"]].copy()
star_pct["MAX_G"] = star_pct["SEASON"].map(lambda s: SEASON_MAX_GAMES.get(s, DEFAULT_MAX_GAMES))
star_pct["GP_PCT"] = (star_pct["GP"] / star_pct["MAX_G"]) * 100
avg_pct = star_pct.groupby("SEASON")["GP_PCT"].mean().reset_index()

fig, ax = plt.subplots(figsize=(12, 6.75))
colors = [bar_color(s) for s in avg_pct["SEASON"]]
bars = ax.bar(avg_pct["SEASON"], avg_pct["GP_PCT"], color=colors, edgecolor="white", linewidth=0.5)
for bar, val in zip(bars, avg_pct["GP_PCT"]):
    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
            f"{val:.1f}%", ha="center", va="bottom", fontsize=10, fontweight="bold")

ax.axhline(y=65/82*100, color=C_THRESH, linestyle="--", linewidth=2, alpha=0.8, label=f"79.3% = 65/82 games")
ax.set_ylabel("Avg % of Season Games Played")
ax.set_title("Star Player Availability Rate by Season")
ax.set_ylim(60, 100)
ax.yaxis.set_major_formatter(mtick.PercentFormatter())
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, label="Post-Rule"),
    mpatches.Patch(facecolor=C_COVID, label="COVID Shortened"),
    plt.Line2D([0], [0], color=C_THRESH, linestyle="--", linewidth=2, label="79.3% Threshold"),
], loc="lower left", framealpha=0.9)
plt.xticks(rotation=45, ha="right")
add_source(ax)
plt.tight_layout()
save_chart(fig, "07_availability_pct")
plt.show()
""")

# ── CELL 22–23: Chart 9 — Fetch league-wide pace & 3PA ────────────────────
md("## 9. The Modern NBA: Pace, Spacing & Star Injuries")
code("""
# Fetch league-wide team stats for pace (Advanced) and 3PA (Base)
league_trends = []
for season in SEASONS:
    print(f"League stats {season}...", end=" ")
    try:
        base_df = fetch_with_retry(lambda s=season: LeagueDashTeamStats(
            season=s, per_mode_detailed="PerGame",
            measure_type_detailed_defense="Base",
            season_type_all_star="Regular Season",
        ))
        time.sleep(3)
        adv_df = fetch_with_retry(lambda s=season: LeagueDashTeamStats(
            season=s, per_mode_detailed="PerGame",
            measure_type_detailed_defense="Advanced",
            season_type_all_star="Regular Season",
        ))
        time.sleep(3)
        league_trends.append({
            "SEASON": season,
            "PACE": adv_df["PACE"].mean(),
            "FG3A": base_df["FG3A"].mean(),
            "FG3M": base_df["FG3M"].mean(),
            "FG3_PCT": base_df["FG3_PCT"].mean() * 100,
            "PTS": base_df["PTS"].mean(),
        })
        print(f"pace={adv_df['PACE'].mean():.1f}, 3PA={base_df['FG3A'].mean():.1f}")
    except Exception as e:
        print(f"FAILED: {e}")

league_df = pd.DataFrame(league_trends)
print(f"\\nCollected league trends for {len(league_df)} seasons")
""")

# ── Chart 9a — Pace & 3PA Trend ──────────────────────────────────────────
code("""
fig, ax1 = plt.subplots(figsize=(13, 6.75))
ax2 = ax1.twinx()

# Pace line
ln1 = ax1.plot(league_df["SEASON"], league_df["PACE"], color="#2ECC71", linewidth=3,
               marker="o", markersize=6, label="Pace (poss/game)", zorder=5)
ax1.set_ylabel("Pace (Possessions per Game)", color="#2ECC71", fontsize=12)
ax1.tick_params(axis="y", labelcolor="#2ECC71")

# 3PA line
ln2 = ax2.plot(league_df["SEASON"], league_df["FG3A"], color="#9B59B6", linewidth=3,
               marker="s", markersize=6, label="3PA per Game", zorder=5)
ax2.set_ylabel("3-Point Attempts per Game", color="#9B59B6", fontsize=12)
ax2.tick_params(axis="y", labelcolor="#9B59B6")

# Rule era shading
rule_idx = SEASONS.index(RULE_START_SEASON)
ax1.axvspan(rule_idx - 0.5, len(SEASONS) - 0.5, alpha=0.06, color=C_POST)
ax1.axvline(x=rule_idx - 0.5, color=C_POST, linestyle="-", linewidth=1.5, alpha=0.5)

# COVID shading
for cs in ["2019-20", "2020-21"]:
    if cs in SEASONS:
        ax1.axvspan(SEASONS.index(cs) - 0.4, SEASONS.index(cs) + 0.4, alpha=0.08, color="gray")

lns = ln1 + ln2
labs = [l.get_label() for l in lns]
ax1.legend(lns, labs, loc="upper left", fontsize=11, framealpha=0.9)

ax1.set_title("The Modern NBA: Faster Pace & More 3-Point Shooting", fontsize=16, fontweight="bold")
plt.xticks(rotation=45, ha="right")
add_source(ax1, y=-0.18)
fig.tight_layout()
save_chart(fig, "09_pace_and_3pa_trend")
plt.show()
""")

# ── Chart 9b — Star Injuries (significant missed time) ───────────────────
md("## 10. Star Players With Significant Missed Time")
code("""
# Stars who played < 50% of the season = significant injury / missed time
# Also track stars who played < 30 games (major injury)
injury_data = []
for season in SEASONS:
    max_g = SEASON_MAX_GAMES.get(season, DEFAULT_MAX_GAMES)
    stars = classified_df[(classified_df["SEASON"] == season) & classified_df["IS_STAR"]].copy()
    n_stars = len(stars)
    half = max_g * 0.5
    sig_miss = stars[stars["GP"] < half]  # < 50% of games
    major_miss = stars[stars["GP"] < 30]   # < 30 games
    injury_data.append({
        "SEASON": season,
        "N_STARS": n_stars,
        "SIG_MISS": len(sig_miss),
        "MAJOR_MISS": len(major_miss),
        "SIG_PCT": len(sig_miss) / n_stars * 100 if n_stars else 0,
    })
injury_df = pd.DataFrame(injury_data)

fig, ax = plt.subplots(figsize=(13, 6.75))
colors = [bar_color(s) for s in injury_df["SEASON"]]

bars = ax.bar(injury_df["SEASON"], injury_df["SIG_PCT"], color=colors,
              edgecolor="white", linewidth=0.5, alpha=0.85)

for bar, val, n_miss, n_total in zip(bars, injury_df["SIG_PCT"], injury_df["SIG_MISS"], injury_df["N_STARS"]):
    if val > 0:
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
                f"{n_miss}/{n_total}", ha="center", va="bottom", fontsize=9, fontweight="bold")

# Rule era
rule_idx = SEASONS.index(RULE_START_SEASON)
ax.axvline(x=rule_idx - 0.5, color=C_POST, linestyle="-", linewidth=1.5, alpha=0.5)

ax.set_ylabel("% of Stars Missing 50%+ of Season")
ax.set_title("Star Players With Significant Missed Time (<50% GP)\\nHigher = more stars sidelined by injuries",
             fontsize=15, fontweight="bold")
ax.yaxis.set_major_formatter(mtick.PercentFormatter())
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, label="Post-Rule"),
    mpatches.Patch(facecolor=C_COVID, label="COVID Shortened"),
], loc="upper left", framealpha=0.9)
plt.xticks(rotation=45, ha="right")
add_source(ax)
plt.tight_layout()
save_chart(fig, "10_star_injuries")
plt.show()

# Print the injured stars for recent seasons
print("\\nStars with significant missed time (recent seasons):")
for season in SEASONS[-8:]:
    max_g = SEASON_MAX_GAMES.get(season, DEFAULT_MAX_GAMES)
    half = max_g * 0.5
    stars = classified_df[(classified_df["SEASON"] == season) & classified_df["IS_STAR"]].copy()
    missed = stars[stars["GP"] < half].sort_values("GP")
    if len(missed):
        print(f"\\n  {season} (<{half:.0f} GP):")
        for _, r in missed.iterrows():
            print(f"    {r['PLAYER_NAME']:<26} {r['GP']:.0f} GP ({r['GP']/max_g*100:.0f}% of season)")
""")

# ── Chart 9c — Pace vs Star Availability correlation ─────────────────────
code("""
# Combine pace data with star availability
avail_for_corr = []
for season in SEASONS:
    max_g = SEASON_MAX_GAMES.get(season, DEFAULT_MAX_GAMES)
    stars = classified_df[(classified_df["SEASON"] == season) & classified_df["IS_STAR"]]
    avg_gp_pct = (stars["GP"] / max_g).mean() * 100
    avail_for_corr.append({"SEASON": season, "AVAIL_PCT": avg_gp_pct})
avail_df = pd.DataFrame(avail_for_corr)
combo = league_df.merge(avail_df, on="SEASON")

fig, ax = plt.subplots(figsize=(12, 7))

# Size points by 3PA to show all three dimensions
sizes = (combo["FG3A"] / combo["FG3A"].max()) * 300 + 50
for _, row in combo.iterrows():
    c = C_POST if row["SEASON"] >= RULE_START_SEASON else (C_COVID if row["SEASON"] in SEASON_MAX_GAMES else C_PRE)
    ax.scatter(row["PACE"], row["AVAIL_PCT"], s=sizes[combo["SEASON"]==row["SEASON"]].values[0],
               color=c, alpha=0.7, edgecolors="white", linewidth=1, zorder=5)
    # Label select seasons
    if row["SEASON"] in ["2000-01", "2010-11", "2015-16", "2019-20", "2022-23", "2025-26"]:
        ax.annotate(row["SEASON"][-5:], (row["PACE"], row["AVAIL_PCT"]),
                    textcoords="offset points", xytext=(8, -5), fontsize=8, color="#555")

ax.set_xlabel("Pace (Possessions per Game)", fontsize=12)
ax.set_ylabel("Star Availability (% of Season GP)", fontsize=12)
ax.set_title("Faster Pace vs Star Availability\\n(bubble size = 3PA per game)", fontsize=15, fontweight="bold")
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, label="Post-Rule"),
    mpatches.Patch(facecolor=C_COVID, label="COVID Shortened"),
], loc="lower left", framealpha=0.9)
ax.yaxis.set_major_formatter(mtick.PercentFormatter())
add_source(ax, y=-0.12)
plt.tight_layout()
save_chart(fig, "11_pace_vs_availability")
plt.show()

# Correlation
non_covid = combo[~combo["SEASON"].isin(["2019-20", "2020-21"])]
corr_pace = non_covid["PACE"].corr(non_covid["AVAIL_PCT"])
corr_3pa = non_covid["FG3A"].corr(non_covid["AVAIL_PCT"])
print(f"\\nCorrelation (COVID excluded):")
print(f"  Pace vs Availability:  r = {corr_pace:.3f}")
print(f"  3PA vs Availability:   r = {corr_3pa:.3f}")
print(f"  (Negative = higher pace/3PA correlates with lower star availability)")
""")

# ── CELL: Chart 10 — YoY GP change ───────────────────────────────────────
md("## 12. Year-over-Year GP Change for Returning Stars")
code("""
yoy_data = []
for i in range(1, len(SEASONS)):
    p, cur = SEASONS[i-1], SEASONS[i]
    prev_stars = classified_df[(classified_df["SEASON"]==p) & classified_df["IS_STAR"]][["PLAYER_NAME","GP"]].rename(columns={"GP":"PREV"})
    curr_stars = classified_df[(classified_df["SEASON"]==cur) & classified_df["IS_STAR"]][["PLAYER_NAME","GP"]].rename(columns={"GP":"CURR"})
    m = prev_stars.merge(curr_stars, on="PLAYER_NAME")
    m["CHANGE"] = m["CURR"] - m["PREV"]
    m["LABEL"] = f"{p[-2:]}→{cur[-2:]}"
    m["CURR_S"] = cur
    yoy_data.append(m)
yoy_df = pd.concat(yoy_data, ignore_index=True)

fig, ax = plt.subplots(figsize=(13, 6.75))
labels = yoy_df["LABEL"].unique()
bd = [yoy_df[yoy_df["LABEL"]==t]["CHANGE"].values for t in labels]
bp = ax.boxplot(bd, positions=range(len(labels)), widths=0.6, patch_artist=True,
                showfliers=True, flierprops={"marker":"o","markersize":4,"alpha":0.4})
for i, (patch, lbl) in enumerate(zip(bp["boxes"], labels)):
    cur_season = SEASONS[i + 1]
    patch.set_facecolor(bar_color(cur_season))
    patch.set_alpha(0.7 if cur_season >= RULE_START_SEASON else 0.5)

ax.axhline(y=0, color="gray", linestyle="-", linewidth=1, alpha=0.4)
for i, d in enumerate(bd):
    if len(d):
        med = np.median(d)
        ax.text(i, med + 2 if med >= 0 else med - 3, f"{med:+.0f}", ha="center", fontsize=9, fontweight="bold")

ax.set_xticks(range(len(labels)))
ax.set_xticklabels(labels, fontsize=10)
ax.set_ylabel("Change in Games Played")
ax.set_title("Year-over-Year GP Change for Returning Stars")
ax.legend(handles=[
    mpatches.Patch(facecolor=C_PRE, alpha=0.5, label="Pre-Rule"),
    mpatches.Patch(facecolor=C_POST, alpha=0.7, label="Post-Rule"),
    mpatches.Patch(facecolor=C_COVID, alpha=0.5, label="COVID-Affected"),
], loc="lower left", framealpha=0.9)
add_source(ax)
plt.tight_layout()
save_chart(fig, "08_yoy_gp_change")
plt.show()
""")

# ── CELL: Chart 13 — Summary Dashboard ────────────────────────────────────
md("## 13. Summary Dashboard")
code("""
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
nc = classified_df[~classified_df["SEASON"].isin(["2019-20","2020-21"])].copy()
nc["ERA"] = nc["SEASON"].apply(lambda s: "Post-Rule" if s >= RULE_START_SEASON else "Pre-Rule")
nc_stars = nc[nc["IS_STAR"]]

# Panel 1: Avg GP
ax1 = axes[0, 0]
eg = nc.groupby(["ERA","TIER"])["GP"].mean().reset_index()
tiers = ["Star", "Non-Star"]
x = np.arange(len(tiers)); w = 0.35
for i, (era, col) in enumerate([("Pre-Rule", C_PRE), ("Post-Rule", C_POST)]):
    ed = eg[eg["ERA"] == era]
    vals = [ed[ed["TIER"]==t]["GP"].values[0] if len(ed[ed["TIER"]==t]) else 0 for t in tiers]
    bars = ax1.bar(x + i*w - w/2, vals, w, label=era, color=col, alpha=0.8)
    for b, v in zip(bars, vals):
        ax1.text(b.get_x()+b.get_width()/2, v+0.5, f"{v:.1f}", ha="center", fontsize=11, fontweight="bold")
ax1.axhline(y=65, color=C_THRESH, linestyle="--", alpha=0.7)
ax1.set_xticks(x); ax1.set_xticklabels(tiers, fontsize=12)
ax1.set_ylabel("Avg Games Played"); ax1.set_title("Average GP by Era"); ax1.legend(fontsize=10)

# Panel 2: % meeting threshold
ax2 = axes[0, 1]
ep = nc_stars.groupby("ERA").apply(lambda g: (g["GP"] >= 65).mean() * 100).reset_index(name="PCT")
ep = ep.set_index("ERA").reindex(["Pre-Rule", "Post-Rule"]).reset_index()
bc = [C_PRE if e == "Pre-Rule" else C_POST for e in ep["ERA"]]
bars = ax2.bar(ep["ERA"], ep["PCT"], color=bc, alpha=0.8)
for b, v in zip(bars, ep["PCT"]):
    ax2.text(b.get_x()+b.get_width()/2, v+1.5, f"{v:.1f}%", ha="center", fontsize=13, fontweight="bold")
ax2.set_ylabel("% Meeting Threshold"); ax2.set_title("Stars Meeting 65-Game Threshold")
ax2.set_ylim(0, 100); ax2.yaxis.set_major_formatter(mtick.PercentFormatter())

# Panel 3: Histogram
ax3 = axes[1, 0]
for era, col in [("Pre-Rule", C_PRE), ("Post-Rule", C_POST)]:
    d = nc_stars[nc_stars["ERA"] == era]["GP"]
    ax3.hist(d, bins=15, alpha=0.45, color=col, label=era, edgecolor="white", density=True)
    # Convert density to percentage
ax3.axvline(x=65, color=C_THRESH, linestyle="--", linewidth=2.5)
ax3.set_xlabel("Games Played"); ax3.set_ylabel("Density")
ax3.set_title("GP Distribution: Stars"); ax3.legend(fontsize=10)

# Panel 4: Key findings text
ax4 = axes[1, 1]; ax4.axis("off")
pre = nc_stars[nc_stars["ERA"] == "Pre-Rule"]["GP"]
post_gp = nc_stars[nc_stars["ERA"] == "Post-Rule"]["GP"]
pp = (pre >= 65).mean() * 100
pop = (post_gp >= 65).mean() * 100

txt = (
    f"KEY FINDINGS\\n"
    f"{'━' * 38}\\n\\n"
    f"Average GP:\\n"
    f"  Pre-Rule:   {pre.mean():.1f}\\n"
    f"  Post-Rule:  {post_gp.mean():.1f}\\n"
    f"  Change:     {post_gp.mean()-pre.mean():+.1f} games\\n\\n"
    f"Median GP:\\n"
    f"  Pre-Rule:   {pre.median():.0f}\\n"
    f"  Post-Rule:  {post_gp.median():.0f}\\n\\n"
    f"Meeting 65 Games:\\n"
    f"  Pre-Rule:   {pp:.1f}%\\n"
    f"  Post-Rule:  {pop:.1f}%\\n"
    f"  Change:     {pop-pp:+.1f} pp\\n\\n"
    f"COVID seasons excluded.\\n"
    f"Star = All-Star or All-NBA (3yr window).\\n"
    f"Pre: {len(pre)} | Post: {len(post_gp)} player-seasons"
)
ax4.text(0.05, 0.95, txt, transform=ax4.transAxes, fontsize=12, va="top",
         fontfamily="monospace", bbox=dict(boxstyle="round,pad=0.6", facecolor="#F8F9FA", edgecolor="#DEE2E6"))

fig.suptitle("NBA 65-Game Rule: Impact Summary", fontsize=20, fontweight="bold", y=1.01)
plt.tight_layout()
save_chart(fig, "09_summary_dashboard")
plt.show()
""")

# ── CELL: Statistical Comparison ───────────────────────────────────────────
md("## 14. Statistical Comparison")
code("""
summary = stars_non_covid.groupby("ERA").agg(
    avg_gp=("GP", "mean"), median_gp=("GP", "median"), std_gp=("GP", "std"),
    pct_65=("GP", lambda x: (x >= 65).mean() * 100),
    pct_70=("GP", lambda x: (x >= 70).mean() * 100),
    avg_mpg=("MIN", "mean"), avg_ppg=("PTS", "mean"), n=("GP", "count"),
).round(1)
summary.columns = ["Avg GP", "Median GP", "Std GP", "% >= 65", "% >= 70", "Avg MPG", "Avg PPG", "N"]
summary = summary.reindex(["Pre-Rule", "Post-Rule"])

print("=" * 80)
print("STATISTICAL COMPARISON: PRE-RULE vs POST-RULE (COVID EXCLUDED)")
print("Star = All-Star or All-NBA in prior 3 seasons (NBA PPP definition)")
print("=" * 80)
print()
print(summary.to_string())

if "Pre-Rule" in summary.index and "Post-Rule" in summary.index:
    diff = summary.loc["Post-Rule"] - summary.loc["Pre-Rule"]
    print()
    print("Difference (Post - Pre):")
    for col in diff.index:
        val = diff[col]
        print(f"  {col}: {'+' if val > 0 else ''}{val:.1f}")

print()
print("NOTE: 2025-26 season is still in progress (ends April 13).")
print("Re-run this notebook after the season ends for final numbers.")
""")

# ── Write notebook ─────────────────────────────────────────────────────────
with open("nba_65_game_rule_analysis.ipynb", "w") as f:
    nbf.write(nb, f)
print(f"Notebook written with {len(c)} cells.")
