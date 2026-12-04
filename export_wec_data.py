# 从服务器 MySQL 导出站点打包数据：python export_wec_data.py（读同目录 secrets 的 mysql 段）
# 产出 functions/wec_data.mjs，之后重新发布站点即可让网站用上最新数据。
import json
from pathlib import Path

import pymysql

SECRETS_FILE = Path(__file__).with_name('dingtalk_bot_secrets.json')
OUT = Path(__file__).with_name('functions') / 'wec_data.mjs'


def main():
    cfg = json.loads(SECRETS_FILE.read_text(encoding='utf-8'))['mysql']
    conn = pymysql.connect(
        host=cfg.get('host', '127.0.0.1'), port=int(cfg.get('port', 3306)),
        user=cfg['user'], password=cfg['password'], database=cfg['database'],
        charset='utf8mb4', cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT season,`round`,name,country,circuit,month,`format` FROM wec_races ORDER BY season,`round`')
            races = cur.fetchall()
            cur.execute('SELECT season,category,pos,entity,car_number,manufacturer,team,drivers,points '
                        'FROM wec_standings ORDER BY season,category,pos')
            standings = cur.fetchall()
    finally:
        conn.close()

    data = {}
    for season in sorted({r['season'] for r in races} | {r['season'] for r in standings}, reverse=True):
        data[str(season)] = {
            'season': season,
            'calendar': [r for r in races if r['season'] == season],
            'standings': {},
        }
        for r in standings:
            if r['season'] == season:
                data[str(season)]['standings'].setdefault(r['category'], []).append(r)
    OUT.write_text('export const DATA = ' + json.dumps(data, ensure_ascii=False) + ';\n', encoding='utf-8')
    print('已导出', OUT, '：races', len(races), 'standings', len(standings))


if __name__ == '__main__':
    main()