"""NPC search, destinations and persistent personal places, independent of Windows/Qt."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import copy
import json
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

LANGUAGES = ('fr', 'en', 'de', 'es', 'pt')
MODES = ('Trajet', 'Position', 'Nom')
COORDS = re.compile(r'^\s*\[?\s*(-?\d{1,4})\s*[,;]\s*(-?\d{1,4})\s*\]?\s*$')
ROUTE = re.compile(r'^/travel\s+-?\d{1,4}\s*,\s*-?\d{1,4}$', re.I)
MAX_FAVORITES = 20
RECENT_WINDOW_DAYS = 7  # "25 fois cette semaine" - fenêtre glissante sur laquelle la fréquence d'usage est comptée


def normalize(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', str(text).casefold().replace('œ', 'oe'))
                   if not unicodedata.combining(c))


def _now() -> float:
    return datetime.now(timezone.utc).timestamp()


def recency_sort_key(usage: dict, key: str, name: str, now: float | None = None) -> tuple:
    """Items used within RECENT_WINDOW_DAYS sort first, by usage count desc then most-recent-first;
    everything else follows in plain alphabetical order. Used as the default (no search text) order
    for PNJ/Quête/Donjon lists in the overlay, shared so the three modes don't each reinvent it."""
    now = now if now is not None else _now()
    cutoff = now - RECENT_WINDOW_DAYS * 86400
    recent = [t for t in usage.get(key, []) if t >= cutoff]
    count = len(recent)
    last = max(recent) if recent else 0.0
    return (0 if count else 1, -count, -last, normalize(name))


def coordinates(text: str) -> tuple[int, int] | None:
    if text.strip().startswith('[') != text.strip().endswith(']'):
        return None
    match = COORDS.fullmatch(text)
    return (int(match[1]), int(match[2])) if match else None


def is_travel_command(text: str) -> bool:
    """Only complete coordinate commands; no extra chat or arbitrary command suffix."""
    return bool(ROUTE.fullmatch(text.strip()))


@dataclass(frozen=True)
class Place:
    key: str
    name: str
    names: dict
    npc_id: int | None = None
    x: int | None = None
    y: int | None = None
    map_id: int | None = None
    subarea_id: int | None = None
    world: int = 1
    zone: str = ''
    region: str = ''
    custom: bool = False
    color: str = '#9D7BFF'

    @property
    def located(self):
        return self.x is not None and self.y is not None

    @property
    def position(self):
        return f'[{self.x},{self.y}]' if self.located else 'Position non renseignée'


class Catalog:
    def __init__(self, data: dict):
        if not isinstance(data.get('npcs'), list) or not data['npcs']:
            raise ValueError('Catalogue PNJ vide ou invalide')
        self.data = data
        self.version = str(data.get('version', '?'))
        self.subareas = {int(x['id']): x for x in data.get('subAreas', [])}
        self.areas = {int(x['id']): x for x in data.get('areas', [])}
        self.npc_count = len(data['npcs'])
        self.places = []
        for npc in data['npcs']:
            names = npc.get('names') or {}
            name = names.get('fr') or next(iter(names.values()), f"PNJ {npc['id']}")
            positions = npc.get('positions') or [None]
            for pos in positions:
                pos = pos or {}
                sub = self.subareas.get(pos.get('subAreaId'), {})
                area = self.areas.get(sub.get('areaId'), {})
                self.places.append(Place(
                    key=f"npc:{npc['id']}:{pos.get('mapId', 'unknown')}", name=name, names=names,
                    npc_id=int(npc['id']), x=pos.get('x'), y=pos.get('y'),
                    map_id=pos.get('mapId'), subarea_id=pos.get('subAreaId'), world=pos.get('worldMap', -1),
                    zone=sub.get('name', {}).get('fr', ''), region=area.get('name', {}).get('fr', '')))
        self.by_key = {p.key: p for p in self.places}
        self._search = {p.key: normalize(' '.join([*p.names.values(), p.zone, p.region,
                         *self.subareas.get(p.subarea_id, {}).get('name', {}).values(),
                         *self.areas.get(self.subareas.get(p.subarea_id, {}).get('areaId'), {}).get('name', {}).values()]))
                        for p in self.places}

    @classmethod
    def load(cls, path: Path):
        return cls(json.loads(Path(path).read_text(encoding='utf-8')))

    def corrected(self, place: Place, state: dict) -> Place:
        fix = state.get('fixes', {}).get(place.key)
        if not fix:
            return place
        return replace(place, x=int(fix['x']), y=int(fix['y']), world=int(fix.get('world', place.world)))

    def custom_places(self, state: dict) -> list[Place]:
        return [Place(key='custom:' + c['id'], name=c['name'], names={'fr': c['name']}, x=int(c['x']),
                      y=int(c['y']), world=int(c.get('world', 1)), custom=True, color=c.get('color', '#9D7BFF'))
                for c in state.get('customs', [])]

    def resolve(self, key: str, state: dict) -> Place | None:
        p = self.by_key.get(key) or next((p for p in self.custom_places(state) if p.key == key), None)
        return self.corrected(p, state) if p else None

    def search(self, query='', region='', state=None, language='fr') -> list[Place]:
        state = state or {}
        coords, term = coordinates(query), normalize(query).strip()
        rows = [*self.places, *self.custom_places(state)]
        out = []
        for p in rows:
            p = self.corrected(p, state)
            if region and p.region != region:
                continue
            if coords:
                if (p.x, p.y) != coords:
                    continue
            elif term and not all(t in self._search.get(p.key, normalize(p.name)) for t in term.split()):
                continue
            elif not term and not p.located:
                continue
            out.append(p)
        if coords and not out and not region:
            out.append(Place('position:' + str(coords), f'Position [{coords[0]},{coords[1]}]', {}, x=coords[0], y=coords[1]))
        out.sort(key=lambda p: (not p.located, normalize(p.names.get(language, p.name)), p.world, p.map_id or 0))
        return out

    def command(self, place: Place, mode='Trajet', state=None, language='fr') -> str:
        state = state or {}
        if mode == 'Nom':
            return place.names.get(language, place.name)
        if not place.located:
            return ''
        if mode == 'Position':
            return place.position
        return f'/travel {place.x},{place.y}'


class PersonalPlaces:
    """Own settings file; never write PNJ Dofus or the multi-account INI."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = {'schemaVersion': 1, 'profile': 'main', 'profiles': [{'id': 'main', 'name': 'Principal', 'favorites': []}],
                     'customs': [], 'fixes': {},
                     'theme': 'DofusMulti', 'opacity': 100, 'language': 'fr', 'mode': 'Trajet', 'usage': {}}
        self.warning = ''
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(loaded, dict) or not isinstance(loaded.get('profiles'), list) or not loaded['profiles']:
                    raise ValueError('Format invalide')
                for profile in loaded['profiles']:
                    if (not isinstance(profile, dict) or not isinstance(profile.get('id'), str)
                            or not isinstance(profile.get('name'), str) or not isinstance(profile.get('favorites'), list)
                            or not all(isinstance(k, str) for k in profile['favorites'])):
                        raise ValueError('Profil invalide')
                for key in self.data:
                    if key in loaded and isinstance(loaded[key], type(self.data[key])):
                        self.data[key] = loaded[key]
                if not any(p.get('id') == self.data['profile'] for p in self.data['profiles']):
                    self.data['profile'] = self.data['profiles'][0]['id']
            except (ValueError, OSError, TypeError):
                # Preserve invalid user files for recovery instead of silently losing them.
                self.warning = 'Réglages PNJ illisibles : fichier conservé, valeurs par défaut chargées.'
                self.path.rename(self.path.with_name(self.path.name + '.invalid-' + uuid4().hex[:8]))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(self.path)

    @property
    def profile(self):
        return next(p for p in self.data['profiles'] if p['id'] == self.data['profile'])

    def toggle_favorite(self, key: str):
        favorites = self.profile['favorites']
        if key in favorites:
            favorites.remove(key)
        elif len(favorites) >= MAX_FAVORITES:
            raise ValueError(f'Ce profil a déjà {MAX_FAVORITES} favoris. Retire une étoile pour en ajouter un autre.')
        else:
            favorites.append(key)
        self.save()

    def record_usage(self, key: str, when: float | None = None):
        """Log one real use (a /travel actually sent, or a quest actually opened) so the
        overlay's default ordering can surface what's actually used a lot lately."""
        when = when if when is not None else _now()
        usage = self.data.setdefault('usage', {})
        entries = usage.setdefault(key, [])
        entries.append(when)
        cutoff = when - RECENT_WINDOW_DAYS * 86400
        usage[key] = [t for t in entries if t >= cutoff]
        self.save()

    def sort_key(self, key: str, name: str, now: float | None = None) -> tuple:
        return recency_sort_key(self.data.get('usage', {}), key, name, now)

    def add_profile(self, name: str):
        name = name.strip()
        if not name:
            raise ValueError('Donne un nom au profil.')
        profile = {'id': uuid4().hex, 'name': name[:60], 'favorites': []}
        self.data['profiles'].append(profile)
        self.data['profile'] = profile['id']
        self.save()

    def remove_profile(self):
        if len(self.data['profiles']) == 1:
            raise ValueError('Conserve au moins un profil.')
        self.data['profiles'].remove(self.profile)
        self.data['profile'] = self.data['profiles'][0]['id']
        self.save()

    def put_custom(self, name, x, y, world=1, color='#9D7BFF', key=None):
        if not name.strip():
            raise ValueError('Donne un nom au lieu.')
        custom_id = key.removeprefix('custom:') if key else uuid4().hex
        entry = {'id': custom_id, 'name': name.strip()[:100], 'x': int(x), 'y': int(y), 'world': int(world), 'color': color}
        self.data['customs'] = [c for c in self.data['customs'] if c['id'] != custom_id] + [entry]
        self.save()
        return 'custom:' + custom_id

    def remove_custom(self, key):
        self.data['customs'] = [c for c in self.data['customs'] if 'custom:' + c['id'] != key]
        for profile in self.data['profiles']:
            profile['favorites'] = [k for k in profile['favorites'] if k != key]
        self.data['fixes'].pop(key, None)
        self.save()
