# -*- coding: utf-8 -*-
"""make_test_city.py — generate a synthetic test city as an .osm file for the OSMC exporter.

    py -3 make_test_city.py [OUT.osm] [--center "lat,lon"] [--seed N]

The city is deterministic for a given --seed and exercises as many exporter features as one
grid can hold: a road hierarchy (motorway/trunk and links, primary..residential, one-way,
lanes, maxspeed, a roundabout, bridges over the river, a tunnel, footway/path/cycleway/steps/
track/pedestrian), a river with a riverbank polygon + a stream + a canal to a park pond,
buildings of most supported types (levels/height/material/colour, roof:shape=onion and
skillion with roof:height/roof:direction, building:parts including a raised sky bridge,
addr:* plates on a house row), a civic/amenity spread (school + playground, hospital,
library, theatre, museum, town hall, church/mosque/chapel, market, fuel, parking, prison,
cinema ...), industry (factory/warehouse, chimney, storage tanks, silo, water tower,
transformer tower, wastewater plant, military ground, construction + proposed/abandoned
rail), an airport corner (runway/taxiway/apron/helipad/hangar), the green belt (wood/forest/
scrub/meadow/wetland/sand/bare_rock/cemetery/farmland/orchard/vineyard/allotments), and
transit rails: a metro line (tunnel + station halls with railway=subway_entrance nodes), a
tram in the boulevard, a mainline rail with a station and platforms, light rail, narrow
gauge, a funicular, plus bus routes (relations) with named stops and platforms.

The printout ends with a ready export command line (--clip polygon + --spawn-lonlat).
"""
import argparse
import math
import random
import xml.sax.saxutils as esc

DEG_LAT = 1.0 / 111320.0


class Osm:
    """A tiny OSM XML writer: nodes are deduplicated by position (1 cm), ways and relations append."""

    def __init__(self, center_lat, center_lon):
        self.lat0, self.lon0 = center_lat, center_lon
        self.mlon = DEG_LAT / max(0.2, math.cos(math.radians(center_lat)))
        self.keys = {}          # quantized (x, y) -> node id
        self.pos = {}           # node id -> (lon, lat)
        self.ntags = {}         # node id -> {tag: value}
        self.ways = []          # [(id, [node ids], tags)]
        self.rels = []          # [(id, members, tags)]
        self.nid, self.wid, self.rid = 1_000_000, 2_000_000, 3_000_000

    def node(self, x, y, tags=None):
        """A node at local meters (x east, y north); reuses the node already standing on the spot."""
        key = (round(x * 100), round(y * 100))
        if key in self.keys:
            nid = self.keys[key]
            for k, v in (tags or {}).items():
                self.ntags.setdefault(nid, {}).setdefault(k, v)   # first tag of a key wins
            return nid
        self.nid += 1
        self.keys[key] = self.nid
        self.pos[self.nid] = (self.lon0 + x * self.mlon, self.lat0 + y * DEG_LAT)
        if tags:
            self.ntags[self.nid] = dict(tags)
        return self.nid

    def way(self, pts, tags, closed=False):
        """pts: (x, y) meters or node ids; a closed way repeats the first point."""
        ids = [p if isinstance(p, int) else self.node(*p) for p in pts]
        if closed and ids[0] != ids[-1]:
            ids.append(ids[0])
        self.wid += 1
        self.ways.append((self.wid, ids, dict(tags or {})))
        return self.wid

    def poly(self, cx, cy, w, h, tags):
        """An axis-aligned rectangle centered at (cx, cy)."""
        return self.way([(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2),
                         (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)], tags, closed=True)

    def rel(self, members, tags):
        self.rid += 1
        self.rels.append((self.rid, list(members), dict(tags)))
        return self.rid

    def save(self, path):
        def q(s):
            return esc.escape(s, {'"': '&quot;'})

        def tags_xml(tags):
            return ''.join('<tag k="%s" v="%s"/>' % (q(k), q(v))
                           for k, v in sorted(tags.items()))
        out = ["<?xml version='1.0' encoding='UTF-8'?>",
               '<osm version="0.6" generator="make_test_city.py">']
        for nid in sorted(self.pos):
            lon, lat = self.pos[nid]
            out.append('<node id="%d" lat="%.7f" lon="%.7f">%s</node>'
                       % (nid, lat, lon, tags_xml(self.ntags.get(nid, {}))))
        for wid, ids, tags in self.ways:
            out.append('<way id="%d">%s%s</way>' % (wid, ''.join('<nd ref="%d"/>' % i for i in ids), tags_xml(tags)))
        for rid, members, tags in self.rels:
            mem = ''.join('<member type="%s" ref="%d" role="%s"/>' % (t, r, ro) for t, r, ro in members)
            out.append('<relation id="%d">%s%s</relation>' % (rid, mem, tags_xml(tags)))
        out.append('</osm>')
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(out))


# ---------------------------------------------------------------------------- layout constants
# local meters, the city grid is 7x6 streets of ~240 m blocks around (0, 0); the origin is the centre

VX = [-720, -480, -240, 0, 240, 480, 720]
HY = [-560, -320, 0, 240, 480, 720]
VNAMES = dict(zip(VX, ['улица Луновая', 'улица Западная', 'улица Садовая', 'улица Советская',
                       'улица Школьная', 'улица Кольцевая', 'улица Восточная']))
HNAMES = dict(zip(HY, ['улица Южная', 'улица Заводская', 'проспект Ленина', 'улица Парковая',
                       'улица Северная', 'улица Дальсеверная']))
RIVER_Y = -840
MOTORWAY_X = 1060
TRUNK_Y = -1080


def roads(c):
    # east-west streets across the city
    for y in HY:
        cls = 'primary' if y == 0 else ('secondary' if abs(y) == 480 else ('tertiary' if abs(y) in (240, 320) else 'residential'))
        extra = {'lanes': '4', 'maxspeed': '60'} if y == 0 else ({'lanes': '2'} if cls in ('primary', 'secondary') else {})
        c.way([(-1000, y), (1000, y)], {'highway': cls, 'name': HNAMES[y], **extra})
    # north-south streets; the four crossing the river are split around a bridge way
    for x in VX:
        cls = 'primary' if x == 0 else ('secondary' if abs(x) == 480 else ('tertiary' if x == 240 else 'residential'))
        extra = {'lanes': '4', 'maxspeed': '60'} if x == 0 else ({'lanes': '2'} if cls in ('primary', 'secondary') else {})
        if x in (-720, -240, 240, 720):
            c.way([(x, 800), (x, RIVER_Y + 60)], {'highway': cls, 'name': VNAMES[x], **extra})
            c.way([(x, RIVER_Y + 60), (x, RIVER_Y - 60)],
                  {'highway': cls, 'name': VNAMES[x], 'bridge': 'yes', 'layer': '1', **extra})
            c.way([(x, RIVER_Y - 60), (x, TRUNK_Y)], {'highway': cls, 'name': VNAMES[x], **extra})
        else:
            c.way([(x, -560), (x, 800)], {'highway': cls, 'name': VNAMES[x], **extra})
    # a one-way pair through the centre
    c.way([(-600, 120), (120, 120)], {'highway': 'unclassified', 'name': 'переулок Односторонний', 'oneway': 'yes', 'lanes': '1'})
    c.way([(-600, 180), (120, 180)], {'highway': 'unclassified', 'name': 'переулок Обратный', 'oneway': '-1', 'lanes': '1'})
    c.way([(120, 150), (480, 150)], {'highway': 'service', 'name': 'Ангарский проезд'})
    # the secondary ring climbs a ridge in the north-east through a tunnel
    c.way([(480, 720), (480, 900)], {'highway': 'secondary', 'name': 'улица Кольцевая', 'tunnel': 'yes', 'layer': '-1'})
    # pedestrian centre, cycling and foot networks
    c.poly(120, 360, 120, 60, {'highway': 'pedestrian', 'name': 'Пешеходная улица'})
    c.way([(-1000, RIVER_Y + 110), (1000, RIVER_Y + 110)], {'highway': 'cycleway', 'name': 'Набережная велосипедная', 'surface': 'asphalt'})
    c.way([(-1000, RIVER_Y + 80), (1000, RIVER_Y + 80)], {'highway': 'footway', 'name': 'Набережная'})
    c.way([(240, 240), (330, 330), (420, 240)], {'highway': 'steps', 'steps': '6', 'ramp': 'yes'})
    c.way([(760, -200), (1250, -500)], {'highway': 'track', 'tracktype': 'grade3'})
    c.way([(760, 100), (1000, 100), (1000, 480)], {'highway': 'path'})
    c.way([(-1300, 240), (-760, 240)], {'highway': 'tertiary', 'name': 'улица Дальняя'})
    c.way([(-1300, 480), (-760, 480)], {'highway': 'residential', 'name': 'улица Луговая'})
    # a small roundabout off the Речная street with a spur into it
    ring = [(130 + 42 * math.sin(a * math.tau / 12), -430 + 42 * math.cos(a * math.tau / 12)) for a in range(13)]
    c.way([(0, -430), (90, -430)], {'highway': 'residential', 'name': 'тупик Круглый'})
    c.way(ring, {'highway': 'residential', 'junction': 'roundabout', 'name': 'Кольцо Мира', 'oneway': 'yes'})
    # the trunk road south of the river, the motorway east of the city, and link ramps between them
    c.way([(-1300, TRUNK_Y), (1400, TRUNK_Y)], {'highway': 'trunk', 'name': 'Южная объездная', 'ref': 'Р-120', 'lanes': '4'})
    c.way([(MOTORWAY_X, -1300), (MOTORWAY_X, 1300)], {'highway': 'motorway', 'ref': 'М-10', 'lanes': '6', 'nat_ref': 'Е-105'})
    c.way([(MOTORWAY_X, 600), (620, 600), (480, 720)], {'highway': 'motorway_link', 'lanes': '1', 'maxspeed': '40'})
    c.way([(480, 480), (860, 480), (MOTORWAY_X, 420)], {'highway': 'trunk_link', 'lanes': '1'})
    c.way([(720, TRUNK_Y), (MOTORWAY_X, TRUNK_Y + 180), (MOTORWAY_X, TRUNK_Y + 360)], {'highway': 'motorway_link', 'lanes': '1'})
    # construction works and a rest area
    c.way([(480, -320), (720, -320)], {'highway': 'construction', 'construction': 'residential',
                                       'name': 'улица Строителей', 'status': 'construction'})
    c.poly(-1000, -560, 260, 200, {'highway': 'rest_area', 'name': 'Отдых у леса'})


def water(c):
    river = [(x, RIVER_Y + 40 * math.sin(x / 320.0)) for x in range(-1400, 1401, 100)]
    c.way(river, {'waterway': 'river', 'name': 'река Тестовка'})
    bank = [(x, RIVER_Y - 40 + 40 * math.sin(x / 320.0)) for x in range(-1400, 1401, 100)] + \
           [(x, RIVER_Y + 62 + 40 * math.sin(x / 320.0)) for x in reversed(range(-1400, 1401, 100))]
    c.way(bank, {'waterway': 'riverbank'})
    c.way([(-480, -640), (-480, RIVER_Y - 70)], {'waterway': 'stream', 'name': 'ручей Сухой'})
    # a canal from the river to the central park pond; the pond itself is natural=water
    c.way([(120, RIVER_Y + 15), (120, -40), (300, -40), (300, 300)], {'waterway': 'canal', 'name': 'имени Тестова'})
    c.poly(300, 360, 130, 90, {'natural': 'water', 'water': 'pond'})
    c.poly(-950, 640, 220, 160, {'landuse': 'reservoir', 'name': 'Резервуар Северный'})
    c.poly(-700, 640, 90, 70, {'natural': 'water', 'water': 'basin'})
    c.poly(560, 560, 60, 40, {'leisure': 'swimming_pool', 'name': 'Бассейн Дельфин'})


def rails(c):
    """Draws every rail; returns the tram track way ids for the tram route relation."""
    # METRO: a diagonal tunnel; its halls and entrances are built in civic()
    c.way([(-960, -660), (-480, -200), (-60, 140), (240, 360), (900, 720)],
          {'railway': 'subway', 'name': 'линия 1', 'tunnel': 'yes', 'layer': '-1',
           'electrified': 'contact_line', 'voltage': '825', 'gauge': '1520'})
    for i, (mx, my) in enumerate([(-480, -200), (-60, 140), (240, 360)]):
        c.node(mx, my, {'railway': 'subway', 'station': 'subway', 'name': 'Тестовая %d' % (i + 1)})
    # TRAM in the boulevard (the rails ride inside the pavement)
    tram = [c.way([(-1000, -8), (1000, -8)], {'railway': 'tram', 'name': 'трамвай №1', 'trolley_wires': 'yes'}),
            c.way([(-1000, 8), (1000, 8)], {'railway': 'tram', 'trolley_wires': 'yes'})]
    # MAINLINE on the west with a station and two platforms
    c.way([(-1150, -1200), (-1150, 1200)], {'railway': 'rail', 'ref': 'главный ход', 'tracks': '2',
                                            'electrified': 'contact_line', 'voltage': '3000', 'gauge': '1520'})
    c.poly(-1050, 100, 130, 70, {'building': 'train_station', 'name': 'вокзал Тестово',
                                 'addr:street': 'Вокзальная площадь', 'addr:housenumber': '1'})
    c.poly(-1115, 100, 14, 110, {'railway': 'platform', 'name': 'платформа 1'})
    c.poly(-990, 100, 14, 110, {'railway': 'platform', 'name': 'платформа 2'})
    # LIGHT RAIL to the industrial zone; NARROW GAUGE in the park; a MONORAIL test beam by the motorway
    c.way([(480, -420), (900, -420), (1030, -320)], {'railway': 'light_rail', 'name': 'заводская ветка'})
    c.way([(-480, 360), (-300, 430), (-120, 360)], {'railway': 'narrow_gauge', 'name': 'детская дорога'})
    c.way([(1000, 800), (1250, 900), (1400, 1100)], {'railway': 'monorail', 'name': 'эстакада'})
    # a FUNICULAR down the river slope, an ABANDONED spur with a DISUSED platform, PROPOSED and CONSTRUCTION lines
    c.way([(640, -700), (660, -760), (680, -810)], {'railway': 'funicular', 'name': 'фуникулёр набережной'})
    c.way([(-880, -400), (-1150, -400)], {'railway': 'abandoned', 'name': 'старая ветка'})
    c.poly(-920, -430, 40, 12, {'railway': 'platform', 'disused': 'yes'})
    c.way([(240, 360), (500, 500), (800, 520)], {'railway': 'proposed', 'name': 'линия 2 (проект)'})
    c.way([(-240, -450), (-240, -560)], {'railway': 'construction', 'name': 'линия 3 (стройка)', 'layer': '-1'})
    # pedestrian platforms (closed ways) at a metro hall and a bus pull-in
    c.poly(60, 200, 40, 18, {'public_transport': 'platform', 'wheelchair': 'yes'})
    c.poly(-520, -160, 40, 18, {'highway': 'platform', 'public_transport': 'platform'})
    return tram


def stops_and_buses(c, tram_ways):
    stops1 = [(-900, 0, 'Ж/Д Вокзал'), (-500, 0, 'Улица Западная'), (-60, 0, 'Центр'), (240, 0, 'Парк'),
              (600, 0, 'Стадион'), (940, 0, 'Моторная')]
    ids1 = [c.node(x, y, {'highway': 'bus_stop', 'public_transport': 'platform', 'platforms': '1',
                          'shelter': 'yes', 'bench': 'yes', 'bin': 'yes', 'name': n,
                          'operator': 'Тестгортранс'}) for x, y, n in stops1]
    c.rel([(1, i, 'platform') for i in ids1],
          {'type': 'route', 'route': 'bus', 'ref': '1', 'from': 'Ж/Д Вокзал', 'to': 'Моторная',
           'operator': 'Тестгортранс'})
    stops2 = [(240, 0, 'Парк'), (600, 0, 'Стадион'), (940, 0, 'Моторная'), (0, -500, 'Речной порт'),
              (0, 500, 'Северный рынок'), (0, -240, 'Перекрёсток')]
    ids2 = [c.node(x, y, {'highway': 'bus_stop', 'public_transport': 'platform', 'shelter': 'no', 'name': n})
            for x, y, n in stops2]
    c.rel([(1, i, 'platform') for i in ids2],
          {'type': 'route', 'route': 'bus', 'ref': '2', 'from': 'Парк', 'to': 'Северный рынок'})
    tram_ids = [c.node(x, -60, {'highway': 'bus_stop', 'public_transport': 'platform',
                                'name': 'пр-т Ленина, %d' % abs(x // 100)}) for x in (-800, -400, 0, 400, 800)]
    c.rel([(1, i, 'platform') for i in tram_ids] + [(0, w, '') for w in tram_ways],
          {'type': 'route', 'route': 'tram', 'ref': '1', 'name': 'трамвай №1'})
    c.poly(880, 120, 160, 110, {'amenity': 'bus_station', 'name': 'Автовокзал', 'shelter': 'yes'})


def civic(c, rnd):
    # downtown: civic polygons around the central square
    c.poly(120, 60, 90, 60, {'amenity': 'townhall', 'name': 'Мэрия', 'building': 'civic', 'building:levels': '4',
                             'building:material': 'stone', 'addr:street': 'проспект Ленина', 'addr:housenumber': '1', 'addr:city': 'Тестово'})
    c.poly(-120, 60, 80, 60, {'amenity': 'theatre', 'name': 'Театр драмы', 'building': 'public', 'building:levels': '3',
                              'roof:shape': 'skillion', 'roof:height': '3'})
    c.poly(-120, -60, 80, 60, {'tourism': 'museum', 'name': 'Краеведческий музей', 'building': 'public', 'building:levels': '2'})
    c.poly(120, -60, 80, 60, {'amenity': 'library', 'name': 'Библиотека', 'building': 'public', 'building:levels': '3', 'building:material': 'brick'})
    c.poly(60, 120, 100, 60, {'amenity': 'marketplace', 'name': 'Центральный рынок'})
    c.poly(-160, 200, 70, 40, {'place': 'square', 'name': 'площадь Ленина'})
    c.node(-160, 200, {'historic': 'monument', 'name': 'памятник Тесту'})
    # places of worship: an onion-dome church, a mosque, a cemetery chapel (cemetery lives in greenery())
    c.poly(400, 160, 46, 34, {'building': 'church', 'amenity': 'place_of_worship', 'denomination': 'orthodox',
                              'name': 'церковь Тестова', 'roof:shape': 'onion', 'roof:height': '9',
                              'roof:material': 'metal', 'building:material': 'brick'})
    c.poly(-760, 60, 44, 30, {'building': 'mosque', 'amenity': 'place_of_worship', 'denomination': 'muslim',
                              'roof:shape': 'onion', 'roof:height': '7', 'building:material': 'stone'})
    # a mall, a supermarket, offices: a tower on a podium plus a raised sky bridge between them
    c.poly(360, -160, 150, 110, {'building': 'retail', 'shop': 'mall', 'name': 'ТЦ Глобус', 'building:levels': '3',
                                 'addr:street': 'проспект Ленина', 'addr:housenumber': '10'})
    c.poly(360, -160, 60, 40, {'building': 'supermarket', 'name': 'Продукты 24', 'building:levels': '1'})
    c.poly(700, -60, 120, 80, {'building': 'apartments', 'name': 'Подиум', 'building:levels': '4', 'building:material': 'panels'})
    c.poly(700, -60, 50, 40, {'building': 'apartments', 'name': 'Башня', 'building:levels': '17',
                              'building:material': 'glass', 'building:colour': '#88aacc'})
    c.poly(700, 0, 60, 16, {'building:part': 'yes', 'height': '26', 'min_height': '14', 'building:material': 'glass'})
    # healthcare
    c.poly(-240, 60, 90, 60, {'amenity': 'hospital', 'name': 'Городская больница №1', 'building': 'hospital',
                              'building:levels': '6', 'addr:street': 'улица Садовая', 'addr:housenumber': '7'})
    c.node(-200, 100, {'amenity': 'clinic', 'name': 'Поликлиника'})
    c.node(-220, 100, {'amenity': 'doctors', 'name': 'Стоматология'})
    # the education quarter: fenced school + playground + pitch, a kindergarten across the street
    c.poly(-660, 360, 190, 150, {'amenity': 'school', 'name': 'Школа №42',
                                 'addr:street': 'улица Школьная', 'addr:housenumber': '5'})
    c.poly(-660, 360, 90, 60, {'building': 'school', 'building:levels': '3', 'building:material': 'brick'})
    c.poly(-660, 470, 120, 60, {'leisure': 'playground', 'name': 'Детская площадка'})
    c.poly(-520, 470, 120, 60, {'leisure': 'pitch', 'sport': 'soccer', 'name': 'поле Школы'})
    c.way([(-760, 285), (-560, 285), (-560, 435), (-760, 435)], {'barrier': 'fence'}, closed=True)
    c.poly(-240, 560, 90, 60, {'amenity': 'kindergarten', 'building': 'kindergarten',
                               'name': 'Детский сад №3', 'building:levels': '2'})
    c.poly(600, 620, 200, 160, {'amenity': 'university', 'name': 'Тестовский университет'})
    c.poly(600, 620, 110, 70, {'building': 'university', 'building:levels': '5'})
    c.poly(660, 700, 70, 50, {'amenity': 'college', 'building': 'college', 'building:levels': '3'})
    # sports & leisure cluster in the north-east
    c.poly(240, 600, 220, 170, {'leisure': 'stadium', 'name': 'Стадион Тест'})
    c.poly(240, 600, 110, 70, {'leisure': 'pitch', 'sport': 'soccer'})
    c.poly(40, 600, 60, 40, {'leisure': 'ice_rink', 'name': 'Каток'})
    c.poly(40, 700, 70, 50, {'leisure': 'sports_centre', 'building': 'yes', 'name': 'Манеж'})
    c.poly(-240, 680, 120, 90, {'leisure': 'park', 'name': 'сквер Мира'})
    c.poly(-360, 640, 60, 50, {'leisure': 'dog_park', 'name': 'Дог-парк'})
    c.poly(-360, 720, 60, 50, {'leisure': 'miniature_golf'})
    c.poly(40, 760, 60, 40, {'amenity': 'fountain', 'name': 'Фонтан на сквере'})
    # parks, ponds and the metro halls under them (a hall + two entrance nodes per station)
    c.poly(420, 320, 260, 240, {'leisure': 'park', 'name': 'Центральный парк'})
    c.poly(-760, 300, 180, 120, {'leisure': 'garden', 'name': 'Ботанический сад'})
    for (hx, hy, nm) in [(-480, -200, 'Тестовая 1'), (-160, 140, 'Тестовая 2'), (240, 360, 'Тестовая 3')]:
        c.poly(hx, hy, 110, 60, {'building': 'transportation', 'subway': 'yes', 'name': nm})
        c.node(hx - 40, hy - 38, {'railway': 'subway_entrance', 'name': nm, 'entrance': 'main'})
        c.node(hx + 40, hy + 38, {'railway': 'subway_entrance', 'name': nm})
    # an above-ground metro halt beside the line
    c.poly(600, 500, 70, 40, {'building': 'train_station', 'subway': 'yes', 'name': 'Восточная'})


def houses(c, rnd):
    """Two apartment blocks and a skillion-roof house row carrying addr:* plates."""
    for (cx, cy) in [(-600, -100), (-360, -100)]:
        c.poly(cx, cy, 78, 22, {'building': 'apartments', 'building:levels': rnd.choice(['5', '9', '12', '16']),
                                'building:material': rnd.choice(['panels', 'brick', 'concrete', 'glass']),
                                'addr:street': HNAMES[-320], 'addr:housenumber': str(rnd.randint(1, 40))})
    x = -690
    for i in range(6):
        c.poly(x + 30, -200, 44, 26, {'building': rnd.choice(['house', 'detached', 'villa', 'bungalow',
                                                              'semidetached_house', 'terrace']),
                                      'building:levels': rnd.choice(['1', '2', '2', '3']),
                                      'roof:shape': 'skillion', 'roof:height': rnd.choice(['2.5', '3', '4']),
                                      'roof:direction': rnd.choice(['N', 'NE', 'E', 'S', 'W', '135']),
                                      'addr:street': 'улица Луновая', 'addr:housenumber': str(i + 1),
                                      'addr:city': 'Тестово', 'addr:postcode': '394000'})
        x += 80
    # a row of minor structures at the block edge
    for i, kind in enumerate(['garages', 'shed', 'static_caravan', 'container', 'cabin', 'hut']):
        c.poly(-720 + 40 + i * 60, -280, 30, 20, {'building': kind})


def industry(c, rnd):
    c.poly(480, -460, 420, 220, {'landuse': 'industrial', 'name': 'Заводской район'})
    c.poly(420, -460, 150, 90, {'building': 'factory', 'name': 'Станкостроительный', 'building:material': 'metal',
                                'building:levels': '2', 'addr:street': 'улица Заводская', 'addr:housenumber': '2'})
    c.poly(620, -500, 130, 80, {'building': 'manufacture'})
    c.poly(560, -380, 160, 70, {'building': 'warehouse', 'building:material': 'metal', 'building:levels': '1'})
    c.poly(340, -380, 60, 40, {'building': 'service', 'building:levels': '2'})
    c.poly(470, -430, 10, 10, {'man_made': 'chimney', 'height': '60'})
    for i in range(3):
        c.poly(700, -420 + i * 45, 34, 34, {'man_made': 'storage_tank', 'name': 'РВС-%d' % (i + 1)})
    c.poly(760, -460, 24, 24, {'man_made': 'silo'})
    c.poly(320, -520, 20, 20, {'man_made': 'water_tower', 'height': '28'})
    c.poly(300, -460, 14, 14, {'building': 'transformer_tower'})
    c.poly(660, -360, 16, 16, {'man_made': 'tower', 'tower:type': 'communication'})
    c.poly(300, -330, 90, 60, {'man_made': 'wastewater_plant', 'name': 'Очистные'})
    c.poly(620, -580, 100, 60, {'man_made': 'bunker_silo'})
    c.poly(760, -580, 70, 50, {'amenity': 'waste_disposal', 'name': 'Полигон ТБО'})
    # military ground (the exporter fences it) and the depot services
    c.poly(120, -460, 180, 140, {'landuse': 'military', 'name': 'Военный городок'})
    c.poly(-120, -320, 90, 60, {'amenity': 'fuel', 'name': 'АЗС Бак'})
    c.poly(-120, -320, 40, 24, {'building': 'roof', 'roof:shape': 'flat'})   # the fuel canopy: a not-a-building case
    c.node(-70, -300, {'amenity': 'car_wash', 'name': 'Мойка'})
    c.node(-90, -340, {'amenity': 'charging_station', 'brand': 'Тест'})
    c.poly(-240, -160, 90, 70, {'amenity': 'parking', 'name': 'Парковка центра'})
    c.poly(100, -460, 90, 60, {'building': 'parking', 'building:levels': '4', 'name': 'Паркинг'})
    # construction and a ruin
    c.poly(760, -260, 60, 40, {'building': 'construction', 'building:levels:construction': '3', 'name': 'стройка'})
    c.poly(760, -180, 50, 34, {'building': 'ruins', 'name': 'развалины'})


def greenery(c):
    # the green belt around the city
    c.poly(-1100, 900, 700, 500, {'natural': 'wood', 'leaf_type': 'broadleaved', 'name': 'Лес Северный'})
    c.poly(-200, 1050, 900, 400, {'landuse': 'forest', 'name': 'Урочище'})
    c.poly(900, 900, 600, 400, {'natural': 'wood', 'leaf_type': 'needleleaved', 'name': 'Сосновый бор'})
    c.poly(1250, 200, 400, 500, {'natural': 'scrub'})
    c.poly(1250, -900, 500, 300, {'natural': 'grassland'})
    c.poly(1050, -720, 260, 160, {'natural': 'heath'})
    c.poly(430, -1000, 500, 220, {'natural': 'wetland', 'wetland': 'marsh'})
    c.poly(200, -1250, 700, 240, {'natural': 'sand', 'name': 'Пески'})
    c.poly(900, -1150, 300, 220, {'natural': 'bare_rock', 'name': 'Скалы'})
    c.poly(-1250, 100, 260, 700, {'natural': 'wood', 'name': 'прирельсовая роща'})
    # farms and gardens south of the river
    c.poly(-500, -1250, 700, 340, {'landuse': 'farmland'})
    c.poly(300, -1300, 400, 260, {'landuse': 'orchard'})
    c.poly(700, -1320, 300, 220, {'landuse': 'vineyard'})
    c.poly(-1200, -1200, 300, 300, {'landuse': 'plant_nursery'})
    c.poly(-900, -1100, 260, 160, {'landuse': 'meadow'})
    c.poly(-1250, -800, 220, 160, {'landuse': 'grass'})
    c.poly(-1050, -900, 120, 90, {'landuse': 'village_green'})
    c.poly(-1120, 360, 240, 200, {'landuse': 'allotments', 'name': 'СНТ Кедры'})
    c.poly(-1120, 360, 90, 70, {'building': 'allotment_house', 'building:levels': '1'})
    # a cemetery with a chapel
    c.poly(-300, -980, 240, 180, {'landuse': 'cemetery', 'name': 'Старое кладбище'})
    c.poly(-300, -950, 36, 26, {'building': 'chapel', 'amenity': 'place_of_worship',
                                'roof:shape': 'onion', 'roof:height': '6'})
    # leisure leftovers near the park and the stadium
    c.poly(120, 480, 90, 70, {'leisure': 'fitness_station', 'name': 'Воркаут'})
    c.poly(-120, 440, 90, 70, {'leisure': 'recreation_ground'})
    c.poly(-360, 200, 90, 70, {'leisure': 'golf_course'})
    c.poly(430, 80, 90, 70, {'landuse': 'flowerbed', 'name': 'Клумбы'})


def misc(c):
    for (x, y) in [(60, 40), (-40, 120), (200, 140), (300, 240)]:
        c.node(x, y, {'amenity': 'bench'})
    c.node(-60, 160, {'amenity': 'fountain'})
    c.node(-700, -100, {'historic': 'memorial', 'name': 'мемориал'})
    c.node(140, 500, {'amenity': 'police'})
    c.poly(660, 240, 70, 50, {'amenity': 'fire_station', 'name': 'Пожарная часть'})
    c.node(-340, 120, {'amenity': 'post_office', 'name': 'Почта 394000'})
    c.poly(-340, 180, 60, 40, {'amenity': 'community_centre', 'building': 'civic'})
    c.poly(-620, 120, 60, 40, {'amenity': 'courthouse', 'building': 'government'})
    c.poly(-620, 20, 60, 40, {'amenity': 'prison', 'name': 'Изолятор'})
    c.poly(160, 240, 50, 40, {'office': 'research', 'name': 'НИИ Теста', 'building': 'office', 'building:levels': '5'})
    c.poly(160, 300, 50, 40, {'amenity': 'research_institute', 'building': 'office'})
    c.poly(-160, -180, 60, 40, {'amenity': 'social_centre'})
    c.poly(-160, -240, 60, 40, {'amenity': 'arts_centre'})
    c.poly(860, 320, 90, 60, {'amenity': 'car_wash', 'name': 'Мойка самообслуживания'})
    c.poly(920, -60, 90, 60, {'amenity': 'childcare'})
    c.poly(940, 40, 60, 40, {'amenity': 'toilets'})
    c.poly(-460, 120, 70, 50, {'amenity': 'cinema', 'name': 'Кинозал'})
    c.poly(-460, 200, 70, 50, {'shop': 'mall', 'building': 'retail', 'name': 'Пассаж'})


def aeroway(c):
    c.poly(1300, 700, 700, 50, {'aeroway': 'runway', 'ref': '09/27', 'surface': 'asphalt'})
    c.poly(1300, 620, 500, 20, {'aeroway': 'taxiway', 'ref': 'A'})
    c.poly(1180, 540, 300, 120, {'aeroway': 'apron'})
    c.poly(1180, 420, 90, 70, {'aeroway': 'helipad', 'ref': 'H1'})
    c.poly(1180, 480, 120, 60, {'building': 'hangar', 'name': 'Ангар'})
    c.poly(1080, 460, 40, 30, {'aeroway': 'terminal', 'building': 'transportation'})


def build(center_lat, center_lon, seed):
    rnd = random.Random(seed)
    c = Osm(center_lat, center_lon)
    roads(c)
    water(c)
    tram_ways = rails(c)
    stops_and_buses(c, tram_ways)
    civic(c, rnd)
    houses(c, rnd)
    industry(c, rnd)
    greenery(c)
    misc(c)
    aeroway(c)
    return c


def main():
    ap = argparse.ArgumentParser(description='generate a synthetic test city .osm for the OSMC exporter')
    ap.add_argument('out', nargs='?', default='test_city.osm')
    ap.add_argument('--center', default='55.7500,37.6000', metavar='LAT,LON',
                    help='city centre (default 55.7500,37.6000)')
    ap.add_argument('--seed', type=int, default=7, help='deterministic generator seed (default 7)')
    a = ap.parse_args()
    lat, lon = (float(s) for s in a.center.split(','))
    c = build(lat, lon, a.seed)
    c.save(a.out)
    print('nodes: %d, ways: %d, relations: %d' % (len(c.pos), len(c.ways), len(c.rels)))
    print('wrote', a.out)
    # the export boundary (the city extent + 150 m collar) and the spawn, as WGS84 "lon lat" pairs
    corners = [(-1750, -1550), (1800, -1550), (1800, 1450), (-1750, 1450)]
    clip = '; '.join('%.5f %.5f' % (lon + x * c.mlon, lat + y * DEG_LAT) for x, y in corners)
    print('\nexport it (1.21 world; drop --format for the 26.x one):\n')
    print('  osmc.exe %s -o test_city.zip --nogui --format 1.21 --encounters ^' % a.out)
    print('      --clip "%s" --spawn-lonlat "%.5f %.5f"' % (clip, lon, lat))


if __name__ == '__main__':
    main()
