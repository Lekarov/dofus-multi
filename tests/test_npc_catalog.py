from pathlib import Path
import json
import pytest
from npc_catalog import Catalog, PersonalPlaces, Place, coordinates, is_travel_command, MAX_FAVORITES


@pytest.fixture
def catalog():
    return Catalog({'version':'test','npcs':[
        {'id':1,'names':{'fr':'Mériana','en':'Meriana'},'positions':[{'mapId':10,'subAreaId':3,'worldMap':1,'x':-6,'y':-3}]},
        {'id':2,'names':{'fr':'Otomaï','en':'Otomai'},'positions':[{'mapId':11,'subAreaId':3,'worldMap':1,'x':1,'y':1}, {'mapId':12,'subAreaId':4,'worldMap':2,'x':1,'y':1}]},
        {'id':3,'names':{'fr':'Inconnu'},'positions':[]}],
        'subAreas':[{'id':3,'areaId':2,'name':{'fr':'Marécages','en':'Swamps'}}, {'id':4,'areaId':5,'name':{'fr':'Incarnam'}}],
        'areas':[{'id':2,'name':{'fr':'Amakna'}},{'id':5,'name':{'fr':'Incarnam'}}]})


def test_names_languages_region_and_ambiguous_positions(catalog):
    assert catalog.search('meriana')[0].npc_id==1
    assert catalog.search('otomai')[0].npc_id==2
    assert len(catalog.search('1,1'))==2  # distinct worlds/maps must not be collapsed
    assert len(catalog.search('swamps'))==2
    assert len(catalog.search('',region='Incarnam'))==1
    assert not catalog.search('Nobody')
    assert catalog.search('Inconnu')[0].located is False


def test_routes_use_travel_only(catalog):
    p=catalog.search('meriana')[0]
    assert catalog.command(p)=='/travel -6,-3'
    # settings saved by versions before 1.20 must not bring the zaap back
    assert catalog.command(p,state={'zaapFor':{p.key:101},'zaapOn':{p.key:True},'zaapDefault':True})=='/travel -6,-3'
    assert catalog.command(p,'Position')=='[-6,-3]'
    assert catalog.command(p,'Nom')=='Mériana'


def test_unknown_positions_never_generate_route(catalog):
    p=catalog.search('Inconnu')[0]
    for mode in ['Trajet','Position']:assert catalog.command(p,mode)==''
    assert catalog.command(p,'Nom')=='Inconnu'


def test_coordinate_query_and_command_whitelist(catalog):
    assert coordinates(' [-55, 15] ')==(-55,15)
    assert coordinates('[1,2') is None
    assert coordinates('/travel 1,2') is None
    assert catalog.command(catalog.search('-55,15')[0],'/travel')=='/travel -55,15'
    for text in ['/travel 1,2','/travel -6, -3']:assert is_travel_command(text)
    for text in ['/travel 1,2;/invite stranger','/zaap 5,-18','/zaap -16,1;/travel -6,-3','/travel 1,2\n/quit','/travel x,y','']:assert not is_travel_command(text)


def test_profiles_favorites_and_personal_places_persist(tmp_path,catalog):
    path=tmp_path/'npc-settings.json';store=PersonalPlaces(path)
    key=store.put_custom('Banque',4,-18)
    store.toggle_favorite(key);store.add_profile('Équipe 2')
    assert store.profile['favorites']==[]
    store.toggle_favorite(catalog.places[0].key)
    again=PersonalPlaces(path)
    assert again.profile['name']=='Équipe 2'
    assert again.profile['favorites']==[catalog.places[0].key]
    assert catalog.resolve(key,again.data).name=='Banque'
    again.remove_custom(key)
    assert not any(key in p['favorites'] for p in again.data['profiles'])
    again.remove_profile()
    with pytest.raises(ValueError):again.remove_profile()


def test_six_favorites_and_corrected_coordinates(tmp_path,catalog):
    store=PersonalPlaces(tmp_path/'settings.json')
    for i in range(MAX_FAVORITES):store.toggle_favorite('entry:'+str(i))
    with pytest.raises(ValueError):store.toggle_favorite('one-too-many')
    p=catalog.places[0];store.data['fixes'][p.key]={'x':2,'y':5,'world':1}
    assert catalog.command(catalog.resolve(p.key,store.data),'/travel',store.data)=='/travel 2,5'
    assert catalog.search('2,5',state=store.data)[0].key==p.key
    assert catalog.command(p,'/travel')=='/travel -6,-3'  # immutable catalog


@pytest.mark.parametrize('content',['{broken','{}','{"profiles":[{}]}'])
def test_corrupt_settings_preserved(tmp_path,content):
    p=tmp_path/'settings.json';p.write_text(content,encoding='utf-8')
    store=PersonalPlaces(p)
    assert store.warning
    assert list(tmp_path.glob('*.invalid-*'))[0].read_text(encoding='utf-8')==content
    store.save();assert PersonalPlaces(p).profile['name']=='Principal'


def test_bundled_catalog_has_complete_identifiers():
    catalog=Catalog.load(Path(__file__).parents[1]/'data/npc-catalog.json')
    assert catalog.npc_count==6472
    meriana=next(p for p in catalog.search('meriana') if (p.x,p.y)==(-6,-3))
    assert catalog.command(meriana)=='/travel -6,-3'
    assert len(catalog.places)==len(catalog.by_key)
    for p in catalog.places:
        if not p.located:assert catalog.command(p)==''
        else:assert is_travel_command(catalog.command(p))
