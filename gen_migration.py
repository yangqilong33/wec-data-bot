import json
import pathlib

BS = chr(92)


def unwrap(path):
    rows = json.load(open(path, encoding='utf-8'))['rows']
    out = []
    for r in rows:
        d = {}
        for c in r['cells']:
            k, t, v = c['column'], c.get('type'), c.get('value')
            if t == 'integer':
                d[k] = int(v)
            elif t == 'null' or v is None:
                d[k] = None
            else:
                d[k] = v
        d.pop('id', None)
        out.append(d)
    return out


races = unwrap('insert_races.json')
standings = []
for f in ['insert_standings.json', 'insert_2026_hypercar_manufacturers.json',
          'insert_2026_hypercar_drivers.json', 'insert_2026_lmgt3_teams.json',
          'insert_2026_lmgt3_drivers.json']:
    standings += unwrap(f)

CAL = ('season', 'round', 'name', 'country', 'circuit', 'month', 'format')
STA = ('season', 'category', 'pos', 'entity', 'car_number', 'manufacturer', 'team', 'drivers', 'points')

data = {}
for s in sorted({r['season'] for r in races} | {r['season'] for r in standings}, reverse=True):
    cal = sorted([{k: r[k] for k in CAL} for r in races if r['season'] == s], key=lambda r: r['round'])
    st = {}
    for r in sorted([r for r in standings if r['season'] == s], key=lambda r: (r['category'], r['pos'])):
        st.setdefault(r['category'], []).append({k: r[k] for k in STA})
    data[str(s)] = {'season': s, 'calendar': cal, 'standings': st}

pathlib.Path('functions/wec_data.mjs').write_text(
    'export const DATA = ' + json.dumps(data, ensure_ascii=False) + ';\n', encoding='utf-8')


def sv(v):
    if v is None:
        return 'NULL'
    if isinstance(v, int):
        return str(v)
    return "'" + v.replace(BS, BS + BS).replace("'", "''") + "'"


sql = [
    'SET NAMES utf8mb4;',
    'CREATE TABLE wec_races (season INT NOT NULL, round INT NOT NULL, name VARCHAR(120) NOT NULL, country VARCHAR(8), circuit VARCHAR(120), month VARCHAR(7), format VARCHAR(40), PRIMARY KEY (season, round)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;',
    'CREATE TABLE wec_standings (season INT NOT NULL, category VARCHAR(40) NOT NULL, pos INT NOT NULL, entity VARCHAR(160) NOT NULL, car_number VARCHAR(10), manufacturer VARCHAR(80), team VARCHAR(160), drivers TEXT, points INT, PRIMARY KEY (season, category, pos)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;',
    'INSERT INTO wec_races (season,round,name,country,circuit,month,format) VALUES\n'
    + ',\n'.join('(' + ','.join(sv(r[k]) for k in CAL) + ')' for r in sorted(races, key=lambda r: (r['season'], r['round']))) + ';',
    'INSERT INTO wec_standings (season,category,pos,entity,car_number,manufacturer,team,drivers,points) VALUES\n'
    + ',\n'.join('(' + ','.join(sv(r[k]) for k in STA) + ')' for r in sorted(standings, key=lambda r: (r['season'], r['category'], r['pos']))) + ';',
]
pathlib.Path('server_seed.sql').write_text('\n'.join(sql), encoding='utf-8')

print('races', len(races), 'standings', len(standings), 'seasons', list(data.keys()))
print('2025 cats', {k: len(v) for k, v in data['2025']['standings'].items()})
print('2026 cats', {k: len(v) for k, v in data['2026']['standings'].items()})