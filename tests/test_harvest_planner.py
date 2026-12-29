"""Circuit invariants and real static-data checks; never touch a running game."""
from pathlib import Path
import random
import pytest
from harvest_planner import HarvestCatalog, distance, local_groups, loop_length, plan_circuit

BUNDLE = Path(__file__).parents[1]


def tile(x, y, qty=1, world=1, area=1, name='Ortie'):
    return dict(x=x, y=y, world=world, areaId=area, mapId=(world+1)*100000+(x+100)*200+y+100,
                region=f'Région {area}', resources={name: qty})


def catalog(maps):
    return HarvestCatalog(dict(maps=maps, resources=[]))


def ids(maps):
    return {m['mapId'] for m in maps}


def assert_circuit(plan, maps, hop):
    """Full coverage, each group finished in one go, always nearest-first inside it."""
    assert len(ids(plan.stops)) == len(plan.stops) == len(maps) and ids(plan.stops) == ids(maps)
    assert plan.length == loop_length(plan.stops)
    left = {frozenset(ids(g)) for g in local_groups(maps, hop)}
    assert plan.groups == len(left)
    stops = plan.stops
    while stops:
        group = next(g for g in left if stops[0]['mapId'] in g)
        block, stops = stops[:len(group)], stops[len(group):]
        assert ids(block) == group
        left.remove(group)
        for i, s in enumerate(block[:-1]):
            assert distance(s, block[i+1]) == min(distance(s, o) for o in block[i+1:])
        if stops and any(s['world'] == block[-1]['world'] for s in stops):
            assert stops[0]['world'] == block[-1]['world']
            assert distance(block[-1], stops[0]) == min(distance(block[-1], s) for s in stops
                                                       if s['world'] == block[-1]['world'])
    assert not left


def test_all_regions_are_merged_and_nearby_maps_finished_first():
    maps = [tile(x, y, 2, area=1) for x in range(4) for y in range(3)]
    maps += [tile(20+x, 0, area=2) for x in range(3)] + [tile(-60, 5, area=3)]
    plan = plan_circuit(catalog(maps), ['Ortie'])
    assert_circuit(plan, maps, 4)
    assert plan.groups == 3
    assert [s['areaId'] for s in plan.stops] == [1]*12 + [2]*3 + [3]


def test_a_group_can_cross_a_region_border():
    maps = [tile(x, 0, area=1 if x < 3 else 2) for x in range(6)]
    assert plan_circuit(catalog(maps), ['Ortie']).groups == 1


def test_remote_map_waits_until_local_stragglers_are_done():
    # From (4,0) the other group (9,0) is nearer than the straggler (-4,0).
    maps = [tile(x, 0) for x in (-4, 0, 4)] + [tile(9, 0)]
    plan = plan_circuit(catalog(maps), ['Ortie'], max_hop=4)
    assert plan.stops[-1]['x'] == 9
    assert_circuit(plan, maps, 4)


def test_only_travel_commands_and_loop_back_to_start():
    plan = plan_circuit(catalog([tile(x, 0) for x in range(4)]), ['Ortie'])
    assert all(plan.command_at(i) == f"/travel {s['x']},{s['y']}" for i, s in enumerate(plan.stops))
    assert plan.command_at(len(plan.stops)) == plan.command_at(0)


def test_other_world_comes_after_the_current_one():
    maps = [tile(x, 0, world=w, area=w) for w in (1, 2) for x in (0, 1, 50)]
    plan = plan_circuit(catalog(maps), ['Ortie'])
    assert_circuit(plan, maps, 4)
    worlds = [s['world'] for s in plan.stops]
    assert worlds in ([1]*3+[2]*3, [2]*3+[1]*3)


def test_missing_resource_and_invalid_input():
    plan = plan_circuit(catalog([tile(0, 0)]), ['Ortie', 'Sauge'])
    assert plan.missing == ['Sauge'] and len(plan.stops) == 1 and plan.length == 0
    for maps, selected, hop in (([], ['Ortie'], 4), ([tile(0, 0)], [], 4), ([tile(0, 0)], ['Ortie'], 0)):
        with pytest.raises(ValueError):
            plan_circuit(catalog(maps), selected, hop)


def test_deterministic_for_irregular_maps():
    rng = random.Random(72)
    maps = [tile(x, y, rng.randrange(1, 5)) for x in range(40) for y in range(40) if rng.random() < .12]
    first, second = (plan_circuit(catalog(maps), ['Ortie'], 2) for _ in range(2))
    assert [s['mapId'] for s in first.stops] == [s['mapId'] for s in second.stops]
    assert_circuit(first, maps, 2)


def test_imported_catalog_is_unchanged():
    c = HarvestCatalog.load(BUNDLE)
    assert len(c.maps) == 3046 and len(c.resources) == 86
    assert not any((m['x'], m['y']) == (-27, 7) for m in c.maps)
    assert len(ids(c.maps)) == len(c.maps)
    assert all((BUNDLE/'data/harvest-icons'/r['icon']).exists() for r in c.resources)


@pytest.mark.parametrize('selected', [["Bois d'Orme"], ['Ortie', 'Sauge'], ['Bois de Chene'], ['Fer'], ['Goujon'], ['Frostiz']])
@pytest.mark.parametrize('hop', [1, 4, 8])
def test_real_resources_cover_every_known_map(selected, hop):
    c = HarvestCatalog.load(BUNDLE)
    maps = [m for m in c.maps if any(m['resources'].get(n, 0) > 0 for n in selected)]
    assert_circuit(plan_circuit(c, selected, hop), maps, hop)


def test_elm_covers_all_regions():
    plan = plan_circuit(HarvestCatalog.load(BUNDLE), ["Bois d'Orme"])
    assert len(plan.stops) == 47
    assert {'Amakna', 'Astrub', 'Bonta', 'Plaines de Cania'} <= {s['region'] for s in plan.stops}
