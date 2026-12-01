"use strict";

// ---------- constantes ----------
const CORES = { ana: "#3b5bdb", bruno: "#b7700a", carla: "#0f8a7e", rui: "#7b3fa8", eva: "#c2417a",
  insider: "#b4351f", atacante: "#b4351f", auditor: "#2e7d32", sistema: "#6b7280" };
const PAPEIS = {
  escrevente: "Pede operações e as executa depois de aprovadas. Não ocupa vaga de aprovação.",
  oficial: "Aprova na vaga de oficial da serventia titular. Também pede operações, emite checkpoint e lê a auditoria da serventia.",
  substituto: "Aprova na vaga de substituto, ou na vaga única do nível 1. Também pede operações.",
  registrador_externo: "Ocupa a vaga do nível 3, lê todas as operações e a auditoria e emite checkpoint. Não pede operações.",
};
const SOLICITANTES = ["oficial", "substituto", "escrevente"];
const APROVADORES = ["oficial", "substituto", "registrador_externo"];
const ESTADOS = { criada: "criada", em_aprovacao: "em aprovação", aprovada: "aprovada", executada: "executada",
  recusada: "recusada", expirada: "expirada" };
const ICONES = { pendente: "○", ok: "✓", divergente: "≠", erro: "!", pulado: "-" };
const VAGAS_DO_NIVEL = { 1: "1 vaga: oficial ou substituto da serventia", 2: "2 vagas: oficial e substituto da serventia",
  3: "3 vagas: oficial e substituto da serventia e registrador externo" };

const S = { versao: 0, registros: [], estado: null, catalogo: null, vista: { tipo: "roteiro" }, opAberta: null,
  emVoo: false, assinaturaRoteiro: "", assinaturaControles: "", cenasAbertas: new Set(), intervalo: "1.5" };

// ---------- utilidades ----------
const $ = (sel, raiz = document) => raiz.querySelector(sel);
function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function curto(v, n = 8) { v = String(v ?? ""); return v.length > n ? v.slice(0, n) + "…" : v; }
function avatar(id, grande = false) {
  return `<span class="avatar${grande ? " grande" : ""}" style="--cor:${CORES[id] || "#6b7280"}" aria-hidden="true">${esc((id || "?")[0].toUpperCase())}</span>`;
}
function selo(classe, texto) { return `<span class="selo ${esc(classe)}">${esc(texto)}</span>`; }
function json(v) { return esc(JSON.stringify(v, null, 2)); }
function horaLocal(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return iso || "";
  return d.toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit" });
}
function pessoa(id) { return (S.estado?.pessoas || []).find(p => p.id === id); }
function titular() { return S.catalogo?.atos?.[0]?.id_serventia; }
function nomeServentia(s) { return s === titular() ? "serventia titular dos atos" : s; }
function rotuloEsperado(e) { return e ? `${e[0]}${e[1] ? " (" + e[1] + ")" : ""}` : ""; }
function opcoesPessoas(selecionada, filtro = () => true) {
  return (S.estado?.pessoas || []).filter(filtro)
    .map(p => `<option value="${esc(p.id)}"${p.id === selecionada ? " selected" : ""}>${esc(p.id)} (${esc(p.papel)})</option>`).join("");
}

async function api(metodo, caminho, corpo) {
  const r = await fetch(caminho, { method: metodo,
    headers: corpo !== undefined ? { "content-type": "application/json" } : {},
    body: corpo !== undefined ? JSON.stringify(corpo) : undefined });
  const tipo = r.headers.get("content-type") || "";
  const dados = tipo.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((dados && dados.detail) || `HTTP ${r.status}`);
  return dados;
}

let timerAviso;
function avisar(texto) {
  const el = $("#aviso");
  el.textContent = texto;
  el.classList.add("visivel");
  clearTimeout(timerAviso);
  timerAviso = setTimeout(() => el.classList.remove("visivel"), 4500);
}

async function acao(nome, params = {}) {
  try {
    const reg = await api("POST", `/api/acoes/${nome}`, params);
    await atualizar();
    if (reg && reg.resultado === "erro") avisar(reg.resumo);
    return reg;
  } catch (e) {
    avisar(e.message);
    return null;
  }
}

// ---------- atualização periódica ----------
let fila = Promise.resolve();
function atualizar() {
  fila = fila.then(_atualizar).catch(err => console.error(err));
  return fila;
}

async function _atualizar() {
  S.emVoo = true;
  try {
    const e = await api("GET", `/api/estado?desde=${S.registros.length}&versao=${S.versao}`);
    const reiniciou = e.versao !== S.versao;
    if (reiniciou) { S.versao = e.versao; S.registros = []; S.assinaturaRoteiro = ""; }
    const novos = e.registros;
    S.registros.push(...novos);
    S.estado = e;
    renderTopo();
    renderMenu();
    if (reiniciou || novos.length) {
      renderAtividades(novos, reiniciou);
      S.catalogo = await api("GET", "/api/catalogo");
      if (reiniciou && S.vista.tipo === "pessoa" && !pessoa(S.vista.id)) S.vista = { tipo: "roteiro" };
      if (reiniciou) renderVista(); else await atualizarVista();
      if (S.opAberta) await abrirOperacao(S.opAberta.id, S.opAberta.como, true);
    } else if (S.vista.tipo === "roteiro") {
      renderRoteiro();
    }
  } finally {
    S.emVoo = false;
  }
}

// ---------- topo, menu e registro de atividades ----------
function renderTopo() {
  const e = S.estado, l = e.ledger, a = e.roteiro.automatico;
  $("#relogio").textContent = e.relogio.local + (e.relogio.fora_expediente ? " · fora do expediente" : "");
  const ia = $("#botao-ia");
  const preparo = e.ia.preparo.estado;
  if (e.ia.ligada) ia.textContent = `ligada · ${e.ia.versao}`;
  else if (e.ia.disponivel) ia.textContent = "desligada";
  else ia.textContent = preparo === "em_andamento" ? "preparando o modelo…" : "sem modelo · preparar";
  ia.classList.toggle("ligado", e.ia.ligada);
  ia.disabled = preparo === "em_andamento";
  ia.title = e.ia.preparo.mensagem || (e.ia.ligada ? "nível final = max(piso, sugestão)" : "só o piso de regras");
  const chips = [
    `<span class="chip">${l.eventos} eventos no ledger</span>`,
    `<span class="chip">checkpoints: servidor ${l.checkpoints_servidor} · testemunha ${l.checkpoints_testemunha}</span>`,
    l.integro ? `<span class="chip ok">cadeia íntegra</span>`
      : `<span class="chip ruim" title="${esc(l.problemas.join("\n"))}">cadeia com ${l.problemas.length} problema(s)</span>`,
  ];
  if (a.ativo) chips.push(`<span class="chip atencao">demo automática ${a.pausado ? "pausada" : "em andamento"}</span>`);
  $("#status").innerHTML = chips.join("");
}

function renderMenu() {
  const v = S.vista;
  const item = (vista, rotulo, extra = "") => {
    const atual = vista.tipo === v.tipo && (vista.id || "") === (v.id || "");
    return `<button data-vista='${esc(JSON.stringify(vista))}'${atual ? ' aria-current="page"' : ""}>${extra}<span>${rotulo}</span></button>`;
  };
  const pessoas = (S.estado?.pessoas || []).map(p =>
    item({ tipo: "pessoa", id: p.id }, `${esc(p.nome)}<span class="papel">${esc(p.papel)}</span>`, avatar(p.id))).join("");
  const html = `<h4>Demo</h4>${item({ tipo: "roteiro" }, "Roteiro da demo")}
    <h4>Pessoas</h4>${pessoas}
    <h4>Ferramentas</h4>${item({ tipo: "cadastro" }, "Cadastro de aprovador")}
    ${item({ tipo: "auditoria" }, "Auditoria pública")}${item({ tipo: "insider" }, "Insider (ataques)")}`;
  if ($("#menu").innerHTML !== html) $("#menu").innerHTML = html;
}

function htmlAtividade(r, nova) {
  const eventos = (r.eventos_novos || []).map(e =>
    `<span class="evento-mini ${esc(e.tipo)}" title="operação ${esc(e.id_operacao || "nenhuma")}">#${e.seq} ${esc(e.tipo)}${e.motivo ? ": " + esc(e.motivo) : ""}</span>`).join("");
  let req = "";
  if (r.requisicao) {
    const q = r.requisicao;
    let quem = "";
    if (q.metodo !== "SQL") {
      quem = q.token_de ? ` com o token de ${esc(q.token_de)}`
        : (q.caminho.endsWith("/decisoes") ? " sem token: autenticada pela assinatura Ed25519 do envelope" : " sem token (rota pública)");
    }
    req = `<div><strong>Requisição</strong> <code>${esc(q.metodo)} ${esc(q.caminho)}</code>${quem}${q.corpo ? `<pre>${json(q.corpo)}</pre>` : ""}</div>`;
  }
  const resp = r.resposta != null ? `<div><strong>Resposta${r.status ? " HTTP " + r.status : ""}</strong><pre>${json(r.resposta)}</pre></div>` : "";
  const det = r.detalhes?.length ? `<ul>${r.detalhes.map(d => `<li>${esc(d)}</li>`).join("")}</ul>` : "";
  const semEventos = r.acao !== "nota" && !eventos ? `<div class="discreto">nenhum evento novo no ledger</div>` : "";
  return `<li class="atividade ${esc(r.resultado)}${nova ? " nova" : ""}"><details><summary>
      <div class="meta">${avatar(r.ator)}<span>#${r.n} · ${esc(r.hora_local)} · ${esc(r.ator)}</span>${selo(r.resultado, r.resultado)}</div>
      <div class="titulo-ativ">${esc(r.titulo)}</div>
      <div class="resumo">${esc(r.resumo)}</div>
      ${eventos ? `<div class="eventos-novos">${eventos}</div>` : ""}
    </summary><div class="mais">${det}${semEventos}${req}${resp}</div></details></li>`;
}

function renderAtividades(novos, reiniciou) {
  const lista = $("#lista-atividades");
  if (reiniciou) lista.innerHTML = S.registros.slice().reverse().map(r => htmlAtividade(r, false)).join("");
  else lista.insertAdjacentHTML("afterbegin", novos.slice().reverse().map(r => htmlAtividade(r, true)).join(""));
  $("#contagem-atividades").textContent = `${S.registros.length} ações`;
}

// ---------- vistas ----------
function vistaDoEndereco() {
  const [tipo, id] = decodeURIComponent(location.hash.slice(1)).split("/");
  if (["auditoria", "insider", "cadastro", "roteiro"].includes(tipo)) return { tipo };
  if (tipo === "pessoa" && id) return { tipo, id };
  return { tipo: "roteiro" };
}

function irPara(vista) {
  S.vista = vista;
  const hash = "#" + vista.tipo + (vista.id ? "/" + vista.id : "");
  if (location.hash !== hash) history.replaceState(null, "", hash);
  S.assinaturaRoteiro = "";
  S.assinaturaControles = "";
  renderMenu();
  renderVista();
  $("#conteudo").focus({ preventScroll: true });
  $("#conteudo").scrollTop = 0;
}

function renderVista() {
  const el = $("#conteudo");
  S.assinaturaRoteiro = "";
  S.assinaturaControles = "";
  switch (S.vista.tipo) {
    case "pessoa": el.innerHTML = htmlPessoaBase(pessoa(S.vista.id)); ligarFormulario(); break;
    case "auditoria": el.innerHTML = htmlAuditoriaBase(); break;
    case "insider": el.innerHTML = htmlInsiderBase(); break;
    case "cadastro": el.innerHTML = htmlCadastroBase(); break;
    default: el.innerHTML = htmlRoteiroBase();
  }
  return atualizarVista();
}

async function atualizarVista() {
  switch (S.vista.tipo) {
    case "pessoa": return renderOperacoesPessoa();
    case "auditoria": return renderAuditoria();
    case "insider": return renderInsider();
    case "cadastro": return renderPropostas();
    default: return renderRoteiro();
  }
}

// ---------- roteiro ----------
function htmlRoteiroBase() {
  return `<div class="cabeca"><div><h2>Roteiro da demo</h2>
      <p class="discreto">As 9 cenas da demo automática, em passos. Execute um passo por vez, uma cena, ou a demo inteira em modo automático.
      Cada passo chama a mesma ação de um botão das outras telas, indicado em "à mão", e o resultado aparece no registro de atividades.</p></div></div>
    <div class="cartao">
      <div class="controles-roteiro" id="controles-roteiro"></div>
      <div class="progresso"><div id="barra" style="width:0"></div></div>
      <p class="discreto pequeno" id="progresso-texto"></p>
      <div id="ops-roteiro" class="linha"></div>
    </div>
    <div id="cenas"></div>`;
}

function renderRoteiro() {
  if (!S.estado || !$("#cenas")) return;
  const r = S.estado.roteiro, a = r.automatico;
  const rodando = a.ativo && !a.pausado;
  const assinaturaControles = JSON.stringify([a, r.cursor >= r.total]);
  if (assinaturaControles !== S.assinaturaControles) {
    S.assinaturaControles = assinaturaControles;
    const intervalos = [["0.5", "rápido (0,5 s)"], ["1.5", "normal (1,5 s)"], ["3", "devagar (3 s)"], ["6", "apresentação (6 s)"]];
    const select = `<label class="pequeno">Intervalo entre passos <select id="intervalo">${intervalos.map(([v, t]) =>
      `<option value="${v}"${v === S.intervalo ? " selected" : ""}>${t}</option>`).join("")}</select></label>`;
    $("#controles-roteiro").innerHTML = a.ativo
      ? `<button id="r-pausa" class="primario">${a.pausado ? "Continuar" : "Pausar"}</button>
         <button id="r-parar">Parar</button>
         <span class="discreto pequeno">${a.pausado ? "Pausada: dá para agir à mão nas outras telas e depois continuar." : "Ações manuais ficam bloqueadas enquanto a demo roda."}</span>`
      : `<button id="r-completa" class="primario">Rodar a demo completa</button>
         <button id="r-continuar"${r.cursor >= r.total ? " disabled" : ""}>Continuar automático daqui</button>
         <button id="r-proximo"${r.cursor >= r.total ? " disabled" : ""}>Executar o próximo passo</button>
         ${select}`;
  }
  $("#barra").style.width = `${Math.round(100 * r.cursor / r.total)}%`;
  $("#progresso-texto").textContent = r.cursor >= r.total
    ? `Roteiro concluído: ${r.total} passos.`
    : `${r.cursor} de ${r.total} passos executados. "Rodar a demo completa" reinicia o ambiente antes de começar.`;
  const ops = Object.entries(r.operacoes);
  const htmlOps = ops.length ? `<span class="discreto pequeno">Operações do roteiro:</span>` + ops.map(([nome, id]) =>
    `<button class="pequeno" data-op="${esc(id)}" data-como="rui" title="abrir como rui (registrador externo lê todas)">${esc(nome)} · ${esc(curto(id, 8))}</button>`).join("") : "";
  if ($("#ops-roteiro").innerHTML !== htmlOps) $("#ops-roteiro").innerHTML = htmlOps;

  const assinatura = JSON.stringify([r.cursor, rodando, r.cenas.map(c => c.passos.map(p => [p.estado, p.mensagem]))]);
  if (assinatura === S.assinaturaRoteiro) return;
  S.assinaturaRoteiro = assinatura;
  const cenaAtual = r.cenas.findIndex(c => c.passos.some(p => p.k === r.cursor));
  $("#cenas").innerHTML = r.cenas.map((c, i) => {
    const feitos = c.passos.filter(p => p.estado !== "pendente").length;
    const problemas = c.passos.filter(p => ["divergente", "erro"].includes(p.estado)).length;
    const aberta = S.cenasAbertas.has(i) || i === cenaAtual;
    const passos = c.passos.map(p => `
      <li class="passo ${esc(p.estado)}${p.k === r.cursor ? " atual" : ""}">
        <span class="icone" title="${esc(p.estado)}">${ICONES[p.estado] || "?"}</span>
        <div>
          <div>${esc(p.titulo)}</div>
          <div class="onde">À mão: ${esc(p.onde)}${p.esperado ? ` · esperado: ${esc(rotuloEsperado(p.esperado))}` : ""}</div>
          ${p.estado !== "pendente" ? `<div class="obtido">${esc(p.mensagem)}${p.estado === "divergente" ? ` (obtido: ${esc(rotuloEsperado(p.obtido))})` : ""}</div>` : ""}
        </div>
        <button data-passo="${p.k}"${rodando ? " disabled" : ""}>${p.estado === "pendente" ? "Executar" : "De novo"}</button>
      </li>`).join("");
    return `<details class="cartao cena" data-cena="${i}"${aberta ? " open" : ""}>
      <summary><h3>${esc(c.titulo)}</h3><span>${problemas ? selo("bloqueado", `${problemas} com diferença`) + " " : ""}${selo(feitos === c.passos.length ? "ok" : "info", `${feitos}/${c.passos.length}`)}${c.requer_modelo ? " " + selo("alerta", "usa o modelo") : ""}</span></summary>
      <ol class="passos">${passos}</ol></details>`;
  }).join("");
}

// ---------- pessoas ----------
function htmlPessoaBase(p) {
  if (!p) return `<p class="vazio">Pessoa não encontrada.</p>`;
  const podePedir = SOLICITANTES.includes(p.papel), aprova = APROVADORES.includes(p.papel);
  const checkpoint = ["oficial", "registrador_externo"].includes(p.papel)
    ? `<button data-acao="checkpoint" data-params='${esc(JSON.stringify({ como: p.id }))}'>Emitir checkpoint</button>` : "";
  return `<div class="cabeca">
      <div class="titulo">${avatar(p.id, true)}<div><h2>${esc(p.nome)} <span class="discreto">(${esc(p.papel)})</span></h2>
        <p class="discreto">${esc(PAPEIS[p.papel] || "")}</p>
        <p class="discreto pequeno">${esc(nomeServentia(p.serventia))} · chave pública <code>${esc(curto(p.chave_publica, 18))}</code> (a privada fica na máquina de ${esc(p.id)}, aqui simulada pelo painel)</p></div></div>
      <div class="linha">${checkpoint}</div></div>
    ${aprova ? `<section class="cartao"><h3>Pendentes para ${esc(p.id)}</h3><div id="pendentes"><p class="vazio">carregando…</p></div></section>` : ""}
    ${podePedir ? htmlFormularioPedido(p) : ""}
    <section class="cartao"><h3>Operações visíveis para ${esc(p.id)}</h3><div id="ops"><p class="vazio">carregando…</p></div></section>`;
}

function htmlFormularioPedido(p) {
  const atos = (S.catalogo?.atos || []).map(a =>
    `<option value="${esc(a.matricula)}">${esc(a.tipo)} · ${esc(a.descricao)} · ${esc(a.status)} (${esc(curto(a.matricula, 10))})</option>`).join("");
  return `<section class="cartao"><h3>Nova solicitação</h3>
    <form id="form-pedido" autocomplete="off">
      <div class="grade-form">
        <label>Ato <select name="matricula">${atos}</select></label>
        <label>Tipo <select name="tipo_operacao"><option value="retificacao">Retificação</option><option value="cancelamento">Cancelamento (exclusão lógica)</option></select></label>
        <label>Campo <select name="campo"></select></label>
        <label>Valor novo <input name="valor" placeholder="valor corrigido"></label>
        <label>Finalidade <input name="finalidade" value="${esc(S.catalogo?.finalidade || "")}"></label>
        <label>Justificativa <input name="justificativa" value="${esc(S.catalogo?.justificativa || "")}"></label>
      </div>
      <div id="previa-piso" class="faixa info"></div>
      <div class="linha">
        <button type="submit" class="primario">Criar solicitação como ${esc(p.id)}</button>
        <button type="button" id="botao-previa">Prévia da IA</button>
        <span class="discreto pequeno">A prévia calcula os sinais e a sugestão do modelo sem criar a operação.</span>
      </div>
      <div id="previa-ia"></div>
    </form></section>`;
}

function ligarFormulario() {
  const f = $("#form-pedido");
  if (!f) return;
  const preencherCampos = () => {
    const ato = (S.catalogo?.atos || []).find(a => a.matricula === f.matricula.value);
    const anterior = f.campo.value;
    f.campo.innerHTML = (ato?.campos || []).map(c =>
      `<option value="${esc(c.campo)}">${esc(c.campo)} · atual: ${esc(c.valor_atual)} · ${esc(c.codigo)}, nível ${c.nivel}</option>`).join("");
    if ([...f.campo.options].some(o => o.value === anterior)) f.campo.value = anterior;
    atualizarPiso();
  };
  const atualizarPiso = () => {
    const cancelamento = f.tipo_operacao.value === "cancelamento";
    f.campo.disabled = f.valor.disabled = cancelamento;
    const ato = (S.catalogo?.atos || []).find(a => a.matricula === f.matricula.value);
    const campo = (ato?.campos || []).find(c => c.campo === f.campo.value);
    const codigo = cancelamento ? "OP-04" : campo?.codigo;
    const item = S.catalogo?.catalogo?.[codigo];
    $("#previa-piso").innerHTML = item
      ? `Piso de regras (${esc(S.catalogo.versao_politica)}): <strong>${esc(codigo)}</strong>, ${esc(item.descricao)}, nível ${item.nivel}: ${esc(VAGAS_DO_NIVEL[item.nivel])}.
         ${S.estado?.ia.ligada ? "Com a IA ligada, o nível final pode subir, nunca descer." : "IA desligada: o nível final é o do piso."}`
      : "Escolha o campo.";
  };
  f.matricula.addEventListener("change", preencherCampos);
  f.campo.addEventListener("change", atualizarPiso);
  f.tipo_operacao.addEventListener("change", atualizarPiso);
  preencherCampos();
  f.addEventListener("submit", async ev => {
    ev.preventDefault();
    const como = S.vista.id, cancelamento = f.tipo_operacao.value === "cancelamento";
    if (!cancelamento && !f.valor.value.trim()) { avisar("Informe o valor novo."); f.valor.focus(); return; }
    const params = { como, matricula: f.matricula.value, tipo_operacao: f.tipo_operacao.value,
      finalidade: f.finalidade.value, justificativa: f.justificativa.value };
    if (cancelamento) params.alteracoes = [];
    else Object.assign(params, { campo: f.campo.value, valor: f.valor.value });
    const reg = await acao("criar", params);
    if (reg?.operacao) { f.valor.value = ""; abrirOperacao(reg.operacao, como); }
  });
  $("#botao-previa").addEventListener("click", async () => {
    if (f.tipo_operacao.value === "cancelamento") { avisar("A prévia da IA vale para retificações."); return; }
    const reg = await acao("previa_ia", { como: S.vista.id, campo: f.campo.value, matricula: f.matricula.value });
    if (reg?.resposta) {
      const { sinais: s, previa, nivel_piso } = reg.resposta;
      $("#previa-ia").innerHTML = `<div class="faixa info">Piso ${nivel_piso}; o modelo sugere <strong>nível ${previa.sugestao}</strong>.
        Sinais: hora ${s.hora}, pedidos de ${esc(S.vista.id)} em 24 h ${s.volume_24h}, recusas em 30 dias ${s.rejeicoes_30d}, conflitos das pessoas do ato ${s.conflitos}.
        ${barrasProbabilidade(previa.probabilidades)}</div>`;
    }
  });
}

function barrasProbabilidade(prob) {
  return Object.entries(prob || {}).map(([nivel, p]) => {
    const v = Number(p);
    return `<div class="barra-prob"><span>nível ${esc(nivel)}</span><div class="trilho"><div style="width:${Math.round(v * 100)}%"></div></div><span class="num">${(v * 100).toFixed(1)}%</span></div>`;
  }).join("");
}

function tabelaOperacoes(ops, como) {
  if (!ops.length) return `<p class="vazio">Nenhuma operação.</p>`;
  const linhas = ops.map(o => `<tr class="clicavel" data-op="${esc(o.id_operacao)}" data-como="${esc(como)}" tabindex="0">
      <td><code>${esc(curto(o.id_operacao, 8))}</code></td>
      <td>${esc(o.codigo_operacao)} · ${esc(o.campos.join(", ") || o.tipo_operacao)}</td>
      <td>${avatar(o.solicitante)} ${esc(o.solicitante)}</td>
      <td>${selo(o.estado, ESTADOS[o.estado] || o.estado)}${o.pendente_para_mim ? " " + selo("alerta", "sua vez") : ""}</td>
      <td class="num">${o.nivel_piso} → ${o.nivel_final}</td>
      <td class="num">${o.aprovacoes.length}/${o.quorum_exigido} ${esc(o.aprovacoes.join(", "))}</td>
      <td>${esc(o.vagas_pendentes.join("; ") || "nenhuma")}</td>
      <td class="num">${o.tentativas_bloqueadas || ""}</td></tr>`).join("");
  return `<div class="rolagem"><table><thead><tr><th>Operação</th><th>Pedido</th><th>Solicitante</th><th>Estado</th>
    <th>Nível</th><th>Aprovações</th><th>Vagas livres</th><th title="tentativas bloqueadas">Bloq.</th></tr></thead><tbody>${linhas}</tbody></table></div>`;
}

async function renderOperacoesPessoa() {
  const como = S.vista.id;
  if (!pessoa(como) || !$("#ops")) return;
  const ops = await api("GET", `/api/operacoes?como=${encodeURIComponent(como)}`);
  if (S.vista.id !== como || !$("#ops")) return;
  const visiveis = ops.filter(o => !o.sem_acesso && !o.status);
  const ocultas = ops.length - visiveis.length;
  $("#ops").innerHTML = tabelaOperacoes(visiveis, como)
    + (ocultas ? `<p class="discreto pequeno">${ocultas} operação(ões) de outra serventia não aparecem para ${esc(como)}.</p>` : "");
  if ($("#pendentes")) {
    const pend = visiveis.filter(o => o.pendente_para_mim);
    $("#pendentes").innerHTML = pend.length ? tabelaOperacoes(pend, como)
      : `<p class="vazio">Nada aguardando ${esc(como)}. Operações em que ${esc(como)} cabe numa vaga livre aparecem aqui.</p>`;
  }
}

// ---------- detalhe da operação ----------
function infoEvento(e) {
  const p = e.payload || {};
  switch (e.tipo) {
    case "operacao_criada": return `por ${p.solicitante_id}; ${p.codigo_operacao}, nível ${p.nivel_piso} → ${p.nivel_final}${p.ia?.aplicada ? `, IA sugeriu ${p.ia.sugestao}` : ""}`;
    case "aprovacao_registrada": case "recusa_registrada": return `${p.envelope?.aprovador_id} na vaga ${p.vaga}; assina o hash ${curto(p.envelope?.hash_solicitacao, 10)}`;
    case "conteudo_alterado": return `hash ${curto(p.hash_anterior, 10)} → ${curto(p.hash_novo, 10)}; aprovações invalidadas: ${(p.aprovacoes_invalidadas || []).join(", ") || "nenhuma"}`;
    case "tentativa_bloqueada": return `${p.motivo}${p.ator ? " (" + p.ator + ")" : ""}`;
    case "operacao_executada": return `aprovadores ${(p.aprovadores || []).join(", ")}; executada por ${p.executado_por}`;
    case "aprovador_registrado": return `${p.aprovador_id} (${p.papel}) por ${p.origem}`;
    default: return "";
  }
}

function htmlDetalhe(d, como, id) {
  const seletor = `<label>Agindo como <select id="como-detalhe">${opcoesPessoas(como)}</select></label>`;
  if (d.status !== 200) {
    return `<div class="faixa ruim">${esc(como)} não pode ler esta operação (HTTP ${d.status}): ${esc(JSON.stringify(d.resposta))}</div><div class="acoes-op">${seletor}</div>`;
  }
  const v = d.visao, p = pessoa(como), c = v.conteudo;
  const item = S.catalogo?.catalogo?.[v.codigo_operacao];
  const solicitante = como === c.solicitante_id;
  const P = extra => `data-params='${esc(JSON.stringify({ como, operacao: id, ...extra }))}'`;
  const guardada = d.versao_guardada
    ? `<button data-acao="aprovar_versao_guardada" ${P({})} title="hash guardado ${esc(curto(d.versao_guardada, 12))}">Aprovar a versão guardada${d.versao_guardada !== v.hash_solicitacao ? " (desatualizada)" : ""}</button>` : "";
  const acoes = `<div class="acoes-op">${seletor}
      <button data-acao="revisar" ${P({})} title="baixa e confere os hashes localmente, como ref04-aprovador revisar">Revisar</button>
      <button class="primario" data-acao="decidir" ${P({ decisao: "aprova" })}>Aprovar</button>
      <button data-acao="decidir" ${P({ decisao: "recusa" })}>Recusar</button>
      <button data-acao="guardar_versao" ${P({})} title="guarda a versão vista agora, para assinar depois">Guardar esta versão</button>
      ${guardada}
      <button data-acao="executar" ${P({})}>Executar</button>
      ${["oficial", "registrador_externo"].includes(p?.papel) ? `<button data-acao="auditoria" ${P({})}>Auditoria</button>` : ""}
    </div>
    <div class="acoes-op" style="margin-top:8px">
      <label>Alterar valor${c.alteracoes[0] ? ` de ${esc(c.alteracoes[0].campo)}` : ""} <input id="novo-valor" placeholder="novo valor"${c.alteracoes.length ? "" : " disabled"}></label>
      <button id="botao-alterar"${c.alteracoes.length ? "" : " disabled"}>Alterar${solicitante ? "" : " (só o solicitante altera)"}</button>
    </div>
    <p class="discreto pequeno" style="margin-top:8px">Os botões não filtram nada: quem decide é o gateway. Tente, por exemplo, aprovar como o solicitante ou executar antes do quórum.</p>`;
  const vagas = v.vagas.map((vg, i) => {
    const ocupante = d.ocupantes[String(i)];
    const excecao = v.excecao && v.excecao.vaga === i;
    return `<div class="vaga${ocupante ? " ocupada" : ""}"><div class="papel-vaga">${esc(vg.papeis.join(" ou "))}</div>
      <div class="discreto pequeno">${vg.titular ? "da serventia titular" : "qualquer serventia"}${excecao ? " · o solicitante, por exceção" : ""}</div>
      <div>${ocupante ? `${avatar(ocupante)} ${esc(ocupante)}` : `<span class="discreto">livre</span>`}</div></div>`;
  }).join("");
  // Depois da execução, o ato já tem o valor novo: o "antes" vem do que o painel viu logo antes de executar.
  const executada = v.estado === "executada";
  const antes = Object.fromEntries((executada ? d.alvo_campos_antes || [] : d.alvo_campos || []).map(x => [x.campo, x.valor_atual]));
  const alteracoes = c.alteracoes.length
    ? c.alteracoes.map(a => `<div><code>${esc(a.campo)}</code>: ${a.campo in antes ? `${esc(antes[a.campo])} → ` : ""}<strong>${esc(a.valor_novo)}</strong>${executada ? ` <span class="discreto pequeno">(aplicado)</span>` : ""}</div>`).join("")
    : "cancelamento do ato";
  const ia = v.ia?.aplicada
    ? `<p>Sugestão: <strong>nível ${v.ia.sugestao}</strong> (modelo ${esc(v.ia.versao_modelo)})</p>${barrasProbabilidade(v.ia.probabilidades)}
       <p class="pequeno">Principais fatores: ${esc((v.ia.explicacao || []).map(x => `${x.atributo} (+${x.contribuicao})`).join(", ") || "nenhum")}</p>
       <p class="pequeno discreto">Sinais: ${esc(JSON.stringify(v.ia.sinais))}</p>`
    : `<p class="discreto">IA desligada na criação: vale só o piso.</p>`;
  const linhaTempo = d.eventos.map(e => `<li class="${esc(e.tipo)}"><span class="num">#${e.seq}</span><span class="discreto">${esc(horaLocal(e.registrado_em))}</span>
      <span><strong>${esc(e.tipo)}</strong> ${esc(infoEvento(e))}</span></li>`).join("");
  return `<div class="faixa ${v.estado === "executada" ? "boa" : ["recusada", "expirada"].includes(v.estado) ? "ruim" : "info"}">
      ${selo(v.estado, ESTADOS[v.estado] || v.estado)} <strong>${esc(v.codigo_operacao)}</strong> ${esc(item?.descricao || "")} ·
      nível do piso ${v.nivel_piso} → nível final <strong>${v.nivel_final}</strong>${v.nivel_final > v.nivel_piso ? " (elevado pela IA)" : ""}
      · ${v.aprovacoes.length}/${v.quorum_exigido} aprovações${v.tentativas_bloqueadas ? ` · ${v.tentativas_bloqueadas} tentativa(s) bloqueada(s)` : ""}
      <div style="margin-top:6px">${alteracoes}</div></div>
    <section class="cartao">${acoes}</section>
    <section class="cartao"><h4>Vagas de aprovação</h4><div class="vagas">${vagas}</div>
      <ul class="pequeno">${v.justificativa_quorum.map(j => `<li>${esc(j)}</li>`).join("")}</ul></section>
    <section class="cartao"><h4>Classificador de risco</h4>${ia}</section>
    <section class="cartao"><h4>Linha do tempo no ledger</h4>
      <p class="discreto pequeno">${d.origem_eventos === "auditoria" ? "Visão de auditoria (oficial da titular ou registrador externo)." : `${esc(como)} não tem a visão de auditoria: eventos da exportação pública do ledger.`}</p>
      <ol class="linha-tempo">${linhaTempo}</ol></section>`;
}

async function abrirOperacao(id, como, silencioso = false) {
  let d;
  try {
    d = await api("GET", `/api/operacoes/${encodeURIComponent(id)}?como=${encodeURIComponent(como)}`);
  } catch (e) {
    if (!silencioso) avisar(e.message);
    return;
  }
  const valor = $("#novo-valor")?.value || "";
  S.opAberta = { id, como };
  $("#detalhe-titulo").innerHTML = `Operação <code>${esc(curto(id, 13))}</code>`;
  $("#detalhe-corpo").innerHTML = htmlDetalhe(d, como, id);
  if ($("#novo-valor")) $("#novo-valor").value = valor;
  $("#como-detalhe")?.addEventListener("change", ev => abrirOperacao(id, ev.target.value));
  $("#botao-alterar")?.addEventListener("click", () => {
    const novo = $("#novo-valor").value.trim();
    if (!novo) { avisar("Informe o novo valor."); return; }
    acao("alterar", { como, operacao: id, valor: novo }).then(() => { if ($("#novo-valor")) $("#novo-valor").value = ""; });
  });
  if (!$("#detalhe").open) $("#detalhe").showModal();
}

// ---------- auditoria pública ----------
function htmlAuditoriaBase() {
  const comoCp = opcoesPessoas("ana", p => ["oficial", "registrador_externo"].includes(p.papel));
  return `<div class="cabeca"><div><h2>Auditoria pública</h2>
      <p class="discreto">O auditor usa só rotas públicas (exportação, verificação, provas de inclusão), sem token, e lê a cópia da testemunha direto do diretório dela, nunca pela API do serviço.</p></div></div>
    <section class="cartao"><h3>Verificar</h3>
      <div class="linha">
        <button data-acao="verificar_api" title="GET /ledger/verificacao">Verificar pela API</button>
        <button class="primario" data-acao="verificar_independente" data-params='{"testemunha":true}'>Verificador independente com a testemunha</button>
        <button data-acao="verificar_independente" data-params='{"testemunha":false}'>Verificador sem a testemunha</button>
        <button data-acao="exportar" title="grava exportado/painel/ (entrada do ref04-verificador)">Exportar</button>
        <a class="botao" href="/api/visualizacao" target="_blank" rel="noopener">Abrir a visualização da cadeia</a>
      </div>
      <div class="linha" style="margin-top:10px">
        <label>Prova de inclusão do evento <input id="seq-prova" type="number" min="1" value="1" style="width:90px"></label>
        <button id="botao-prova">Gerar e conferir a prova</button>
        <label>Checkpoint sob demanda como <select id="como-checkpoint">${comoCp}</select></label>
        <button id="botao-checkpoint">Emitir checkpoint</button>
        <button data-acao="checkpoint_periodico" title="o que a tarefa de fundo faz a cada 300 s">Rodar o checkpoint periódico</button>
      </div></section>
    <div id="estado-auditoria"></div>
    <div class="grade"><section class="cartao"><h3>Checkpoints do servidor</h3><div id="cps-servidor"></div></section>
      <section class="cartao"><h3>Checkpoints da testemunha</h3><div id="cps-testemunha"></div></section></div>
    <section class="cartao"><div class="cabeca" style="margin-bottom:6px"><h3>Ledger (exportação pública)</h3>
      <label>Filtrar <input id="filtro-ledger" placeholder="tipo, operação ou motivo"></label></div><div id="tabela-ledger"></div></section>`;
}

function tabelaCheckpoints(lista, outra) {
  if (!lista.length) return `<p class="vazio">Nenhum checkpoint.</p>`;
  const chaves = new Set(outra.map(c => `${c.tamanho}:${c.raiz}`));
  return `<table><thead><tr><th>Eventos</th><th>Raiz</th><th>Emitido</th><th></th></tr></thead><tbody>${lista.map(c =>
    `<tr><td class="num">${c.tamanho}</td><td><code>${esc(curto(c.raiz, 16))}</code></td><td>${esc(horaLocal(c.emitido_em))}</td>
     <td>${chaves.has(`${c.tamanho}:${c.raiz}`) ? "" : selo("alerta", "só aqui")}</td></tr>`).join("")}</tbody></table>`;
}

let ledgerAtual = null;
function renderTabelaLedger() {
  if (!ledgerAtual || !$("#tabela-ledger")) return;
  const filtro = ($("#filtro-ledger")?.value || "").toLowerCase();
  const linhas = ledgerAtual.eventos.filter(e => !filtro || `${e.tipo} ${e.id_operacao || ""} ${infoEvento(e)}`.toLowerCase().includes(filtro))
    .slice().reverse().map(e => `<tr${e.id_operacao ? ` class="clicavel" data-op="${esc(e.id_operacao)}" data-como="rui"` : ""}>
      <td class="num">${e.seq}</td><td>${esc(horaLocal(e.registrado_em))}</td><td>${e.tipo === "tentativa_bloqueada" ? selo("bloqueado", e.tipo) : esc(e.tipo)}</td>
      <td><code>${esc(curto(e.id_operacao || "", 8))}</code></td><td>${esc(infoEvento(e))}</td><td><code>${esc(curto(e.hash_evento, 10))}</code></td></tr>`).join("");
  $("#tabela-ledger").innerHTML = `<div class="rolagem"><table><thead><tr><th>Seq</th><th>Registrado</th><th>Tipo</th><th>Operação</th>
    <th>Detalhe</th><th>Hash</th></tr></thead><tbody>${linhas}</tbody></table></div>`;
}

async function renderAuditoria() {
  if (!$("#tabela-ledger")) return;
  ledgerAtual = await api("GET", "/api/ledger");
  const l = S.estado.ledger;
  $("#estado-auditoria").innerHTML = l.integro
    ? `<div class="faixa boa">Cadeia íntegra pelo verificador independente com a testemunha: ${l.eventos} eventos.${l.avisos.length ? `<ul>${l.avisos.map(a => `<li>aviso: ${esc(a)}</li>`).join("")}</ul>` : ""}</div>`
    : `<div class="faixa ruim">O verificador independente com a testemunha encontrou problemas:<ul>${l.problemas.map(p => `<li>${esc(p)}</li>`).join("")}</ul></div>`;
  $("#cps-servidor").innerHTML = (ledgerAtual.arquivo_servidor_existe ? "" : `<p class="faixa ruim pequeno">O arquivo de checkpoints do servidor não existe.</p>`)
    + tabelaCheckpoints(ledgerAtual.checkpoints_servidor, ledgerAtual.checkpoints_testemunha);
  $("#cps-testemunha").innerHTML = tabelaCheckpoints(ledgerAtual.checkpoints_testemunha, ledgerAtual.checkpoints_servidor);
  renderTabelaLedger();
}

// ---------- insider ----------
function htmlInsiderBase() {
  return `<div class="cabeca"><div><h2>Insider e atacante</h2>
      <p class="discreto">Quem controla o servidor e o banco não passa pelas regras do gateway. Estas ações mostram que o gateway, na execução, ou o verificador independente percebem o efeito.</p></div></div>
    <div class="faixa alerta">As ações abaixo alteram o banco e os arquivos do ambiente do painel. "Reiniciar ambiente" desfaz tudo.</div>
    <div class="grade">
      <section class="cartao"><h3>Trocar no banco o valor aprovado</h3>
        <p class="discreto pequeno">UPDATE direto em <code>solicitacoes</code>. Na execução, o hash do conteúdo não confere com o aprovado (conteudo_adulterado).</p>
        <div class="linha"><label>Operação <select id="ins-op"></select></label><label>Valor novo <input id="ins-valor" value="forceps"></label>
        <button id="ins-alterar" class="perigo">Trocar no banco</button></div></section>
      <section class="cartao"><h3>Reenviar uma aprovação do ledger</h3>
        <p class="discreto pequeno">Copia uma aprovação assinada da exportação pública e a reenvia, na mesma operação (replay) ou em outra (envelope de outra operação).</p>
        <div class="linha"><label>Aprovação da operação <select id="ins-origem"></select></label><label>Enviar para <select id="ins-destino"></select></label>
        <button id="ins-reenviar" class="perigo">Reenviar</button></div></section>
      <section class="cartao"><h3>Apagar o ledger</h3>
        <p class="discreto pequeno">O papel da aplicação não tem DELETE; o administrador esbarra no trigger append-only.</p>
        <div class="linha"><button data-acao="insider_apagar_como_aplicacao" class="perigo">DELETE como aplicação</button>
        <button data-acao="insider_apagar_como_admin" class="perigo">DELETE como administrador</button></div></section>
      <section class="cartao"><h3>Truncar o ledger</h3>
        <p class="discreto pequeno">O superusuário desliga o trigger e apaga os últimos eventos. A cadeia continua encadeada; quem acusa é o checkpoint.</p>
        <div class="linha"><label>Eventos a apagar <input id="ins-n" type="number" min="1" value="3" style="width:80px"></label>
        <button id="ins-truncar" class="perigo">Truncar</button></div></section>
      <section class="cartao"><h3>Apagar os checkpoints do servidor</h3>
        <p class="discreto pequeno">Sem o arquivo, a verificação da API deixa o truncamento passar; a cópia da testemunha, fora do alcance do servidor, ainda o revela.</p>
        <button data-acao="insider_apagar_checkpoints" class="perigo">Apagar o arquivo do servidor</button></section>
    </div>`;
}

async function renderInsider() {
  if (!$("#ins-op")) return;
  const ops = (await api("GET", "/api/operacoes?como=rui")).filter(o => !o.status);
  const ledger = await api("GET", "/api/ledger");
  const comAprovacao = new Set(ledger.eventos.filter(e => e.tipo === "aprovacao_registrada").map(e => e.id_operacao));
  const opcao = o => `<option value="${esc(o.id_operacao)}">${esc(curto(o.id_operacao, 8))} · ${esc(o.codigo_operacao)} ${esc(o.campos.join(", "))} · ${esc(ESTADOS[o.estado] || o.estado)}</option>`;
  const preencher = (sel, lista) => {
    const anterior = $(sel).value;
    $(sel).innerHTML = lista.map(opcao).join("") || `<option value="">nenhuma</option>`;
    if ([...$(sel).options].some(o => o.value === anterior)) $(sel).value = anterior;
  };
  preencher("#ins-op", ops);
  preencher("#ins-origem", ops.filter(o => comAprovacao.has(o.id_operacao)));
  preencher("#ins-destino", ops);
}

// ---------- cadastro governado ----------
function htmlCadastroBase() {
  return `<div class="cabeca"><div><h2>Cadastro governado de aprovador</h2>
      <p class="discreto">OP-05, nível 3: o novo aprovador gera a chave na máquina dele e os dados exatos, com a chave pública, precisam de endossos assinados
      que ocupem as vagas do nível 3 (oficial e substituto da serventia e registrador externo). Registrador externo só entra pelo bootstrap da implantação.</p></div></div>
    <section class="cartao"><h3>Propor</h3>
      <form id="form-cadastro" class="linha" autocomplete="off">
        <label>Id <input name="id" value="${pessoa("eva") ? "fabio" : "eva"}" required></label>
        <label>Nome <input name="nome" value="${pessoa("eva") ? "Fabio" : "Eva"}" required></label>
        <label>Papel <select name="papel"><option>substituto</option><option>oficial</option><option>escrevente</option><option>registrador_externo</option></select></label>
        <label>Serventia <input name="serventia" value="${esc(titular() || "")}" size="38"></label>
        <button class="primario" type="submit">Gerar chave e propor</button>
      </form></section>
    <div id="propostas"></div>`;
}

function renderPropostas() {
  if (!$("#propostas")) return;
  const propostas = Object.entries(S.estado.propostas || {});
  const html = propostas.length ? propostas.map(([id, pr]) => {
    const d = pr.dados;
    const endossar = (S.estado.pessoas || []).map(p =>
      `<button data-acao="endossar" data-params='${esc(JSON.stringify({ como: p.id, candidato: id }))}'${pr.endossos.includes(p.id) ? " disabled" : ""}>${avatar(p.id)} ${esc(p.id)}</button>`).join(" ");
    const marcas = pr.endossos.map(e => `<label class="linha" style="flex-direction:row;align-items:center"><input type="checkbox" name="end" value="${esc(e)}" checked> ${esc(e)}</label>`).join("");
    return `<section class="cartao" data-proposta="${esc(id)}"><h3>${esc(d.nome)} (${esc(d.id)}), ${esc(d.papel)}</h3>
      <p class="discreto pequeno">${esc(nomeServentia(d.serventia))} · chave pública <code>${esc(curto(d.chave_publica, 20))}</code></p>
      <h4>Endossar como</h4><div class="linha">${endossar}</div>
      <h4 style="margin-top:12px">Enviar</h4>
      <div class="linha">${marcas || `<span class="vazio">nenhum endosso coletado</span>`}
        <label>Enviado por <select class="enviar-como">${opcoesPessoas("ana")}</select></label>
        <button class="primario enviar-cadastro">Enviar cadastro com os endossos marcados</button></div></section>`;
  }).join("") : `<p class="vazio">Nenhuma proposta em aberto. Aprovadores cadastrados aparecem no menu, com a chave que geraram.</p>`;
  if ($("#propostas").innerHTML !== html) $("#propostas").innerHTML = html;
}

// ---------- eventos ----------
document.addEventListener("click", async ev => {
  const alvo = ev.target;
  const b = alvo.closest("[data-acao]");
  if (b) {
    ev.preventDefault();
    b.disabled = true;
    try { await acao(b.dataset.acao, JSON.parse(b.dataset.params || "{}")); } finally { b.disabled = false; }
    return;
  }
  const nav = alvo.closest("[data-vista]");
  if (nav) { irPara(JSON.parse(nav.dataset.vista)); return; }
  const op = alvo.closest("[data-op]");
  if (op) { abrirOperacao(op.dataset.op, op.dataset.como || "rui"); return; }
  const p = alvo.closest("[data-passo]");
  if (p) {
    p.disabled = true;
    try {
      const sit = await api("POST", `/api/roteiro/passos/${p.dataset.passo}`);
      if (sit.estado === "erro" || sit.estado === "pulado") avisar(sit.mensagem);
    } catch (e) { avisar(e.message); }
    await atualizar();
    return;
  }
  const comandos = {
    "r-completa": () => api("POST", "/api/roteiro/automatico", { do_inicio: true, intervalo: Number(S.intervalo) }),
    "r-continuar": () => api("POST", "/api/roteiro/automatico", { do_inicio: false, intervalo: Number(S.intervalo) }),
    "r-proximo": () => api("POST", "/api/roteiro/proximo"),
    "r-pausa": () => api("POST", `/api/roteiro/${S.estado.roteiro.automatico.pausado ? "continuar" : "pausar"}`),
    "r-parar": () => api("POST", "/api/roteiro/parar"),
    "botao-prova": () => acao("prova", { seq: Number($("#seq-prova").value) }),
    "botao-checkpoint": () => acao("checkpoint", { como: $("#como-checkpoint").value }),
    "ins-alterar": () => acao("insider_alterar_conteudo", { operacao: $("#ins-op").value, valor: $("#ins-valor").value }),
    "ins-reenviar": () => acao("reenviar_aprovacao", { operacao_origem: $("#ins-origem").value, operacao_destino: $("#ins-destino").value }),
    "ins-truncar": () => acao("insider_truncar", { n: Number($("#ins-n").value) }),
  };
  if (comandos[alvo.id]) {
    if (alvo.id === "r-completa" && S.registros.length > 1 && !confirm("A demo completa reinicia o ambiente (banco, checkpoints e testemunha). Continuar?")) return;
    if (alvo.id.startsWith("ins-") && !$(alvo.id === "ins-reenviar" ? "#ins-origem" : "#ins-op")?.value && alvo.id !== "ins-truncar") { avisar("Escolha uma operação."); return; }
    try { const r = await comandos[alvo.id](); if (r?.estado === "erro") avisar(r.mensagem); } catch (e) { avisar(e.message); }
    await atualizar();
    return;
  }
  if (alvo.classList.contains("enviar-cadastro")) {
    const caixa = alvo.closest("[data-proposta]");
    const endossantes = [...caixa.querySelectorAll("input[name=end]:checked")].map(i => i.value);
    await acao("cadastrar", { como: caixa.querySelector(".enviar-como").value, candidato: caixa.dataset.proposta, endossantes });
  }
});

document.addEventListener("keydown", ev => {
  if (ev.key === "Enter" && ev.target.matches("tr[data-op]")) abrirOperacao(ev.target.dataset.op, ev.target.dataset.como || "rui");
});
document.addEventListener("change", ev => {
  if (ev.target.id === "intervalo") S.intervalo = ev.target.value;
});
document.addEventListener("input", ev => {
  if (ev.target.id === "filtro-ledger") renderTabelaLedger();
});
document.addEventListener("toggle", ev => {
  const cena = ev.target.closest?.("[data-cena]");
  if (!cena || ev.target !== cena) return;
  const i = Number(cena.dataset.cena);
  if (cena.open) S.cenasAbertas.add(i); else S.cenasAbertas.delete(i);
}, true);
document.addEventListener("submit", async ev => {
  if (ev.target.id !== "form-cadastro") return;
  ev.preventDefault();
  const f = ev.target;
  await acao("propor_cadastro", { id: f.id.value.trim(), nome: f.nome.value.trim(), papel: f.papel.value, serventia: f.serventia.value.trim() });
});

$("#botao-ia").addEventListener("click", async () => {
  const ia = S.estado.ia;
  if (!ia.disponivel) {
    if (!confirm("Preparar o modelo de risco (10.000 solicitações, seed 42)? Leva alguns minutos; se já houver um modelo assinado válido, ele é reaproveitado.")) return;
    try { await api("POST", "/api/modelo/preparar"); } catch (e) { avisar(e.message); }
    return atualizar();
  }
  acao("ia", { ligada: !ia.ligada });
});
$("#botao-reiniciar").addEventListener("click", () => {
  if (confirm("Reiniciar o ambiente? Banco, checkpoints, testemunha e chaves são recriados e o registro de atividades recomeça.")) acao("reiniciar");
});
$("#detalhe").addEventListener("close", () => { S.opAberta = null; });
$("#fechar-detalhe").addEventListener("click", () => $("#detalhe").close());

// ---------- início ----------
window.addEventListener("hashchange", () => irPara(vistaDoEndereco()));
(async () => {
  S.vista = vistaDoEndereco();
  await atualizar();
  const op = new URLSearchParams(location.search).get("operacao");   // ?operacao=ID abre o detalhe direto
  if (op) abrirOperacao(op, S.vista.tipo === "pessoa" ? S.vista.id : "rui");
  setInterval(() => { if (!S.emVoo) atualizar(); }, 1000);
})();
