// Ocupação de Cabos — interface (JS puro, sem build)
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const vazio = v => v === null || v === undefined || v === '' || (typeof v === 'number' && isNaN(v));
const fmt = (v, d = 1) => vazio(v) || isNaN(Number(v)) ? '–' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = v => vazio(v) ? '–' : fmt(v * 100, 1) + ' %';
const norm = s => String(s ?? '').replace(/\s+/g, '').toUpperCase();
const numOu = (v, padrao = null) => { if (vazio(v) || (typeof v === 'string' && !v.trim())) return padrao; const x = Number(String(v).replace(',', '.')); return isNaN(x) ? padrao : x; };

const APLIC_CABO = ['MT3,6/6', 'MT6/10', 'MT8,7/15', 'MT12/20', 'MT15/25', 'MT20/35', 'MTAL3,6/6', 'MTAL6/10', 'MTAL8,7/15',
  'MTAL12/20', 'MTAL15/25', 'MTAL20/35', 'BT', 'CT', 'CTBL', 'INST(P)', 'INST(T)', 'UTP'];
const APLIC_TRECHO = ['MT', 'BT', 'CT', 'INST', 'C/I', 'F', 'R'];
const CORES_APLIC = { MT: '#c00000', BT: '#e69138', F: '#e69138', CT: '#3d85c6', INST: '#6aa84f', 'C/I': '#8e7cc3', R: '#46bdc6', REDE: '#46bdc6' };

const S = { pid: null, proj: null, res: null, aba: 'painel', selTrecho: null, filtroT: '', filtroStT: '', filtroC: '', filtroStC: '',
  filtroCat: '', viewer: null, viewerUrl: null, sel3d: null, modo3d: 'status', contexto3d: true, destaque: null, vinculos: null };

// ---------------------------------------------------------------- utilidades de UI
function aviso(msg, erro = false, ms = 4000) {
  const el = $('#aviso'); el.textContent = msg; el.className = erro ? 'erro' : ''; el.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => el.hidden = true, ms);
}
function modal(html) { $('#modal-corpo').innerHTML = html; $('#modal').hidden = false; }
function fecharModal() { $('#modal').hidden = true; $('#modal-corpo').innerHTML = ''; }
function chip(s) { const k = s === 'OK' ? 'OK' : s === 'PEND' ? 'PEND' : 'SEM'; return `<span class="st st-${k}">${esc(s || '–')}</span>`; }
// cores de status (mesmas do CSS)
const COR = { ok: '#2E7D4F', pend: '#C62828', sem: '#B9C2BD', suporte: '#8F9A95', destaque: '#8C4A1C',
  sem3d: '#7D8783', suporte3d: '#5F6965' };   // no 3D os neutros são mais escuros para aparecer sobre o fundo zinco
// limite de ocupação = 1 − reserva exigida (a marca tracejada dentro da régua)
function limiteOcup(tipo, ovReserva) {
  const p = S.proj?.premissas || {};
  if (tipo === 'eletroduto') return p.modo === 'corrigido' && vazio(ovReserva) ? null : 1 - (vazio(ovReserva) ? (p.reserva_eletroduto ?? 0.4) : ovReserva);
  return 1 - (vazio(ovReserva) ? (p.reserva_leito ?? 0.2) : ovReserva);
}
// régua de ocupação desenhada como o perfil em U da bandeja
function barra(v, st, lim = limiteOcup('leito')) {
  if (vazio(v)) return '<span class="muted">–</span>';
  const cls = st === 'PEND' ? 'pend' : st === 'OK' ? 'ok' : '';
  const marca = lim > 0 && lim < 1 ? `<b style="left:${lim * 100}%"></b>` : '';
  const tit = `ocupação ${fmt(v * 100, 1)} %` + (marca ? `; limite com reserva ${fmt(lim * 100, 0)} %` : '');
  return `<div class="calha ${cls}" title="${tit}"><div class="perfil${v > 1 ? ' estoura' : ''}"><i style="width:${Math.min(v * 100, 100)}%"></i>${marca}</div><span>${fmt(v * 100, 0)}%</span></div>`;
}
// a régua mostra só a verificação de ocupação (o status geral fica na etiqueta ao lado)
function stOcupacao(rTrecho) {
  const sts = (rTrecho?.unidades || []).map(u => S.res.unidades[u]?.st_ocupacao);
  return sts.includes('PEND') ? 'PEND' : sts.includes('OK') ? 'OK' : '';
}
function carimbo() {
  const el = $('#carimbo'); if (!el) return;
  if (!S.proj) { el.innerHTML = ''; return; }
  const i = S.proj.info || {};
  const c = (rot, v) => `<div><small>${rot}</small><b${v ? '' : ' class="vazio-c"'} title="${esc(v || '')}">${esc(v || '–')}</b></div>`;
  el.innerHTML = c('Projeto', S.proj.nome) + c('Documento', i.documento) + c('Rev.', i.revisao);
}

async function api(metodo, url, corpo, ehForm = false) {
  const op = { method: metodo, headers: {} };
  if (corpo !== undefined) {
    if (ehForm) op.body = corpo; else { op.body = JSON.stringify(corpo); op.headers['Content-Type'] = 'application/json'; }
  }
  const r = await fetch(url, op);
  const txt = await r.text();
  let d; try { d = JSON.parse(txt); } catch { d = { erro: txt.slice(0, 300) }; }
  if (!r.ok) throw new Error(d.erro || r.statusText);
  return d;
}

// ---------------------------------------------------------------- salvar (com atraso)
let tSalvar = null, salvando = null, pendente = false;
function statusSalvar(t) { $('#status-salvar').textContent = t; }
function salvar() { statusSalvar('alterações não salvas…'); clearTimeout(tSalvar); tSalvar = setTimeout(enviar, 500); }
async function enviar() {
  clearTimeout(tSalvar); tSalvar = null;
  if (salvando) { pendente = true; return salvando; }
  const p = S.proj;
  salvando = (async () => {
    try {
      statusSalvar('salvando…');
      const r = await api('PUT', `/api/projetos/${S.pid}`, { nome: p.nome, info: p.info, premissas: p.premissas, catalogo: p.catalogo, trechos: p.trechos, cabos: p.cabos });
      S.res = r.resultados;
      statusSalvar('salvo às ' + new Date().toLocaleTimeString('pt-BR'));
    } catch (e) { statusSalvar('erro ao salvar'); aviso('Erro ao salvar: ' + e.message, true); }
    finally { salvando = null; }
    if (pendente) { pendente = false; await enviar(); } else render();
  })();
  return salvando;
}
async function flush() { if (tSalvar) await enviar(); else if (salvando) await salvando; }

function aplicarEstado(d) { S.pid = d.id; S.proj = d.projeto; S.res = d.resultados; localStorage.setItem('ocup_pid', d.id); }

// ---------------------------------------------------------------- projetos
async function listarProjetos(selecionar) {
  const lst = await api('GET', '/api/projetos');
  const sel = $('#sel-projeto');
  sel.innerHTML = lst.length ? lst.map(p => `<option value="${esc(p.id)}">${esc(p.nome)} — ${p.n_trechos ?? 0} trechos, ${p.n_cabos ?? 0} cabos</option>`).join('')
    : '<option value="">(nenhum projeto)</option>';
  const alvo = selecionar || localStorage.getItem('ocup_pid');
  if (lst.some(p => p.id === alvo)) sel.value = alvo;
  return lst;
}
async function abrirProjeto(pid) {
  if (!pid) { S.pid = null; S.proj = null; render(); return; }
  await flush();
  aplicarEstado(await api('GET', `/api/projetos/${pid}`));
  S.selTrecho = null; S.vinculos = null; S.destaque = null; S.viewerUrl = null;
  render();
}
async function novoProjeto() { abrirAssistente(); }

// ---------------------------------------------------------------- assistente de projeto novo (passo a passo)
// 1 dados do projeto → 2 premissas → 3 modelo IFC → 4 lista de cabos → 5 conferência.
// O projeto é criado ao sair do passo 1; os passos seguintes já gravam nele (dá para fechar a qualquer momento).
const PASSOS_ASSIST = ['Projeto', 'Premissas', 'Modelo IFC', 'Lista de cabos', 'Conferência'];
function abrirAssistente() {
  S.assist = { passo: 0, dados: { nome: '', documento: '', revisao: '0', cliente: '', unidade: '', responsavel: '' },
    ifc: null, lista: null, listaPrevia: null };
  renderAssist();
}
function renderAssist() {
  const a = S.assist; if (!a) return;
  const trilha = `<ol class="assist-passos">${PASSOS_ASSIST.map((p, i) =>
    `<li class="${i < a.passo ? 'feito' : i === a.passo ? 'atual' : ''}">${esc(p)}</li>`).join('')}</ol>`;
  const corpo = [assistProjeto, assistPremissas, assistIfc, assistLista, assistConferencia][a.passo]();
  modal(`<div class="assist"><h2>Novo projeto</h2>${trilha}<div class="assist-corpo">${corpo}</div></div>`);
  const foco = $('#modal-corpo [autofocus]'); if (foco) foco.focus();
}
function rodapeAssist({ voltar = true, pular = '', proximo = 'Próximo', acao = 'assist-prox' } = {}) {
  return `<div class="assist-pe">${voltar ? '<button class="sec" data-acao="assist-volta">Voltar</button>' : ''}<span style="flex:1"></span>
    ${pular ? `<button class="sec" data-acao="assist-prox">${esc(pular)}</button>` : ''}<button data-acao="${acao}">${esc(proximo)}</button></div>`;
}
function assistProjeto() {
  const d = S.assist.dados;
  const c = (k, rot, ph = '', extra = '') => `<label>${rot}</label><input id="as-${k}" value="${esc(d[k])}" placeholder="${esc(ph)}" ${extra}>`;
  return `<p class="muted">Identificação que vai no carimbo e na memória de cálculo. Só o nome é obrigatório; o resto pode ser preenchido depois na aba Premissas.</p>
    <div class="grade" style="grid-template-columns:180px 1fr">
      ${c('nome', 'Nome do projeto', 'ex.: Ocupação de leitos - CWA-03', 'autofocus')}
      ${c('documento', 'Nº do documento', 'ex.: P24082-MC-003')}${c('revisao', 'Revisão')}
      ${c('cliente', 'Cliente')}${c('unidade', 'Unidade / área', 'ex.: CWA-03')}${c('responsavel', 'Responsável')}
    </div>${rodapeAssist({ voltar: false, proximo: 'Criar projeto', acao: 'assist-criar' })}`;
}
function assistPremissas() {
  const p = S.proj.premissas;
  return `<p class="muted">Os valores já vêm com o padrão. Mude só o que for diferente neste projeto; tudo continua editável na aba Premissas.</p>
    <div class="grade" style="grid-template-columns:260px 1fr">
      <label>Modo de cálculo</label>${sel('prem|modo', p.modo, [['legado', 'Legado — reproduz as planilhas'], ['corrigido', 'Corrigido — NBR 5410 e correções']])}
      <label>Tensão dos cabos de BT</label>${sel('prem|tensao_bt', p.tensao_bt || '', [['', 'Não definida (escolher por cabo)'], ...tensoesBT().map(t => [t, t])])}
      <label>Instrumentação sem referência</label>${sel('prem|instrumentacao_padrao', p.instrumentacao_padrao || 'TA',
        [['TA', 'TA: blindagem total (fita de alumínio)'], ['ITA', 'ITA: blindagem individual por par e total']])}
      <label>Reserva em leitos [%]</label>${inp('prem|reserva_leito', p.reserva_leito, { tipo: 'pct' })}
      <label>Reserva em eletrodutos [%]</label>${inp('prem|reserva_eletroduto', p.reserva_eletroduto, { tipo: 'pct' })}
      <label>Nº de camadas admitido</label>${inp('prem|camadas', p.camadas, { tipo: 'num' })}
      <label>Carga admissível [kg/m por 100 mm]</label>${inp('prem|kg_m_100mm', p.kg_m_100mm, { tipo: 'num' })}
      <label>Peso próprio padrão do leito [kg/m]</label>${inp('prem|carga_propria_padrao', p.carga_propria_padrao, { tipo: 'num' })}
      <label>Carga com reserva em leitos</label>${sel('prem|carga_reserva', p.carga_reserva || 'exigida', [['cabos', 'Reserva cheia de cabos iguais aos do trecho (N-1997 9.1.3)'], ['exigida', 'Soma só a reserva exigida da carga admissível (ex.: 20 %)'], ['livre', 'Soma toda a largura livre (planilhas antigas)']])}
      <label>Carga em leitos com septo</label>${sel('prem|carga_septo', p.carga_septo || 'leito', [['leito', 'Leito inteiro: peso próprio + cabos dos dois lados'], ['separado', 'Cada lado com o peso do leito inteiro']])}
    </div>${rodapeAssist({ voltar: false })}`;
}
function assistIfc() {
  const ms = S.proj.ifc?.modelos || [], r = S.assist.ifc;
  const nIfc = S.proj.trechos.filter(t => (t.ifc_guids || []).length).length;
  return `<p class="muted">Os arquivos IFC do modelo 3D (bandejas, eletrocalhas e eletrodutos). Projeto dividido por área? Escolha todos de uma vez.
    Os trechos são agrupados pela TAG.</p>
    <p><button data-acao="assist-ifc">${ms.length ? 'Adicionar mais arquivos IFC…' : 'Escolher arquivos IFC…'}</button>
    <input type="file" id="assist-arq-ifc" accept=".ifc" multiple hidden></p>
    ${ms.length ? `<div class="assist-ok"><b>${ms.length} ${ms.length > 1 ? 'arquivos' : 'arquivo'}:</b> ${ms.map(m => esc(m.nome)).join(', ')}<br>
      ${S.proj.trechos.length} trechos (${nIfc} com elementos no modelo)${r ? `; nesta importação: ${(r.novos || []).length} novos, ${(r.atualizados || []).length} atualizados` : ''}.</div>
      ${(S.proj.ifc?.diagnostico?.avisos || []).length ? `<details><summary class="aviso-linha">${S.proj.ifc.diagnostico.avisos.length} aviso(s) da leitura</summary><ul class="lista-av">${S.proj.ifc.diagnostico.avisos.slice(0, 12).map(x => `<li class="aviso-linha">${esc(x)}</li>`).join('')}</ul></details>` : ''}`
      : '<p class="muted">Sem IFC, os trechos podem vir da planilha ou ser criados à mão na aba Trechos.</p>'}
    ${rodapeAssist({ pular: ms.length ? '' : 'Pular, sem IFC', proximo: 'Próximo' })}`;
}
function assistLista() {
  const r = S.assist.lista, pv = S.assist.listaPrevia;
  let meio;
  if (pv) {
    meio = `<p><b>${esc(pv.arq.name)}</b>: ${pv.cabos} cabos em ${pv.secoes.length} seções. Marque as que entram no projeto:</p>
      <div class="lista-secoes">${pv.secoes.map((s, i) => `<label><input type="checkbox" class="sec-assist" data-i="${i}" checked>
        ${esc(s.nome || 'Sem seção')} <span class="muted">(${s.cabos})</span></label>`).join('')}</div>
      <p><button data-acao="assist-lista-ok">Importar as seções marcadas</button> <button class="sec" data-acao="assist-lista-cancela">Outro arquivo</button></p>`;
  } else {
    meio = `<p><button data-acao="assist-lista">${S.proj.cabos.length ? 'Importar outra lista…' : 'Escolher a lista de cabos…'}</button>
      <input type="file" id="assist-arq-lista" accept=".xlsx,.xlsm,.csv" hidden>
      <a class="muted" href="/api/modelo_lista_cabos.xlsx" style="margin-left:8px">modelo de lista (.xlsx)</a></p>`;
  }
  const ok = S.proj.cabos.length ? `<div class="assist-ok"><b>${S.proj.cabos.length} cabos no projeto</b>${r ? ` (nesta importação: ${r.novos} novos, ${r.atualizados} atualizados, ${r.ignorados} linhas ignoradas)` : ''}.
    ${r && (r.sem_formacao || []).length ? `<br><span class="aviso-linha">${r.sem_formacao.length} sem formação na lista: ficam com erro até completar.</span>` : ''}</div>` : '';
  return `<p class="muted">Planilha com uma linha por cabo (.xlsx, .xlsm ou .csv). O app reconhece as colunas TAG, formação, isolação, DE, PARA e trecho/rota,
    inclusive listas "DE-PARA" com seções. Também pode pular e cadastrar os cabos depois na aba Cabos.</p>${meio}${ok}
    ${rodapeAssist({ pular: S.proj.cabos.length ? '' : 'Pular, sem lista', proximo: 'Ver conferência' })}`;
}
function assistConferencia() {
  const R = S.res || { cabos: {}, trechos: {} }, cabos = S.proj.cabos;
  const erro = cabos.filter(c => R.cabos[c.tag]?.erro).length;
  const semRota = cabos.filter(c => !(c.rota || []).length).length;
  const rotaPend = cabos.filter(c => (R.cabos[c.tag]?.pendentes || []).length || (c.rota_pendente || []).length).length;
  const seg = cabos.filter(c => (R.cabos[c.tag]?.segregacao || []).length).length;
  const trs = S.proj.trechos, reprov = trs.filter(t => R.trechos[t.id]?.status === 'PEND').length;
  const comCabos = trs.filter(t => (R.trechos[t.id]?.n_cabos || 0) > 0).length;
  const semIfc = trs.filter(t => !(t.ifc_guids || []).length).length;
  const linha = (rot, v, ruim, aba) => `<tr><td>${rot}</td><td class="num"><b${ruim && v ? ' class="txt-pend"' : ''}>${v}</b></td>
    <td>${ruim && v && aba ? `<button class="sec peq" data-acao="assist-ir" data-aba="${aba}">ver</button>` : ''}</td></tr>`;
  return `<p class="muted">Resumo do projeto montado. O que estiver em vermelho precisa de ajuste antes de emitir a memória.</p>
    <table class="t assist-tab"><tbody>
      ${linha('Trechos', trs.length)}${linha('Trechos com cabos', comCabos)}${linha('Trechos reprovados', reprov, true, 'trechos')}
      ${linha('Trechos sem elemento no IFC', semIfc, !!(S.proj.ifc?.modelos || []).length, 'vinculos')}
      ${linha('Cabos', cabos.length)}${linha('Cabos sem item no catálogo', erro, true, 'vinculos')}
      ${linha('Cabos sem rota', semRota, true, 'cabos')}${linha('Cabos com trecho da rota não encontrado', rotaPend, true, 'vinculos')}
      ${linha('Conflitos de segregação', seg, true, 'vinculos')}
    </tbody></table>
    ${rodapeAssist({ proximo: 'Concluir', acao: 'assist-fim' })}`;
}
async function assistCriar() {
  const d = S.assist.dados;
  for (const k of Object.keys(d)) d[k] = ($('#as-' + k)?.value ?? d[k]).trim();
  if (!d.nome) { aviso('Dê um nome ao projeto.', true); return $('#as-nome')?.focus(); }
  await flush();
  const r = await api('POST', '/api/projetos', { nome: d.nome });
  aplicarEstado(r);
  Object.assign(S.proj.info, { titulo: d.nome, documento: d.documento, revisao: d.revisao || '0', cliente: d.cliente,
    unidade: d.unidade, responsavel: d.responsavel });
  await enviar();
  await listarProjetos(r.id);
  S.aba = 'painel'; render();
  S.assist.passo = 1; renderAssist();
}
async function assistImportarLista(arq, secoes) {
  if (secoes === undefined) {
    const fd = new FormData(); fd.append('arquivo', arq); fd.append('previa', '1');
    await flush();
    const pv = await api('POST', `/api/projetos/${S.pid}/lista_cabos`, fd, true);
    if ((pv.secoes || []).filter(s => s.nome).length > 1) { S.assist.listaPrevia = { arq, secoes: pv.secoes, cabos: pv.cabos }; return renderAssist(); }
  }
  const d = await enviarArquivo('lista_cabos', arq, secoes ? { secoes: JSON.stringify(secoes) } : {});
  S.assist.lista = d.relatorio_lista; S.assist.listaPrevia = null;
  renderAssist();
}

// ---------------------------------------------------------------- índices
function unidadesDoTrecho(t) {
  const comps = (t.tipo || 'leito') === 'leito' ? (t.compartimentos || []) : [];
  return comps.length ? comps.map(c => `${t.id}-${c.sufixo}`) : [t.id];
}
function indiceNomes() {
  const idx = new Map();
  for (const t of S.proj.trechos) {
    const comps = (t.tipo || 'leito') === 'leito' ? (t.compartimentos || []) : [];
    const alvo = comps.length ? { tipo: 'trecho', id: t.id } : { tipo: 'unidade', id: t.id };
    for (const n of [t.id, ...(t.apelidos || [])]) if (!idx.has(norm(n))) idx.set(norm(n), alvo);
    for (const c of comps) {
      const uid = `${t.id}-${c.sufixo}`;
      for (const n of [uid, ...(c.apelidos || [])]) if (!idx.has(norm(n))) idx.set(norm(n), { tipo: 'unidade', id: uid });
    }
  }
  return idx;
}
function todosDestinos() {
  const out = [];
  for (const t of S.proj.trechos) { const us = unidadesDoTrecho(t); out.push(t.id); us.forEach(u => u !== t.id && out.push(u)); }
  return out;
}
function trechoDaUnidade(uid) { return S.res?.unidades?.[uid]?.trecho ?? uid; }
function guidsDeNomes(nomes) {
  const tp = new Map(S.proj.trechos.map(t => [t.id, t]));
  const out = new Set();
  for (const n of nomes) { const t = tp.get(trechoDaUnidade(n)); (t?.ifc_guids || []).forEach(g => out.add(g)); }
  return [...out];
}
function statusCabo(tag) {
  const r = S.res?.cabos?.[tag];
  if (!r) return { st: '–', txt: '' };
  if (r.erro) return { st: 'PEND', txt: r.erro };
  if (!r.rota.length) return { st: 'SEM ROTA', txt: 'Cabo sem trechos na rota' };
  if (r.pendentes.length) return { st: 'PEND', txt: 'Trechos não encontrados: ' + r.pendentes.join(', ') };
  if (r.segregacao.length) return { st: 'PEND', txt: 'Segregação: ' + r.segregacao.join(', ') };
  const ruins = r.rota.filter(u => S.res.unidades[u]?.status === 'PEND');
  if (ruins.length) return { st: 'PEND', txt: 'Passa por trechos reprovados: ' + ruins.join(', ') };
  return { st: 'OK', txt: r.tensao_indefinida ? `Tensão não definida; usando ${r.tensao} (${r.referencia})` : '' };
}

// ---------------------------------------------------------------- edição genérica (data-bind)
function alvoBind(bind) {
  const [obj, ...k] = bind.split('|');
  const p = S.proj;
  if (obj === 'prem') return [p.premissas, k[0]];
  if (obj === 'info') return [p.info, k[0]];
  if (obj === 'proj') return [p, k[0]];
  if (obj === 'cabo') return [p.cabos[+k[0]], k[1]];
  if (obj === 'cat') return [p.catalogo[+k[0]], k[1]];
  if (obj === 'div') return [p.premissas.divisao_ci[+k[0]], +k[1]];
  if (obj === 'trecho') return [p.trechos.find(t => t.id === k[0]), k[1]];
  if (obj === 'comp') return [p.trechos.find(t => t.id === k[0]).compartimentos[+k[1]], k[2]];
  throw new Error('bind ' + bind);
}
function lerValor(el) {
  const t = el.dataset.tipo || 'texto';
  if (el.type === 'checkbox') return el.checked;
  const v = el.value;
  if (t === 'num') return numOu(v);
  if (t === 'pct') { const x = numOu(v); return x === null ? null : x / 100; }
  if (t === 'lista') return v.split(/[;\n]+/).map(s => s.trim()).filter(Boolean);
  if (t === 'maius') return v.trim().toUpperCase();
  return v.trim();
}
function inp(bind, valor, { tipo = 'texto', lista, ph = '', w, cls = '' } = {}) {
  let v = valor;
  if (tipo === 'pct') v = vazio(valor) ? '' : +(valor * 100).toFixed(4);
  if (tipo === 'lista') v = (valor || []).join('; ');
  if (vazio(v)) v = '';
  return `<input data-bind="${esc(bind)}" data-tipo="${tipo}" value="${esc(v)}" placeholder="${esc(ph)}"${lista ? ` list="${lista}"` : ''}${w ? ` style="width:${w}"` : ''} class="${cls}">`;
}
function sel(bind, valor, opcoes) {
  return `<select data-bind="${esc(bind)}">${opcoes.map(o => { const [v, r] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}"${String(v) === String(valor ?? '') ? ' selected' : ''}>${esc(r)}</option>`; }).join('')}</select>`;
}
document.addEventListener('change', e => {
  const el = e.target.closest('[data-bind]');
  if (!el || !S.proj) return;
  const [obj, chave] = alvoBind(el.dataset.bind);
  if (!obj) return;
  obj[chave] = lerValor(el);
  if (el.dataset.bind.startsWith('trecho|') && chave === 'tipo' && obj.tipo === 'eletroduto') obj.compartimentos = [];
  if (el.dataset.bind.startsWith('cat|') && chave === 'padrao' && obj.padrao) {   // um padrão por código
    S.proj.catalogo.forEach(i => { if (i !== obj && norm(i.codigo) === norm(obj.codigo)) i.padrao = false; });
    render();
  }
  salvar();
});

// ---------------------------------------------------------------- ordenação das tabelas (clique no cabeçalho)
// Vale para as tabelas com a classe "ord". A ordem fica em S.ordem por aba e tabela e é reaplicada a cada render.
const COLADOR = new Intl.Collator('pt-BR', { numeric: true, sensitivity: 'base' });
function valorCelula(td) {
  if (!td) return '';
  const c = td.querySelector('input,select');
  const t = c ? (c.tagName === 'SELECT' ? (c.options[c.selectedIndex]?.text || '') : c.value) : td.textContent;
  return t.trim();
}
function numeroCelula(t) {   // "5,78" | "1.234,5" | "60 mm" | "45%" -> número; texto -> null
  const m = t.replace(/\s/g, '').match(/^-?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?(?=[^\d.,]|$)/);
  return m ? parseFloat(m[0].replace(/\./g, '').replace(',', '.')) : null;
}
function chaveTabela(tab) { return `${S.aba}:${$$('#conteudo table.ord').indexOf(tab)}`; }
function aplicarOrdem() {
  S.ordem = S.ordem || {};
  $$('#conteudo table.ord').forEach(tab => {
    const o = S.ordem[chaveTabela(tab)];
    tab.querySelectorAll('thead th').forEach((th, i) => {
      th.classList.toggle('ordenavel', !!th.textContent.trim());
      th.classList.toggle('asc', !!o && o.col === i && o.dir === 1);
      th.classList.toggle('desc', !!o && o.col === i && o.dir === -1);
    });
    if (!o) return;
    // tabelas com grupos (ex.: cabos por tipo) têm um tbody por grupo: ordena dentro de cada um
    [...tab.tBodies].forEach(corpo => {
      const fixas = [...corpo.rows].filter(r => r.classList.contains('grupo'));
      const linhas = [...corpo.rows].filter(r => !r.classList.contains('grupo'));
      if (linhas.length < 2 || linhas.some(r => r.cells.length === 1 && r.cells[0].colSpan > 1)) return;
      const vals = new Map(linhas.map(r => [r, valorCelula(r.cells[o.col])]));
      const vazio = v => v === '' || v === '–' || v === '-';
      linhas.sort((a, b) => {
        const va = vals.get(a), vb = vals.get(b);
        if (vazio(va) || vazio(vb)) return vazio(va) - vazio(vb);     // vazios sempre no fim
        const na = numeroCelula(va), nb = numeroCelula(vb);
        return o.dir * (na !== null && nb !== null && na !== nb ? na - nb : COLADOR.compare(va, vb));
      });
      corpo.append(...fixas, ...linhas);
    });
  });
}
function clicarCabecalho(th) {
  const tab = th.closest('table'), k = chaveTabela(tab), col = [...th.parentElement.children].indexOf(th);
  S.ordem = S.ordem || {};
  const o = S.ordem[k];
  // 1º clique: crescente; 2º: decrescente; 3º: volta à ordem original
  S.ordem[k] = !o || o.col !== col ? { col, dir: 1 } : o.dir === 1 ? { col, dir: -1 } : undefined;
  render();
}

// ---------------------------------------------------------------- render
const RENDER = {};
function render() {
  const a = document.activeElement, key = a?.dataset?.bind;
  const sel0 = [a?.selectionStart, a?.selectionEnd];
  const rolagens = $$('[data-rola]').map(el => [el.dataset.rola, el.scrollTop]);
  const rolMain = $('#conteudo').scrollTop;
  datalists();
  carimbo();
  $$('#abas a').forEach(x => x.classList.toggle('ativa', x.dataset.aba === S.aba));
  const modelo = S.aba === 'modelo' && S.proj;
  $('#conteudo').hidden = !!modelo;
  $('#aba-modelo').hidden = !modelo;
  if (!S.proj) { $('#conteudo').innerHTML = `<div class="vazio"><h2>Nenhum projeto aberto</h2><button data-acao="novo">+ Criar projeto</button></div>`; return; }
  if (modelo) RENDER.modelo(); else $('#conteudo').innerHTML = RENDER[S.aba]();
  aplicarOrdem();
  $('#conteudo').scrollTop = rolMain;
  rolagens.forEach(([k, t]) => { const el = $(`[data-rola="${k}"]`); if (el) el.scrollTop = t; });
  if (key) {
    const n = $(`[data-bind="${CSS.escape(key)}"]`);
    if (n) { n.focus(); try { n.setSelectionRange(...sel0); } catch { /* select */ } }
  }
}

// ---------------------------------------------------------------- Painel
RENDER.painel = () => {
  const r = S.res.resumo, p = S.proj;
  const piores = Object.values(S.res.unidades).filter(u => u.status === 'PEND').sort((a, b) => (b.ocupacao_pct || 0) - (a.ocupacao_pct || 0)).slice(0, 12);
  const semNada = !p.trechos.length && !p.cabos.length;
  const nU = r.n_unidades || 0, ok = r.unidades_ok || 0, pend = r.unidades_pend || 0, sem = r.unidades_sem_cabos || 0;
  const larg = n => nU ? (n / nU * 100) + '%' : '0';
  const seg = (n, cls, rot) => n ? `<i class="${cls}" style="width:${larg(n)}" title="${n} ${rot}"></i>` : '';
  // problemas que pedem ação; "grave" = impede o cálculo ou reprova
  const questoes = [
    [r.cabos_com_erro, 'Cabos com formação fora do catálogo', true],
    [r.cabos_com_pendencia, 'Cabos citando trecho que não existe', true],
    [r.cabos_segregacao, 'Cabos em trecho de outra família (segregação)', true],
    [r.cabos_tensao_indefinida, 'Cabos sem tensão definida (o catálogo tem mais de uma)', false],
    [r.cabos_sem_rota, 'Cabos sem rota definida', false],
    [r.trechos_sem_ifc, 'Trechos sem elemento no IFC', false],
  ];
  const tpor = new Map(p.trechos.map(t => [t.id, t]));
  const limUn = u => limiteOcup(u.tipo, tpor.get(u.trecho)?.ov_reserva);
  return `
  <h2 style="margin-bottom:2px">${esc(p.nome)}</h2>
  <p class="muted" style="margin:0 0 14px">${r.modo === 'corrigido' ? 'Cálculo no modo corrigido (NBR 5410)' : 'Cálculo no modo legado (regras das planilhas)'}, ${(S.proj.premissas.catalogo_preferido || 'fabricante') === 'planilha' ? 'com os cabos das planilhas antigas' : 'com os cabos do catálogo de fabricante'}. Altere em Premissas.</p>
  ${semNada ? `<div class="comecar"><h3>Como começar</h3>
    <p><b>Opção A — modelo primeiro:</b> importe o IFC das bandejas. Os trechos são criados a partir da TAG dos segmentos;
    depois cadastre/importe os cabos e monte as rotas (manual ou automática pelo modelo).</p>
    <p><b>Opção B — rotas primeiro:</b> crie os trechos e cabos aqui (ou importe uma planilha antiga .xlsm / lista de cabos).
    Quando o IFC ficar pronto, importe-o e use a aba <i>Vínculos</i> para casar os nomes.</p>
    <button data-acao="imp-ifc">Importar IFC</button> <button class="sec" data-acao="imp-planilha">Importar planilha .xlsm</button>
    <button class="sec" data-acao="imp-lista">Importar lista de cabos</button> <a class="muted" href="/api/modelo_lista_cabos.xlsx">baixar modelo de lista</a></div>` : ''}
  <div class="resumo">
   <div class="quadro">
    <h3>Trechos</h3>
    <div class="contagem"><b>${r.n_trechos}</b><span>trechos, ${nU} unidades de cálculo (compartimentos contam à parte)</span></div>
    <div class="faixa" role="img" aria-label="${ok} OK, ${pend} reprovadas, ${sem} sem cabos">${seg(ok, 'f-ok', 'OK')}${seg(pend, 'f-pend', 'reprovadas')}${seg(sem, 'f-sem', 'sem cabos')}</div>
    <div class="faixa-leg"><span style="--c:var(--terra)"><b>${ok}</b>OK</span><span style="--c:var(--sinal)"><b>${pend}</b>reprovadas</span><span style="--c:#B9C2BD"><b>${sem}</b>sem cabos</span></div>
   </div>
   <div class="quadro">
    <h3>Cabos</h3>
    <div class="contagem"><b>${r.n_cabos}</b><span>cabos cadastrados</span></div>
    <ul class="questoes">${questoes.map(([n, rot, grave]) => `<li class="${n ? 'ha' + (grave ? ' grave' : '') : 'zero'}"><span>${rot}</span><b>${n || 0}</b></li>`).join('')}</ul>
   </div>
  </div>
  <div class="duas" style="height:auto">
   <div class="esq"><h3>Unidades reprovadas, maior ocupação primeiro</h3>
    ${piores.length ? `<table class="t ord"><thead><tr><th>Unidade</th><th>Tipo</th><th>Ocupação</th><th>Carga</th><th>Vol. comb.</th><th>Status</th></tr></thead><tbody>
    ${piores.map(u => `<tr data-ir-trecho="${esc(u.trecho)}"><td>${esc(u.id)}</td><td>${esc(u.tipo)}</td><td>${barra(u.ocupacao_pct, u.st_ocupacao === 'PEND' ? 'PEND' : 'OK', limUn(u))}</td>
      <td>${u.tipo === 'leito' ? chip(u.st_geral_carga) : '–'}</td><td>${u.tipo === 'leito' ? chip(u.st_geral_vol) : '–'}</td><td>${chip(u.status)}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nenhuma unidade reprovada.</p>'}
   </div>
   <div class="dir"><h3>Modelo IFC</h3>
    ${p.ifc ? `<div class="grade"><label>${(p.ifc.modelos || []).length > 1 ? 'Arquivos' : 'Arquivo'}</label><div>${(p.ifc.modelos || []).map(m => `<span class="chip">${esc(m.nome)}</span>`).join(' ')}</div>
      <label>Schema</label><div>${esc(p.ifc.schema)}</div><label>Importado em</label><div>${esc((p.ifc.importado_em || '').replace('T', ' '))}</div>
      <label>Elementos</label><div>${Object.entries(p.ifc.diagnostico?.contagem || {}).map(([k, v]) => `<span class="chip">${esc(k)}: ${v}</span>`).join('')}</div>
      <label>Conexões</label><div>${p.ifc.n_conexoes}</div></div>
      ${(p.ifc.diagnostico?.avisos || []).length ? `<h3>Avisos da leitura</h3><ul class="lista-av">${p.ifc.diagnostico.avisos.slice(0, 8).map(a => `<li class="aviso-linha">${esc(a)}</li>`).join('')}</ul>` : ''}`
      : '<p class="muted">Nenhum IFC importado.</p>'}
    <h3>Histórico</h3><ul class="lista-av">${(p.historico || []).slice(-8).reverse().map(h => `<li class="muted">${esc((h.quando || '').replace('T', ' '))} — ${esc(h.acao)}</li>`).join('') || '<li class="muted">–</li>'}</ul>
   </div></div>`;
};

// ---------------------------------------------------------------- Trechos
RENDER.trechos = () => {
  const f = norm(S.filtroT);
  const lst = S.proj.trechos.filter(t => (!f || norm(t.id).includes(f) || norm(t.aplicacao).includes(f) || (t.apelidos || []).some(a => norm(a).includes(f)))
    && (!S.filtroStT || (S.filtroStT === 'SEMIFC' ? !(t.ifc_guids || []).length : (S.res.trechos[t.id]?.status || '') === S.filtroStT)));
  const linhas = lst.map(t => {
    const r = S.res.trechos[t.id] || {};
    const dim = t.tipo === 'eletroduto' ? (t.diametro_pol || fmt(t.diametro_mm, 0) + ' mm') : fmt(t.largura, 0);
    return `<tr data-trecho="${esc(t.id)}" class="${S.selTrecho === t.id ? 'sel' : ''}"><td><b>${esc(t.id)}</b>${(t.compartimentos || []).length && t.tipo !== 'eletroduto' ? ` <span class="chip">${t.compartimentos.length} comp.</span>` : ''}</td>
      <td>${esc(t.tipo)}</td><td>${esc(t.aplicacao)}</td><td class="num">${dim}</td><td class="num">${fmt(t.comprimento, 2)}</td>
      <td class="num">${r.n_cabos ?? 0}</td><td>${barra(r.ocupacao_pct, stOcupacao(r), limiteOcup(t.tipo, t.ov_reserva))}</td><td>${chip(r.status)}</td>
      <td>${(t.ifc_guids || []).length ? `<span title="${t.ifc_guids.length} elementos">✓</span>` : t.ausente_no_ifc ? '<span class="aviso-linha" title="não está mais no IFC">ausente</span>' : '–'}</td></tr>`;
  }).join('');
  return `<div class="duas"><div class="esq" data-rola="trechos">
    <div class="filtros"><input id="filtro-trechos" placeholder="Filtrar trecho / aplicação…" value="${esc(S.filtroT)}">
      <select id="filtro-st-trechos">${[['', 'Todos'], ['PEND', 'Reprovados'], ['OK', 'OK'], ['SEM CABOS', 'Sem cabos'], ['SEMIFC', 'Sem IFC']].map(([v, r]) => `<option value="${v}"${S.filtroStT === v ? ' selected' : ''}>${r}</option>`).join('')}</select>
      <span class="muted">${lst.length} de ${S.proj.trechos.length}</span><span style="flex:1"></span>
      <button data-acao="novo-trecho">+ Novo trecho</button></div>
    <table class="t ord"><thead><tr><th>Trecho</th><th>Tipo</th><th>Aplic.</th><th class="num">Larg./Ø</th><th class="num">Compr. [m]</th><th class="num">Cabos</th><th>Ocupação</th><th>Status</th><th>IFC</th></tr></thead>
    <tbody>${linhas || '<tr><td colspan="9" class="muted">Nenhum trecho.</td></tr>'}</tbody></table></div>
    <div class="dir" data-rola="det-trecho">${detalheTrecho()}</div></div>`;
};

function detalheTrecho() {
  const t = S.proj.trechos.find(x => x.id === S.selTrecho);
  if (!t) return '<p class="muted">Selecione um trecho na lista.</p>';
  const b = k => `trecho|${t.id}|${k}`;
  const ehLeito = (t.tipo || 'leito') === 'leito';
  const us = unidadesDoTrecho(t).map(u => S.res.unidades[u]).filter(Boolean);
  const comps = t.compartimentos || [];
  return `<div style="display:flex;gap:8px;align-items:center"><h2 style="margin:0;flex:1">${esc(t.id)}</h2>
    ${(t.ifc_guids || []).length ? `<button class="sec peq" data-acao="ver3d-trecho" data-id="${esc(t.id)}">Ver no 3D</button>` : ''}
    <button class="perigo peq" data-acao="excluir-trecho" data-id="${esc(t.id)}">Excluir</button></div>
    <p class="muted">${t.origem === 'ifc' ? 'Criado a partir do IFC' : 'Criado manualmente / planilha'}${(t.ifc_guids || []).length ? ` · ${t.ifc_guids.length} elementos IFC, ${t.n_segmentos ?? '?'} segmentos` : ''}${arquivosDoTrecho(t)}${(t.partes || 1) > 1 ? ` · <span class="aviso-linha">${t.partes} partes desconectadas no modelo</span>` : ''}</p>
    <div class="grade">
      <label>Nome (TAG)</label><div style="display:flex;gap:6px"><input id="novo-nome-trecho" value="${esc(t.id)}"><button class="sec peq" data-acao="renomear" data-id="${esc(t.id)}">Renomear</button></div>
      <label>Tipo</label>${sel(b('tipo'), t.tipo || 'leito', [['leito', 'Leito / eletrocalha'], ['eletroduto', 'Eletroduto']])}
      <label>Aplicação</label>${inp(b('aplicacao'), t.aplicacao, { tipo: 'maius', lista: 'dl-aplic-trecho', ph: 'MT, BT, CT, INST, C/I' })}
      ${ehLeito ? `<label>Largura [mm]</label>${inp(b('largura'), t.largura, { tipo: 'num' })}<label>Altura [mm]</label>${inp(b('altura'), t.altura, { tipo: 'num' })}`
      : `<label>Diâmetro nominal</label>${inp(b('diametro_pol'), t.diametro_pol, { ph: 'ex.: 1.1/2"' })}<label>Diâmetro interno [mm]</label>${inp(b('diametro_mm'), t.diametro_mm, { tipo: 'num' })}`}
      <label>Comprimento [m]</label>${inp(b('comprimento'), t.comprimento, { tipo: 'num' })}
      <label>Peso próprio [kg/m]</label>${inp(b('carga_propria'), t.carga_propria, { tipo: 'num', ph: String(S.proj.premissas.carga_propria_padrao) })}
      <label>Reserva (sobrepõe) [%]</label>${inp(b('ov_reserva'), t.ov_reserva, { tipo: 'pct', ph: fmt((ehLeito ? S.proj.premissas.reserva_leito : S.proj.premissas.reserva_eletroduto) * 100, 0) })}
      ${ehLeito ? `<label>Camadas (sobrepõe)</label>${inp(b('ov_camadas'), t.ov_camadas, { tipo: 'num', ph: String(S.proj.premissas.camadas) })}
      <label>Carga adm. [kg/m/100mm]</label>${inp(b('ov_kg_m_100mm'), t.ov_kg_m_100mm, { tipo: 'num', ph: String(S.proj.premissas.kg_m_100mm) })}
      <label>Vol. comb. máx [dm³/m]</label>${inp(b('ov_vol_comb'), t.ov_vol_comb, { tipo: 'num', ph: String(S.proj.premissas.vol_comb_max) })}` : ''}
      <label>Apelidos</label>${inp(b('apelidos'), t.apelidos, { tipo: 'lista', ph: 'outros nomes usados nas rotas (separe com ;)' })}
      <label>Observação</label>${inp(b('obs'), t.obs)}
    </div>
    ${ehLeito ? `<h3>Compartimentos (septo divisor) <button class="sec peq" data-acao="add-comp" data-id="${esc(t.id)}">+ compartimento</button>
      ${comps.length === 2 || /^C\s*\/\s*I$/i.test(t.aplicacao || '') ? `<button class="sec peq" data-acao="dividir-ci" data-id="${esc(t.id)}" title="larguras C/I pela tabela das Premissas">Dividir C/I pela tabela</button>` : ''}</h3>
      ${comps.length ? `<table class="t"><thead><tr><th>Sufixo</th><th>Largura [mm]</th><th>Aplicação</th><th>Apelidos</th><th></th></tr></thead><tbody>
      ${comps.map((c, i) => `<tr><td>${inp(`comp|${t.id}|${i}|sufixo`, c.sufixo, { tipo: 'maius' })}</td><td>${inp(`comp|${t.id}|${i}|largura`, c.largura, { tipo: 'num' })}</td>
        <td>${inp(`comp|${t.id}|${i}|aplicacao`, c.aplicacao, { tipo: 'maius', lista: 'dl-aplic-trecho' })}</td><td>${inp(`comp|${t.id}|${i}|apelidos`, c.apelidos, { tipo: 'lista' })}</td>
        <td><button class="perigo peq" data-acao="del-comp" data-id="${esc(t.id)}" data-i="${i}">✕</button></td></tr>`).join('')}</tbody></table>
        <p class="muted">Cada compartimento tem a sua ocupação (ex.: C/I → C e I)${(S.proj.premissas.carga_septo || 'leito') === 'leito' ? '; a carga é a do leito inteiro, com os cabos dos dois lados' : ''}. Cabos citando o trecho inteiro vão para o compartimento da sua família.</p>` : '<p class="muted">Sem divisão — o leito é calculado inteiro.</p>'}` : ''}
    ${us.map(u => blocoUnidade(u)).join('')}`;
}

function blocoUnidade(u) {
  const cabos = u.cabos || [];
  const linhaRes = u.tipo === 'leito'
    ? `<table class="t" style="margin:6px 0"><thead><tr><th>Verificação</th><th class="num">Valor</th><th class="num">%</th><th>Status</th></tr></thead><tbody>
      <tr><td>Ocupação (largura)</td><td class="num">${fmt(u.ocupacao_mm, 1)} / ${fmt(u.largura, 0)} mm</td><td class="num">${pct(u.ocupacao_pct)}</td><td>${chip(u.st_ocupacao)}</td></tr>
      <tr><td>Reserva</td><td class="num">${fmt(u.reserva_mm, 1)} mm</td><td class="num">${pct(u.reserva_pct)}</td><td>${chip(u.st_reserva)}</td></tr>
      <tr><td>Camadas necessárias</td><td class="num">${fmt(u.camadas_necessarias, 0)}</td><td></td><td></td></tr>
      <tr><td${u.carga_leito_inteiro ? ' title="Peso próprio do leito + cabos dos dois lados do septo, contra a carga admissível da largura total"' : ''}>${u.carga_leito_inteiro ? `Carga do leito inteiro (${fmt(u.carga_adm_kg_m, 1)} kg/m adm.)` : 'Carga (cabos + leito)'}</td><td class="num">${fmt(u.carga_kg_m, 2)} kg/m</td><td class="num">${pct(u.carga_pct)}</td><td>${chip(u.st_carga)}</td></tr>
      <tr><td title="Carga atual somada à carga que a reserva poderá receber">Carga + reserva</td><td class="num">${u.reserva_100_kg_m == null ? '–' : fmt(u.carga_kg_m + u.reserva_100_kg_m, 2) + ' kg/m'}</td><td class="num">${u.reserva_carga_pct == null ? '–' : pct(u.carga_pct + u.reserva_carga_pct)}</td><td>${chip(u.st_reserva_carga)}</td></tr>
      <tr><td>Volume combustível</td><td class="num">${fmt(u.vol_comb, 3)} dm³/m</td><td class="num">${pct(u.vol_comb_pct)}</td><td>${chip(u.st_vol_comb)}</td></tr></tbody></table>`
    : `<table class="t" style="margin:6px 0"><thead><tr><th>Verificação</th><th class="num">Valor</th><th class="num">%</th><th>Status</th></tr></thead><tbody>
      <tr><td>Ocupação (área)</td><td class="num">${fmt(u.ocupacao_mm2, 1)} mm²</td><td class="num">${pct(u.ocupacao_pct)}</td><td>${chip(u.st_ocupacao)}</td></tr>
      <tr><td>Reserva</td><td class="num">${fmt(u.reserva_mm2, 1)} mm²</td><td class="num">${pct(u.reserva_pct)}</td><td>${chip(u.st_reserva)}</td></tr></tbody></table>`;
  const lim = limiteOcup(u.tipo, S.proj.trechos.find(t => t.id === u.trecho)?.ov_reserva);
  return `<h3>${u.compartimento ? 'Compartimento ' + esc(u.compartimento) + ', ' : 'Resultado, '}${esc(u.aplicacao || 'sem aplicação')} ${chip(u.status)}</h3>
    <div class="regua-det">${barra(u.ocupacao_pct, u.st_ocupacao, lim)}${lim ? `<span class="muted">tracejado = limite com reserva (${fmt(lim * 100, 0)} %)</span>` : ''}</div>
    ${linhaRes}${corte(u)}
    <div style="display:flex;gap:6px;align-items:center;margin:6px 0"><b style="flex:1">Cabos neste ${u.compartimento ? 'compartimento' : 'trecho'} (${cabos.length})</b>
      <input list="dl-cabos" placeholder="TAG do cabo…" data-add-cabo="${esc(u.id)}" style="width:170px"><button class="peq" data-acao="add-cabo-unid" data-id="${esc(u.id)}">Adicionar</button></div>
    ${cabos.length ? `<table class="t"><thead><tr><th>TAG</th><th>Aplic.</th><th>Formação</th><th class="num">Ø ext [mm]</th><th class="num">Larg. [mm]</th><th></th></tr></thead><tbody>
    ${cabos.map(tag => { const c = S.proj.cabos.find(x => x.tag === tag) || {}; const r = S.res.cabos[tag] || {};
      return `<tr><td>${esc(tag)}</td><td>${esc(c.aplicacao)}</td><td>${esc((c.n_cabos || 1) + '× ' + (c.n_condutores ?? '?') + '×' + (vazio(c.secao) ? '?' : String(c.secao).replace('.', ',')) + ' mm²')}${c.montagem === 'T' ? ' trif.' : ''}</td>
      <td class="num">${fmt(r.d_externo, 1)}</td><td class="num">${fmt(r.largura_mm, 1)}</td><td><button class="sec peq" data-acao="rota" data-tag="${esc(tag)}">rota</button>
      <button class="perigo peq" data-acao="tirar-cabo" data-tag="${esc(tag)}" data-id="${esc(u.id)}">✕</button></td></tr>`; }).join('')}</tbody></table>` : '<p class="muted">Nenhum cabo.</p>'}`;
}

function corte(u) {
  const cabos = (u.cabos || []).map(t => [S.proj.cabos.find(c => c.tag === t) || {}, S.res.cabos[t] || {}]).filter(([, r]) => r.d_externo);
  if (u.tipo === 'eletroduto') {
    const D = u.diametro_mm || 0; if (!D) return '';
    const fr = Math.min(u.ocupacao_pct || 0, 1.5);
    return `<svg class="corte" viewBox="-60 -60 120 120" style="height:130px"><circle r="50" fill="#fff" stroke="#1F2427" stroke-width="2.5"/>
      <circle r="${50 * Math.sqrt(Math.min(fr, 1))}" fill="${u.st_ocupacao === 'PEND' ? COR.pend : COR.ok}" fill-opacity=".45"/>
      <text y="4" text-anchor="middle" font-size="9">${pct(u.ocupacao_pct)} da seção</text></svg>`;
  }
  const W = u.largura || 0; if (!W) return '';
  const tr = S.proj.trechos.find(t => t.id === u.trecho) || {};
  const camAdm = Math.max(1, Math.round(numOu(tr.ov_camadas, null) ?? numOu(S.proj.premissas.camadas, 1)));
  // peças = um cabo (montagem L) ou um trifólio (T). A largura segue a regra do cálculo:
  // trifólio ocupa 2 diâmetros; circuito MT reserva mais 1 diâmetro de espaço (fator 2).
  const pecas = [];
  for (const [c, r] of cabos) {
    const d = r.d_externo, n = Math.max(1, Math.round(c.n_cabos || 1));
    const fMT = (c.aplicacao || '').toUpperCase().startsWith('MT') ? 2 : 1;
    const cor = corFamilia(c.aplicacao);
    const tri = (c.montagem || 'L').toUpperCase() === 'T' && n > 1;
    const info = `${c.aplicacao || '?'} · ${n}× ${c.n_condutores ?? '?'}×${vazio(c.secao) ? '?' : String(c.secao).replace('.', ',')} mm²${tri ? ' trifólio' : ''} · Ø ${fmt(d, 1)} mm`;
    if (tri) {
      for (let i = 0; i < n; i += 3) {
        const k = Math.min(3, n - i);
        pecas.push({ tag: c.tag, info, d, k, tri: true, w: (k === 3 ? 2 * d : k * d) * fMT, h: k === 3 ? d * 1.866 : d, cor });
      }
    } else for (let i = 0; i < n; i++) pecas.push({ tag: c.tag, info, d, k: 1, tri: false, w: d * fMT, h: d, cor });
  }
  if (!pecas.length) return '';
  // arrumação por gravidade, maiores primeiro: cada peça vai para o ponto mais baixo onde cabe
  // na largura do leito (mais à esquerda no empate). O topo ocupado é guardado como um perfil.
  pecas.sort((a, b) => b.h - a.h || b.w - a.w);
  const larg = Math.max(W, ...pecas.map(p => p.w));
  let perfil = [{ x0: 0, x1: larg, y: 0, cam: 0 }];
  const sob = (x, w) => perfil.filter(s => s.x0 < x + w - 1e-6 && s.x1 > x + 1e-6);
  for (const p of pecas) {
    const lim = Math.max(W, p.w);
    const cands = [...new Set([0, ...perfil.map(s => s.x0), ...perfil.map(s => s.x1 - p.w)])].filter(x => x >= -1e-6 && x + p.w <= lim + 1e-6);
    let melhor = null;
    for (const x of cands) {
      const y = Math.max(...sob(x, p.w).map(s => s.y));
      if (!melhor || y < melhor.y - 1e-6 || (Math.abs(y - melhor.y) <= 1e-6 && x < melhor.x)) melhor = { x, y };
    }
    p.x = Math.max(0, melhor.x); p.y0 = melhor.y;
    p.cam = 1 + Math.max(0, ...sob(p.x, p.w).filter(s => s.y >= p.y0 - 1e-6).map(s => s.cam));
    const x1 = p.x + p.w, novoP = [];
    for (const s of perfil) {
      if (s.x1 <= p.x + 1e-6 || s.x0 >= x1 - 1e-6) { novoP.push(s); continue; }
      if (s.x0 < p.x) novoP.push({ ...s, x1: p.x });
      if (s.x1 > x1) novoP.push({ ...s, x0: x1 });
    }
    novoP.push({ x0: p.x, x1, y: p.y0 + p.h, cam: p.cam });
    perfil = novoP.sort((a, b) => a.x0 - b.x0);
  }
  const nCam = Math.max(...pecas.map(p => p.cam));
  const pilha = Math.max(...pecas.map(p => p.y0 + p.h));
  const Ht = numOu(tr.altura, 0) > 0 ? numOu(tr.altura) : Math.max(pilha * 1.15, W * 0.15);
  const topo = Math.max(Ht, pilha) * 1.06;
  // escala: cabe em ~560 × 230 px; textos e traços com tamanho fixo na tela
  const padE = larg * 0.07, padD = larg * 0.03, padB = topo * 0.05;
  const vbW = larg + padE + padD, vbH = topo + padB;
  const esc1 = Math.min(560 / vbW, 230 / vbH), px = 1 / esc1;
  // passar o mouse: dica com TAG, formação e camada; os outros cabos esmaecem (ver dicaCorte)
  const circulo = (cx, cy, p, fora) => `<circle class="cb" cx="${cx}" cy="${cy}" r="${p.d / 2}" fill="${p.cor}" fill-opacity=".8" stroke="${fora ? COR.pend : '#fff'}" stroke-width="${fora ? 2 * px : 0.8 * px}"
    data-tag="${esc(p.tag)}" data-dica="${esc(p.info)} · ${p.cam}ª camada${fora ? ' (acima das admitidas)' : ''}"/>`;
  const desenho = [], rotulos = [];
  for (const p of pecas) {
    const d = p.d, y = -(p.y0 + d / 2), fora = p.cam > camAdm;
    if (p.tri) {
      desenho.push(circulo(p.x + d / 2, y, p, fora));
      if (p.k >= 2) desenho.push(circulo(p.x + 1.5 * d, y, p, fora));
      if (p.k === 3) desenho.push(circulo(p.x + d, y - d * 0.866, p, fora));
    } else desenho.push(circulo(p.x + d / 2, y, p, fora));
  }
  for (let k = 1; k <= nCam; k++) {   // rótulo de cada camada na altura média dos seus cabos
    const ps = pecas.filter(p => p.cam === k);
    const ym = ps.reduce((s, p) => s + p.y0 + p.h / 2, 0) / ps.length;
    rotulos.push(`<text x="${-6 * px}" y="${-ym}" text-anchor="end" dominant-baseline="middle" font-size="${11 * px}" fill="${k > camAdm ? COR.pend : '#545E63'}">${k}ª</text>`);
  }
  const avisos = [];
  if (nCam > camAdm) avisos.push(`As camadas acima da ${camAdm}ª (contorno vermelho) passam do número de camadas admitido.`);
  if (pilha > Ht && numOu(tr.altura, 0) > 0) avisos.push(`A pilha de cabos (${fmt(pilha, 0)} mm) passa da altura do leito (${fmt(Ht, 0)} mm).`);
  if (larg > W + 1e-6) avisos.push('Há cabo mais largo que o leito.');
  const mt = /^MT/i.test(u.aplicacao || '') ? ' Em MT o cálculo soma ainda 40 mm de folga.' : '';
  const NOMES_FAM = { MT: 'Média tensão', BT: 'Baixa tensão / força', CT: 'Controle', INST: 'Instrumentação', REDE: 'Rede' };
  const fams = [...new Set(cabos.map(([c]) => familia(c.aplicacao)))];
  const legenda = fams.length > 1 ? `<div class="legenda">${fams.map(f => `<span><i style="background:${CORES_APLIC[f]};opacity:.8"></i>${NOMES_FAM[f]}</span>`).join('')}</div>` : '';
  return `<svg class="corte" viewBox="${-padE} ${-topo} ${vbW} ${vbH}" style="height:${Math.round(vbH * esc1)}px" preserveAspectRatio="xMidYMid meet" role="img"
      aria-label="Corte do leito com ${nCam} camada(s) de cabos">
    ${desenho.join('')}
    ${rotulos.join('')}
    <path d="M0 ${-Ht} V0 H${W} V${-Ht}" fill="none" stroke="#1F2427" stroke-width="${2.5 * px}" stroke-linejoin="miter"/>
  </svg>${legenda}<div class="muted">Desenho ilustrativo em escala: ${nCam} ${nCam === 1 ? 'camada' : 'camadas'} na largura de ${fmt(W, 0)} mm, cabos maiores embaixo, cada um no ponto mais baixo onde cabe.
    O cálculo soma as larguras dos cabos (${fmt(u.ocupacao_mm, 1)} mm) e divide pela largura × camadas admitidas (${fmt(W, 0)} × ${camAdm}).${mt}</div>
    ${avisos.map(a => `<div class="aviso-linha">${a}</div>`).join('')}`;
}
function familia(aplic) {
  const a = (aplic || '').toUpperCase();
  if (a.startsWith('MT')) return 'MT';
  if (a.startsWith('INST')) return 'INST';
  if (a === 'UTP') return 'REDE';
  if (a.startsWith('CT')) return 'CT';
  const tp = (S.proj?.premissas?.tipos_cabo || []).find(t => String(t.codigo).toUpperCase() === a);   // tipo criado pelo usuário
  return tp ? ({ INST: 'INST', CONTROLE: 'CT', REDE: 'REDE' }[tp.familia] || 'BT') : 'BT';
}
const corFamilia = aplic => CORES_APLIC[familia(aplic)];

// ---------------------------------------------------------------- Cabos
// grupo da tabela de cabos: [ordem, título da linha separadora]
function grupoCabo(aplic) {
  const a = (aplic || '').toUpperCase().trim();
  if (a.startsWith('MT')) return [0, 'Cabos de Média Tensão'];
  if (a.startsWith('BT')) return [1, 'Cabos de Força (Baixa Tensão)'];
  if (a.startsWith('CT')) return [2, 'Cabos de Controle'];
  if (a.startsWith('INST')) return [3, 'Cabos de Instrumentação'];
  if (a === 'UTP') return [4, 'Cabos de Rede'];
  const tp = (S.proj?.premissas?.tipos_cabo || []).find(t => String(t.codigo).toUpperCase() === a);
  if (tp) return [5, `Cabos de ${tp.nome || tp.codigo}`];
  return a ? [6, `Cabos ${a}`] : [7, 'Cabos sem aplicação'];
}
RENDER.cabos = () => {
  const f = norm(S.filtroC);
  const lin = [], grupos = new Map();
  S.proj.cabos.forEach((c, i) => {
    const r = S.res.cabos[c.tag] || {}; const st = statusCabo(c.tag);
    if (f && !(norm(c.tag).includes(f) || norm(c.aplicacao).includes(f) || (c.rota || []).some(x => norm(x).includes(f)) || norm(c.origem).includes(f) || norm(c.destino).includes(f))) return;
    if (S.filtroStC && (S.filtroStC === 'OK' ? st.st !== 'OK' : st.st === 'OK')) return;
    const b = k => `cabo|${i}|${k}`;
    const [ordG, nomeG] = grupoCabo(c.aplicacao);
    if (!grupos.has(nomeG)) grupos.set(nomeG, { ord: ordG, linhas: [] });
    const rotaTxt = (c.rota || []).map(x => `<span class="chip${(r.pendentes || []).includes(x) ? ' ruim' : ''}">${esc(x)}</span>`).join('') + (c.rota_pendente || []).map(x => `<span class="chip ruim" title="texto da rota original sem trecho">${esc(x)}</span>`).join('');
    lin.push(`<tr><td style="min-width:150px">${inp(b('tag'), c.tag)}</td><td style="min-width:95px">${inp(b('aplicacao'), c.aplicacao, { tipo: 'maius', lista: 'dl-aplic-cabo' })}</td>
      <td style="width:62px">${inp(b('n_cabos'), c.n_cabos, { tipo: 'num' })}</td><td style="width:62px">${inp(b('n_condutores'), c.n_condutores, { tipo: 'num' })}</td>
      <td style="width:70px">${inp(b('secao'), c.secao, { tipo: 'num' })}</td><td style="min-width:105px">${sel(b('montagem'), (c.montagem || 'L').toUpperCase(), [['L', 'Lado a lado'], ['T', 'Trifólio']])}</td>
      <td style="min-width:120px"${r.tensao_indefinida ? ` class="tensao-indef" title="Há mais de uma tensão no catálogo para esta formação; por enquanto o cálculo usa ${esc(r.tensao)} (${esc(r.referencia)}). Escolha a do projeto."` : ''}>${(r.tensoes || []).length > 1 || c.tensao
        ? sel(b('tensao'), c.tensao || '', [['', r.tensao_indefinida ? 'a definir' : `${r.tensao || '–'} (padrão)`],
          ...[...new Set([...(r.tensoes || []), ...(c.tensao ? [c.tensao] : [])])].map(t => [t, t])])
        : `<span class="muted">${esc(r.tensao || '–')}</span>`}</td>
      <td style="min-width:150px">${(r.opcoes || []).length > 1 || c.referencia ? sel(b('referencia'), c.referencia || '',
        [['', 'padrão' + (c.referencia ? '' : ': ' + (r.referencia || '–'))], ...[...new Set([...(r.opcoes || []), ...(c.referencia ? [c.referencia] : [])])].map(o => [o, o])])
        : `<span class="muted">${esc(r.referencia || '–')}</span>`}</td>
      <td style="min-width:90px">${inp(b('origem'), c.origem)}</td><td style="min-width:90px">${inp(b('destino'), c.destino)}</td>
      <td style="cursor:pointer;min-width:200px" data-acao="rota" data-tag="${esc(c.tag)}" title="clique para editar a rota">${rotaTxt || '<span class="muted">(definir rota)</span>'}</td>
      <td class="num">${fmt(r.comprimento_circuito, 1)}</td><td class="num">${fmt(r.d_externo, 1)}</td>
      <td title="${esc(st.txt)}">${chip(st.st)}</td><td><button class="perigo peq" data-acao="del-cabo" data-i="${i}">✕</button></td></tr>`);
    grupos.get(nomeG).linhas.push(lin.pop());
    lin.push(null);   // só conta a linha (o total do filtro)
  });
  const corpos = [...grupos.entries()].sort((a, b) => a[1].ord - b[1].ord || COLADOR.compare(a[0], b[0]))
    .map(([nome, g]) => `<tbody><tr class="grupo"><td colspan="15">${esc(nome)} <span>(${g.linhas.length})</span></td></tr>${g.linhas.join('')}</tbody>`);
  return `<div class="filtros"><input id="filtro-cabos" placeholder="Filtrar TAG, aplicação, trecho…" value="${esc(S.filtroC)}">
    <select id="filtro-st-cabos">${[['', 'Todos'], ['PEND', 'Com pendência'], ['OK', 'OK']].map(([v, r]) => `<option value="${v}"${S.filtroStC === v ? ' selected' : ''}>${r}</option>`).join('')}</select>
    <span class="muted">${lin.length} de ${S.proj.cabos.length}</span><span style="flex:1"></span>
    <a class="muted" href="/api/modelo_lista_cabos.xlsx">modelo de lista (.xlsx)</a>
    <button class="sec" data-acao="imp-lista">Importar lista</button><button data-acao="novo-cabo">+ Novo cabo</button></div>
  <div data-rola="cabos"><table class="t ord"><thead><tr><th>TAG</th><th>Aplicação</th><th title="nº de cabos do circuito">Nº cabos</th><th title="nº de condutores (ou pares/ternas)">Nº cond.</th><th>Seção [mm²]</th><th title="Lado a lado: cada cabo ocupa 1 diâmetro na largura. Trifólio: 3 cabos de 1 condutor em triângulo, ocupam 2 diâmetros a cada 3.">Montagem</th><th title="tensão de isolamento; vazio = a da premissa (BT) ou a do item padrão">Tensão</th><th title="marca/referência do catálogo">Referência</th>
    <th>Origem</th><th>Destino</th><th>Rota</th><th class="num">Compr. [m]</th><th class="num">Ø ext</th><th>Status</th><th></th></tr></thead>
    ${corpos.join('') || '<tbody><tr><td colspan="15" class="muted">Nenhum cabo.</td></tr></tbody>'}</table></div>`;
};

// editor de rota (modal)
function abrirRota(tag) {
  const c = S.proj.cabos.find(x => x.tag === tag);
  if (!c) return;
  const r = c.rota || [];
  S.rotaEd = { tag, rota: [...r], de: r[0] ? trechoDaUnidade(r[0]) : '', ate: r.length > 1 ? trechoDaUnidade(r[r.length - 1]) : '',
    seg: true, ponte: S.ultimaPonte ?? 1.5 };
  desenharRota();
}
function desenharRota(msg = '') {
  const ed = S.rotaEd, c = S.proj.cabos.find(x => x.tag === ed.tag);
  if ($('#ra-de')) { ed.de = $('#ra-de').value.trim(); ed.ate = $('#ra-ate').value.trim(); ed.seg = $('#ra-seg').checked; ed.ponte = numOu($('#ra-ponte').value, 0); }
  const idx = indiceNomes();
  const nomes = S.proj.trechos.map(t => t.id);
  modal(`<h2>Rota do cabo ${esc(ed.tag)} <span class="muted">${esc(c.aplicacao || '')}</span></h2>
    <div class="duas" style="height:auto"><div class="esq">
      <ol class="rota-lista">${ed.rota.map((x, i) => `<li>${idx.has(norm(x)) ? esc(x) : `<span class="chip ruim" title="não existe no projeto">${esc(x)}</span>`}
        <button class="sec peq" data-acao="rota-sobe" data-i="${i}">↑</button><button class="sec peq" data-acao="rota-desce" data-i="${i}">↓</button>
        <button class="perigo peq" data-acao="rota-tira" data-i="${i}">✕</button></li>`).join('') || '<li class="muted">Rota vazia</li>'}</ol>
      ${(c.rota_pendente || []).length ? `<p class="aviso-linha">Texto da rota original sem trecho correspondente: ${c.rota_pendente.map(esc).join(', ')} <button class="sec peq" data-acao="rota-limpa-pend">descartar</button></p>` : ''}
      <div style="display:flex;gap:6px"><input id="rota-add" list="dl-destinos" placeholder="Trecho (digite para buscar)…" style="flex:1"><button data-acao="rota-add">Adicionar</button></div>
      <p class="muted">Pode colar vários separados por ; ou quebra de linha.</p>
      <div style="display:flex;gap:6px;margin-top:8px"><button class="sec" data-acao="rota-ordenar">Ordenar pela conectividade do modelo</button>
      <button class="sec" data-acao="rota-3d">Ver no 3D</button></div>
    </div><div class="dir" style="min-width:300px">
      <h3 style="margin-top:0">Rota automática (menor caminho no IFC)</h3>
      <div class="grade" style="grid-template-columns:70px 1fr"><label>De</label><input id="ra-de" list="dl-trechos" value="${esc(ed.de)}">
      <label>Até</label><input id="ra-ate" list="dl-trechos" value="${esc(ed.ate)}">
      <label></label><label><input type="checkbox" id="ra-seg"${ed.seg ? ' checked' : ''}> respeitar segregação (${esc(c.aplicacao || 'sem aplicação')})</label>
      <label>Lacunas</label><label>pular lacunas do modelo até <input id="ra-ponte" type="number" step="0.1" min="0" value="${esc(ed.ponte)}" style="width:60px"> m</label></div>
      <button data-acao="rota-auto" style="margin-top:8px">Calcular rota</button>
      <p class="muted">Usa as conexões entre segmentos e conexões do IFC. Trechos de outra família são evitados quando a segregação está marcada.
      Lacunas = pontas de bandeja próximas mas não conectadas no modelo (são usadas só se necessário e avisadas).</p>
    </div></div>
    ${msg ? `<p class="aviso-linha">${msg}</p>` : ''}
    <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:12px"><button class="sec" data-acao="fechar-modal">Cancelar</button><button data-acao="rota-salvar">Aplicar rota</button></div>
    <datalist id="dl-trechos">${nomes.map(n => `<option value="${esc(n)}">`).join('')}</datalist>`);
}

// ---------------------------------------------------------------- Modelo 3D
const modelos3d = () => (S.proj?.ifc?.modelos || []).filter(m => m.glb);
async function garantirViewer() {
  if (!modelos3d().length) return false;
  if (!S.viewer) {
    try {
      const { Visualizador } = await import('./viewer.js');
      S.viewer = new Visualizador($('#viewer'), g => { S.sel3d = g; RENDER.modelo(); });
    } catch (e) {
      $('#viewer').innerHTML = `<div class="vazio">Não foi possível carregar o visualizador 3D (three.js via internet).<br><span class="muted">${esc(e.message)}</span></div>`;
      S.viewer = false; return false;
    }
  }
  if (S.viewer === false) return false;
  const urls = modelos3d().map(m => `/api/projetos/${S.pid}/glb/${encodeURIComponent(m.id)}?v=${encodeURIComponent(m.importado_em || '')}`);
  const url = urls.join('|');
  if (S.viewerUrl !== url) {
    S.viewerUrl = url;
    try { await S.viewer.carregar(urls); } catch (e) { aviso('Erro ao carregar o modelo 3D: ' + e.message, true); }
  }
  return true;
}
function corElemento(g) {
  const ifcEl = S.proj.ifc?.elementos?.[g];
  const r = S.res.elementos[g];
  const destacado = S.destaque && S.destaque.has(g);
  if (S.destaque && !destacado) return { cor: '#AAB3AF', opac: ifcEl ? 0.3 : 0.08, visivel: S.contexto3d || !!ifcEl };
  if (!ifcEl) return { cor: '#AAB3AF', opac: 0.15, visivel: S.contexto3d };
  if (ifcEl[0] === 'suporte') return { cor: COR.suporte3d, opac: 0.6 };
  if (destacado && S.modo3d === 'status') return { cor: COR.destaque, opac: 1 };
  if (!r) return { cor: COR.sem3d, opac: 0.9 };
  if (S.modo3d === 'ocupacao') {
    const v = r.ocupacao_pct; if (vazio(v)) return { cor: COR.sem3d, opac: 0.9 };
    const cor = v > 1 ? '#c00000' : v > 0.8 ? '#e69138' : v > 0.5 ? '#f1c232' : v > 0.2 ? '#93c47d' : '#38761d';
    return { cor, opac: 1 };
  }
  if (S.modo3d === 'aplicacao') {
    const t = S.proj.trechos.find(x => x.id === r.trecho.split(' / ')[0]);
    return { cor: CORES_APLIC[(t?.aplicacao || '').toUpperCase()] || '#999999', opac: 1 };
  }
  return { cor: r.status === 'OK' ? COR.ok : r.status === 'PEND' ? COR.pend : COR.sem3d, opac: 1 };
}
RENDER.modelo = async () => {
  const pn = $('#painel-3d');
  if (!modelos3d().length) { pn.innerHTML = ''; $('#viewer').innerHTML = `<div class="vazio">Importe um IFC para ver o modelo 3D.<br><button data-acao="imp-ifc">Importar IFC</button></div>`; return; }
  const g = S.sel3d, e = g && S.proj.ifc.elementos[g], r = g && S.res.elementos[g];
  const legenda = S.modo3d === 'ocupacao' ? [['#38761d', '≤20%'], ['#93c47d', '≤50%'], ['#f1c232', '≤80%'], ['#e69138', '≤100%'], ['#c00000', '>100%'], [COR.sem3d, 'sem cálculo']]
    : S.modo3d === 'aplicacao' ? Object.entries(CORES_APLIC) : [[COR.ok, 'OK'], [COR.pend, 'Pendente'], [COR.sem3d, 'Sem cabos ou sem trecho'], [COR.suporte3d, 'Suporte'], [COR.destaque, 'Destaque']];
  pn.innerHTML = `<h3 style="margin-top:0">Visualização</h3>
    <div class="grade" style="grid-template-columns:90px 1fr"><label>Colorir por</label><select id="modo3d">${[['status', 'Status'], ['ocupacao', 'Ocupação %'], ['aplicacao', 'Aplicação']].map(([v, r2]) => `<option value="${v}"${S.modo3d === v ? ' selected' : ''}>${r2}</option>`).join('')}</select>
    <label>Contexto</label><label><input type="checkbox" id="ctx3d"${S.contexto3d ? ' checked' : ''}> mostrar demais elementos</label></div>
    <div class="legenda">${legenda.map(([c, t]) => `<span><i style="background:${c}"></i>${esc(t)}</span>`).join('')}</div>
    <h3>Destacar</h3><div style="display:flex;gap:6px"><input id="busca3d" list="dl-busca3d" placeholder="trecho ou TAG de cabo" style="flex:1"><button class="peq" data-acao="destacar">Ir</button></div>
    ${S.destaque ? `<p class="muted">${esc(S.destaqueNome || '')} — ${S.destaque.size} elementos <button class="sec peq" data-acao="limpar-destaque">limpar</button> <button class="sec peq" data-acao="enquadrar-destaque">enquadrar</button></p>` : ''}
    <button class="sec peq" data-acao="enquadrar">Enquadrar tudo</button>
    <h3>Seleção</h3>
    ${e ? `<div class="grade" style="grid-template-columns:90px 1fr"><label>Categoria</label><div>${esc(e[0])} (${esc(e[1])})</div>
      <label>Nome</label><div>${esc(e[2])}</div><label>TAG</label><div>${esc(e[3] || '–')}</div><label>Trecho</label><div>${esc(r?.trecho || e[4] || '–')}</div>
      <label>Status</label><div>${r ? chip(r.status) + ' ' + pct(r.ocupacao_pct) : '–'}</div><label>GlobalId</label><div class="muted">${esc(g)}</div></div>
      ${(r?.trecho || e[4]) ? `<button class="peq" data-ir-trecho="${esc((r?.trecho || e[4]).split(' / ')[0])}">Abrir trecho</button>` : ''}`
      : g ? `<p class="muted">Elemento de contexto (${esc(g)})</p>` : '<p class="muted">Clique em um elemento do modelo.</p>'}
    <datalist id="dl-busca3d">${S.proj.trechos.map(t => `<option value="${esc(t.id)}">`).join('')}${S.proj.cabos.map(c => `<option value="${esc(c.tag)}">`).join('')}</datalist>`;
  if (await garantirViewer()) S.viewer.colorir(corElemento);
};
function destacar(nome) {
  nome = (nome || '').trim(); if (!nome) return;
  const cabo = S.proj.cabos.find(c => norm(c.tag) === norm(nome));
  let guids, rot;
  if (cabo) { guids = guidsDeNomes(S.res.cabos[cabo.tag]?.rota || []); rot = 'Cabo ' + cabo.tag; }
  else {
    const t = S.proj.trechos.find(x => norm(x.id) === norm(nome) || (x.apelidos || []).some(a => norm(a) === norm(nome)));
    if (!t) { aviso('Não encontrado: ' + nome, true); return; }
    guids = t.ifc_guids || []; rot = 'Trecho ' + t.id;
  }
  if (!guids.length) { aviso(rot + ' não tem elementos no IFC.', true); return; }
  S.destaque = new Set(guids); S.destaqueNome = rot;
  S.aba = 'modelo'; render();
  setTimeout(() => S.viewer && S.viewer.enquadrar(guids), 50);
}

// ---------------------------------------------------------------- Vínculos e pendências
RENDER.vinculos = () => {
  if (!S.vinculos) { api('GET', `/api/projetos/${S.pid}/vinculos`).then(v => { S.vinculos = v; render(); }).catch(e => aviso(e.message, true)); return '<p class="muted">Carregando…</p>'; }
  const temIfc = !!S.proj.ifc;
  const alvos = todosDestinos().filter(n => { const t = S.proj.trechos.find(x => x.id === trechoDaUnidade(n)); return (t?.ifc_guids || []).length; });
  const semIfc = Object.entries(S.vinculos).filter(([id]) => S.proj.trechos.some(t => t.id === id));
  const cabosPend = S.proj.cabos.filter(c => (S.res.cabos[c.tag]?.pendentes || []).length);
  const cabosErro = S.proj.cabos.filter(c => S.res.cabos[c.tag]?.erro);
  const cabosSeg = S.proj.cabos.filter(c => (S.res.cabos[c.tag]?.segregacao || []).length);
  const ausentes = S.proj.trechos.filter(t => t.ausente_no_ifc);
  return `<h2>Vínculos e pendências</h2>
  <h3>Trechos sem elemento no IFC (${semIfc.length})</h3>
  ${!temIfc ? '<p class="muted">Importe o IFC para poder vincular os trechos criados manualmente/planilha aos trechos do modelo.</p>' : semIfc.length ? `
  <p class="muted">Vincular junta o trecho ao trecho/compartimento do modelo: as rotas passam a apontar para o destino e o nome antigo vira apelido.</p>
  <table class="t"><thead><tr><th>Trecho do projeto</th><th>Cabos</th><th>Vincular a (sugestões primeiro)</th><th></th></tr></thead><tbody>
  ${semIfc.map(([id, sug], k) => `<tr><td><b>${esc(id)}</b></td><td class="num">${S.res.trechos[id]?.n_cabos ?? 0}</td>
    <td><select id="vinc-${k}">${[...sug, '──────────', ...alvos.filter(a => !sug.includes(a))].map(a => `<option${a.startsWith('───') ? ' disabled' : ''}>${esc(a)}</option>`).join('')}</select></td>
    <td><button class="peq" data-acao="vincular" data-id="${esc(id)}" data-k="${k}">Vincular</button> <button class="sec peq" data-ir-trecho="${esc(id)}">abrir</button></td></tr>`).join('')}</tbody></table>` : '<p class="muted">Todos os trechos têm elementos no IFC.</p>'}
  ${ausentes.length ? `<h3>Trechos que sumiram do IFC na última importação (${ausentes.length})</h3><p>${ausentes.map(t => `<span class="chip ruim" data-ir-trecho="${esc(t.id)}" style="cursor:pointer">${esc(t.id)}</span>`).join('')}</p>` : ''}
  <h3>Cabos com trecho não encontrado na rota (${cabosPend.length})</h3>
  ${cabosPend.length ? `<table class="t ord"><thead><tr><th>Cabo</th><th>Itens não encontrados</th><th></th></tr></thead><tbody>${cabosPend.map(c => `<tr><td>${esc(c.tag)}</td>
    <td>${S.res.cabos[c.tag].pendentes.map(x => `<span class="chip ruim">${esc(x)}</span>`).join('')}</td><td><button class="sec peq" data-acao="rota" data-tag="${esc(c.tag)}">editar rota</button></td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nenhum.</p>'}
  <h3>Cabos sem formação no catálogo (${cabosErro.length})</h3>
  ${cabosErro.length ? `<table class="t ord"><thead><tr><th>Cabo</th><th>Chave procurada</th><th>Erro</th><th></th></tr></thead><tbody>${cabosErro.map(c => `<tr><td>${esc(c.tag)}</td><td>${esc(S.res.cabos[c.tag].chave)}</td>
    <td class="aviso-linha">${esc(S.res.cabos[c.tag].erro)}</td><td>${S.res.cabos[c.tag].chave ? `<button class="sec peq" data-acao="cat-add" data-cod="${esc(S.res.cabos[c.tag].chave)}">criar no catálogo</button>` : ''}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nenhum.</p>'}
  <h3>Conflitos de segregação (${cabosSeg.length})</h3>
  ${cabosSeg.length ? `<table class="t ord"><thead><tr><th>Cabo</th><th>Aplicação</th><th>Trechos incompatíveis</th><th></th></tr></thead><tbody>${cabosSeg.map(c => `<tr><td>${esc(c.tag)}</td><td>${esc(c.aplicacao)}</td>
    <td>${S.res.cabos[c.tag].segregacao.map(x => `<span class="chip ruim">${esc(x)} (${esc(S.res.unidades[x]?.aplicacao)})</span>`).join('')}</td><td><button class="sec peq" data-acao="rota" data-tag="${esc(c.tag)}">editar rota</button></td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nenhum.</p>'}`;
};

// ---------------------------------------------------------------- Premissas
RENDER.premissas = () => {
  const p = S.proj.premissas, i = S.proj.info;
  return `<div class="duas" style="height:auto"><div class="esq" style="max-width:640px"><h2>Premissas de cálculo</h2>
    <div class="grade" style="grid-template-columns:260px 1fr">
      <label>Modo de cálculo</label>${sel('prem|modo', p.modo, [['legado', 'Legado — reproduz as planilhas'], ['corrigido', 'Corrigido — NBR 5410 e correções']])}
      <label title="Para cabos de BT que não têm tensão própria na aba Cabos">Tensão dos cabos de BT</label>${sel('prem|tensao_bt', p.tensao_bt || '',
        [['', 'Não definida (escolher por cabo)'], ...tensoesBT().map(t => [t, t])])}
      <label title="Vale para os cabos sem referência escolhida na aba Cabos">Cabos sem referência escolhida</label>${sel('prem|catalogo_preferido', p.catalogo_preferido || 'fabricante',
        [['fabricante', 'Catálogo de fabricante (ex.: Prysmian)'], ['planilha', 'Valores das planilhas antigas (legado)']])}
      <label title="Cabos de instrumentação sem referência escolhida na aba Cabos (catálogo Poliron). Formações sem ITA, como 1 par, usam MA/TA. O ITA tem, em média, Ø 11 % maior e 23 % mais peso">Instrumentação sem referência</label>${sel('prem|instrumentacao_padrao', p.instrumentacao_padrao || 'TA',
        [['TA', 'TA: blindagem total (fita de alumínio)'], ['ITA', 'ITA: blindagem individual por par e total']])}
      <label title="O que se soma à carga atual na verificação de carga com reserva">Carga com reserva em leitos</label>${sel('prem|carga_reserva', p.carga_reserva || 'exigida',
        [['cabos', 'Reserva cheia de cabos iguais aos do trecho (N-1997 9.1.3)'], ['exigida', 'Soma só a reserva exigida da carga admissível (ex.: 20 %)'], ['livre', 'Soma toda a largura livre (planilhas antigas)']])}
      <label title="Em leitos divididos por septo (ex.: C/I)">Carga em leitos com septo</label>${sel('prem|carga_septo', p.carga_septo || 'leito',
        [['leito', 'Leito inteiro: peso próprio + cabos dos dois lados'], ['separado', 'Cada lado com o peso do leito inteiro (planilhas antigas)']])}
      <label>Reserva em leitos [%]</label>${inp('prem|reserva_leito', p.reserva_leito, { tipo: 'pct' })}
      <label>Nº de camadas admitido</label>${inp('prem|camadas', p.camadas, { tipo: 'num' })}
      <label title="Carga de trabalho segura do fabricante (ensaio NBR IEC 61537) para o vão entre suportes do projeto; a N-1997 9.2.5.3 limita o vão a 3 m">Carga admissível [kg/m por 100 mm]</label>${inp('prem|kg_m_100mm', p.kg_m_100mm, { tipo: 'num' })}
      <label title="ABNT NBR 5410, 6.2.11.3.5: com várias camadas, até 3,5 dm³/m (cabos BF) ou 7 dm³/m (AF ou AF/R)">Volume combustível máx. [dm³/m]</label>${inp('prem|vol_comb_max', p.vol_comb_max, { tipo: 'num' })}
      <label>Reserva em eletrodutos [%]</label>${inp('prem|reserva_eletroduto', p.reserva_eletroduto, { tipo: 'pct' })}
      <label>Peso próprio padrão do leito [kg/m]</label>${inp('prem|carga_propria_padrao', p.carga_propria_padrao, { tipo: 'num' })}
    </div>
    <h3>Divisão dos leitos de Controle / Instrumentação (septo)</h3>
    <table class="t" style="max-width:460px"><thead><tr><th>Largura do leito [mm]</th><th>Controle (C) [mm]</th><th>Instrumentação (I) [mm]</th><th></th></tr></thead><tbody>
    ${(p.divisao_ci || []).map((l, k) => `<tr><td>${inp(`div|${k}|0`, l[0], { tipo: 'num' })}</td><td>${inp(`div|${k}|1`, l[1], { tipo: 'num' })}</td>
      <td>${inp(`div|${k}|2`, l[2], { tipo: 'num' })}</td><td><button class="perigo peq" data-acao="div-del" data-i="${k}">✕</button></td></tr>`).join('')}</tbody></table>
    <div style="display:flex;gap:6px;margin-top:6px"><button class="sec peq" data-acao="div-add">+ largura</button>
    <button class="peq" data-acao="dividir-ci">Aplicar a todos os leitos C/I</button></div>
    <p class="muted">Usada ao importar o IFC (trechos novos) e pelos botões "Dividir C/I". Largura fora da tabela: até 200 mm meio a meio; acima, instrumentação ≈ 1/3.
    "Aplicar a todos" sobrescreve as larguras dos compartimentos C e I de todos os leitos C/I.</p>
    <h3>Tipos de cabo criados no projeto</h3>
    ${tiposCabo().length ? `<table class="t" style="max-width:460px"><thead><tr><th>Código</th><th>Nome</th><th>Segregação</th><th></th></tr></thead><tbody>
    ${tiposCabo().map((t, k) => `<tr><td>${esc(t.codigo)}</td><td>${esc(t.nome)}</td><td>${esc((FAM_SEG.find(f => f[0] === t.familia) || ['', '–'])[1])}</td>
      <td><button class="perigo peq" data-acao="tipo-del" data-i="${k}" title="Excluir o tipo">✕</button></td></tr>`).join('')}</tbody></table>`
      : '<p class="muted">Nenhum. Crie em Cabos → Cadastrar cabo → "+ Outro tipo" (ex.: fibra óptica, cabo de rede).</p>'}
    <div class="card" style="margin-top:12px"><b>Diferenças do modo corrigido</b><ul class="lista-av">
      <li>Eletrodutos: limite de ocupação da NBR 5410 (53% 1 cabo, 31% 2 cabos, 40% 3 ou mais) em vez da reserva fixa.</li>
      <li>Carga com reserva usa a carga admissível sobreposta do trecho (a planilha ignorava a sobreposição).</li>
      <li>Comprimento do cabo soma também os eletrodutos da rota.</li></ul>
      <span class="muted">Detalhes em docs/ENGENHARIA_REVERSA.md.</span></div>
  </div><div class="dir"><h2>Dados do documento</h2>
    <div class="grade" style="grid-template-columns:120px 1fr">
      <label>Nome do projeto</label>${inp('proj|nome', S.proj.nome)}
      <label>Título</label>${inp('info|titulo', i.titulo)}<label>Documento</label>${inp('info|documento', i.documento)}
      <label>Revisão</label>${inp('info|revisao', i.revisao)}<label>Cliente</label>${inp('info|cliente', i.cliente)}
      <label>Unidade/Área</label>${inp('info|unidade', i.unidade)}<label>Responsável</label>${inp('info|responsavel', i.responsavel)}
      <label>Objetivo</label><textarea data-bind="info|objetivo" rows="4">${esc(i.objetivo)}</textarea></div>
    <p class="muted">Usados no cabeçalho da memória de cálculo (PDF) e do relatório Excel.</p></div></div>`;
};

// ---------------------------------------------------------------- Catálogo
// tensões de isolamento dos cabos de BT de fabricante no catálogo do projeto (maior primeiro)
function tensoesBT() {
  const vs = new Map();
  S.proj.catalogo.forEach(it => { if (it.marca && it.tensao_isolamento && /^BT-/i.test(it.codigo)) vs.set(norm(it.tensao_isolamento), it.tensao_isolamento); });
  return [...vs.values()].sort((a, b) => valTensao(b) - valTensao(a));
}
const rotuloItem = it => [it.marca, it.referencia].filter(Boolean).join(' ') || 'Planilha (legado)';
// "BT-1x3x95" → "3 × 95 mm²"; INST(P)/INST(T) contam pares/ternas
function formacaoTxt(codigo) {
  const m = /^(.*)-\d+[xX](\d+)[xX]([\d.,]+)$/.exec(String(codigo || '').trim());
  if (!m) return '';
  const n = +m[2], s = m[3].replace('.', ',');
  const un = /\(P\)/i.test(m[1]) ? (n === 1 ? ' par' : ' pares') : /\(T\)/i.test(m[1]) ? (n === 1 ? ' terna' : ' ternas') : '';
  return `${n}${un} × ${s} mm²`;
}
RENDER.catalogo = () => {
  const f = norm(S.filtroCat);
  const usados = new Set(Object.values(S.res.cabos).filter(r => !r.erro).map(r => norm(r.chave) + '|' + norm(r.referencia)));
  const faltando = [...new Set(Object.values(S.res.cabos).filter(r => r.erro && r.chave).map(r => r.chave))];
  const refs = [...new Set(S.proj.catalogo.map(rotuloItem))].sort();
  const lin = [];
  let n = 0;
  S.proj.catalogo.forEach((it, i) => {
    const rot = rotuloItem(it);
    if (S.filtroRef && rot !== S.filtroRef) return;
    if (f && !(norm(it.codigo).includes(f) || norm(rot).includes(f))) return;
    n++;
    if (lin.length >= 300) return;
    const b = k => `cat|${i}|${k}`;
    const emUso = usados.has(norm(it.codigo) + '|' + norm(rot));
    lin.push(`<tr><td style="min-width:120px">${inp(b('codigo'), it.codigo, { tipo: 'maius' })}</td>
      <td style="white-space:nowrap">${esc(formacaoTxt(it.codigo))}</td>
      <td style="min-width:80px">${inp(b('marca'), it.marca)}</td><td style="min-width:150px">${inp(b('referencia'), it.referencia)}</td>
      <td style="min-width:70px">${inp(b('tensao_isolamento'), it.tensao_isolamento)}</td>
      <td style="min-width:90px">${inp(b('isolacao'), it.isolacao)}</td><td style="min-width:90px">${inp(b('cobertura'), it.cobertura)}</td>
      <td style="width:70px">${inp(b('d_condutor'), it.d_condutor, { tipo: 'num' })}</td><td style="width:70px">${inp(b('esp_isolacao'), it.esp_isolacao, { tipo: 'num' })}</td>
      <td style="width:70px">${inp(b('d_externo'), it.d_externo, { tipo: 'num' })}</td><td style="width:70px">${inp(b('peso_kg_km'), it.peso_kg_km, { tipo: 'num' })}</td>
      <td style="width:70px">${inp(b('rcc'), it.rcc, { tipo: 'num' })}</td>
      <td style="text-align:center"><input type="checkbox" data-bind="${b('padrao')}"${it.padrao ? ' checked' : ''} title="usar esta referência quando o cabo não escolher"></td>
      <td class="muted" style="white-space:nowrap" title="${esc(it.documento || '')}">${esc(it.fonte || '')}</td>
      <td>${emUso ? '<span class="chip">em uso</span>' : ''}</td><td><button class="perigo peq" data-acao="cat-del" data-i="${i}">✕</button></td></tr>`);
  });
  return `<div class="filtros"><input id="filtro-cat" placeholder="Filtrar código ou referência (ex.: BT-1x3x95, Sintenax)…" value="${esc(S.filtroCat)}" style="width:280px">
    <select id="filtro-ref"><option value="">Todas as marcas/referências</option>${refs.map(r => `<option${S.filtroRef === r ? ' selected' : ''}>${esc(r)}</option>`).join('')}</select>
    <span class="muted">${n} de ${S.proj.catalogo.length} itens${n > lin.length ? ' — mostrando 300, use os filtros' : ''}</span><span style="flex:1"></span>
    <button class="sec" data-acao="cat-pdf">Importar catálogo de fabricante (PDF)</button>
    <button class="sec" data-acao="cat-trazer">Trazer itens do catálogo padrão</button>
    ${S.proj.catalogo.some(it => !it.marca) ? '<button class="perigo" data-acao="cat-sem-legado">Remover itens da planilha (legado)</button>' : ''}
    <button data-acao="cat-add">+ Item</button></div>
    ${faltando.length ? `<p class="aviso-linha">Formações usadas por cabos e ausentes do catálogo: ${faltando.map(k => `<a class="chip ruim" data-acao="cat-add" data-cod="${esc(k)}" style="cursor:pointer">+ ${esc(k)}</a>`).join('')}</p>` : ''}
    <p class="muted">Código = APLICAÇÃO-1xNºCONDUTORESxSEÇÃO, com a seção em mm² (ex.: CT-1x4x2,5 = 4 × 2,5 mm²; INST(P)-1x1x1,5 = 1 par × 1,5 mm²). Diâmetros em mm, peso em kg/km, resistência em Ω/km a 20 °C.
    Pode haver várias marcas/referências com o mesmo código: o cabo usa a referência escolhida na aba Cabos; sem escolha, a marcada como <b>padrão</b>;
    sem padrão, a de fabricante de maior tensão de isolamento (ex.: 0,6/1 kV antes de 450/750 V). A da planilha (legado) só entra quando nenhum fabricante tem a formação,
    ou se em Premissas a opção "Cabos sem referência escolhida" estiver em "planilhas antigas".</p>
    <div data-rola="cat" style="overflow:auto"><table class="t ord"><thead><tr><th>Código</th><th title="nº de condutores (ou pares/ternas) × seção">Formação</th><th>Marca</th><th>Referência</th><th>Tensão</th><th>Isolação</th><th>Cobertura</th>
    <th>Ø cond. [mm]</th><th>Esp. isol. [mm]</th><th>Ø ext. [mm]</th><th>Peso [kg/km]</th><th>R 20°C [Ω/km]</th><th>Padrão</th><th>Fonte</th><th></th><th></th></tr></thead>
    <tbody>${lin.join('')}</tbody></table></div>
    <input type="file" id="arq-catpdf" accept=".pdf" multiple hidden>`;
};

// ---------------------------------------------------------------- IFC / mapeamento
RENDER.ifc = () => {
  const ifc = S.proj.ifc;
  if (!ifc) return `<div class="vazio"><h2>Nenhum IFC importado</h2><p>O leitor é genérico: reconhece segmentos e conexões de bandeja/eletrocalha/eletroduto
    (IfcCableCarrierSegment/Fitting, IfcFlowSegment/Fitting, proxies com nomes típicos) e agrupa por TAG.</p><button data-acao="imp-ifc">Importar IFC</button></div>`;
  const d = ifc.diagnostico || {};
  const perfil = S.perfilEd ?? JSON.stringify(ifc.perfil, null, 2);
  const tagAtual = (ifc.perfil?.campos?.tag || [])[0] || '';
  const ms = ifc.modelos || [];
  return `<div class="duas" style="height:auto"><div class="esq"><h2>Arquivos IFC do projeto</h2>
    ${tabelaModelos(ms, true)}
    <p><button data-acao="imp-ifc">Adicionar arquivos IFC…</button></p>
    <p class="muted">Projeto separado por área (um IFC por CW, por exemplo): importe todos. Trechos com a mesma TAG em arquivos
    diferentes são somados, e bandejas que se encontram na divisa entre arquivos são ligadas automaticamente para a rota.
    Importar de novo um arquivo com o mesmo nome substitui o anterior.</p>
    <h2>Leitura</h2>
    <div class="grade"><label>Elementos</label><div>${Object.entries(d.contagem || {}).map(([k, v]) => `<span class="chip">${esc(k)}: ${v}</span>`).join('')}</div>
      <label>Conexões encontradas</label><div>${d.n_conexoes ?? ifc.n_conexoes}</div>
      <label>Trechos</label><div>${S.proj.trechos.filter(t => (t.ifc_guids || []).length).length}</div></div>
    <h3>Campo usado como TAG do trecho</h3>
    <p>Atual: <b>${esc(tagAtual)}</b></p>
    ${(d.candidatos_tag || []).length ? `<table class="t"><thead><tr><th>Propriedade candidata</th><th class="num">Cobertura</th><th class="num">Valores distintos</th><th>Exemplos</th><th></th></tr></thead><tbody>
    ${d.candidatos_tag.map(c => `<tr><td>${esc(c.campo)}</td><td class="num">${pct(c.cobertura)}</td><td class="num">${c.distintos}</td><td class="muted">${esc((c.exemplos || []).slice(0, 3).join(' · '))}</td>
      <td><button class="sec peq" data-acao="usar-tag" data-campo="${esc(c.campo)}">usar este</button></td></tr>`).join('')}</tbody></table>` : '<p class="muted">Sem candidatos.</p>'}
    <h3>Avisos (${(d.avisos || []).length})</h3><ul class="lista-av">${(d.avisos || []).map(a => `<li class="aviso-linha">${esc(a)}</li>`).join('') || '<li class="muted">Nenhum</li>'}</ul>
  </div><div class="dir"><h2>Perfil de mapeamento</h2>
    <p class="muted">Diz onde estão TAG, largura, altura, diâmetro etc. Cada campo aceita uma lista de candidatos em ordem:
    <code>Pset.Propriedade</code>, <code>*.Propriedade</code> (qualquer pset) ou <code>@Name</code>/<code>@TypeName</code>/<code>@ObjectType</code>.
    <code>agrupamento</code> monta o nome do trecho ({tag}, {largura}); <code>regras_aplicacao</code> define a aplicação e os compartimentos por expressão regular.</p>
    <textarea class="json" id="perfil-json" spellcheck="false">${esc(perfil)}</textarea>
    <div style="display:flex;gap:6px;margin-top:6px"><button data-acao="reler-ifc">Reler IFC com este perfil</button>
    <button class="sec" data-acao="perfil-padrao">Restaurar padrão</button><button class="sec" data-acao="perfil-baixar">Baixar perfil (.json)</button>
    <button class="sec" data-acao="perfil-carregar">Carregar perfil…</button></div>
    <p class="muted">Reler mantém as edições feitas nos trechos (aplicação, sobreposições, compartimentos) e as rotas dos cabos.</p>
    <input type="file" id="arq-perfil" accept=".json" hidden></div></div>`;
};

function tabelaModelos(ms, acoes) {
  if (!ms.length) return '<p class="muted">Nenhum arquivo.</p>';
  return `<table class="t"><thead><tr><th>Arquivo</th><th>Schema</th><th class="num">Elementos</th><th class="num">Trechos</th>
    <th class="num" title="Ligações encontradas entre bandejas deste arquivo e de outros arquivos do projeto">Ligações na divisa</th><th>Importado em</th>${acoes ? '<th></th>' : ''}</tr></thead><tbody>
    ${ms.map(m => `<tr><td>${esc(m.nome)}</td><td>${esc(m.schema || '')}</td><td class="num">${m.n_elementos ?? '–'}</td>
      <td class="num">${m.n_trechos ?? '–'}</td><td class="num">${m.ligacoes_entre_arquivos ?? '–'}</td>
      <td>${esc((m.importado_em || '').replace('T', ' '))}</td>
      ${acoes ? `<td style="white-space:nowrap"><button class="sec peq" data-acao="ifc-subst" data-mid="${esc(m.id)}" title="Trocar por uma versão nova deste arquivo">Substituir…</button>
        <button class="sec peq perigo" data-acao="ifc-remover" data-mid="${esc(m.id)}">Remover</button></td>` : ''}</tr>`).join('')}</tbody></table>`;
}
function arquivosDoTrecho(t) {
  const pm = Object.keys(t.ifc_por_modelo || {});
  const ms = S.proj.ifc?.modelos || [];
  if (ms.length < 2 || !pm.length) return '';
  return ' · ' + (pm.length > 1 ? 'nos arquivos ' : 'no arquivo ') + pm.map(id => esc(ms.find(m => m.id === id)?.nome || id)).join(' + ');
}

// ---------------------------------------------------------------- importações
async function enviarArquivo(rota, arq, extra = {}) {
  await flush();
  const fd = new FormData();
  const lista = [].concat(arq || []);
  lista.forEach(a => fd.append('arquivo', a));
  Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
  aviso('Processando ' + (lista.length > 1 ? `${lista.length} arquivos` : (lista[0]?.name || '')) + '…', false, 600000);
  const d = await api('POST', `/api/projetos/${S.pid}/${rota}`, fd, true);
  $('#aviso').hidden = true;
  aplicarEstado(d); S.vinculos = null; S.viewerUrl = rota === 'ifc' ? null : S.viewerUrl;
  await listarProjetos(S.pid);
  render();
  return d;
}
function listaHtml(t, lst, max = 40) {
  if (!lst || !lst.length) return '';
  return `<p><b>${t} (${lst.length}):</b> ${lst.slice(0, max).map(x => `<span class="chip">${esc(typeof x === 'string' ? x : JSON.stringify(x))}</span>`).join('')}${lst.length > max ? ' …' : ''}</p>`;
}
async function importarIfc(arqs, extra = {}) {
  const d = await enviarArquivo('ifc', arqs, extra);
  const r = d.relatorio_ifc, dg = d.projeto.ifc.diagnostico;
  const ms = d.projeto.ifc.modelos || [];
  const enviados = new Set((r.arquivos || []).map(a => a.arquivo));
  modal(`<h2>${enviados.size > 1 ? `${enviados.size} arquivos IFC importados` : 'IFC importado'}</h2>
    ${tabelaModelos(ms.filter(m => enviados.has(m.nome)), false)}
    <p>O projeto tem agora ${ms.length} ${ms.length > 1 ? 'arquivos IFC' : 'arquivo IFC'}, com ${Object.entries(dg.contagem || {}).map(([k, v]) => `${esc(k)}: ${v}`).join(', ')}; ${dg.n_conexoes} conexões.</p>
    ${listaHtml('Trechos novos', r.novos)}${listaHtml('Trechos atualizados', r.atualizados)}${listaHtml('Trechos que sumiram do IFC', r.ausentes)}
    ${(dg.avisos || []).length ? `<h3>Avisos</h3><ul class="lista-av">${dg.avisos.slice(0, 15).map(a => `<li class="aviso-linha">${esc(a)}</li>`).join('')}</ul>` : ''}
    <p class="muted">Confira na aba IFC / Mapeamento se a TAG e as larguras foram lidas do campo certo.</p>
    <button data-acao="fechar-modal">OK</button> <button class="sec" data-acao="ir-aba" data-aba="modelo">Ver no 3D</button>`);
}
async function importarPlanilha(arq) {
  const d = await enviarArquivo('planilha', arq);
  const r = d.relatorio_planilha || {};
  const outros = Object.entries(r).filter(([k, v]) => !Array.isArray(v) && typeof v !== 'object');
  modal(`<h2>Planilha importada</h2><p>${esc(arq.name)}</p>
    ${outros.map(([k, v]) => `<div><b>${esc(k)}:</b> ${esc(v)}</div>`).join('')}
    ${Object.entries(r).filter(([, v]) => Array.isArray(v)).map(([k, v]) => listaHtml(k.replace(/_/g, ' '), v)).join('')}
    <p class="muted">Se o IFC já foi importado, use a aba Vínculos para casar trechos da planilha com os do modelo.</p>
    <button data-acao="fechar-modal">OK</button> <button class="sec" data-acao="ir-aba" data-aba="vinculos">Ir para Vínculos</button>`);
}
async function importarCatalogoPdf(arqs) {
  await flush();
  const fd = new FormData();
  arqs.forEach(a => fd.append('arquivo', a));
  aviso('Lendo ' + arqs.length + ' catálogo(s)…', false, 120000);
  const d = await api('POST', `/api/projetos/${S.pid}/catalogo_pdf`, fd, true);
  $('#aviso').hidden = true;
  aplicarEstado(d); render();
  modal(`<h2>Catálogos importados</h2><table class="t"><thead><tr><th>Arquivo</th><th>Marca / referência</th><th>Tensão</th><th>Aplicação</th><th class="num">Cabos</th><th class="num">Novos</th><th class="num">Atualizados</th></tr></thead><tbody>
    ${d.relatorio_catalogo.map(r => `<tr><td>${esc(r.arquivo)}</td><td>${esc(r.marca + ' ' + r.referencia)}</td><td>${esc(r.tensao)}</td><td>${esc(r.aplicacao)}</td>
      <td class="num">${r.itens}</td><td class="num">${r.novos}</td><td class="num">${r.atualizados}</td></tr>
      ${r.avisos.length ? `<tr><td colspan="7" class="aviso-linha">${r.avisos.map(esc).join('<br>')}</td></tr>` : ''}`).join('')}</tbody></table>
    <p class="muted">A aplicação (BT, CT, CTBL, INST…) é sugerida pelo nome do produto. Se estiver errada, corrija o código dos itens na aba Catálogo
    (filtre pela referência). Para um cabo usar estes dados, escolha a referência na aba Cabos ou marque a referência como padrão.</p>
    <button data-acao="fechar-modal">OK</button>`);
}
async function importarLista(arq, secoes) {
  if (secoes === undefined) {
    // lista com seções (ex.: "3- Cabos de Controle e Instrumentação"): escolher quais importar
    const fd = new FormData(); fd.append('arquivo', arq); fd.append('previa', '1');
    const pv = await api('POST', `/api/projetos/${S.pid}/lista_cabos`, fd, true);
    if ((pv.secoes || []).filter(s => s.nome).length > 1) {
      S.listaPendente = { arq, secoes: pv.secoes };
      modal(`<h2>Importar lista de cabos</h2><p>${esc(arq.name)}: ${pv.cabos} cabos em ${pv.secoes.length} seções. Marque as que entram no projeto:</p>
        <div class="lista-secoes">${pv.secoes.map((s, i) => `<label><input type="checkbox" class="sec-lista" data-i="${i}" checked>
          ${esc(s.nome || 'Sem seção')} <span class="muted">(${s.cabos})</span></label>`).join('')}</div>
        <p class="muted">Colunas reconhecidas: ${(pv.colunas || []).map(esc).join(', ')}</p>
        <div style="display:flex;gap:6px"><button data-acao="lista-ok">Importar</button><button class="sec" data-acao="fechar-modal">Cancelar</button></div>`);
      return;
    }
  }
  const d = await enviarArquivo('lista_cabos', arq, secoes ? { secoes: JSON.stringify(secoes) } : {});
  const r = d.relatorio_lista;
  modal(`<h2>Lista de cabos importada</h2><p>${esc(arq.name)}: ${r.novos} novos, ${r.atualizados} atualizados, ${r.ignorados} linhas ignoradas${r.fora_das_secoes ? `, ${r.fora_das_secoes} de seções não marcadas` : ''}.</p>
    ${listaHtml('Sem formação na lista (fica com erro até completar)', r.sem_formacao, 30)}
    ${listaHtml('Formação não reconhecida', r.formacao_nao_reconhecida, 30)}
    ${listaHtml('Sem aplicação definida', r.sem_aplicacao, 30)}
    <p class="muted">Colunas reconhecidas: ${(r.colunas || []).map(esc).join(', ')}. Aplicação, nº de cabos/condutores e montagem saem da formação
    (ex.: 1x4C, 1x1P, 3x1C, 2x(3x1C)) e da isolação (ex.: PVC 500V, HEPR 0,6/1kV). Confira na aba Cabos.</p><button data-acao="fechar-modal">OK</button>`);
}

// ---------------------------------------------------------------- ações (cliques)
const ACOES = {
  'novo': novoProjeto,
  'assist-criar': assistCriar,
  'assist-prox': () => { S.assist.passo = Math.min(S.assist.passo + 1, PASSOS_ASSIST.length - 1); S.assist.listaPrevia = null; renderAssist(); },
  'assist-volta': () => { S.assist.passo = Math.max(S.assist.passo - 1, 1); S.assist.listaPrevia = null; renderAssist(); },
  'assist-ifc': () => $('#assist-arq-ifc').click(),
  'assist-lista': () => $('#assist-arq-lista').click(),
  'assist-lista-cancela': () => { S.assist.listaPrevia = null; renderAssist(); },
  'assist-lista-ok': () => {
    const pv = S.assist.listaPrevia;
    const marcadas = $$('.sec-assist').filter(x => x.checked).map(x => pv.secoes[+x.dataset.i].nome);
    if (!marcadas.length) return aviso('Marque ao menos uma seção.', true);
    return assistImportarLista(pv.arq, marcadas);
  },
  'assist-ir': el => { S.assist = null; fecharModal(); S.aba = el.dataset.aba; render(); },
  'assist-fim': () => { S.assist = null; fecharModal(); S.aba = 'painel'; render(); },
  'fechar-modal': fecharModal,
  'ir-aba': el => { fecharModal(); S.aba = el.dataset.aba; render(); },
  'imp-ifc': () => { S.substituirIfc = null; $('#arq-ifc').click(); },
  'ifc-subst': el => { S.substituirIfc = el.dataset.mid; $('#arq-ifc').click(); },
  'ifc-remover': async el => {
    const m = (S.proj.ifc?.modelos || []).find(x => x.id === el.dataset.mid);
    if (!m || !confirm(`Tirar "${m.nome}" do projeto?\n\nOs trechos que só existem nesse arquivo ficam marcados como ausentes; cabos e rotas não são apagados.`)) return;
    await flush();
    const d = await api('DELETE', `/api/projetos/${S.pid}/ifc/${encodeURIComponent(m.id)}`);
    aplicarEstado(d); S.viewerUrl = null; render();
    const n = d.relatorio_remocao.ausentes.length;
    aviso(`"${m.nome}" removido.` + (n ? ` ${n} trechos ficaram ausentes do modelo.` : ''), false, 7000);
  },
  'imp-planilha': () => $('#arq-planilha').click(),
  'imp-lista': () => $('#arq-lista').click(),
  'lista-ok': async () => {
    const pl = S.listaPendente; if (!pl) return;
    const marcadas = [...document.querySelectorAll('.sec-lista')].filter(c => c.checked).map(c => pl.secoes[+c.dataset.i].nome);
    if (!marcadas.length) { aviso('Marque ao menos uma seção.', true); return; }
    fecharModal(); S.listaPendente = null;
    await importarLista(pl.arq, marcadas);
  },
  'novo-trecho': () => {
    const id = (prompt('Nome (TAG) do trecho, ex.: LT F-101(600):') || '').trim(); if (!id) return;
    if (S.proj.trechos.some(t => norm(t.id) === norm(id))) return aviso('Já existe um trecho com esse nome.', true);
    const m = id.match(/\((\d+)\)\s*$/);
    S.proj.trechos.push({ id, tipo: 'leito', aplicacao: '', largura: m ? +m[1] : null, altura: null, diametro_mm: null, diametro_pol: '',
      carga_propria: null, comprimento: null, compartimentos: [], ov_reserva: null, ov_camadas: null, ov_kg_m_100mm: null, ov_vol_comb: null,
      apelidos: [], origem: 'manual', obs: '', ifc_guids: [] });
    S.selTrecho = id; salvar(); render();
  },
  'excluir-trecho': el => {
    const id = el.dataset.id;
    const n = S.res.trechos[id]?.n_cabos || 0;
    if (!confirm(`Excluir o trecho ${id}?${n ? ` ${n} cabo(s) passam por ele; a rota manterá o nome como pendência.` : ''}`)) return;
    S.proj.trechos = S.proj.trechos.filter(t => t.id !== id); S.selTrecho = null; salvar(); render();
  },
  'renomear': async el => {
    const novo = $('#novo-nome-trecho').value.trim(); if (!novo || novo === el.dataset.id) return;
    await flush();
    aplicarEstado(await api('POST', `/api/projetos/${S.pid}/renomear`, { antigo: el.dataset.id, novo }));
    S.selTrecho = novo; aviso('Trecho renomeado; rotas atualizadas e nome antigo guardado como apelido.'); render();
  },
  'add-comp': el => {
    const t = S.proj.trechos.find(x => x.id === el.dataset.id); t.compartimentos = t.compartimentos || [];
    const suf = t.compartimentos.length ? 'B' + (t.compartimentos.length + 1) : 'A';
    t.compartimentos.push({ sufixo: suf, largura: t.compartimentos.length ? 0 : (t.largura || 0) / 2, aplicacao: t.aplicacao || '', apelidos: [] });
    salvar(); render();
  },
  'del-comp': el => { const t = S.proj.trechos.find(x => x.id === el.dataset.id); t.compartimentos.splice(+el.dataset.i, 1); salvar(); render(); },
  'ver3d-trecho': el => destacar(el.dataset.id),
  'add-cabo-unid': el => {
    const uid = el.dataset.id, campo = $(`[data-add-cabo="${CSS.escape(uid)}"]`);
    const tag = campo.value.trim(); if (!tag) return;
    let c = S.proj.cabos.find(x => norm(x.tag) === norm(tag));
    if (!c) { if (!confirm(`Cabo ${tag} não existe. Criar?`)) return; c = novoCabo(tag); }
    c.rota = c.rota || [];
    if (!c.rota.some(x => norm(x) === norm(uid))) c.rota.push(uid);
    campo.value = ''; salvar();
  },
  'tirar-cabo': el => {
    const c = S.proj.cabos.find(x => x.tag === el.dataset.tag), uid = el.dataset.id, idx = indiceNomes();
    const t = trechoDaUnidade(uid);
    c.rota = (c.rota || []).filter(x => { const a = idx.get(norm(x)); return !a || (a.id !== uid && !(a.tipo === 'trecho' && a.id === t)); });
    salvar();
  },
  'novo-cabo': () => abrirCadastro(),
  'cad-op': el => { const k = el.dataset.k, v = el.dataset.v; if (S.cad.form === 'item') S.cad.form = null; S.cad[k] = String(S.cad[k]) === v ? null : (k === 'n' || k === 's' ? numOu(v) : v); S.cad.sel = null; renderCad(); },
  'cad-sel': el => { S.cad.sel = +el.dataset.i; renderCad(); },
  'tipo-del': el => {
    const t = tiposCabo()[+el.dataset.i], usado = S.proj.cabos.filter(c => norm(c.aplicacao) === norm(t.codigo)).length;
    if (!confirm(`Excluir o tipo ${t.nome} (${t.codigo})?` + (usado ? `

${usado} cabos usam esse tipo; eles continuam, mas deixam de ser checados na segregação.` : ''))) return;
    S.proj.premissas.tipos_cabo = tiposCabo().filter((_, k) => k !== +el.dataset.i); salvar(); render();
  },
  'cad-novo-tipo': () => { S.cad.form = S.cad.form === 'tipo' ? null : 'tipo'; renderCad('nt-nome'); },
  'cad-form-fechar': () => { S.cad.form = null; renderCad(); },
  'cad-tipo-ok': () => {
    const t = S.cad.nt, nome = t.nome.trim(), cod = t.codigo.trim().toUpperCase().replace(/\s+/g, '');
    if (!nome) { aviso('Dê um nome ao tipo (ex.: Fibra óptica).', true); return $('#nt-nome')?.focus(); }
    if (!/^[A-Z][A-Z0-9()]{0,11}$/.test(cod)) { aviso('Código: letras e números, começando por letra (ex.: FO).', true); return $('#nt-codigo')?.focus(); }
    if (/^(MT|BT|CT|INST)/.test(cod)) { aviso('Os códigos que começam com MT, BT, CT e INST já são de Força, Controle e Instrumentação.', true); return $('#nt-codigo')?.focus(); }
    if (tiposCabo().some(x => x.codigo.toUpperCase() === cod)) { aviso(`Já existe o tipo ${cod}.`, true); return $('#nt-codigo')?.focus(); }
    S.proj.premissas.tipos_cabo = [...tiposCabo(), { codigo: cod, nome, familia: t.familia }];
    salvar();
    Object.assign(S.cad, { form: null, nt: { nome: '', codigo: '', familia: 'INST' }, fam: 'X:' + cod, tens: null, vari: null, n: null, s: null, sel: null });
    renderCad();
    aviso(`Tipo ${nome} (${cod}) criado. Agora cadastre o cabo dele no catálogo.`, false, 6000);
  },
  'cad-novo-item': el => {
    const c = S.cad;
    if (!c.fam) return aviso('Escolha antes o tipo do cabo (ou crie um).', true);
    const vs = VARIANTES[c.fam];
    c.nv = { tens: c.tens && !/^Não informada/.test(c.tens) ? c.tens : '', vari: c.vari || (vs ? vs[0] : ''), n: c.n ?? '', s: c.s ?? '',
      marca: '', ref: '', d: c.d || '', peso: '', dc: '' };
    c.form = 'item'; renderCad(el?.dataset?.foco || 'nv-tens');
  },
  'cad-item-ok': () => {
    const c = S.cad, nv = c.nv, cod = codigoNovo(c);
    const d = numOu(nv.d), peso = numOu(nv.peso), dc = numOu(nv.dc);
    if (!cod) { aviso('Informe o nº de condutores e a seção.', true); return $(vazio(nv.n) ? '#nv-n' : '#nv-s')?.focus(); }
    if (!(d > 0)) { aviso('Informe o diâmetro externo do cabo.', true); return $('#nv-d')?.focus(); }
    if (!(peso > 0)) { aviso('Informe o peso do cabo em kg/km.', true); return $('#nv-peso')?.focus(); }
    if (dc && dc >= d) { aviso('O Ø do condutor deve ser menor que o Ø externo.', true); return $('#nv-dc')?.focus(); }
    const marca = nv.marca.trim(), ref = nv.ref.trim() || (marca ? '' : 'Genérico');
    const igual = S.proj.catalogo.findIndex(x => norm(x.codigo) === norm(cod) && norm(rotuloItem(x)) === norm([marca, ref].filter(Boolean).join(' ')));
    if (igual >= 0) { aviso(`${cod} ${[marca, ref].filter(Boolean).join(' ')} já está no catálogo; foi escolhido.`, false, 6000); }
    else {
      const tens = nv.tens.trim().replace(/\s*(k?V)$/i, ' $1');
      S.proj.catalogo.push({ codigo: cod, d_condutor: dc || null, d_externo: d, peso_kg_km: peso, marca, referencia: ref,
        tensao_isolamento: tens || null, ...(c.fam === 'F' ? { condutor: nv.vari } : {}), padrao: false, fonte: 'Cadastro manual' });
      salvar();
    }
    const i = igual >= 0 ? igual : S.proj.catalogo.length - 1, f = infoItem(S.proj.catalogo[i]);
    Object.assign(c, { form: null, nv: null, tens: f.tens, vari: f.vari, n: f.n, s: f.s, sel: i, d: '' });
    renderCad('cad-qtd');
  },
  'cad-mont': el => { S.cad.mont = el.dataset.v; renderCad(); },
  'cad-ok': () => {
    const c = S.cad, tag = c.tag.trim();
    if (!tag) { aviso('Informe a TAG do cabo.', true); return $('#cad-tag')?.focus(); }
    if (S.proj.cabos.some(x => norm(x.tag) === norm(tag))) { aviso(`Já existe um cabo com a TAG ${tag}.`, true); return $('#cad-tag')?.focus(); }
    const it = c.sel !== null ? S.proj.catalogo[c.sel] : null;
    if (!it) return aviso('Escolha um cabo na lista do catálogo.', true);
    const f = infoItem(it);
    const variasRefs = S.proj.catalogo.filter(x => norm(x.codigo) === norm(it.codigo)).length > 1;
    Object.assign(novoCabo(tag), { aplicacao: f.pre, n_condutores: f.n, secao: f.s, n_cabos: Math.max(1, Math.round(numOu(c.qtd, 1))),
      montagem: c.mont, origem: c.origem.trim(), destino: c.destino.trim(), referencia: variasRefs ? rotuloItem(it) : '',
      tensao: it.marca && it.tensao_isolamento ? it.tensao_isolamento : '' });
    fecharModal(); S.cad = null; S.filtroC = ''; salvar(); render();
    aviso(`Cabo ${tag} cadastrado. Defina a rota clicando em "(definir rota)" na tabela.`, false, 6000);
  },
  'del-cabo': el => { const c = S.proj.cabos[+el.dataset.i]; if (!confirm('Excluir o cabo ' + c.tag + '?')) return; S.proj.cabos.splice(+el.dataset.i, 1); salvar(); render(); },
  'rota': el => abrirRota(el.dataset.tag),
  'rota-sobe': el => { const i = +el.dataset.i, r = S.rotaEd.rota; if (i > 0) [r[i - 1], r[i]] = [r[i], r[i - 1]]; desenharRota(); },
  'rota-desce': el => { const i = +el.dataset.i, r = S.rotaEd.rota; if (i < r.length - 1) [r[i + 1], r[i]] = [r[i], r[i + 1]]; desenharRota(); },
  'rota-tira': el => { S.rotaEd.rota.splice(+el.dataset.i, 1); desenharRota(); },
  'rota-add': () => {
    const v = $('#rota-add').value; const novos = v.split(/[;\n]+/).map(s => s.trim()).filter(Boolean);
    novos.forEach(n => { if (!S.rotaEd.rota.some(x => norm(x) === norm(n))) S.rotaEd.rota.push(n); });
    desenharRota(); $('#rota-add')?.focus();
  },
  'rota-limpa-pend': () => { S.proj.cabos.find(x => x.tag === S.rotaEd.tag).rota_pendente = []; salvar(); desenharRota(); },
  'rota-ordenar': async () => {
    await flush();
    const r = await api('POST', `/api/projetos/${S.pid}/ordenar_rota`, { rota: S.rotaEd.rota, ponte_max: numOu($('#ra-ponte')?.value, 0) });
    S.rotaEd.rota = r.rota;
    desenharRota(r.continua ? 'Rota contínua no modelo.' : `Rota com ${r.partes} partes desconectadas no modelo.${(r.fora_do_modelo || []).length ? ' Fora do modelo: ' + r.fora_do_modelo.join(', ') : ''}`);
  },
  'rota-auto': async () => {
    await flush();
    const c = S.proj.cabos.find(x => x.tag === S.rotaEd.tag), ed = S.rotaEd;
    ed.de = $('#ra-de').value.trim(); ed.ate = $('#ra-ate').value.trim(); ed.seg = $('#ra-seg').checked;
    ed.ponte = S.ultimaPonte = numOu($('#ra-ponte').value, 0);
    const r = await api('POST', `/api/projetos/${S.pid}/rota_auto`, { origem: ed.de, destino: ed.ate, aplicacao: c.aplicacao || '', segregar: ed.seg, ponte_max: ed.ponte });
    if (!r.ok) return desenharRota('Rota automática: ' + esc(r.erro) + (ed.ponte ? '' : ' Tente permitir pular lacunas do modelo.'));
    ed.rota = r.rota_compartimentos || r.rota;
    const lac = (r.lacunas || []).map(l => `${esc(l.entre[0])} ↔ ${esc(l.entre[1])} (${fmt(l.distancia, 2)} m)`);
    desenharRota(`Rota automática: ${r.rota.length} trechos, ${fmt(r.comprimento, 1)} m.${lac.length ? ' Atravessa lacuna(s) do modelo: ' + lac.join('; ') + ' — corrija o modelo ou confirme.' : ''} Revise e clique em Aplicar.`);
  },
  'rota-3d': () => { const g = guidsDeNomes(S.rotaEd.rota.map(x => { const a = indiceNomes().get(norm(x)); return a ? a.id : x; })); fecharModal(); if (!g.length) return aviso('Rota sem elementos no IFC.', true); S.destaque = new Set(g); S.destaqueNome = 'Rota de ' + S.rotaEd.tag; S.aba = 'modelo'; render(); setTimeout(() => S.viewer && S.viewer.enquadrar(g), 50); },
  'rota-salvar': () => { const c = S.proj.cabos.find(x => x.tag === S.rotaEd.tag); c.rota = S.rotaEd.rota; fecharModal(); salvar(); },
  'destacar': () => destacar($('#busca3d').value),
  'limpar-destaque': () => { S.destaque = null; RENDER.modelo(); },
  'enquadrar-destaque': () => S.viewer && S.viewer.enquadrar([...S.destaque]),
  'enquadrar': () => S.viewer && S.viewer.enquadrar(),
  'vincular': async el => {
    const destino = $('#vinc-' + el.dataset.k).value;
    await flush();
    const d = await api('POST', `/api/projetos/${S.pid}/vincular`, { origem: el.dataset.id, destino });
    aplicarEstado(d); S.vinculos = null; await listarProjetos(S.pid);
    aviso(`${el.dataset.id} → ${destino}: ${d.relatorio_vinculo.rotas_alteradas} rota(s) atualizada(s).`); render();
  },
  'cat-add': el => {
    const cod = el.dataset.cod || (prompt('Código (ex.: BT-1x3x95):') || '').trim().toUpperCase(); if (!cod) return;
    S.proj.catalogo.unshift({ codigo: cod, d_condutor: null, d_externo: null, peso_kg_km: null });
    S.filtroCat = cod; S.aba = 'catalogo'; salvar(); render();
  },
  'div-add': () => { S.proj.premissas.divisao_ci = S.proj.premissas.divisao_ci || []; S.proj.premissas.divisao_ci.push([null, null, null]); salvar(); render(); },
  'div-del': el => { S.proj.premissas.divisao_ci.splice(+el.dataset.i, 1); salvar(); render(); },
  'dividir-ci': async el => {
    const id = el.dataset.id;
    if (id) {
      const t = S.proj.trechos.find(x => x.id === id);
      if (!(t.compartimentos || []).length) t.compartimentos = [{ sufixo: 'C', largura: null, aplicacao: 'CT', apelidos: [] }, { sufixo: 'I', largura: null, aplicacao: 'INST', apelidos: [] }];
      salvar();
    } else if (!confirm('Sobrescrever as larguras C e I de todos os leitos C/I pela tabela?')) return;
    await flush();
    const d = await api('POST', `/api/projetos/${S.pid}/dividir_ci`, id ? { trechos: [id] } : {});
    aplicarEstado(d);
    const n = d.relatorio_divisao.alterados.length;
    aviso(id ? (n ? 'Compartimentos ajustados pela tabela.' : 'Já estava conforme a tabela (ou o trecho não tem compartimentos C e I).') : `${n} leito(s) C/I ajustado(s).`);
    render();
  },
  'cat-pdf': () => $('#arq-catpdf').click(),
  'cat-trazer': async () => {
    await flush();
    const d = await api('POST', `/api/projetos/${S.pid}/catalogo_padrao`, {});
    aplicarEstado(d); render();
    aviso(`Catálogo padrão: ${d.relatorio_catalogo.novos} itens novos, ${d.relatorio_catalogo.atualizados} atualizados.`);
  },
  'cat-del': el => { S.proj.catalogo.splice(+el.dataset.i, 1); salvar(); render(); },
  'cat-sem-legado': () => {
    const leg = S.proj.catalogo.filter(it => !it.marca);
    if (!confirm(`Remover os ${leg.length} itens da planilha (legado) do catálogo deste projeto?\n\nCabos cuja formação só existe no legado (ex.: instrumentação) ficam com erro até o item ser importado ou criado.`)) return;
    S.proj.catalogo = S.proj.catalogo.filter(it => it.marca);
    if (S.filtroRef === 'Planilha (legado)') S.filtroRef = '';
    salvar(); render();
  },
  'usar-tag': el => {
    const pf = JSON.parse(S.perfilEd ?? JSON.stringify(S.proj.ifc.perfil));
    pf.campos.tag = [el.dataset.campo, ...pf.campos.tag.filter(x => x !== el.dataset.campo)];
    S.perfilEd = JSON.stringify(pf, null, 2); render(); aviso('Campo colocado em 1º lugar no perfil. Clique em "Reler IFC com este perfil".');
  },
  'reler-ifc': async () => {
    let pf; try { pf = JSON.parse($('#perfil-json').value); } catch (e) { return aviso('JSON do perfil inválido: ' + e.message, true); }
    S.perfilEd = null;
    await flush();
    const d = await enviarArquivo('ifc', null, { perfil: JSON.stringify(pf) });
    const r = d.relatorio_ifc; aviso(`IFC relido: ${r.novos.length} trechos novos, ${r.atualizados.length} atualizados, ${r.ausentes.length} ausentes.`, false, 7000);
  },
  'perfil-padrao': async () => { S.perfilEd = JSON.stringify(await api('GET', '/api/perfil_padrao'), null, 2); render(); },
  'perfil-baixar': () => {
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([$('#perfil-json').value], { type: 'application/json' }));
    a.download = 'perfil_ifc.json'; a.click();
  },
  'perfil-carregar': () => $('#arq-perfil').click(),
};
function novoCabo(tag) {
  const c = { tag, aplicacao: '', secao: null, n_cabos: 1, n_condutores: null, montagem: 'L', rota: [], rota_pendente: [], origem: '', destino: '', fonte: 'manual', obs: '' };
  S.proj.cabos.push(c); return c;
}

// ---------------------------------------------------------------- cadastro de cabo guiado: tipo → tensão → formação, filtrando o catálogo
const NOMES_TIPO = { F: 'Força', C: 'Controle', I: 'Instrumentação', R: 'Rede' };
const ORDEM_CAD = ['fam', 'tens', 'vari', 'n', 's'];
// tipos criados pelo usuário (premissas.tipos_cabo): { codigo: 'FO', nome: 'Fibra óptica', familia: 'INST' | 'CONTROLE' | 'FORCA' | 'REDE' | '' }
const FAM_SEG = [['INST', 'Instrumentação'], ['CONTROLE', 'Controle'], ['FORCA', 'Força'], ['REDE', 'Rede'], ['', 'Nenhuma (passa em qualquer leito)']];
const tiposCabo = () => S.proj.premissas.tipos_cabo || [];
const nomeTipo = v => NOMES_TIPO[v] || tiposCabo().find(t => 'X:' + t.codigo === v)?.nome || String(v).replace(/^X:/, '');
const ordemTipo = v => { const i = 'FCIR'.indexOf(v); return i < 0 ? 4 : i; };
const numBr = v => String(v).replace('.', ',');
const VARIANTES = { F: ['Cobre', 'Alumínio'], C: ['Sem blindagem', 'Blindado'], I: ['Pares', 'Ternas'], R: ['UTP'] };
// lê do código do catálogo o tipo, a tensão e a formação ("MT8,7/15-1X3x120", "CTBL-1x4x2,5"…)
function infoItem(it) {
  const m = /^(.*)-\d+[xX](\d+)[xX]([\d.,]+)$/.exec(String(it.codigo || '').trim());
  if (!m) return null;
  const pre = m[1].toUpperCase(), n = +m[2], s = numOu(m[3]);
  let fam, tens = '', vari = '';
  if (pre.startsWith('MT')) {
    fam = 'F'; const al = pre.startsWith('MTAL'); vari = al ? 'Alumínio' : 'Cobre';
    tens = pre.slice(al ? 4 : 2).replace(/^(\d+),(\d+)$/, '$1/$2') + ' kV';
  } else if (pre === 'BT') { fam = 'F'; vari = 'Cobre'; }
  else if (pre.startsWith('CT')) { fam = 'C'; vari = pre === 'CTBL' ? 'Blindado' : 'Sem blindagem'; }
  else if (pre.startsWith('INST')) { fam = 'I'; vari = pre.includes('(T)') ? 'Ternas' : 'Pares'; }
  else if (pre === 'UTP') { fam = 'R'; vari = 'UTP'; }
  else { const tp = tiposCabo().find(t => String(t.codigo).toUpperCase() === pre); if (!tp) return null; fam = 'X:' + tp.codigo; }
  if (!tens) tens = it.tensao_isolamento ? String(it.tensao_isolamento).trim().replace(/\s*(k?V)$/i, ' $1')
    : it.marca || fam.startsWith('X:') ? 'Não informada' : 'Não informada (planilha)';
  return { pre, n, s, fam, tens, vari };
}
const valTensao = t => { const m = /([\d,]+)\s*(k?V)\s*$/i.exec(t || ''); return m ? numOu(m[1]) * (/k/i.test(m[2]) ? 1000 : 1) : 1e9; };
function abrirCadastro() {
  S.cad = { tag: '', origem: '', destino: '', fam: null, tens: null, vari: null, n: null, s: null, d: '', qtd: 1, mont: 'L', sel: null,
    form: null, nt: { nome: '', codigo: '', familia: 'INST' }, nv: null };
  renderCad('cad-tag');
}
function cadFiltra(lista, ate) {
  const c = S.cad, ks = ORDEM_CAD.slice(0, ate ? ORDEM_CAD.indexOf(ate) : ORDEM_CAD.length);
  return lista.filter(x => ks.every(k => vazio(c[k]) || String(x[k]) === String(c[k])));
}
const ICONE_MONT = {
  L: '<svg width="34" height="12" viewBox="0 0 34 12" aria-hidden="true"><circle cx="6" cy="6" r="5"/><circle cx="17" cy="6" r="5"/><circle cx="28" cy="6" r="5"/></svg>',
  T: '<svg width="24" height="20" viewBox="0 0 24 20" aria-hidden="true"><circle cx="6.5" cy="14.5" r="5"/><circle cx="17.5" cy="14.5" r="5"/><circle cx="12" cy="5" r="5"/></svg>',
};
function formTipo(c) {
  const t = c.nt;
  return `<div class="cad-form"><h3>Novo tipo de cabo</h3>
    <div class="cad-topo">
      <label>Nome<input id="nt-nome" value="${esc(t.nome)}" placeholder="ex.: Fibra óptica"></label>
      <label>Código<input id="nt-codigo" value="${esc(t.codigo)}" maxlength="12" placeholder="ex.: FO"></label>
      <label>Segregação<select id="nt-familia">${FAM_SEG.map(([v, r]) => `<option value="${v}"${t.familia === v ? ' selected' : ''}>${r}</option>`).join('')}</select></label>
    </div>
    <p class="muted">O código vai no começo do código do catálogo (ex.: FO-1x12x0,5) e na coluna Aplicação do cabo.
    A segregação diz em que leitos ele pode passar: Instrumentação passa em leitos I e C/I, Controle em C e C/I, Força em F/BT/MT, Rede só em leitos e eletrodutos R (rede).</p>
    <div class="cad-pe"><span style="flex:1"></span><button class="sec" data-acao="cad-form-fechar">Cancelar</button><button data-acao="cad-tipo-ok">Criar tipo</button></div></div>`;
}
function prefixoNovo(fam, nv) {
  if (fam === 'F') {
    const m = /([\d.,]+)\s*\/\s*([\d.,]+)\s*kV/i.exec(nv.tens || '');
    if (m && numOu(m[2]) > 1) return (nv.vari === 'Alumínio' ? 'MTAL' : 'MT') + numBr(numOu(m[1])) + '/' + numBr(numOu(m[2]));
    return 'BT';
  }
  if (fam === 'C') return nv.vari === 'Blindado' ? 'CTBL' : 'CT';
  if (fam === 'I') return nv.vari === 'Ternas' ? 'INST(T)' : 'INST(P)';
  if (fam === 'R') return 'UTP';
  return String(fam || '').replace(/^X:/, '');
}
function codigoNovo(c) {
  const nv = c.nv, n = numOu(nv.n), sec = numOu(nv.s);
  if (!c.fam || !(n > 0) || !(sec > 0)) return '';
  return `${prefixoNovo(c.fam, nv)}-1x${numBr(n)}x${numBr(sec)}`;
}
function formItem(c) {
  const nv = c.nv, vs = VARIANTES[c.fam];
  const nomeN = c.fam === 'I' ? (nv.vari === 'Ternas' ? 'Nº de ternas' : 'Nº de pares') : 'Nº de condutores';
  const cod = codigoNovo(c);
  const campo = (id, rot, v, extra = '') => `<label>${rot}<input id="nv-${id}" value="${esc(v ?? '')}" ${extra}></label>`;
  return `<div class="cad-form"><h3>Cabo novo no catálogo do projeto (${esc(nomeTipo(c.fam))})</h3>
    <div class="cad-grade">
      ${campo('tens', 'Tensão de isolamento', nv.tens, `placeholder="${c.fam === 'F' ? 'ex.: 0,6/1 kV ou 8,7/15 kV' : 'ex.: 300/500 V'}"`)}
      ${vs ? `<label>${{ F: 'Condutor', C: 'Blindagem', I: 'Agrupamento' }[c.fam]}<select id="nv-vari">${vs.map(v => `<option${nv.vari === v ? ' selected' : ''}>${v}</option>`).join('')}</select></label>` : ''}
      ${campo('n', nomeN, nv.n, 'type="number" min="1" step="1"')}
      ${campo('s', 'Seção [mm²]', nv.s, 'type="number" min="0" step="any"')}
      ${campo('marca', 'Marca', nv.marca, 'placeholder="ex.: Prysmian"')}
      ${campo('ref', 'Referência / linha', nv.ref, 'placeholder="ex.: SINTENAX FLEX"')}
      ${campo('d', 'Ø externo [mm] *', nv.d, 'type="number" min="0" step="0.1"')}
      ${campo('peso', 'Peso [kg/km] *', nv.peso, 'type="number" min="0" step="any"')}
      ${campo('dc', 'Ø do condutor [mm]', nv.dc, 'type="number" min="0" step="0.01" placeholder="opcional"')}
    </div>
    <p class="muted">Código no catálogo: <b>${esc(cod || '—')}</b>. * obrigatório: Ø externo dá a largura ocupada e o peso dá a carga.
    Sem o Ø do condutor, o volume de material combustível do cabo fica em branco.${c.fam === 'F' ? ' Força acima de 1 kV vira média tensão (MT), com espaçamento de 1 diâmetro.' : ''}</p>
    <div class="cad-pe"><span style="flex:1"></span><button class="sec" data-acao="cad-form-fechar">Cancelar</button><button data-acao="cad-item-ok">Adicionar ao catálogo e escolher</button></div></div>`;
}
function renderCad(foco) {
  const c = S.cad; if (!c) return;
  const lista = S.proj.catalogo.map((it, i) => { const f = infoItem(it); return f && { it, i, ...f }; }).filter(Boolean);
  const ops = {};
  for (const k of ORDEM_CAD) {   // opções de cada etapa = o que sobra com as escolhas anteriores
    const cont = new Map();
    for (const x of cadFiltra(lista, k)) cont.set(x[k], (cont.get(x[k]) || 0) + 1);
    if (k === 'fam') tiposCabo().forEach(t => { if (!cont.has('X:' + t.codigo)) cont.set('X:' + t.codigo, 0); });
    const o = [...cont.entries()];
    if (k === 'fam') o.sort((a, b) => ordemTipo(a[0]) - ordemTipo(b[0]) || nomeTipo(a[0]).localeCompare(nomeTipo(b[0])));
    else if (k === 'tens') o.sort((a, b) => valTensao(a[0]) - valTensao(b[0]));
    else if (k === 'n' || k === 's') o.sort((a, b) => a[0] - b[0]);
    else o.sort();
    if (!vazio(c[k]) && !o.some(([v]) => String(v) === String(c[k]))) c[k] = null;
    if (k !== 'fam' && c.fam && o.length === 1) c[k] = o[0][0];
    ops[k] = o;
  }
  let res = c.fam ? cadFiltra(lista) : [];
  const dAlvo = numOu(c.d);
  if (dAlvo > 0) res = res.filter(x => !vazio(x.it.d_externo) && Math.abs(x.it.d_externo - dAlvo) <= Math.max(1, dAlvo * 0.1))
    .sort((a, b) => Math.abs(a.it.d_externo - dAlvo) - Math.abs(b.it.d_externo - dAlvo));
  else res.sort((a, b) => a.n - b.n || a.s - b.s || rotuloItem(a.it).localeCompare(rotuloItem(b.it)));
  if (res.length === 1) c.sel = res[0].i;
  if (c.sel !== null && !res.some(x => x.i === c.sel)) c.sel = null;

  const botoes = (k, fmtV = v => v, extra = '') => `<div class="ops">${ops[k].map(([v, q]) => `<button type="button" class="op" data-acao="cad-op" data-k="${k}" data-v="${esc(v)}"
    aria-pressed="${String(c[k]) === String(v)}">${esc(fmtV(v))}<small>${q}</small></button>`).join('')}${extra}</div>`;
  const maisNovo = (campo, txt) => `<button type="button" class="op novo" data-acao="cad-novo-item" data-foco="nv-${campo}" title="Cadastrar no catálogo um cabo com outro valor">${txt}</button>`;
  const nomeVari = { F: 'Condutor', C: 'Blindagem', I: 'Agrupamento' }[c.fam];
  const nomeN = c.fam === 'I' ? (c.vari === 'Ternas' ? 'Nº de ternas' : 'Nº de pares') : 'Nº de condutores';
  const sel = c.sel !== null ? S.proj.catalogo[c.sel] : null;
  const MAX = 60;
  const linhas = res.slice(0, MAX).map(x => `<tr data-acao="cad-sel" data-i="${x.i}" class="${x.i === c.sel ? 'sel' : ''}">
    <td>${esc(x.it.codigo)}</td><td>${esc(formacaoTxt(x.it.codigo))}</td><td>${esc(rotuloItem(x.it))}</td><td>${esc(x.tens)}</td>
    <td class="num">${fmt(x.it.d_externo, 1)}</td><td class="num">${fmt(x.it.peso_kg_km, 0)}</td></tr>`).join('');
  modal(`<h2>Cadastrar cabo</h2>
  <div class="cad">
    <div class="cad-topo">
      <label>TAG do cabo<input id="cad-tag" value="${esc(c.tag)}" placeholder="ex.: F-101-PT-01"></label>
      <label>Origem<input id="cad-ori" value="${esc(c.origem)}" placeholder="opcional"></label>
      <label>Destino<input id="cad-des" value="${esc(c.destino)}" placeholder="opcional"></label>
    </div>
    <div class="cad-linha"><label><b>1.</b> Tipo</label>${botoes('fam', nomeTipo, `<button type="button" class="op novo" data-acao="cad-novo-tipo" aria-pressed="${c.form === 'tipo'}">+ Outro tipo</button>`)}</div>
    ${c.form === 'tipo' ? formTipo(c) : ''}
    ${!c.fam ? '<p class="muted" style="margin:0">Escolha o tipo para ver as opções do catálogo. Cada escolha filtra as próximas; clique de novo numa opção para desmarcá-la. Se o cabo não estiver no catálogo, use os botões "+".</p>' : `
    <div class="cad-linha"><label><b>2.</b> Tensão de isolamento</label>${botoes('tens', v => v, maisNovo('tens', '+ outra'))}</div>
    ${ops.vari.length > 1 || (ops.vari.length === 1 && ops.vari[0][0]) ? `<div class="cad-linha"><label>${nomeVari}</label>${botoes('vari')}</div>` : ''}
    <div class="cad-linha"><label><b>3.</b> ${nomeN}</label>${botoes('n', v => v, maisNovo('n', '+ outro'))}</div>
    <div class="cad-linha"><label><b>4.</b> Seção [mm²]</label>${botoes('s', numBr, maisNovo('s', '+ outra'))}</div>
    <div class="cad-linha"><label>Ø externo [mm]</label><div><input id="cad-d" type="number" step="0.1" min="0" value="${esc(c.d)}" placeholder="opcional" style="width:110px">
      <span class="muted">mostra os cabos com diâmetro próximo (± 10 %), do mais parecido ao menos</span></div></div>
    <div>
      <div class="cad-cont"><b>${res.length}</b> ${res.length === 1 ? 'cabo encontrado' : 'cabos encontrados'} no catálogo${res.length > MAX ? `; mostrando ${MAX}, escolha mais filtros` : ''}${res.length > 1 ? '. Clique em um para escolher.' : ''}</div>
      ${c.form === 'item' ? formItem(c) : res.length ? `<div class="cad-res"><table class="t"><thead><tr><th>Código</th><th>Formação</th><th>Marca / referência</th><th>Tensão</th><th class="num">Ø ext [mm]</th><th class="num">Peso [kg/km]</th></tr></thead>
        <tbody>${linhas}</tbody></table></div>` : `<p class="aviso-linha">Nenhum cabo do catálogo com essas escolhas. Desmarque uma opção ou cadastre o cabo que você vai usar.</p>`}
      ${c.form !== 'item' ? `<p style="margin:6px 0 0"><button class="sec peq" data-acao="cad-novo-item">+ Cabo que não está no catálogo…</button></p>` : ''}
    </div>
    <div class="cad-linha"><label>Quantidade no circuito</label><div><input id="cad-qtd" type="number" min="1" step="1" value="${esc(c.qtd)}" style="width:80px">
      <span class="muted">nº de cabos iguais que seguem juntos (ex.: 3 unipolares de uma fase cada)</span></div></div>
    <div class="cad-linha"><label>Montagem no leito</label><div>
      <div class="ops"><button type="button" class="op mont" data-acao="cad-mont" data-v="L" aria-pressed="${c.mont === 'L'}">${ICONE_MONT.L}Lado a lado</button>
      <button type="button" class="op mont" data-acao="cad-mont" data-v="T" aria-pressed="${c.mont === 'T'}">${ICONE_MONT.T}Trifólio</button></div>
      <p class="muted" style="margin:5px 0 0">Lado a lado: cada cabo ocupa 1 diâmetro na largura do leito. Trifólio: 3 cabos de 1 condutor amarrados em triângulo,
      ocupam 2 diâmetros a cada 3 cabos; é o usual em força e média tensão com cabos unipolares.</p></div></div>`}
    <div class="cad-pe"><span class="muted" style="flex:1">${sel ? `Escolhido: <b>${esc(sel.codigo)}</b>, ${esc(rotuloItem(sel))}${vazio(sel.d_externo) ? '' : `, Ø ${fmt(sel.d_externo, 1)} mm`}` : 'Nenhum cabo escolhido ainda.'}</span>
      <button class="sec" data-acao="fechar-modal">Cancelar</button><button data-acao="cad-ok">Cadastrar cabo</button></div>
  </div>`);
  if (foco) { const el = $('#' + foco); if (el) { el.focus(); try { const n = el.value.length; el.setSelectionRange(n, n); } catch { /* number */ } } }
}

document.addEventListener('click', async e => {
  const thOrd = e.target.closest('#conteudo table.ord thead th.ordenavel');
  if (thOrd) { clicarCabecalho(thOrd); return; }
  const ir = e.target.closest('[data-ir-trecho]');
  if (ir) { S.aba = 'trechos'; S.selTrecho = ir.dataset.irTrecho; S.filtroT = ''; S.filtroStT = ''; fecharModal(); render(); return; }
  const aba = e.target.closest('#abas a');
  if (aba) { S.aba = aba.dataset.aba; render(); return; }
  const tr = e.target.closest('tr[data-trecho]');
  if (tr && !e.target.closest('input,select,button')) { S.selTrecho = tr.dataset.trecho; render(); return; }
  const exp = e.target.closest('[data-exp]');
  const fecharMenus = (exceto) => $$('.menu.aberto').forEach(m => m !== exceto && m.classList.remove('aberto'));
  if (exp) { fecharMenus(); await flush(); window.location = `/api/projetos/${S.pid}/exportar/${exp.dataset.exp}`; return; }
  const abre = e.target.closest('.menu > button');
  if (abre) { const m = abre.parentElement; fecharMenus(m); m.classList.toggle('aberto'); return; }
  if (e.target.closest('.menu-itens button')) fecharMenus();
  else if (!e.target.closest('.menu')) fecharMenus();
  const a = e.target.closest('[data-acao]');
  if (a && ACOES[a.dataset.acao]) {
    if (!S.proj && !['novo', 'fechar-modal', 'assist-criar'].includes(a.dataset.acao)) return aviso('Crie ou abra um projeto primeiro.', true);
    try { await ACOES[a.dataset.acao](a); } catch (err) { $('#aviso').hidden = true; aviso(err.message, true, 8000); console.error(err); }
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('#modal').hidden) fecharModal();
  if (e.key === 'Enter' && e.target.id === 'rota-add') ACOES['rota-add']();
  if (e.key === 'Enter' && e.target.id === 'busca3d') destacar(e.target.value);
  if (e.key === 'Enter' && e.target.dataset.addCabo) ACOES['add-cabo-unid']({ dataset: { id: e.target.dataset.addCabo } });
  if (e.key === 'Enter' && e.target.matches('table.t input[data-bind]')) e.target.blur();
});
document.addEventListener('input', e => {
  const id = e.target.id;
  const filtros = { 'filtro-trechos': 'filtroT', 'filtro-cabos': 'filtroC', 'filtro-cat': 'filtroCat' };
  if (filtros[id]) { S[filtros[id]] = e.target.value; clearTimeout(S.tFiltro); S.tFiltro = setTimeout(render, 200); }
  if (id === 'perfil-json') S.perfilEd = e.target.value;
  const cad = { 'cad-tag': 'tag', 'cad-ori': 'origem', 'cad-des': 'destino', 'cad-qtd': 'qtd', 'cad-d': 'd' };
  if (S.cad && /^n[tv]-/.test(id)) {
    const grupo = id[1] === 't' ? S.cad.nt : S.cad.nv, k = id.slice(3);
    if (grupo) grupo[k] = e.target.value;
    if (id === 'nv-vari' || id === 'nv-tens' || id === 'nv-n' || id === 'nv-s') {   // atualiza o código mostrado
      const el = document.querySelector('.cad-form .muted b'); if (el) el.textContent = codigoNovo(S.cad) || '—';
    }
  }
  if (cad[id] && S.cad) {
    S.cad[cad[id]] = e.target.value;
    if (id === 'cad-d') { clearTimeout(S.tCad); S.tCad = setTimeout(() => renderCad('cad-d'), 300); }
  }
});
document.addEventListener('change', e => {
  const id = e.target.id;
  if (id === 'filtro-st-trechos') { S.filtroStT = e.target.value; render(); }
  if (id === 'filtro-st-cabos') { S.filtroStC = e.target.value; render(); }
  if (id === 'filtro-ref') { S.filtroRef = e.target.value; render(); }
  if (id === 'modo3d') { S.modo3d = e.target.value; RENDER.modelo(); }
  if (id === 'ctx3d') { S.contexto3d = e.target.checked; RENDER.modelo(); }
  if (id === 'sel-projeto') abrirProjeto(e.target.value).catch(err => aviso(err.message, true));
  if (id === 'assist-arq-ifc' && e.target.files.length) {
    const fs = [...e.target.files]; e.target.value = '';
    enviarArquivo('ifc', fs).then(d => { S.assist.ifc = d.relatorio_ifc; renderAssist(); })
      .catch(err => { $('#aviso').hidden = true; aviso(err.message, true, 10000); });
    return;
  }
  if (id === 'assist-arq-lista' && e.target.files[0]) {
    const f = e.target.files[0]; e.target.value = '';
    assistImportarLista(f).catch(err => { $('#aviso').hidden = true; aviso(err.message, true, 10000); });
    return;
  }
  if (id === 'arq-ifc' && e.target.files.length) {
    if (!S.proj) { aviso('Crie ou abra um projeto primeiro.', true); e.target.value = ''; return; }
    const fs = [...e.target.files], sub = S.substituirIfc; e.target.value = ''; S.substituirIfc = null;
    importarIfc(sub ? fs.slice(0, 1) : fs, sub ? { substituir: sub } : {})
      .catch(err => { $('#aviso').hidden = true; aviso(err.message, true, 10000); });
    return;
  }
  const arqs = { 'arq-planilha': importarPlanilha, 'arq-lista': importarLista };
  if (arqs[id] && e.target.files[0]) {
    if (!S.proj) { aviso('Crie ou abra um projeto primeiro.', true); e.target.value = ''; return; }
    const f = e.target.files[0]; e.target.value = '';
    arqs[id](f).catch(err => { $('#aviso').hidden = true; aviso(err.message, true, 10000); });
  }
  if (id === 'arq-catpdf' && e.target.files.length) {
    const fs = [...e.target.files]; e.target.value = '';
    importarCatalogoPdf(fs).catch(err => { $('#aviso').hidden = true; aviso(err.message, true, 10000); });
  }
  if (id === 'arq-perfil' && e.target.files[0]) {
    e.target.files[0].text().then(t => { S.perfilEd = t; e.target.value = ''; render(); });
  }
});
$('#bt-novo').onclick = () => novoProjeto().catch(err => aviso(err.message, true));
$('#bt-ifc').onclick = () => ACOES['imp-ifc']();
$('#bt-planilha').onclick = () => ACOES['imp-planilha']();
$('#bt-lista').onclick = () => ACOES['imp-lista']();
$('#modal').addEventListener('click', e => { if (e.target.id === 'modal') fecharModal(); });

// corte do leito: ao passar o mouse num cabo, mostra a dica e destaca todos os círculos do mesmo TAG
function dicaCorte(e) {
  let dica = $('#dica-corte');
  const cb = e.target.closest?.('svg.corte circle.cb');
  document.querySelectorAll('svg.corte.foco').forEach(s => { if (!cb || s !== cb.ownerSVGElement) s.classList.remove('foco'); });
  document.querySelectorAll('svg.corte circle.cb.ativo').forEach(c => { if (!cb || c.dataset.tag !== cb.dataset.tag) c.classList.remove('ativo'); });
  if (!cb) { if (dica) dica.hidden = true; return; }
  if (!dica) { dica = document.createElement('div'); dica.id = 'dica-corte'; document.body.appendChild(dica); }
  const svg = cb.ownerSVGElement;
  svg.classList.add('foco');
  svg.querySelectorAll('circle.cb').forEach(c => c.classList.toggle('ativo', c.dataset.tag === cb.dataset.tag));
  dica.innerHTML = `<b>${esc(cb.dataset.tag)}</b><span>${esc(cb.dataset.dica)}</span>`;
  dica.hidden = false;
  const x = Math.min(e.clientX + 14, innerWidth - dica.offsetWidth - 8), y = e.clientY + 16 + dica.offsetHeight > innerHeight ? e.clientY - dica.offsetHeight - 10 : e.clientY + 16;
  dica.style.left = x + 'px'; dica.style.top = y + 'px';
}
document.addEventListener('mousemove', dicaCorte);
window.addEventListener('beforeunload', e => { if (tSalvar || salvando) { enviar(); e.preventDefault(); } });

// listas de autocompletar globais
function datalists() {
  let el = $('#dls'); if (!el) { el = document.createElement('div'); el.id = 'dls'; el.hidden = true; document.body.appendChild(el); }
  if (!S.proj) { el.innerHTML = ''; return; }
  el.innerHTML = `<datalist id="dl-aplic-cabo">${APLIC_CABO.map(a => `<option value="${esc(a)}">`).join('')}</datalist>
    <datalist id="dl-aplic-trecho">${APLIC_TRECHO.map(a => `<option value="${esc(a)}">`).join('')}</datalist>
    <datalist id="dl-cabos">${S.proj.cabos.map(c => `<option value="${esc(c.tag)}">`).join('')}</datalist>
    <datalist id="dl-destinos">${todosDestinos().map(n => `<option value="${esc(n)}">`).join('')}</datalist>`;
}

// ---------------------------------------------------------------- início
(async () => {
  try {
    const lst = await listarProjetos();
    const pid = $('#sel-projeto').value || lst[0]?.id;
    if (pid) await abrirProjeto(pid); else render();
  } catch (e) { aviso('Servidor indisponível: ' + e.message, true, 20000); }
})();
