import { el, json, fmt, pct, bonito, chamada } from './util.js';
import { iniciarMapa } from './mapa.js';
import { iniciarArena } from './arena.js';
import { iniciarPlacar } from './placar.js';

function abertura(resumo) {
  const { Governador: gov } = resumo.cargos;
  const tile = (v, r) => el('div', { class: 'tile' }, el('b', { text: v }), el('span', { text: r }));
  const vc = resumo.votoCruzado;
  document.getElementById('hero-tiles').replaceChildren(
    tile(fmt(resumo.secoes), `seções em ${resumo.municipios} municípios`),
    tile(pct(resumo.comparecimento, resumo.aptos), `comparecimento de ${fmt(resumo.aptos)} aptos`),
    tile(fmt(gov.diferenca_votos), 'votos separaram os candidatos a governador'),
    tile(pct(vc.secoes_cruzadas, vc.secoes_analisadas), 'das seções deram vitória a lados opostos nos dois cargos'));
}

function ferramentas(lista) {
  document.getElementById('ferramentas-grade').replaceChildren(...lista.map((f) =>
    el('details', { class: 'ferramenta revelar' },
      el('summary', {},
        el('div', { class: 'ferramenta-nome' }, f.nome, f.nova && el('span', { class: 'selo', text: 'nova' })),
        el('p', { text: f.descricao })),
      el('div', { class: 'corpo' },
        el('div', {}, el('p', { class: 'bloco-titulo', text: 'O agente chama' }), el('pre', { text: chamada(f.nome, f.exemplo.argumentos) })),
        el('div', {}, el('p', { class: 'bloco-titulo', text: 'A ferramenta devolve' }), el('pre', { text: bonito(f.exemplo.retorno, 2400) }))))));
}

function ambiente(a) {
  const item = (r, v) => el('li', {}, `${r}: `, el('b', { text: v }));
  document.getElementById('metodo-ambiente').append(el('ul', {},
    item('Modelo', `${a.modelo_local} (${a.quantizacao_modelo_local})`),
    item('Máquina', `${a.sistema_operacional.split('-').slice(0, 2).join(' ')}, ${a.cpu.nucleos_fisicos} núcleos, ${a.ram_total_gb} GB`),
    item('GPU dedicada', a.gpu ? JSON.stringify(a.gpu) : 'nenhuma'),
    item('Versões', `LangGraph ${a.versoes.langgraph}, CrewAI ${a.versoes.crewai}, FastMCP ${a.versoes.fastmcp}`),
    item('Rodada de', new Date(a.timestamp_utc).toLocaleDateString('pt-BR'))));
}

async function iniciar() {
  const [resumo, municipios, lista, arena] = await Promise.all(
    ['resumo', 'municipios', 'ferramentas', 'arena'].map((n) => json(`data/${n}.json`)));
  abertura(resumo);
  ferramentas(lista);
  ambiente(arena.ambiente);
  const api = iniciarArena(arena);
  iniciarPlacar(arena, api.abrir);
  revelar();
  await iniciarMapa(resumo, municipios);
}

// Entradas ao rolar: cada bloco aparece quando chega à tela.
function revelar() {
  document.documentElement.classList.add('js');
  const obs = new IntersectionObserver((entradas) => {
    for (const e of entradas) if (e.isIntersecting) { e.target.classList.add('visivel'); obs.unobserve(e.target); }
  }, { rootMargin: '0px 0px -8% 0px' });
  for (const no of document.querySelectorAll('.revelar, #placar-matriz')) obs.observe(no);
}

function tema() {
  const botao = document.getElementById('tema'), raiz = document.documentElement;
  const pintar = () => { botao.textContent = raiz.dataset.tema === 'claro' ? '☾ Escuro' : '☀ Claro'; };
  botao.addEventListener('click', () => {
    raiz.dataset.tema = raiz.dataset.tema === 'claro' ? 'escuro' : 'claro';
    try { localStorage.setItem('tema', raiz.dataset.tema); } catch { /* sem armazenamento, vale só nesta visita */ }
    pintar();
  });
  pintar();
}
tema();

iniciar().catch((erro) => {
  console.error(erro);
  document.querySelector('main').prepend(el('p', { class: 'cartao', role: 'alert',
    text: 'Não foi possível carregar os dados da página. Abra-a por um servidor web (não direto do arquivo).' }));
});
