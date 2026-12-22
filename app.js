// Curiozera: no PC (localhost) fala com o server.py; no celular (GitHub Pages) lê e grava o Gist.
const NO_PC = ['localhost', '127.0.0.1'].includes(location.hostname);
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const S = { aba: 'hoje', estado: null, erro: null };
const K = { push: 'curiozera:push', cache: 'curiozera:estado' };
const lerJSON = (k, p) => { try { return JSON.parse(localStorage.getItem(k)) ?? p; } catch { return p; } };
const gravarJSON = (k, v) => localStorage.setItem(k, JSON.stringify(v));

const STATUS = {
  gerando: '⚙️ Gerando o vídeo…', subindo: '⬆️ Publicando o vídeo…', trocando: '🔄 Gerando outra curiosidade…',
  aguardando: '🟡 Esperando sua aprovação', aprovado: '✅ Aprovado: posta às 12:00', postando: '📤 Postando…',
  postado: '🎉 Postado', pulado: '⏭️ Pulado', erro: '⚠️ Erro ao gerar', erro_post: '⚠️ Erro ao postar',
  sem_pauta: '📭 A pauta acabou',
};

function toast(msg) {
  const t = $('#toast'); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 3500);
}
async function api(caminho, { method = 'GET', body } = {}) {
  const r = await fetch(`/api/${caminho}`, { method: body ? 'POST' : method, cache: 'no-store',
    headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined });
  return r.json();
}
function dataBR(iso) { const [a, m, d] = iso.split('-'); return `${d}/${m}`; }

// ---------------------------------------------------------------- dados
async function carregar() {
  try {
    if (NO_PC) S.estado = await api('estado');
    else if (Sync.enabled()) {
      const { 'curiozera.json': e } = await Sync.ler({ 'curiozera.json': null });
      if (e && e.dias) { S.estado = e; gravarJSON(K.cache, e); }
    }
    S.erro = null;
  } catch (err) { S.erro = err.message; }
  desenhar();
}

async function decidir(data, acao) {
  const textos = { aprovar: 'Aprovado! Vai para o Instagram às 12:00', pular: 'Pulado: hoje não posta',
    trocar: 'Gerando outra curiosidade (uns 2 min)…', tentar: 'Tentando de novo…' };
  try {
    if (NO_PC) await api('acao', { body: { data, acao } });
    else await Sync.decidir(data, acao);
    // mostra na hora; o PC confirma em até 30 s
    const d = S.estado?.dias?.find((x) => x.data === data);
    if (d) d.status = { aprovar: 'aprovado', pular: 'pulado', trocar: 'trocando', tentar: 'trocando' }[acao];
    toast(textos[acao]);
    desenhar();
  } catch (err) { toast(`Não deu: ${err.message}`); }
}

// ---------------------------------------------------------------- telas
function cardDia(d, grande) {
  const src = (NO_PC && d.video_local) || (!d.video_apagado && d.video);
  const podeVer = src && !['gerando', 'subindo', 'trocando'].includes(d.status);
  const botoes = [];
  if (d.status === 'aguardando') {
    botoes.push(`<button class="btn sim" data-acao="aprovar">✅ Aprovar (posta às ${esc(S.estado?.horarios?.postar || '12:00')})</button>`);
    botoes.push(`<div class="linha2"><button class="btn" data-acao="trocar">🔄 Trocar</button><button class="btn perigo" data-acao="pular">⏭️ Pular</button></div>`);
  } else if (d.status === 'aprovado') {
    botoes.push(`<div class="linha2"><button class="btn" data-acao="trocar">🔄 Trocar</button><button class="btn perigo" data-acao="pular">⏭️ Cancelar</button></div>`);
  } else if (d.status === 'erro' || d.status === 'sem_pauta') {
    botoes.push(`<button class="btn amarelo" data-acao="tentar">🔁 Tentar de novo</button>`);
  } else if (d.status === 'erro_post') {
    botoes.push(`<button class="btn amarelo" data-acao="aprovar">🔁 Tentar postar de novo</button>`);
  } else if (d.status === 'pulado') {
    botoes.push(`<button class="btn" data-acao="trocar">🔄 Gerar outra</button>`);
  }
  return `<div class="card" data-data="${esc(d.data)}">
    <span class="selo ${esc(d.status)}">${esc(STATUS[d.status] || d.status)}</span>
    ${d.numero ? `<span class="muted"> · #${esc(d.numero)} · ${dataBR(d.data)}</span>` : ''}
    ${d.gancho ? `<div class="gancho">${esc(d.gancho)}</div>` : ''}
    ${podeVer && grande ? `<video src="${esc(src)}" controls playsinline preload="metadata"></video>` : ''}
    ${d.erro && d.status?.startsWith('erro') ? `<p class="muted">Erro: ${esc(d.erro)}</p>` : ''}
    ${d.link ? `<p><a href="${esc(d.link)}" target="_blank" rel="noopener">Ver no Instagram ↗</a></p>` : ''}
    <div class="botoes">${botoes.join('')}</div>
    ${grande ? blocoRedes(d) : ''}
    ${d.legenda && grande ? `<details><summary>Legenda do post</summary><pre>${esc(d.legenda)}</pre></details>` : ''}
  </div>`;
}

// ---------------------------------------------------------------- YouTube e TikTok (robô no Firefox do PC)
const REDES = { youtube: 'YouTube', tiktok: 'TikTok' };
const ST_REDE = { postando: '📤 enviando…', postado: '🎉 postado', esperando: '⏳ esperando o Firefox do checkpointfatos fechar',
  conferir: '🔎 confira se saiu', erro: '⚠️ não postou' };
const pronto = (d) => ['aguardando', 'aprovado', 'postando', 'postado', 'erro_post', 'pulado'].includes(d.status);

function blocoRedes(d) {
  if (!pronto(d)) return '';
  const linhas = Object.entries(REDES).map(([r, nome]) => {
    const x = d.redes?.[r] || {};
    const estado = ST_REDE[x.status] || (S.estado?.robo?.includes(r) ? 'sai sozinho depois de aprovado' : 'manual');
    const cab = `<b>${nome}</b> <span class="muted">· ${esc(estado)}</span>${x.link ? ` · <a href="${esc(x.link)}" target="_blank" rel="noopener">abrir ↗</a>` : ''}
      ${x.erro ? `<p class="muted">${esc(x.erro)}</p>` : ''}`;
    if (!NO_PC || !d.video_local) return `<div class="rede">${cab}</div>`;
    const t = d.textos?.[r] || {};
    const op = (v, n) => `<option value="${v}" ${t.privacidade === v ? 'selected' : ''}>${n}</option>`;
    const ocupado = ['postando', 'postado'].includes(x.status);
    return `<div class="rede" data-rede="${r}">${cab}
      ${x.status === 'conferir' ? '<div class="linha2"><button class="btn sim" data-rd="saiu">Saiu, sim</button><button class="btn" data-rd="naosaiu">Não saiu</button></div>' : ''}
      ${ocupado ? '' : `<details><summary>Título, descrição e postar agora</summary>
        ${r === 'youtube' ? `<label>Título (até 100)</label><input data-c="titulo" maxlength="100" value="${esc(t.titulo)}">` : ''}
        <label>${r === 'youtube' ? 'Descrição' : 'Legenda'}</label><textarea data-c="descricao" rows="9">${esc(t.descricao)}</textarea>
        ${r === 'youtube' ? `<label>Visibilidade</label><select data-c="privacidade">${op('publico', 'Público')}${op('nao_listado', 'Não listado')}${op('privado', 'Privado')}</select>` : ''}
        <div class="botoes"><button class="btn" data-rd="textos">💾 Salvar textos</button>
        <div class="linha2"><button class="btn" data-rd="ensaio">🧪 Ensaio (não publica)</button><button class="btn sim" data-rd="postar">📤 Postar agora</button></div></div></details>`}
    </div>`;
  }).join('');
  return `<div class="redes">${linhas}</div>`;
}

async function acaoRede(botao) {
  const caixa = botao.closest('[data-rede]'), rede = caixa.dataset.rede;
  const data = botao.closest('[data-data]')?.dataset.data, qual = botao.dataset.rd, nome = REDES[rede];
  const campo = (c) => caixa.querySelector(`[data-c="${c}"]`)?.value;
  const body = { rede, data };
  if (['textos', 'ensaio', 'postar'].includes(qual)) body.textos = { titulo: campo('titulo'), descricao: campo('descricao'), privacidade: campo('privacidade') };
  if (qual === 'postar' && !confirm(`Publicar este vídeo agora no ${nome}?`)) return;
  if (qual === 'naosaiu' && !confirm(`Conferiu no ${nome} e o vídeo não está lá?`)) return;
  if (qual === 'ligar') body.ligar = !S.estado.config.robo[rede];
  if (['saiu', 'naosaiu'].includes(qual)) body.postado = qual === 'saiu';
  const caminho = ['saiu', 'naosaiu'].includes(qual) ? 'marcar' : qual;
  if (['ensaio', 'conferir'].includes(qual)) toast(qual === 'ensaio' ? 'Ensaiando… pode levar alguns minutos' : 'Conferindo a conta…');
  botao.disabled = true;
  try {
    const r = await api(`rede/${caminho}`, { body });
    toast(!r.ok ? r.erro : { textos: 'Textos salvos', ensaio: `Ensaio ok na conta ${r.conta}. Nada foi publicado`, postar: `Enviando para o ${nome}…`,
      conferir: `✅ ${nome}: ${r.conta}`, ligar: body.ligar ? `${nome} ligado` : `${nome} desligado`, marcar: 'Anotado' }[caminho]);
  } catch (err) { toast(`Não deu: ${err.message}`); }
  botao.disabled = false;
  document.activeElement?.blur();
  carregar();
}

function telaHoje() {
  const e = S.estado;
  if (!NO_PC && !Sync.enabled()) return `<div class="card"><h2>Conecte ao PC</h2><p class="muted">No PC: Curiozera → Ajustes → <b>Mostrar QR code</b>. Aqui: Ajustes → <b>Ler QR do PC</b>.</p></div>`;
  if (!e) return `<div class="card"><p class="muted">${S.erro ? 'Erro: ' + esc(S.erro) : 'Carregando…'}</p></div>`;
  const d = e.dias.find((x) => x.data === e.hoje);
  // vídeos dos próximos dias (gerados na véspera) também aparecem aqui, para aprovar
  const futuros = e.dias.filter((x) => x.data > e.hoje).sort((x, y) => x.data.localeCompare(y.data))
    .map((x) => `<h3 class="rotulo">${diaNome(x.data, e.hoje)}</h3>` + cardDia(x, true)).join('');
  const rotHoje = futuros ? '<h3 class="rotulo">Hoje</h3>' : '';
  const aviso = e.restantes <= 5 ? `<div class="card"><b>📭 Só ${e.restantes} curiosidades na fila.</b><p class="muted">Peça ao Claude a pauta do próximo mês.</p></div>` : '';
  if (!d) return `${aviso}${futuros}<div class="card"><h2>Hoje</h2><p class="muted">O vídeo é gerado na véspera, às ${esc(e.horarios.vespera || "21:00")} (reserva às ${esc(e.horarios.gerar)}, com o PC ligado). Você recebe uma notificação para aprovar.</p><p class="muted">${e.restantes} curiosidades na fila.</p>
    ${NO_PC ? '<div class="botoes"><button class="btn amarelo" id="gerarAgora">⚙️ Gerar o de hoje agora</button></div>' : ''}</div>`;
  return aviso + futuros + rotHoje + cardDia(d, true);
}

function diaNome(iso, hojeIso) {
  const um = 86400000, dif = Math.round((new Date(iso + 'T12:00') - new Date(hojeIso + 'T12:00')) / um);
  return dif === 1 ? `Amanhã · ${dataBR(iso)}` : dataBR(iso);
}

function telaDia() {
  const d = S.estado?.dias?.find((x) => x.data === S.dia);
  if (!d) { S.aba = 'historico'; return telaHistorico(); }
  return `<button class="btn" id="voltar">← Voltar</button>` + cardDia(d, true);
}

function telaHistorico() {
  const e = S.estado;
  if (!e) return telaHoje();
  return `<div class="card"><h2>Últimos dias</h2>${e.dias.length ? e.dias.map((d) => `<div class="item" data-abrir="${esc(d.data)}" style="cursor:pointer"><div class="d">${dataBR(d.data)}</div><div class="t"><b>${esc(d.gancho || '—')}</b><br><span class="muted">${esc(STATUS[d.status] || d.status)} · toque para abrir</span>${d.link ? ` · <a href="${esc(d.link)}" target="_blank" rel="noopener">abrir</a>` : ''}</div></div>`).join('') : '<p class="muted">Nada ainda.</p>'}
    <p class="muted" style="margin-top:10px">${e.restantes} curiosidades na fila.</p></div>`;
}

function telaProximos() {
  const e = S.estado;
  if (!e) return telaHoje();
  const l = e.proximos || [];
  return `<div class="card"><h2>Próximos fatos</h2><p class="muted">Toque num fato para ler o roteiro. Cada vídeo é gerado na véspera, às ${esc(e.horarios.vespera || '21:00')}.</p>
    ${l.length ? l.map((p) => `<details class="item prox"><summary><span class="d">${dataBR(p.data)}</span> <b>#${p.numero} · ${esc(p.gancho)}</b></summary>
      <ol>${p.falas.map((f) => `<li>${esc(f)}</li>`).join('')}</ol>${p.fonte ? `<p class="muted">Fonte: ${esc(p.fonte)}</p>` : ''}</details>`).join('') : '<p class="muted">A fila acabou.</p>'}
    <p class="muted" style="margin-top:10px">${e.restantes} curiosidades na fila.</p></div>`;
}

function blocoPush() {
  const reg = lerJSON(K.push, null);
  return `<div class="card"><h2>🔔 Notificações ${NO_PC ? 'neste PC' : 'neste celular'}</h2>
    <p class="muted">${reg ? 'Ativadas.' : 'Desativadas.'} Chega um aviso quando o vídeo do dia fica pronto, com o botão Aprovar.</p>
    <div class="botoes"><button class="btn amarelo" id="ativarPush">${reg ? 'Reativar' : 'Ativar notificações'}</button>
    ${reg ? '<button class="btn" id="testePush">Enviar teste</button>' : ''}</div></div>`;
}

function telaAjustes() {
  if (!NO_PC) {
    const ok = Sync.enabled();
    return `<div class="card"><h2>📷 Conectar ao PC</h2>
      <p class="muted">${ok ? `✅ Conectado (Gist ${esc(Sync.config().gistId.slice(0, 8))}…)` : 'No PC: Curiozera → Ajustes → <b>Mostrar QR code</b>.'}</p>
      <div class="botoes"><button class="btn ${ok ? '' : 'amarelo'}" id="lerQr">📷 Ler QR do PC</button></div>
      <div id="leitorQr" class="leitor" hidden><video id="videoQr" playsinline muted></video><button class="btn" id="pararQr">Cancelar</button></div>
      <label>Ou cole o link de configuração</label><input id="linkConfig" placeholder="https://…#config=…"></div>
      ${ok ? blocoPush() : ''}
      <div class="card"><p class="muted">Instale: Chrome ⋮ → Instalar app (iPhone: Compartilhar → Adicionar à Tela de Início e abra pelo ícone). Versão ${CZ_VERSAO}.</p></div>`;
  }
  const c = S.estado?.config || {};
  return `<div class="card"><h2>1. GitHub</h2>
      <p class="muted">${c.github ? '✅ Conectado' : 'Crie um token (validade "No expiration") e cole aqui:'} <a href="https://github.com/settings/tokens/new?scopes=gist,public_repo&description=Curiozera" target="_blank" rel="noopener">criar token</a></p>
      <input id="tokenGh" placeholder="ghp_…" autocomplete="off"><div class="botoes"><button class="btn amarelo" id="salvarGh">Conectar GitHub</button></div></div>
    <div class="card"><h2>2. Instagram</h2>
      <p class="muted">${c.instagram ? `✅ @${esc(c.instagram)}` : 'developers.facebook.com → seu app → Configuração da API com login do Instagram → Gerar token da @checkpointfatos → cole aqui:'}</p>
      <input id="tokenIg" placeholder="IGAA…" autocomplete="off"><div class="botoes"><button class="btn amarelo" id="salvarIg">Conectar Instagram</button></div></div>
    <div class="card"><h2>YouTube e TikTok</h2>
      <p class="muted">O robô abre o Firefox do perfil <b>checkpointfatos</b> minimizado, posta e fecha. Faça o login nesse perfil e deixe a janela dele fechada na hora de postar. Ligado: o vídeo que você aprovar sai sozinho às ${esc(S.estado?.horarios?.postar)}.</p>
      ${Object.entries(REDES).map(([r, nome]) => `<div class="rede" data-rede="${r}"><b>${nome}</b> <span class="muted">· ${c.robo?.[r] ? '✅ ligado' : 'desligado'}</span>
        <div class="linha2"><button class="btn" data-rd="conferir">Conferir conta</button><button class="btn ${c.robo?.[r] ? 'perigo' : 'sim'}" data-rd="ligar">${c.robo?.[r] ? 'Desligar' : 'Ligar'}</button></div></div>`).join('')}</div>
    <div class="card"><h2>3. Celular</h2>
      <p class="muted">Abra no celular, leia este QR e ative as notificações.</p>
      <div class="botoes"><button class="btn amarelo" id="qr" ${c.gist ? '' : 'disabled'}>Mostrar QR code</button></div>
      <div id="qrCodigo" class="qr" hidden></div>
      <p class="muted" style="margin-top:10px"><b>Aparelhos (${(c.aparelhos || []).length}):</b><br>${(c.aparelhos || []).map(esc).join('<br>') || 'nenhum'}</p></div>
    ${blocoPush()}
    <div class="card"><h2>Automação</h2>
      <p class="muted">Gera às ${esc(S.estado?.horarios?.gerar)}, lembra às 11:30 e posta às ${esc(S.estado?.horarios?.postar)} se você aprovar. O PC precisa estar ligado.</p>
      <div class="botoes"><button class="btn ${c.ativo ? 'perigo' : 'sim'}" id="ativo">${c.ativo ? '⏸️ Pausar a automação' : '▶️ Ligar a automação'}</button></div>
      <p class="muted" style="margin-top:8px">Push: ${c.push ? 'pronto' : '⚠️ falta push_vapid.pem ou .vendor'}</p></div>`;
}

function desenhar() {
  document.querySelectorAll('.abas button').forEach((b) => b.classList.toggle('ativa', b.dataset.aba === S.aba));
  const app = $('#app');
  // não apaga o que está sendo digitado nem fecha o formulário aberto (a tela se atualiza sozinha)
  if (app.contains(document.activeElement) && document.activeElement.matches('input,textarea,select')) return;
  const abertos = [...app.querySelectorAll('.rede details[open]')].map((x) => x.closest('[data-data]').dataset.data + x.closest('[data-rede]').dataset.rede);
  const videoTocando = app.querySelector('video:not([paused])');
  if ((S.aba === 'hoje' || S.aba === 'dia') && videoTocando && !videoTocando.paused) return; // não interrompe o vídeo
  app.innerHTML = S.aba === 'hoje' ? telaHoje() : S.aba === 'historico' ? telaHistorico() : S.aba === 'proximos' ? telaProximos() : S.aba === 'dia' ? telaDia() : telaAjustes();
  app.querySelectorAll('[data-abrir]').forEach((el) => {
    el.onclick = (ev) => { if (ev.target.closest('a')) return; S.aba = 'dia'; S.dia = el.dataset.abrir; desenhar(); };
  });
  app.querySelectorAll('.rede details').forEach((x) => {
    x.open = abertos.includes(x.closest('[data-data]').dataset.data + x.closest('[data-rede]').dataset.rede);
  });
  app.querySelectorAll('[data-rd]').forEach((b) => { b.onclick = () => acaoRede(b); });
  app.querySelectorAll('[data-acao]').forEach((b) => {
    b.onclick = () => {
      const data = b.closest('[data-data]').dataset.data;
      if (b.dataset.acao === 'pular' && !confirm('Não postar nada nesse dia?')) return;
      decidir(data, b.dataset.acao);
    };
  });
  const on = (id, fn) => { const el = $(id); if (el) el.onclick = fn; };
  on('#gerarAgora', async () => { const r = await api('gerar-agora', { body: {} }); toast(r.ok ? 'Gerando… (uns 2 min)' : r.erro); carregar(); });
  on('#salvarGh', async () => { const r = await api('github', { body: { token: $('#tokenGh').value } }); toast(r.ok ? (r.repo ? 'GitHub conectado' : 'Conectado, mas o repositório curiozera não existe ainda') : r.erro); carregar(); });
  on('#salvarIg', async () => { const r = await api('instagram', { body: { token: $('#tokenIg').value } }); toast(r.ok ? `Instagram @${r.usuario} conectado` : r.erro); carregar(); });
  on('#ativo', async () => { await api('ativo', { body: { ativo: !S.estado.config.ativo } }); carregar(); });
  on('#voltar', () => { S.aba = 'historico'; desenhar(); });
  on('#qr', mostrarQr);
  on('#ativarPush', ativarPush);
  on('#testePush', testarPush);
  on('#lerQr', lerQr);
  on('#pararQr', pararLeitorQr);
  const link = $('#linkConfig');
  if (link) link.onchange = () => { if (aplicarLinkConfig(link.value)) { S.aba = 'hoje'; carregar(); } };
}

document.querySelectorAll('.abas button').forEach((b) => { b.onclick = () => { S.aba = b.dataset.aba; desenhar(); }; });

// ---------------------------------------------------------------- notificações
function chaveParaBytes(b64url) {
  const bin = atob(b64url.replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}
function descreverAparelho() {
  const ua = navigator.userAgent;
  const tipo = /iPhone|iPad/.test(ua) ? 'iPhone' : /Android/.test(ua) ? 'Android' : 'Computador';
  return `${tipo} (ativado em ${new Date().toLocaleDateString('pt-BR')})`;
}
async function ativarPush() {
  if (!('serviceWorker' in navigator && 'PushManager' in window)) return toast('Este navegador não aceita notificações (no iPhone, abra pelo ícone da Tela de Início)');
  if (!NO_PC && !Sync.enabled()) return toast('Conecte ao PC primeiro');
  if (await Notification.requestPermission() !== 'granted') return toast('Sem permissão para notificar');
  try {
    const reg = await navigator.serviceWorker.register('sw.js');
    await navigator.serviceWorker.ready;
    const anterior = lerJSON(K.push, null);
    const atual = await reg.pushManager.getSubscription();
    const velhos = [anterior?.endpoint, atual?.endpoint].filter(Boolean);
    await atual?.unsubscribe().catch(() => {});
    const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: chaveParaBytes(CZ_CONFIG.pushChavePublica) });
    const { endpoint, keys } = sub.toJSON();
    const registro = { endpoint, keys, aparelho: descreverAparelho(), criadoEm: Date.now(), testeEm: Date.now() };
    if (NO_PC) {
      await api('push-pc', { body: { endpoint, keys, remover: velhos } });
      await api('push-teste', { body: {} });
      toast('Notificações ativadas no PC');
    } else {
      await Sync.atualizarInscricao(endpoint, registro, velhos);
      toast('Ativadas: um teste chega em até 30 s (PC ligado)');
    }
    gravarJSON(K.push, registro);
  } catch (err) { toast(`Não foi possível ativar: ${err.message}`); }
  desenhar();
}
async function testarPush() {
  const registro = lerJSON(K.push, null);
  if (!registro) return;
  try {
    if (NO_PC) { const r = await api('push-teste', { body: {} }); toast(r.ok ? 'Teste enviado' : 'Não enviou (veja server.log)'); return; }
    await Sync.atualizarInscricao(registro.endpoint, { ...registro, testeEm: Date.now() });
    toast('Teste pedido: chega em até 30 s (PC ligado)');
  } catch (err) { toast(`Não deu: ${err.message}`); }
}

// ---------------------------------------------------------------- QR
function carregarScript(src) {
  return new Promise((ok, falha) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = falha; document.head.appendChild(s); });
}
function deBase64url(t) { return atob(t.replace(/-/g, '+').replace(/_/g, '/')); }
function aplicarLinkConfig(texto) {
  const m = String(texto || '').match(/#config=([\w%-]+)/);
  if (!m) return false;
  try {
    const { token, gistId } = JSON.parse(deBase64url(decodeURIComponent(m[1])));
    if (!token || !gistId) throw new Error();
    Sync.setConfig({ token, gistId });
    toast('Conectado ao PC');
    return true;
  } catch { toast('Link de configuração inválido'); return false; }
}
let qrScript;
async function mostrarQr() {
  const caixa = $('#qrCodigo');
  if (!caixa.hidden) { caixa.hidden = true; caixa.innerHTML = ''; return; }
  const r = await api('celular');
  if (!r.url) return toast(r.erro || 'Conecte o GitHub primeiro');
  try {
    qrScript ??= carregarScript('https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js');
    await qrScript;
  } catch { qrScript = null; return toast('Não carregou o gerador de QR'); }
  caixa.innerHTML = '';
  new QRCode(caixa, { text: r.url, width: 240, height: 240, correctLevel: QRCode.CorrectLevel.L });
  caixa.hidden = false;
}
let fluxoQr, jsQrScript;
function pararLeitorQr() {
  fluxoQr?.getTracks().forEach((t) => t.stop()); fluxoQr = null;
  const box = $('#leitorQr'); if (box) box.hidden = true;
}
async function lerQr() {
  const video = $('#videoQr');
  try { fluxoQr = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } }); } catch { return toast('Sem acesso à câmera: cole o link'); }
  video.srcObject = fluxoQr; await video.play(); $('#leitorQr').hidden = false;
  let detectar;
  if ('BarcodeDetector' in window) {
    const det = new BarcodeDetector({ formats: ['qr_code'] });
    detectar = async () => (await det.detect(video))[0]?.rawValue;
  } else {
    try { jsQrScript ??= carregarScript('https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js'); await jsQrScript; } catch { pararLeitorQr(); return toast('Leitor de QR não carregou: cole o link'); }
    const canvas = document.createElement('canvas'); const ctx = canvas.getContext('2d', { willReadFrequently: true });
    detectar = async () => { canvas.width = video.videoWidth; canvas.height = video.videoHeight; ctx.drawImage(video, 0, 0);
      return jsQR(ctx.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height)?.data; };
  }
  const laço = async () => {
    if (!fluxoQr) return;
    const texto = await detectar().catch(() => null);
    if (texto?.includes('#config=')) { pararLeitorQr(); if (aplicarLinkConfig(texto)) { S.aba = 'hoje'; carregar(); } return; }
    requestAnimationFrame(laço);
  };
  laço();
}

// ---------------------------------------------------------------- início
if (location.hash.startsWith('#config=')) {
  const h = location.hash; history.replaceState(null, '', location.pathname + location.search); aplicarLinkConfig(h);
}
if (!NO_PC) S.estado = lerJSON(K.cache, null);
if (Sync.enabled()) Sync.setConfig(Sync.config()); // garante a cópia para o service worker
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('sw.js').catch(() => {});
  navigator.serviceWorker.addEventListener('message', (e) => { if (e.data?.tipo === 'push') carregar(); });
}
desenhar();
carregar();
setInterval(() => { if (!document.hidden) carregar(); }, 30000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) carregar(); });
