"""The clusters the app can use: all run AR-Cluster 6, whose spot lines and filters it understands.

Same six as spot_filt, which tested its filter live on each on 27-28 December 2026.
"""
from __future__ import annotations

from dataclasses import dataclass

from .spotter_search import finder


@dataclass(frozen=True)
class Cluster:
    region: str
    place: str
    host: str
    port: int
    grid: str        # rough: only decides which region is nearer


REGIONS = ("North America", "Europe")
CLUSTERS = {
    "NC7J": Cluster("North America", "Utah", "dxc.ng7m.com", 7373, "DN40"),
    "W4MYA": Cluster("North America", "Virginia", "dxc.w4mya.us", 7373, "FM17"),
    "K3LR": Cluster("North America", "Pennsylvania", "dx.k3lr.com", 23, "EN91"),
    "G3FCA-8": Cluster("Europe", "London", "arc6.ddns.net", 7373, "IO91"),
    "EA1DX": Cluster("Europe", "Spain", "ea1dx.lynxdxg.com", 7373, "IN72"),
    "DL2ND-8": Cluster("Europe", "Germany", "194.36.145.88", 7373, "JO50"),
}
DEFAULT_CLUSTER = "NC7J"


def near_region(grid: str) -> str | None:
    """Region of the cluster nearest a grid square; None if the grid is not valid (yet)."""
    try:
        return min(CLUSTERS.values(), key=lambda c: finder.km(grid, c.grid)).region
    except ValueError:
        return None
