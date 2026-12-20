// Gist secreto do Curiozera (só o celular usa; no PC o app fala com o server.py).
//   curiozera.json  estado publicado pelo PC (vídeos do dia, status)
//   decisoes.json   aprovar / pular / trocar feitos no celular  { "AAAA-MM-DD": { acao, ts } }
//   push.json       aparelhos inscritos para notificações
// A configuração também vai para o Cache Storage: o service worker usa para aprovar direto da notificação.
const Sync = (() => {
  const CFG_KEY = 'curiozera:sync';
  const API = 'https://api.github.com/gists';

  function config() {
    try { return JSON.parse(localStorage.getItem(CFG_KEY)) || {}; } catch { return {}; }
  }
  async function setConfig(cfg) {
    if (cfg) localStorage.setItem(CFG_KEY, JSON.stringify(cfg));
    else localStorage.removeItem(CFG_KEY);
    try {
      const c = await caches.open('curiozera-config');
      if (cfg) await c.put('config', new Response(JSON.stringify(cfg)));
      else await c.delete('config');
    } catch { /* sem Cache Storage */ }
  }
  function enabled() {
    const c = config();
    return Boolean(c.token && c.gistId);
  }

  async function request(url, { method = 'GET', body } = {}) {
    const { token } = config();
    const res = await fetch(url, {
      method, cache: 'no-store',
      headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}`,
        ...(body ? { 'Content-Type': 'application/json' } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) {
      throw new Error(res.status === 401 ? 'token inválido' : res.status === 404 ? 'Gist não encontrado' : `erro ${res.status}`);
    }
    return res.json();
  }

  async function lerArquivo(gist, nome, padrao) {
    const file = gist.files && gist.files[nome];
    if (!file) return padrao;
    let content = file.content;
    if (file.truncated) content = await (await fetch(file.raw_url, { cache: 'no-store' })).text();
    try { return JSON.parse(content || 'null') ?? padrao; } catch { return padrao; }
  }

  async function ler(nomes) {
    const gist = await request(`${API}/${config().gistId}`);
    const saida = {};
    for (const [nome, padrao] of Object.entries(nomes)) saida[nome] = await lerArquivo(gist, nome, padrao);
    return saida;
  }

  async function gravar(nome, valor) {
    await request(`${API}/${config().gistId}`, {
      method: 'PATCH', body: { files: { [nome]: { content: JSON.stringify(valor, null, 1) } } },
    });
  }

  async function decidir(data, acao) {
    const { 'decisoes.json': dec } = await ler({ 'decisoes.json': {} });
    dec[data] = { acao, ts: Date.now() };
    await gravar('decisoes.json', dec);
  }

  async function atualizarInscricao(endpoint, novo, remover = []) {
    const { 'push.json': lista } = await ler({ 'push.json': [] });
    const fora = new Set([endpoint, ...remover]);
    const resto = (Array.isArray(lista) ? lista : []).filter((r) => r && !fora.has(r.endpoint));
    if (novo) resto.push(novo);
    await gravar('push.json', resto);
  }

  return { config, setConfig, enabled, ler, gravar, decidir, atualizarInscricao };
})();
