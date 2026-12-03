"""Which hourly forecast value applies when the truck reaches a point.

Open-Meteo hourly data comes in two kinds:
  - instantaneous values (wind speed) are valid AT the timestamp, so we take the nearest hour;
  - accumulated values (rain, showers, snowfall) are totals for the hour BEFORE the timestamp,
    so a truck passing at 14:20 drives through the 14:00-15:00 total, which is stamped 15:00.
Taking the hour bucket instead of interpolating keeps a short burst of heavy weather from being
averaged away.
"""

import math
from datetime import datetime, timedelta

HOUR = timedelta(hours=1)


def instant_index(eta: datetime, first_hour: datetime, n_hours: int) -> int | None:
    """Index of the hourly value nearest to eta, or None if outside the forecast."""
    idx = math.floor((eta - first_hour) / HOUR + 0.5)
    return idx if 0 <= idx < n_hours else None


def accumulated_index(eta: datetime, first_hour: datetime, n_hours: int) -> int | None:
    """Index of the hourly total covering the hour that contains eta, or None if outside."""
    idx = math.floor((eta - first_hour) / HOUR) + 1
    return idx if 0 <= idx < n_hours else None
