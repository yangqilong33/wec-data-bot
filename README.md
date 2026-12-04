# WEC 赛事数据助手

面向赛车社群的 7×24 第一响应层：钉钉群内提问由机器人基于自有数据库与收录文档先作答，人工只处理例外。附带一个公开数据站（赛历 / 积分榜 / 流式聊天）。

## 架构

```
钉钉群 @ ──Stream 出站 WS──> 机器人 (Python)
                              ├── MySQL：赛历 / 积分榜（结构化数据）
                              ├── docs/：官方规则原文（md/txt，全量注入提示）
                              └── DeepSeek API ──> sessionWebhook 回复群内

浏览器 ──> Qoder Sites 边缘函数 (Deno)
             ├── wec_data.mjs：发布时打包的数据快照
             └── DeepSeek SSE → 逐行 NDJSON → 前端增量渲染

数据同步：MySQL ──export_wec_data.py──> functions/wec_data.mjs ──重新发布──> 网站
```

机器人用 Stream 模式（出站 WebSocket），不需要公网回调地址、开端口或备案；数据库仅监听本地，运维走 SSH 隧道。

## 收录范围与诚实边界

- 数据：2025 / 2026 赛季最终积分榜 + 2025 赛历（共 119 行）。**每站正赛结果、圈速、实时数据未收录**；机器人对未收录内容明说“尚未收录”，通用知识回答须标注非官方核实。
- 去重（msgId 幂等）、限流（每人每日 30 次）、会话历史（10 轮，按群×提问人隔离）均在**内存**：重启清零、单机不可水平扩展。当前社群规模下用内存换简单是有意取舍；持久化路径是落 MySQL。
- 文档知识库为**全量注入**系统提示，建议英文合计 ≤ 8 万字符；启动日志打印实际字符数。文档规模更大时需要分块检索（尚未实现）。
- 网站数据是发布时快照，更新数据需重新发布一次站点。

## 快速开始（Docker，本地一键复现）

```bash
cp .env.example .env                      # 填两个密码
cp dingtalk_bot_secrets.example.json dingtalk_bot_secrets.json   # 填三个密钥 + mysql.password（与 .env 的 MYSQL_PASSWORD 一致）
mkdir -p docs                             # 放入规则文档（md/txt，自备）
docker compose up -d --build
docker compose logs -f bot
```

MySQL 容器首次启动自动执行 `server_seed.sql` 建表灌数；bot 容器通过 `WEC_MYSQL_HOST=db` 连接数据库服务。

## 服务器部署（systemd 常开）

```bash
# 现代 Python 隔离安装（不动系统 Python）
bash Miniconda3-latest-Linux-x86_64.sh -b -p ~/miniconda3
~/miniconda3/bin/python -m venv ~/wecbot/.venv
~/wecbot/.venv/bin/pip install -r requirements.txt
# 上传 dingtalk_stream_bot.py / dingtalk_bot_secrets.json / docs/ 到 ~/wecbot/
# MySQL 中建库（本地访问权限）后导入：mysql -uwec -p wec_data < server_seed.sql
```

`/etc/systemd/system/wec-bot.service`：

```ini
[Unit]
Description=WEC DingTalk Stream Bot
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/root/wecbot
ExecStart=/root/wecbot/.venv/bin/python /root/wecbot/dingtalk_stream_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
systemctl daemon-reload && systemctl enable --now wec-bot
systemctl status wec-bot          # active (running)
journalctl -u wec-bot -n 50 --no-pager
```

注意：同一钉钉 Client ID 只允许一条 Stream 连接，服务器上线后必须停掉其他实例。

## 测试与 CI

```bash
pip install -r requirements-dev.txt
pytest -q
```

覆盖：数据分组（`build_wec_data`）、历史截断（`trim_history`）、secrets 结构校验（`validate_secrets`）、文档读取与坏文件跳过（`load_docs`）。GitHub Actions（`.github/workflows/ci.yml`）在 push / PR 时自动运行。

## 数据更新闭环

1. 在 MySQL 中更新赛历 / 积分（DBeaver over SSH 隧道或命令行）
2. `python export_wec_data.py` 重新生成 `functions/wec_data.mjs`
3. 重新发布站点，网站即用上新数据（机器人读库，无需发布）

## 目录结构

```
dingtalk_stream_bot.py      机器人：Stream 接入 + 限流去重 + 数据/文档注入 + 回复
export_wec_data.py          MySQL → 站点打包数据模块
gen_migration.py            本地 seed payload → wec_data.mjs + server_seed.sql
server_seed.sql             MySQL 建表 + 初始数据
functions/                  Sites 边缘函数（index.ts / routes.mjs / wec_data.mjs）
web/                        数据站前端（静态）
tests/                      pytest 用例
docs/                       规则文档知识库（不进库，自备）
```

## 密钥政策

`dingtalk_bot_secrets.json`、`.env`、`docs/` 均在 `.gitignore` 中，仓库只含 `*.example` 模板。密钥值只填本地文件，不进代码、不进聊天、不进提交；一旦泄露立即在对应平台重置。

## 踩过的坑（排障记录）

- 托管平台网关对无同源 Origin 的 POST 一律 403，钉钉服务端回调无法直连边缘函数 → 改 Stream 出站模式
- 函数打包器只收代码文件，`readTextFile` 读 JSON 报 NotFound → 数据改为 `.mjs` 静态 import
- 多行 heredoc 被终端粘贴塌成一行导致 unit 写入失败 → 单行 `printf` 写配置
- 系统 Python 过旧（3.6）→ Miniconda 用户目录隔离，不碰系统解释器