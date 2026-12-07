// Seção 3: Arena. Reproduz, no tempo real medido, a trilha de cada sistema para a mesma pergunta.
import { el, svg, json, fmt, seg, bonito, chamada } from './util.js';

export const ARQUITETURAS = [
  { id: 'agente único', rotulo: 'Agente único', cor: 'var(--arq-unico)', fluxo: ['pergunta', '*agente', '10 ferramentas', 'resposta'] },
  { id: 'gerador + verificador', rotulo: 'Gerador + verificador', cor: 'var(--arq-gv)', fluxo: ['pergunta', '*gerador', 'ferramentas', '*verificador', 'resposta'] },
  { id: 'supervisor', rotulo: 'Supervisor', cor: 'var(--arq-sup)', fluxo: ['pergunta', '*supervisor', '*buscador ou *comparador', 'ferramentas', 'resposta'] },
];
export const forma = (s) => (s.framework === 'LangGraph' ? 'circulo' : 'quadrado');

export function sistemasOrdenados(sistemas) {
  return ARQUITETURAS.flatMap((a) => sistemas.filter((s) => s.arquitetura === a.id)
    .sort((x, y) => (x.framework < y.framework ? 1 : -1)).map((s) => ({ ...s, arq: a })));
}

const pedeFerramenta = (e) => (e.pedidos && e.pedidos.length) || /'function':/.test(e.saida || '');

export function iniciarArena(arena) {
  const sistemas = sistemasOrdenados(arena.sistemas);
  const seletor = document.getElementById('arena-pergunta');
  const slider = document.getElementById('arena-slider');
  const botao = document.getElementById('arena-play');
  const relogio = document.getElementById('arena-relogio');
  const raiasEl = document.getElementById('arena-raias');
  const detalheEl = document.getElementById('arena-detalhe');
  const estado = { pergunta: null, dados: {}, maxT: 1, T: 0, velocidade: 4, quadro: null, selecionado: null, raias: [], eventos: [] };

  for (const [conjunto, rotulo] of [['nucleo', 'Núcleo (as 20 do projeto original)'], ['novas', 'Novas (usam as ferramentas novas)']]) {
    const grupo = el('optgroup', { label: rotulo });
    for (const p of arena.perguntas.filter((q) => q.conjunto === conjunto)) {
      grupo.append(el('option', { value: p.id, text: `${p.id} · ${p.pergunta}` }));
    }
    seletor.append(grupo);
  }

  const velEl = document.getElementById('arena-velocidade');
  for (const v of [1, 4, 16]) {
    velEl.append(el('button', { type: 'button', text: `${v}×`, 'aria-pressed': String(v === estado.velocidade),
      onclick: () => { estado.velocidade = v; for (const b of velEl.children) b.setAttribute('aria-pressed', String(b.textContent === `${v}×`)); } }));
  }

  const ponto = (cor, classe) => el('span', { class: `ponto ${classe}`, style: `--cor:${cor}` });
  document.getElementById('arena-legenda').replaceChildren(
    ...ARQUITETURAS.map((a) => el('span', { class: 'item' }, el('span', { class: 'amostra', style: `background:${a.cor}` }), `modelo pensando (${a.rotulo.toLowerCase()})`)),
    el('span', { class: 'item' }, el('span', { class: 'amostra', style: 'background:var(--tinta);width:5px;height:14px' }), 'ferramenta respondendo'),
    el('span', { class: 'item' }, ponto('var(--tinta-2)', 'circulo'), 'LangGraph'),
    el('span', { class: 'item' }, ponto('var(--tinta-2)', 'quadrado'), 'CrewAI'));

  async function carregar(id) {
    parar();
    estado.pergunta = arena.perguntas.find((p) => p.id === id);
    seletor.value = id;
    document.getElementById('arena-texto').textContent = estado.pergunta.pergunta;
    document.getElementById('arena-esperado').textContent = estado.pergunta.esperado || '(pergunta de recusa: o sistema deve dizer que não tem esse dado)';
    try { estado.dados = await json(`data/trilhas/${id}.json`); } catch { estado.dados = {}; }
    const tempos = Object.values(estado.dados).map((d) => Math.max(d.latencia || 0, d.trilha.at(-1)?.t || 0));
    estado.maxT = Math.max(1, ...tempos);
    if (estado.selecionado && !estado.dados[estado.selecionado]) estado.selecionado = null;
    montarRaias();
    montarDetalhe();
    irPara(0);
  }

  function montarRaias() {
    estado.raias = [];
    raiasEl.replaceChildren(...ARQUITETURAS.map((arq) => {
      const grupo = el('div', { class: 'grupo', style: `--cor:${arq.cor}` },
        el('div', { class: 'grupo-titulo' }, el('span', { class: 'ponto quadrado', style: 'border-radius:3px' }), arq.rotulo,
          el('span', { class: 'fluxo', 'aria-label': 'Fluxo: ' + arq.fluxo.join(', ').replaceAll('*', '') },
            arq.fluxo.flatMap((n, i) => [i ? '→' : null, el('span', { class: n.startsWith('*') ? 'no-ia' : null, text: n.replaceAll('*', '') })]))));
      for (const s of sistemas.filter((x) => x.arq === arq)) grupo.append(raia(s));
      return grupo;
    }));
  }

  function raia(s) {
    const d = estado.dados[s.id];
    const nome = el('div', {},
      el('div', { class: 'raia-nome' }, el('span', { class: `ponto ${forma(s)}` }), s.framework),
      el('div', { class: 'raia-agente' }));
    if (!d) {
      return el('div', { class: 'raia pendente' }, nome,
        el('div', { class: 'vazio', text: 'Execução pendente: este sistema entra na rodada completa.' }), el('div'));
    }
    const pista = svg('svg', { class: 'pista', viewBox: '0 0 1000 34', preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    pista.append(svg('line', { class: 'trilho', x1: 0, x2: 1000, y1: 17, y2: 17 }));
    const segs = d.trilha.map((e) => {
      const ini = (e.t - e.dur) / estado.maxT * 1000;
      const larg = e.dur / estado.maxT * 1000;
      const r = e.tipo === 'ferramenta'
        ? svg('rect', { class: 'ferramenta-seg', x: ini, y: 3, width: Math.max(5, larg), height: 28 })
        : e.tipo === 'transicao'
          ? svg('rect', { class: 'transicao', x: ini - 3, y: 11, width: 6, height: 12 })
          : svg('rect', { class: 'modelo', x: ini, y: 9, width: Math.max(2, larg - 2), height: 16 });
      pista.append(r);
      return { e, r, ini: e.t - e.dur };
    });
    const cabeca = svg('line', { class: 'cabeca', y1: 0, y2: 34 });
    pista.append(cabeca);
    const medida = (rot) => { const b = el('b', { text: '0' }); return [el('span', {}, b, rot), b]; };
    const [mT, bT] = medida('tempo'), [mM, bM] = medida('modelo'), [mF, bF] = medida('ferramentas');
    const veredito = el('span', { class: 'veredito' });
    const vivo = el('div', { class: 'raia-vivo' });
    const no = el('button', { class: 'raia', type: 'button', 'aria-pressed': String(estado.selecionado === s.id),
      'aria-label': `${s.arq.rotulo}, ${s.framework}: ver o passo a passo`, onclick: () => selecionar(s.id) },
      nome, pista, el('div', { class: 'raia-medidas' }, mT, mM, mF, veredito), vivo);
    estado.raias.push({ s, d, segs, cabeca, bT, bM, bF, veredito, agente: nome.lastChild, no, vivo });
    return no;
  }

  function selecionar(id) {
    estado.selecionado = id;
    for (const r of estado.raias) r.no.setAttribute('aria-pressed', String(r.s.id === id));
    montarDetalhe();
    atualizar();
  }

  function tituloEvento(e) {
    if (e.tipo === 'ferramenta') return ['ferramenta', chamada(e.nome, e.entrada)];
    if (e.tipo === 'transicao') return ['passagem', `${e.agente || ''} → ${e.nome || ''}`];
    if (e.pedidos && e.pedidos.length) return ['modelo', 'Decide chamar ' + e.pedidos.map((p) => chamada(p.nome, p.args)).join(' e ')];
    if (pedeFerramenta(e)) return ['modelo', 'Decide chamar uma ferramenta'];
    return ['modelo', 'Escreve a resposta'];
  }

  function montarDetalhe() {
    estado.eventos = [];
    const r = estado.raias.find((x) => x.s.id === estado.selecionado);
    if (!r) {
      detalheEl.replaceChildren(el('p', { class: 'vazio', text: 'Clique numa raia para ver, passo a passo, o que o sistema pediu e o que recebeu.' }));
      return;
    }
    const lista = el('ol', { class: 'eventos' });
    for (const e of r.d.trilha) {
      const [tipo, titulo] = tituloEvento(e);
      const corpo = el('div', {}, el('div', { class: 'evento-titulo' }, el('span', { class: 'tipo', text: tipo }),
        tipo === 'ferramenta' ? el('code', { text: titulo }) : titulo,
        e.agente && e.tipo !== 'transicao' ? el('small', { class: 'nota', style: 'margin:0', text: e.agente }) : null));
      if (e.tipo === 'ferramenta') corpo.append(el('pre', { text: bonito(e.saida, 1200) }));
      else if (e.tipo === 'modelo' && !pedeFerramenta(e) && e.saida) corpo.append(el('pre', { text: bonito(e.saida, 1200) }));
      const li = el('li', { class: 'evento' },
        el('div', { class: 'evento-tempo' }, seg(e.t), el('br'), `+${seg(e.dur)}`), corpo);
      lista.append(li);
      estado.eventos.push({ li, ini: e.t - e.dur });
    }
    const m = r.d;
    detalheEl.replaceChildren(
      el('div', { class: 'detalhe-topo' },
        el('h3', {}, `${r.s.arq.rotulo} · ${r.s.framework} · ${estado.pergunta.id}`),
        el('span', { class: 'nota', style: 'margin:0', text:
          `${seg(m.latencia)} · ${m.chamadasModelo} chamadas ao modelo · ${m.chamadasFerramentas} a ferramentas · ${fmt((m.tokensIn || 0) + (m.tokensOut || 0))} tokens` })),
      lista,
      el('div', { class: 'resposta-final' },
        el('p', { class: 'bloco-titulo', text: 'Resposta entregue' }), el('p', { text: m.resposta || '(sem resposta)' }),
        el('p', { class: 'bloco-titulo', style: 'margin-top:12px', text: 'Gabarito' }),
        el('p', { text: estado.pergunta.esperado || 'Recusar: o dado não existe na base.' }),
        el('p', { class: 'nota', text: 'Ferramenta esperada: ' + (estado.pergunta.ferramenta_esperada || 'nenhuma') +
          (m.trajetoria == null ? '' : m.trajetoria ? ' (o sistema a usou).' : ' (o sistema não a usou).') })));
  }

  function atualizar() {
    const T = estado.T;
    relogio.textContent = seg(T);
    for (const r of estado.raias) {
      let modelo = 0, ferr = 0, ativo = '', atual = null;
      for (const { e, r: rect, ini } of r.segs) {
        const futuro = ini > T;
        rect.classList.toggle('futuro', futuro);
        if (futuro) continue;
        atual = { e, ini };
        if (e.tipo === 'modelo') modelo++;
        if (e.tipo === 'ferramenta') ferr++;
        if (T < e.t) ativo = e.tipo === 'ferramenta' ? `ferramenta: ${e.nome}` : e.tipo === 'modelo' ? 'modelo pensando…' : '';
      }
      const fim = Math.max(r.d.latencia || 0, r.d.trilha.at(-1)?.t || 0);
      const acabou = T >= fim;
      const x = Math.min(T, fim) / estado.maxT * 1000;
      r.cabeca.setAttribute('x1', x); r.cabeca.setAttribute('x2', x);
      r.bT.textContent = seg(Math.min(T, fim));
      r.bM.textContent = acabou ? r.d.chamadasModelo : modelo;
      r.bF.textContent = acabou ? r.d.chamadasFerramentas : ferr;
      r.agente.textContent = acabou ? 'terminou' : ativo || (T > 0 ? 'aguardando…' : '');
      // O que o sistema está fazendo agora; a resposta final é escrita no ritmo em que o modelo a gerou.
      let texto = T > 0 ? 'lendo a pergunta…' : '', falando = false, digitando = false;
      if (atual) {
        const { e, ini } = atual;
        if (e.tipo === 'ferramenta') texto = `⚙ ${chamada(e.nome, e.entrada)}${T >= e.t ? '  ✓ dados recebidos' : ''}`;
        else if (e.tipo === 'transicao') texto = `passa a vez: ${e.agente || ''} → ${e.nome || ''}`;
        else if (pedeFerramenta(e)) texto = T < e.t ? 'pensando em qual ferramenta usar…' : '→ pede ' + ((e.pedidos || []).map((p) => chamada(p.nome, p.args)).join(' e ') || 'uma ferramenta');
        else {
          const cheio = (e.saida || '').replaceAll('**', '');
          const frac = Math.min(1, (T - ini) / Math.max(0.01, e.dur));
          // Os primeiros 35% do trecho são leitura do retorno; o resto é escrita.
          const escrito = Math.max(0, (frac - 0.35) / 0.65);
          texto = escrito > 0 ? cheio.slice(0, Math.ceil(cheio.length * escrito)) : 'lendo o que a ferramenta devolveu…';
          falando = escrito > 0; digitando = frac < 1;
        }
      }
      if (acabou && !falando) { texto = (r.d.resposta || '').replaceAll('**', ''); falando = true; }
      r.vivo.textContent = texto;
      r.vivo.className = 'raia-vivo' + (falando ? ' falando' : '') + (digitando && !acabou ? ' digitando' : '');
      r.no.classList.toggle('vencedora', acabou && !!r.d.auto);
      r.veredito.className = 'veredito' + (acabou ? (r.d.auto ? ' bom' : ' critico') : '');
      r.veredito.replaceChildren(...(acabou
        ? [r.d.auto ? '✓ Acertou' : '✕ Errou',
           el('small', { text: r.d.juiz == null ? '(checagem automática · juiz pendente)' : r.d.juiz ? '(juiz: correto)' : '(juiz: incorreto)' })]
        : []));
    }
    for (const { li, ini } of estado.eventos) li.classList.toggle('futuro', ini > T);
  }

  function irPara(T) {
    estado.T = Math.max(0, Math.min(estado.maxT, T));
    slider.value = Math.round(estado.T / estado.maxT * 1000);
    slider.setAttribute('aria-valuetext', seg(estado.T));
    atualizar();
  }
  function parar() {
    cancelAnimationFrame(estado.quadro);
    estado.quadro = null;
    botao.textContent = '▶ Reproduzir';
  }
  function tocar() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return irPara(estado.maxT);
    if (estado.T >= estado.maxT) irPara(0);
    botao.textContent = '❚❚ Pausar';
    let antes = performance.now();
    const passo = (agora) => {
      irPara(estado.T + (agora - antes) / 1000 * estado.velocidade);
      antes = agora;
      if (estado.T >= estado.maxT) return parar();
      estado.quadro = requestAnimationFrame(passo);
    };
    estado.quadro = requestAnimationFrame(passo);
  }
  botao.addEventListener('click', () => (estado.quadro ? parar() : tocar()));
  document.getElementById('arena-fim').addEventListener('click', () => { parar(); irPara(estado.maxT); });
  slider.addEventListener('input', () => { parar(); irPara(Number(slider.value) / 1000 * estado.maxT); });
  seletor.addEventListener('change', () => carregar(seletor.value));

  const pronto = carregar('Q21');
  return {
    async abrir(pergunta, sistema) {
      await pronto;
      await carregar(pergunta);
      irPara(estado.maxT);
      if (estado.dados[sistema]) selecionar(sistema);
      document.getElementById('arena').scrollIntoView({ behavior: 'smooth' });
    },
  };
}
