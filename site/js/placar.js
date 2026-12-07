// Placar geral: matriz pergunta × sistema e tabela-resumo por sistema.
import { el, fmt, seg } from './util.js';
import { ARQUITETURAS, sistemasOrdenados, forma } from './arena.js';

const mediana = (xs) => { const s = [...xs].sort((a, b) => a - b); return s.length ? (s[(s.length - 1) >> 1] + s[s.length >> 1]) / 2 : 0; };
const media = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);

export function iniciarPlacar(arena, abrirNaArena) {
  const sistemas = sistemasOrdenados(arena.sistemas);
  const nucleo = arena.perguntas.filter((p) => p.conjunto === 'nucleo');
  const novas = arena.perguntas.filter((p) => p.conjunto === 'novas');
  const exec = new Map(arena.execucoes.map((e) => [`${e.sistema}|${e.pergunta}`, e]));
  const rotulo = (s) => el('span', { class: 'rotulo', style: `--cor:${s.arq.cor}` },
    el('span', { class: `ponto ${forma(s)}` }), `${s.arq.rotulo} · ${s.framework}`);

  // ---- matriz
  const matriz = el('div', { class: 'matriz',
    style: `grid-template-columns: max-content repeat(${nucleo.length}, minmax(18px, 1fr)) 10px repeat(${novas.length}, minmax(18px, 1fr))` });
  matriz.append(el('span'),
    el('span', { style: `grid-column: span ${nucleo.length}`, text: 'Núcleo: as 20 perguntas do projeto original' }), el('span'),
    el('span', { style: `grid-column: span ${novas.length}`, text: 'Novas: pedem as ferramentas novas' }));
  matriz.append(el('span'), ...nucleo.map((p) => el('span', { class: 'col', text: p.id.slice(1) })), el('span'),
    ...novas.map((p) => el('span', { class: 'col', text: p.id.slice(1) })));
  for (const s of sistemas) {
    const celula = (p) => {
      const e = exec.get(`${s.id}|${p.id}`);
      if (!e) return el('span', { class: 'celula pendente', title: `${p.id}: execução pendente` });
      const txt = `${p.id} · ${s.arq.rotulo} · ${s.framework}: ${e.auto ? 'acertou' : 'errou'} em ${seg(e.latencia)}`;
      return el('button', { class: `celula ${e.auto ? 'bom' : 'critico'}`, type: 'button', title: `${txt}\n${p.pergunta}`,
        'aria-label': txt, text: e.auto ? '✓' : '✕', onclick: () => abrirNaArena(p.id, s.id) });
    };
    const linha = [...nucleo.map(celula), el('span', { class: 'vao' }), ...novas.map(celula)];
    linha.forEach((c, i) => c.style.setProperty('--i', i + sistemas.indexOf(s) * 4));
    matriz.append(rotulo(s), ...linha);
  }
  document.getElementById('placar-matriz').replaceChildren(matriz);
  document.getElementById('placar-legenda').replaceChildren(
    el('span', { class: 'item' }, el('span', { class: 'amostra bom' }), '✓ acertou (checagem automática)'),
    el('span', { class: 'item' }, el('span', { class: 'amostra critico' }), '✕ errou'),
    el('span', { class: 'item' }, el('span', { class: 'amostra pendente' }), 'execução pendente'),
    ...ARQUITETURAS.map((a) => el('span', { class: 'item' }, el('span', { class: 'ponto quadrado', style: `--cor:${a.cor};border-radius:3px` }), a.rotulo)),
    el('span', { class: 'item' }, el('span', { class: 'ponto circulo', style: '--cor:var(--tinta-2)' }), 'LangGraph'),
    el('span', { class: 'item' }, el('span', { class: 'ponto quadrado', style: '--cor:var(--tinta-2)' }), 'CrewAI'));

  // ---- tabela
  const tabela = document.getElementById('placar-tabela');
  const cab = ['Sistema', 'Acerto', 'Núcleo', 'Novas', 'Usou a ferramenta esperada', 'Tempo mediano', 'Tokens por pergunta', 'Chamadas a ferramentas'];
  const linhas = sistemas.map((s) => {
    const es = arena.execucoes.filter((e) => e.sistema === s.id);
    if (!es.length) return el('tr', {}, el('td', {}, rotulo(s)), el('td', { colspan: cab.length - 1, style: 'text-align:left', class: 'vazio', text: 'execução pendente' }));
    const de = (conj) => { const ids = new Set(conj.map((p) => p.id)); const x = es.filter((e) => ids.has(e.pergunta)); return `${x.filter((e) => e.auto).length}/${x.length}`; };
    const traj = es.filter((e) => e.trajetoria != null);
    return el('tr', {}, el('td', {}, rotulo(s)),
      el('td', {}, el('b', { text: `${es.filter((e) => e.auto).length}/${es.length}` })),
      el('td', { text: de(nucleo) }), el('td', { text: de(novas) }),
      el('td', { text: traj.length ? `${traj.filter((e) => e.trajetoria).length}/${traj.length}` : '–' }),
      el('td', { text: seg(mediana(es.map((e) => e.latencia))) }),
      el('td', { text: fmt(Math.round(media(es.map((e) => (e.tokensIn || 0) + (e.tokensOut || 0))))) }),
      el('td', { text: media(es.map((e) => e.chamadasFerramentas || 0)).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) }));
  });
  tabela.replaceChildren(el('thead', {}, el('tr', {}, cab.map((c) => el('th', { text: c })))), el('tbody', {}, linhas));
  const pendentes = sistemas.filter((s) => !s.disponivel).length;
  const semJuiz = arena.execucoes.every((e) => e.juiz == null);
  document.getElementById('placar-nota').textContent =
    (pendentes ? `${pendentes} dos ${sistemas.length} sistemas ainda aguardam a rodada completa. ` : '') +
    (semJuiz ? 'Acerto medido só pela checagem automática; o juiz LLM ainda não foi executado.' : '');
}
