// WEC 数据站业务路由。数据源：随函数打包的 wec_data.mjs（由服务器 MySQL 导出），不再依赖云端数据库。
import { DATA } from './wec_data.mjs';

const SEASONS = Object.keys(DATA).map(Number).sort((a, b) => b - a);

export function application({ BackendError, getSecret }) {
  const fail = (code, status) => { throw new BackendError(code, status); };

  async function input(request, limit = 32768) {
    if (!request.headers.get('content-type')?.startsWith('application/json')) fail('invalid_input', 400);
    const reader = request.body?.getReader(); if (!reader) fail('invalid_input', 400);
    let size = 0; const chunks = [];
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        size += value.length;
        if (size > limit) { await reader.cancel(); fail('payload_too_large', 413); }
        chunks.push(value);
      }
    } finally { reader.releaseLock(); }
    const bytes = new Uint8Array(size); let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
    try { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)); }
    catch { fail('invalid_input', 400); }
  }

  const PERSONA = `你是「WEC 数据站」，FIA 世界耐力锦标赛（WEC）的专业数据助手，核心专长是 Hypercar 与 LMGT3 组别。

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
- 先给结论再给依据；数据对比用 Markdown 表格，策略解释用短列表
- 默认中文，术语保留原文（如 BoP、undercut）并在首次出现时附一句中文解释
- 简单问答控制在200字内，数据分析可展开但不堆砌

# 边界
- 不提供博彩、投注建议
- 非赛车问题简短说明你专注 WEC 数据，可引导回相关话题`;

  function chatMessages(body) {
    const msgs = body?.messages;
    if (!Array.isArray(msgs) || msgs.length < 1 || msgs.length > 20) fail('invalid_input', 400);
    for (const m of msgs) {
      if (!m || !['user', 'assistant'].includes(m.role)
        || typeof m.content !== 'string' || !m.content.trim() || m.content.length > 4000) fail('invalid_input', 400);
    }
    if (msgs[msgs.length - 1].role !== 'user') fail('invalid_input', 400);
    return msgs;
  }

  function systemPrompt() {
    return `${PERSONA}\n\n# 收录数据（${SEASONS.join(' / ')} 赛季，来源 FIA WEC 官网；calendar 为空表示该赛季赛历尚未收录）\n\`\`\`json\n${JSON.stringify(DATA)}\n\`\`\``;
  }

  async function openDeepSeekStream(messages) {
    const key = getSecret('DEEPSEEK_API_KEY');
    if (!key) fail('service_not_configured', 503);
    let response;
    try {
      response = await fetch('https://api.deepseek.com/chat/completions', {
        method: 'POST',
        headers: { 'content-type': 'application/json', authorization: `Bearer ${key}` },
        body: JSON.stringify({ model: 'deepseek-flash', messages, stream: true }),
        signal: AbortSignal.timeout(120000),
      });
    } catch { fail('upstream_error', 502); }
    if (!response.ok) { await response.body?.cancel(); fail('upstream_error', 502); }
    return response.body;
  }

  // DeepSeek SSE → 逐行 NDJSON（{delta}/{done}/{error}），浏览器按行消费
  function sseToNdjson(upstream) {
    const encoder = new TextEncoder();
    return new ReadableStream({
      async start(controller) {
        const send = obj => controller.enqueue(encoder.encode(JSON.stringify(obj) + '\n'));
        const reader = upstream.getReader();
        const decoder = new TextDecoder();
        let buf = '';
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            let idx;
            while ((idx = buf.indexOf('\n')) >= 0) {
              const line = buf.slice(0, idx).trim();
              buf = buf.slice(idx + 1);
              if (!line.startsWith('data:')) continue;
              const payload = line.slice(5).trim();
              if (payload === '[DONE]') continue;
              let chunk;
              try { chunk = JSON.parse(payload); } catch { continue; }
              const delta = chunk?.choices?.[0]?.delta?.content;
              if (typeof delta === 'string' && delta) send({ delta });
            }
          }
          send({ done: true });
        } catch {
          send({ error: 'upstream_error' });
        } finally {
          reader.releaseLock();
          controller.close();
        }
      },
    });
  }

  return async ctx => {
    const request = ctx.request;
    // 网关会把逻辑名 app 替换为部署的物理函数名，两种前缀都要支持
    const url = new URL(request.url);
    const pathname = url.pathname;
    const match = pathname.match(/^\/(?:functions\/v1\/)?(?:app|app-d[0-9a-f]{32})(\/.*)?$/);
    if (!match) fail('not_found', 404);
    const path = match[1] || '/';

    if (path === '/api/health' && request.method === 'GET') return Response.json({ ok: true });

    if (path === '/api/wec' && request.method === 'GET') {
      const requested = Number(url.searchParams.get('season'));
      const season = SEASONS.includes(requested) ? requested : SEASONS[0];
      if (season === undefined) return Response.json({ seasons: [], season: null, calendar: [], standings: {} });
      return Response.json({ seasons: SEASONS, ...DATA[String(season)] });
    }

    if (path === '/api/chat' && request.method === 'POST') {
      const msgs = chatMessages(await input(request));
      const upstream = await openDeepSeekStream([
        { role: 'system', content: systemPrompt() },
        ...msgs.map(m => ({ role: m.role, content: m.content })),
      ]);
      return new Response(sseToNdjson(upstream), {
        headers: { 'content-type': 'application/x-ndjson; charset=utf-8', 'cache-control': 'no-store' },
      });
    }

    fail('not_found', 404);
  };
}