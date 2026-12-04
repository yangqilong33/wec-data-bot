/* WEC 数据站前端：聊天 + 赛季数据面板 */
'use strict';

const HISTORY_KEY = 'wec-bot-history';
const MAX_MESSAGES = 20; // 滑动窗口：最新20条(10轮)，system由云端函数注入

// ── 同源请求封装（保留错误码区分，不展示原始服务端错误） ──
class RequestError extends Error {
  constructor(code, status = 0) { super(code); this.code = code; this.status = status; }
}

async function requestBackend(path, init = {}) {
  let response;
  try {
    response = await fetch(`/functions/v1/app${path}`, {
      ...init,
      credentials: 'same-origin',
      signal: init.signal ?? AbortSignal.timeout(20000),
    });
  } catch {
    throw new RequestError('network_error');
  }
  let body;
  try { body = await response.json(); } catch { throw new RequestError('invalid_response', response.status); }
  if (!response.ok) {
    throw new RequestError(typeof body?.error === 'string' ? body.error : 'request_failed', response.status);
  }
  return body;
}

const ERROR_TEXT = {
  service_not_configured: '站点尚未配置 DeepSeek API Key，请站长在站点设置中填入后重试。',
  upstream_error: 'AI 服务暂时不可用，这条先不算，请稍后重试。',
  invalid_input: '输入内容不符合要求，请检查后重试。',
  payload_too_large: '消息太长了，请精简后重试。',
  database_unavailable: '数据服务暂不可用，请稍后重试。',
  network_error: '连接中断，请检查网络后重试。',
  invalid_response: '服务返回了无法识别的结果，请重试。',
};
const errorText = e => ERROR_TEXT[e instanceof RequestError ? e.code : ''] ?? '暂时无法完成操作，请稍后重试。';

// ── 对话历史（设备本地 localStorage） ──
function loadHistory() {
  try {
    const raw = JSON.parse(localStorage.getItem(HISTORY_KEY) ?? '[]');
    if (!Array.isArray(raw)) return [];
    return raw.filter(m => m && (m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string').slice(-MAX_MESSAGES);
  } catch { return []; }
}
function saveHistory() {
  localStorage.setItem(HISTORY_KEY, JSON.stringify(messages.slice(-MAX_MESSAGES)));
}

let messages = loadHistory();
let sending = false;

const messagesEl = document.getElementById('messages');
const formEl = document.getElementById('chat-form');
const inputEl = document.getElementById('chat-input');
const sendBtn = document.getElementById('send-btn');

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function renderMessages() {
  messagesEl.innerHTML = '';
  if (messages.length === 0) {
    messagesEl.innerHTML = `
      <div class="welcome">
        <p>你好，我是 WEC 数据助手。可以问我：</p>
        <ul>
          <li>2026 赛季 Hypercar 制造商冠军是谁？</li>
          <li>勒芒 24 小时在赛历的第几站？</li>
          <li>对比 2025 和 2026 的 LMGT3 车手榜首</li>
        </ul>
        <p class="hint">当前收录：2025 赛历 + 积分榜 · 2026 最终积分榜（持续完善中）</p>
      </div>`;
    return;
  }
  for (const m of messages) {
    const div = document.createElement('div');
    div.className = `msg ${m.role}`;
    if (m.role === 'user') {
      div.textContent = m.content;
    } else {
      // 先转义HTML再渲染Markdown，防止回复中夹带原始HTML
      div.innerHTML = marked.parse(escapeHtml(m.content));
      if (typeof m.seconds === 'number') {
        const meta = document.createElement('div');
        meta.className = 'msg-meta';
        meta.textContent = `思考耗时 ${m.seconds.toFixed(1)} 秒`
          + (typeof m.total === 'number' ? ` · 总耗时 ${m.total.toFixed(1)} 秒` : '');
        div.appendChild(meta);
      }
    }
    messagesEl.appendChild(div);
  }
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function appendNotice(text, cls) {
  const div = document.createElement('div');
  div.className = `msg ${cls}`;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

// 流式聊天：响应为逐行 NDJSON（{delta}/{done}/{error}），返回 body reader
async function openChatStream(payload) {
  let response;
  try {
    response = await fetch('/functions/v1/app/api/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(120000),
    });
  } catch {
    throw new RequestError('network_error');
  }
  if (!response.ok) {
    let code = 'request_failed';
    try {
      const body = await response.json();
      if (typeof body?.error === 'string') code = body.error;
    } catch { /* 保留默认错误码 */ }
    throw new RequestError(code, response.status);
  }
  return response.body.getReader();
}

async function send(text) {
  messages.push({ role: 'user', content: text });
  renderMessages();
  const bubble = appendNotice('', 'assistant pending');
  const meta = document.createElement('div');
  meta.className = 'msg-meta';
  bubble.appendChild(meta);
  const startedAt = performance.now();
  let firstAt = null;
  const ticker = setInterval(() => {
    if (firstAt === null) meta.textContent = `思考中… ${((performance.now() - startedAt) / 1000).toFixed(1)}s`;
  }, 100);
  sending = true;
  sendBtn.disabled = true;
  let acc = '';
  try {
    const reader = await openChatStream({
      messages: messages.slice(-MAX_MESSAGES).map(m => ({ role: m.role, content: m.content })),
    });
    const decoder = new TextDecoder();
    let buf = '';
    let finished = false;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, idx).trim();
        buf = buf.slice(idx + 1);
        if (!line) continue;
        let evt;
        try { evt = JSON.parse(line); } catch { throw new RequestError('invalid_response'); }
        if (typeof evt.delta === 'string' && evt.delta) {
          if (firstAt === null) {
            firstAt = performance.now();
            bubble.classList.remove('pending');
          }
          acc += evt.delta;
          bubble.innerHTML = marked.parse(escapeHtml(acc));
          bubble.appendChild(meta);
          meta.textContent = `思考耗时 ${((firstAt - startedAt) / 1000).toFixed(1)} 秒`;
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (typeof evt.error === 'string') {
          throw new RequestError(evt.error);
        } else if (evt.done) {
          finished = true;
        }
      }
    }
    if (!finished || !acc) throw new RequestError('invalid_response');
    const seconds = Math.round((firstAt - startedAt) / 100) / 10;
    const total = Math.round((performance.now() - startedAt) / 100) / 10;
    messages.push({ role: 'assistant', content: acc, seconds, total });
    messages = messages.slice(-MAX_MESSAGES);
    saveHistory();
    renderMessages();
  } catch (e) {
    messages.pop(); // 失败回滚：撤掉落单的user消息，保持配对
    renderMessages();
    appendNotice(errorText(e), 'error');
  } finally {
    clearInterval(ticker);
    sending = false;
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

formEl.addEventListener('submit', ev => {
  ev.preventDefault();
  const text = inputEl.value.trim();
  if (!text || sending) return;
  inputEl.value = '';
  inputEl.style.height = 'auto';
  send(text);
});

inputEl.addEventListener('keydown', ev => {
  if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
    ev.preventDefault();
    formEl.requestSubmit();
  }
});
inputEl.addEventListener('input', () => {
  inputEl.style.height = 'auto';
  inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + 'px';
});

document.getElementById('clear-history').addEventListener('click', () => {
  if (sending || messages.length === 0) return;
  if (!confirm('清空本机保存的对话历史？')) return;
  messages = [];
  saveHistory();
  renderMessages();
});

// ── 赛季数据面板 ──
let wecData = null;

const SEASON_KEY = 'wec-bot-season';
const seasonSelect = document.getElementById('season-select');

const FLAG_CODES = { QAT: 'qa', ITA: 'it', BEL: 'be', FRA: 'fr', BRA: 'br', USA: 'us', JPN: 'jp', BHR: 'bh' };

const CATEGORY_LABELS = {
  hypercar_manufacturers: 'Hypercar 制造商',
  hypercar_teams: 'Hypercar 车队世界杯',
  hypercar_drivers: 'Hypercar 车手',
  lmgt3_teams: 'LMGT3 车队',
  lmgt3_drivers: 'LMGT3 车手',
};

function renderCalendar() {
  const el = document.getElementById('tab-calendar');
  if (!wecData?.calendar?.length) {
    el.innerHTML = `<div class="state-note">${wecData?.season ?? ''} 赛季赛历尚未收录</div>`;
    return;
  }
  const rows = wecData.calendar.map(r => {
    const code = FLAG_CODES[r.country];
    const flag = code
      ? `<img class="flag" src="assets/flags/${code}.svg" alt="${escapeHtml(r.country)}" loading="lazy">`
      : '';
    return `
    <tr>
      <td class="round">R${r.round}</td>
      <td><span class="race-line">${flag}${escapeHtml(r.name)}</span><span class="sub-line">${escapeHtml(r.circuit)}</span></td>
      <td class="num">${escapeHtml(r.format)}<span class="sub-line">${escapeHtml(r.month)}</span></td>
    </tr>`;
  }).join('');
  el.innerHTML = `<table class="data-table"><thead><tr><th>轮次</th><th>赛事</th><th style="text-align:right">赛制</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderStandings() {
  const el = document.getElementById('standings-body');
  const cat = document.getElementById('category-select').value;
  const list = wecData?.standings?.[cat];
  if (!list?.length) {
    el.innerHTML = '<div class="state-note">该类别暂无积分数据</div>';
    return;
  }
  const rows = list.map(s => {
    const who = s.drivers?.length ? s.drivers.join(' / ') : s.entity;
    const car = s.car_number ? ` <span class="round">#${escapeHtml(s.car_number)}</span>` : '';
    const team = s.team ? `<span class="sub-line">${escapeHtml(s.team)}</span>` : '';
    return `<tr><td class="round">${s.pos}</td><td>${escapeHtml(who)}${car}${team}</td><td class="num">${s.points}</td></tr>`;
  }).join('');
  el.innerHTML = `<table class="data-table"><thead><tr><th>名次</th><th>${CATEGORY_LABELS[cat]}</th><th style="text-align:right">积分</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function syncSeasonOptions(seasons, current) {
  seasonSelect.innerHTML = seasons.map(s => `<option value="${s}">${s} 赛季</option>`).join('');
  seasonSelect.value = String(current);
}

// 类别选项随赛季变化（如 2026 官方未发布 Hypercar 车队世界杯榜）
function syncCategoryOptions() {
  const sel = document.getElementById('category-select');
  const cats = Object.keys(CATEGORY_LABELS).filter(c => wecData?.standings?.[c]?.length);
  const prev = sel.value;
  sel.innerHTML = cats.map(c => `<option value="${c}">${CATEGORY_LABELS[c]}</option>`).join('');
  if (cats.includes(prev)) sel.value = prev;
}

async function loadWecData(season) {
  const calEl = document.getElementById('tab-calendar');
  const stEl = document.getElementById('standings-body');
  calEl.innerHTML = '<div class="state-note">加载中…</div>';
  stEl.innerHTML = '<div class="state-note">加载中…</div>';
  try {
    const query = season ? `?season=${encodeURIComponent(season)}` : '';
    const data = await requestBackend(`/api/wec${query}`);
    if (!data || typeof data !== 'object' || !Array.isArray(data.calendar) || !Array.isArray(data.seasons)) throw new RequestError('invalid_response');
    wecData = data;
    syncSeasonOptions(data.seasons, data.season);
    syncCategoryOptions();
    if (data.season) {
      localStorage.setItem(SEASON_KEY, String(data.season));
      document.getElementById('source-link').href = `https://www.fiawec.com/en/season/${data.season}`;
    }
    renderCalendar();
    renderStandings();
  } catch (e) {
    const html = `<div class="state-note error">${errorText(e)}<button class="ghost-btn retry-btn" type="button" onclick="loadWecData(document.getElementById('season-select').value)">重试</button></div>`;
    calEl.innerHTML = html;
    stEl.innerHTML = html;
  }
}

document.querySelectorAll('.tab').forEach(tab => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach(t => {
      t.classList.toggle('active', t === tab);
      t.setAttribute('aria-selected', String(t === tab));
    });
    document.getElementById('tab-calendar').hidden = tab.dataset.tab !== 'calendar';
    document.getElementById('tab-standings').hidden = tab.dataset.tab !== 'standings';
  });
});
document.getElementById('category-select').addEventListener('change', renderStandings);
seasonSelect.addEventListener('change', () => loadWecData(seasonSelect.value));

// ── 页面背景（官网素材，选择保存在本机） ──
const BG_KEY = 'wec-bot-bg';
const BG_IMAGES = {
  hero: 'assets/bg-hero.webp',
  lmgt3: 'assets/bg-lmgt3.webp',
  track: 'assets/bg-track.webp',
};
const bgSelect = document.getElementById('bg-select');
function applyBackground(id) {
  const url = BG_IMAGES[id];
  document.body.classList.toggle('bg-image', Boolean(url));
  if (url) document.body.style.setProperty('--bg-url', `url("${url}")`);
  else document.body.style.removeProperty('--bg-url');
  localStorage.setItem(BG_KEY, id);
}
bgSelect.addEventListener('change', () => applyBackground(bgSelect.value));
const savedBg = localStorage.getItem(BG_KEY);
if (savedBg === 'solid' || BG_IMAGES[savedBg]) bgSelect.value = savedBg;
applyBackground(bgSelect.value);

renderMessages();
const savedSeason = localStorage.getItem(SEASON_KEY);
loadWecData(savedSeason && /^\d{4}$/.test(savedSeason) ? savedSeason : undefined);