"""One harvest circuit over every zone, /travel only. No game runtime imports."""
from dataclasses import dataclass
from collections import defaultdict
import json
from pathlib import Path


def distance(a, b):
    return abs(a['x']-b['x']) + abs(a['y']-b['y'])


def totals(stops, selected):
    return {name: sum(s['resources'].get(name, 0) for s in stops) for name in selected}


def loop_length(stops):
    return sum(distance(s, stops[(i+1) % len(stops)]) for i, s in enumerate(stops))


@dataclass
class HarvestPlan:
    stops: list
    resources: dict
    missing: list
    length: int
    groups: int = 1
    mode: str = 'Toutes les zones'
    reason: str = ''

    def command_at(self, index):
        stop = self.stops[index % len(self.stops)]
        return f"/travel {stop['x']},{stop['y']}"


class HarvestCatalog:
    def __init__(self, data):
        self.data = data
        self.resources = data['resources']
        self.maps = data['maps']
        self.available = {name for m in self.maps for name in m['resources']}

    @classmethod
    def load(cls, bundle):
        return cls(json.loads((Path(bundle)/'data/harvest.json').read_text(encoding='utf-8')))


def nearest_route(maps, start):
    """Visit every map from start, always going to the nearest unvisited one.

    Do not rotate or apply 2-opt afterwards: both break nearest-first ordering.
    Ties favour visiting outward points first to leave closer points for the return.
    """
    remaining = [m for m in maps if m['mapId'] != start['mapId']]
    route = [start]
    while remaining:
        index = min(range(len(remaining)), key=lambda i: (distance(route[-1], remaining[i]),
                    -distance(start, remaining[i]), remaining[i]['mapId']))
        route.append(remaining.pop(index))
    return route


def local_groups(maps, gap):
    """Split maps into groups linked by hops of at most gap, whatever their region."""
    buckets = defaultdict(list)
    for m in maps:
        buckets[(m['world'], m['x'], m['y'])].append(m)
    offsets = [(x, y) for x in range(-gap, gap+1) for y in range(-gap, gap+1) if abs(x)+abs(y) <= gap]
    groups = []
    while buckets:
        pending = [next(iter(buckets))]
        group = buckets.pop(pending[0])
        while pending:
            world, x, y = pending.pop()
            for dx, dy in offsets:
                key = (world, x+dx, y+dy)
                if key in buckets:
                    group.extend(buckets.pop(key))
                    pending.append(key)
        groups.append(group)
    return groups


def plan_circuit(catalog, selected, max_hop=4):
    """Every matching map in one loop: finish the local group, then the nearest other group.

    Starts with the richest group. Respawn is slow, so no group is visited twice per lap.
    Distances are coordinate estimates, not certified in-game autopilot paths.
    """
    selected = sorted(set(selected))
    if not selected:
        raise ValueError('Choisis au moins une ressource.')
    if not 1 <= max_hop <= 8:
        raise ValueError('Distance de regroupement invalide.')
    maps = [m for m in catalog.maps if any(m['resources'].get(name, 0) > 0 for name in selected)]
    if not maps:
        raise ValueError('Aucune position exploitable pour ces ressources dans les cartes importées.')
    groups = local_groups(maps, max_hop)
    count = len(groups)

    def quantity(group):
        return sum(totals(group, selected).values())

    group = max(groups, key=lambda g: (quantity(g), len(g), -min(m['mapId'] for m in g)))
    # Enter the first group at its edge so nearest-first leaves fewer stragglers behind.
    start = min(group, key=lambda m: (m['x']+m['y'], m['mapId']))
    route = []
    while True:
        route += nearest_route(group, start)
        groups.remove(group)
        if not groups:
            break
        last = route[-1]
        # Another world is only reached once the current one is finished.
        _, _, _, index, start = min(((m['world'] != last['world'], distance(last, m), m['mapId'], i, m)
                                    for i, g in enumerate(groups) for m in g), key=lambda row: row[:3])
        group = groups[index]
    counts = totals(route, selected)
    return HarvestPlan(route, counts, [n for n, q in counts.items() if not q], loop_length(route), count,
                       reason='Le groupe proche est terminé avant de partir vers le suivant.')
