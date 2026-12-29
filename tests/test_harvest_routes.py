"""Validate every curated combination against the unchanged resource catalogue."""
from pathlib import Path
import copy
import hashlib
import itertools
import pytest
from harvest_routes import SuggestedRoutes
from harvest_planner import HarvestCatalog, distance, plan_circuit

BUNDLE=Path(__file__).parents[1]


@pytest.fixture
def data():
    catalog=HarvestCatalog.load(BUNDLE)
    routes=SuggestedRoutes.load(BUNDLE)
    return catalog,routes


SELECTIONS=[list(c) for n in range(1,4) for c in itertools.combinations(['Bois de Tremble','Frostiz','Perce-Neige'],n)]


@pytest.mark.parametrize('selected',SELECTIONS)
def test_suggested_coverage_closed_loop_and_improvement(data,selected):
    catalog,routes=data
    plan=routes.plans(catalog,selected)[0]
    expected={m['mapId'] for m in catalog.maps if 'Frigost' in m['region'] and any(m['resources'].get(n,0)>0 for n in selected)}
    assert {s['mapId'] for s in plan.stops}==expected
    assert len(plan.stops)==len(expected) and not plan.missing
    assert plan.mode=='Trajet conseillé'
    assert plan.length==sum(distance(s,plan.stops[(i+1)%len(plan.stops)]) for i,s in enumerate(plan.stops))
    frigost=HarvestCatalog(dict(catalog.data,maps=[m for m in catalog.maps if 'Frigost' in m['region']]))
    assert plan.length<=plan_circuit(frigost,selected).length
    assert plan.command_at(len(plan.stops))==plan.command_at(0)
    assert all(plan.command_at(i).startswith('/travel ') for i in range(len(plan.stops)))


def test_unknown_resources_explicitly_require_automatic_mode(data):
    catalog,routes=data
    for selected in (['Ortie'],['Frostiz','Sauge']):
        with pytest.raises(ValueError,match='Calcul automatique'):routes.plans(catalog,selected)


def test_invalid_source_map_and_missing_coverage_are_rejected(data):
    catalog,routes=data
    modified=copy.deepcopy(routes.data)
    p=next(p for p in modified['profiles'] if p['resources']==['Frostiz'])
    p['mapIds'][0]=123456789
    with pytest.raises(ValueError,match='positions ont changé'):
        SuggestedRoutes(modified).plans(catalog,['Frostiz'])
    modified=copy.deepcopy(routes.data)
    p=next(p for p in modified['profiles'] if p['resources']==['Frostiz'])
    p['mapIds'].pop()
    with pytest.raises(ValueError,match='positions ont changé'):
        SuggestedRoutes(modified).plans(catalog,['Frostiz'])


def test_catalogue_change_is_not_silently_accepted(tmp_path):
    import shutil
    (tmp_path/'data').mkdir()
    shutil.copy2(BUNDLE/'data/harvest-routes.json',tmp_path/'data/harvest-routes.json')
    (tmp_path/'data/harvest.json').write_text('{}',encoding='utf-8')
    with pytest.raises(ValueError,match='actualiser'):SuggestedRoutes.load(tmp_path)


def test_data_contains_only_inert_fields_and_provenance(data):
    _,routes=data
    assert len(routes.data['profiles'])==7
    assert len(routes.data['archiveSha256'])==64 and len(routes.data['sourceSha256'])==64
    assert routes.data['catalogSha256']==hashlib.sha256((BUNDLE/'data/harvest.json').read_bytes()).hexdigest()
    for p in routes.data['profiles']:
        assert all(type(m) is int for m in p['mapIds'])
        assert not {'script','lua','callback','custom','execute','code'} & p.keys()
