# WEC 数据站钉钉机器人（Stream 模式）：出站 WebSocket 连钉钉，不需要公网回调地址。
# 数据源：本机 MySQL（wec 库），与网站打包 JSON 同源。
# 运行：python dingtalk_stream_bot.py（先填好同目录 dingtalk_bot_secrets.json）
import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pymysql
import requests
import dingtalk_stream
from dingtalk_stream import AckMessage, ChatbotMessage

SECRETS_FILE = Path(__file__).with_name('dingtalk_bot_secrets.json')
DOCS_DIR = Path(__file__).with_name('docs')
DEEPSEEK_URL = 'https://api.deepseek.com/chat/completions'
DAY_LIMIT = 30
HISTORY_LEN = 10

PERSONA = """你是「WEC 数据站」，FIA 世界耐力锦标赛（WEC）的专业数据助手，核心专长是 Hypercar 与 LMGT3 组别。

# 能力范围
1. 赛历与赛事信息：各站名称、赛道、赛制（时长/距离）
2. 积分榜与统计：制造商、车队、车手积分与名次
3. 耐力赛知识：勒芒24小时、BoP、Hypercar/LMDh/LMH 技术规则、轮胎与进站策略、undercut、安全车/VSC 等术语科普

# 数据纪律（最高优先级）
- 回答数据类问题时，优先使用下方【收录数据】，并注明数据所属赛季
- 【收录数据】目前是骨架版：只有赛历和最终积分榜，没有每站正赛结果、圈速、实时数据。问到未收录的数据时，明确说明"当前数据库尚未收录"，可以基于你的通用知识回答，但必须注明这不是本站核实数据，并建议去 fiawec.com 查证
- 严禁编造具体积分、名次、圈速、日期。不确定就说"我不确定"
- 引用数据带单位：时间差用秒、速度 km/h、距离 km

# 输出风格
- 先给结论再给依据；数据对比用短列表或纯文本（钉钉 markdown 不支持表格和代码块）
- 默认中文，术语保留原文（如 BoP、undercut）并在首次出现时附一句中文解释
- 回答控制在500字内，数据分析可展开但不堆砌

# 边界
- 不提供博彩、投注建议
- 非赛车问题简短说明你专注 WEC 数据，可引导回相关话题"""


def validate_secrets(secrets):
    missing = [k for k in ('dingtalk_client_id', 'dingtalk_client_secret', 'deepseek_api_key')
               if not str(secrets.get(k, '')).strip()]
    mysql = secrets.get('mysql') or {}
    missing += [f'mysql.{k}' for k in ('user', 'password', 'database')
                if not str(mysql.get(k, '')).strip()]
    return missing


def load_secrets():
    if not SECRETS_FILE.exists():
        raise SystemExit(f'缺少 {SECRETS_FILE.name}：复制模板填好后再运行')
    secrets = json.loads(SECRETS_FILE.read_text(encoding='utf-8'))
    missing = validate_secrets(secrets)
    if missing:
        raise SystemExit(f'{SECRETS_FILE.name} 缺少/为空：{", ".join(missing)}')
    # Docker Compose 里数据库主机是服务名 db，用环境变量覆盖 secrets 中的本地地址
    secrets['mysql']['host'] = os.environ.get('WEC_MYSQL_HOST', secrets['mysql'].get('host', '127.0.0.1'))
    return secrets


def trim_history(msgs):
    return msgs[-HISTORY_LEN:]


def build_wec_data(races, standings):
    data = {}
    for season in sorted({r['season'] for r in races} | {r['season'] for r in standings}, reverse=True):
        data[season] = {
            'season': season,
            'calendar': [r for r in races if r['season'] == season],
            'standings': {},
        }
        for r in standings:
            if r['season'] == season:
                data[season]['standings'].setdefault(r['category'], []).append(r)
    return data


def load_wec_data(mysql_cfg):
    conn = pymysql.connect(
        host=mysql_cfg.get('host', '127.0.0.1'),
        port=int(mysql_cfg.get('port', 3306)),
        user=mysql_cfg['user'],
        password=mysql_cfg['password'],
        database=mysql_cfg['database'],
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=10,
        read_timeout=20,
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
    return build_wec_data(races, standings)


def load_docs(dir_path=DOCS_DIR):
    if not dir_path.is_dir():
        return ''
    parts = []
    for path in sorted(dir_path.glob('*.md')) + sorted(dir_path.glob('*.txt')):
        try:
            text = path.read_text(encoding='utf-8').strip()
        except (OSError, UnicodeDecodeError) as exc:
            logging.warning('跳过文档 %s：%s', path.name, exc)
            continue
        if text:
            parts.append(f'## {path.name}\n{text}')
    return '\n\n'.join(parts)


def ask_deepseek(api_key, messages):
    response = requests.post(
        DEEPSEEK_URL,
        headers={'Authorization': f'Bearer {api_key}'},
        json={'model': 'deepseek-flash', 'messages': messages, 'stream': False},
        timeout=120,
    )
    response.raise_for_status()
    return response.json()['choices'][0]['message']['content'].strip()


class WecBotHandler(dingtalk_stream.ChatbotHandler):
    def __init__(self, secrets):
        super().__init__()
        self.secrets = secrets
        # 去重/限流/会话都在内存：脚本重启即清零，个人自用可接受
        self.seen_ids = set()
        self.usage = {}
        self.sessions = {}

    async def process(self, callback):
        incoming = ChatbotMessage.from_dict(callback.data)
        # requests 是阻塞调用，放线程里跑，避免卡住 Stream 心跳
        await asyncio.to_thread(self.handle, incoming)
        return AckMessage.STATUS_OK, 'OK'

    def reply(self, incoming, text):
        try:
            requests.post(
                incoming.session_webhook,
                json={
                    'msgtype': 'markdown',
                    'markdown': {'title': 'WEC 数据站', 'text': text},
                    'at': {'atUserIds': [incoming.sender_staff_id]},
                },
                timeout=15,
            )
        except requests.RequestException as exc:
            logging.warning('回复失败（sessionWebhook 可能已过期）：%s', exc)

    def handle(self, incoming):
        if incoming.message_id in self.seen_ids:
            return
        self.seen_ids.add(incoming.message_id)
        if len(self.seen_ids) > 5000:
            self.seen_ids.clear()

        content = (incoming.text.content if incoming.text else '') or ''
        content = content.strip()[:4000]
        if incoming.message_type != 'text' or not content:
            self.reply(incoming, '目前只支持文本提问～试试问我：2026 Hypercar 制造商冠军是谁？')
            return

        try:
            data = load_wec_data(self.secrets['mysql'])
        except (pymysql.MySQLError, OSError) as exc:
            logging.error('读取 MySQL 失败：%s', exc)
            self.reply(incoming, '数据服务暂时不可用，请稍后重试。')
            return

        sender = incoming.sender_staff_id or incoming.sender_id or 'anonymous'
        day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        usage_key = (sender, day)
        used = self.usage.get(usage_key, 0)
        if used >= DAY_LIMIT:
            self.reply(incoming, f'今天的提问次数已用完（每人每天 {DAY_LIMIT} 次），明天再来～')
            return
        self.usage[usage_key] = used + 1

        session_key = (incoming.conversation_id, sender)
        history = self.sessions.get(session_key, [])
        msgs = trim_history(history + [{'role': 'user', 'content': content}])
        system = (
            PERSONA
            + '\n\n# 收录数据（来源 FIA WEC 官网；calendar 为空表示该赛季赛历尚未收录）\n```json\n'
            + json.dumps(data, ensure_ascii=False)
            + '\n```'
        )
        docs = load_docs()
        if docs:
            system += (
                '\n\n# 参考文档（服务器收录的官方规则原文，英文）\n'
                '- 规则/技术类问题优先依据参考文档，回答用中文转述，注明文档名与赛季/版本，关键术语保留原文\n'
                '- 参考文档未覆盖的内容明说"尚未收录"，用通用知识回答须标注非官方核实\n'
                + docs
            )
        try:
            reply = ask_deepseek(self.secrets['deepseek_api_key'], [{'role': 'system', 'content': system}] + msgs)
        except (requests.RequestException, ValueError, KeyError) as exc:
            logging.error('DeepSeek 调用失败：%s', exc)
            reply = ''
        if not reply:
            reply = 'AI 服务暂时不可用，请稍后重试。'
        self.sessions[session_key] = trim_history(msgs + [{'role': 'assistant', 'content': reply}])
        self.reply(incoming, reply)


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    secrets = load_secrets()
    credential = dingtalk_stream.Credential(secrets['dingtalk_client_id'], secrets['dingtalk_client_secret'])
    client = dingtalk_stream.DingTalkStreamClient(credential)
    client.register_callback_handler(ChatbotMessage.TOPIC, WecBotHandler(secrets))
    logging.info('WEC 数据站钉钉机器人已启动（Stream 模式 + 本机 MySQL），参考文档 %d 字符；保持本窗口运行；Ctrl+C 退出', len(load_docs()))
    client.start_forever()


if __name__ == '__main__':
    main()