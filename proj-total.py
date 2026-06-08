"""NBA live combined-total projection.

Formula: T = x + r/(t+r) * (x + m*r),  band = ±k*sqrt(r)
  m = 4.712 (baseline pts/min), k = 3.049 (uncertainty pts/sqrt(min))
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse

M = 4.712
K = 3.049
REG_MINUTES = 48.0
PERIOD_MINUTES = 12.0
OT_MINUTES = 5.0

SCOREBOARD_URL = "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
}

app = FastAPI()
STATIC = Path(__file__).parent / "static"


def project(x: float, t: float, r: float) -> tuple[float, float, float]:
    if r <= 0:
        return x, x, x
    weight = r / (t + r)
    T = x + weight * (x + M * r)
    band = K * math.sqrt(r)
    return T, T - band, T + band


_CLOCK_RE = re.compile(r"^PT(\d+)M([\d.]+)S$")


def parse_clock(clock: str) -> float:
    """ISO-8601 'PT08M15.00S' -> minutes remaining in the current period (float)."""
    if not clock:
        return 0.0
    m = _CLOCK_RE.match(clock)
    if not m:
        return 0.0
    minutes, seconds = int(m.group(1)), float(m.group(2))
    return minutes + seconds / 60.0


def compute_t_r(period: int, clock_minutes_left: float) -> tuple[float, float]:
    """Map (period, minutes left in period) -> (elapsed, remaining) in minutes."""
    if period <= 4:
        r = (4 - period) * PERIOD_MINUTES + clock_minutes_left
        t = REG_MINUTES - r
    else:
        # OT
        ot_index = period - 5  # 0 for OT1
        t = REG_MINUTES + ot_index * OT_MINUTES + (OT_MINUTES - clock_minutes_left)
        r = clock_minutes_left
    return t, r


async def fetch_scoreboard() -> dict:
    async with httpx.AsyncClient(timeout=10.0, headers=HEADERS) as c:
        r = await c.get(SCOREBOARD_URL)
        r.raise_for_status()
        return r.json()


def find_game(sb: dict, selector: str) -> dict | None:
    sel = selector.upper().strip()
    for g in sb["scoreboard"]["games"]:
        if g["gameId"] == selector:
            return g
        if g["homeTeam"]["teamTricode"].upper() == sel:
            return g
        if g["awayTeam"]["teamTricode"].upper() == sel:
            return g
    return None


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/projection")
async def api_projection(team: str = Query(..., description="Team tricode (e.g. OKC) or full gameId")):
    try:
        sb = await fetch_scoreboard()
    except httpx.HTTPError as e:
        raise HTTPException(502, f"NBA API fetch failed: {e}")

    game = find_game(sb, team)
    if not game:
        return JSONResponse({
            "status": "not_found",
            "message": f"No game today for '{team}'. Live games: " +
                       ", ".join(f"{g['awayTeam']['teamTricode']}@{g['homeTeam']['teamTricode']}"
                                 for g in sb["scoreboard"]["games"]) or "none",
        })

    home = game["homeTeam"]
    away = game["awayTeam"]
    status = game["gameStatus"]  # 1=pre, 2=live, 3=final
    x = (home["score"] or 0) + (away["score"] or 0)
    base = {
        "gameId": game["gameId"],
        "home": {"tricode": home["teamTricode"], "name": home["teamName"], "score": home["score"]},
        "away": {"tricode": away["teamTricode"], "name": away["teamName"], "score": away["score"]},
        "period": game["period"],
        "gameClock": game["gameClock"],
        "statusText": game["gameStatusText"],
        "combinedScore": x,
    }

    if status == 1:
        return {**base, "status": "pre", "message": f"Tip-off {game['gameStatusText']}"}
    if status == 3:
        return {**base, "status": "final", "message": f"Final {away['score']}-{home['score']}, total {x}"}

    clock_left = parse_clock(game["gameClock"])
    t, r = compute_t_r(game["period"], clock_left)
    T, lo, hi = project(x, t, r)
    return {
        **base,
        "status": "live",
        "elapsed": round(t, 2),
        "remaining": round(r, 2),
        "projection": round(T, 1),
        "band": round(K * math.sqrt(r), 1) if r > 0 else 0,
        "low": round(lo, 1),
        "high": round(hi, 1),
    }


if __name__ == "__main__":
    import os
    import uvicorn
    # host 0.0.0.0 = reachable from outside (needed on a server)
    # PORT from environment = hosting platforms assign their own port
    port = int(os.environ.get("PORT", 8765))
    uvicorn.run(app, host="0.0.0.0", port=port)
