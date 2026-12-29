"""Validated static suggested routes. No Lua parser, network, hooks or game actions."""
import hashlib
import json
from pathlib import Path
from harvest_planner import HarvestPlan, loop_length, totals


class SuggestedRoutes:
    def __init__(self, data):
        if data.get('schema')!=1 or not isinstance(data.get('profiles'),list):
            raise ValueError('Format des trajets conseillés invalide.')
        self.data=data
        self.supported=set(data['supportedResources'])

    @classmethod
    def load(cls,bundle):
        bundle=Path(bundle)
        data=json.loads((bundle/'data/harvest-routes.json').read_text(encoding='utf-8'))
        if data.get('catalogSha256')!=hashlib.sha256((bundle/'data/harvest.json').read_bytes()).hexdigest():
            raise ValueError('Trajets conseillés à actualiser pour cette base de ressources.')
        return cls(data)

    def plans(self,catalog,selected):
        selected=set(selected)
        if not selected:raise ValueError('Choisis au moins une ressource.')
        profile=next((p for p in self.data['profiles'] if set(p['resources'])==selected),None)
        if not profile:
            raise ValueError('Trajets conseillés disponibles pour Frostiz, Tremble et Perce-Neige à Frigost. Pour les autres ressources, choisis Calcul automatique.')
        expected={m['mapId']:m for m in catalog.maps if m['world']==profile['world'] and m['areaId']==profile['areaId']
                  and any(m['resources'].get(n,0)>0 for n in selected)}
        ids=profile['mapIds']
        if not ids or len(ids)!=len(set(ids)) or set(ids)!=set(expected):
            raise ValueError('Les positions ont changé : utilise Calcul automatique en attendant une actualisation du trajet conseillé.')
        route=[expected[key] for key in ids]
        length=loop_length(route)
        if length!=profile['length']:
            raise ValueError('Les coordonnées du trajet conseillé ne correspondent plus à la base.')
        counts=totals(route,sorted(selected))
        reason=f'Circuit Frigost contrôlé : {len(route)}/{len(expected)} cartes. Boucle estimée : {length} cartes.'
        return [HarvestPlan(route,counts,[],length,mode='Trajet conseillé',reason=reason)]
