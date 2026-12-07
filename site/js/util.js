// Utilitários compartilhados: formatação pt-BR, criação de elementos e o placar de dois candidatos.

export const fmt = (n) => Number(n).toLocaleString('pt-BR');

export function pct(parte, total, casas = 1) {
  if (!total) return '–';
  return (100 * parte / total).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas }) + '%';
}

export const seg = (s, casas = 1) =>
  Number(s).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas }) + ' s';

export function el(tag, attrs = {}, ...filhos) {
  const no = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') no.className = v;
    else if (k === 'text') no.textContent = v;
    else if (k.startsWith('on')) no.addEventListener(k.slice(2), v);
    else no.setAttribute(k, v === true ? '' : v);
  }
  for (const f of filhos.flat()) {
    if (f == null || f === false) continue;
    no.append(f.nodeType ? f : document.createTextNode(String(f)));
  }
  return no;
}

const NS = 'http://www.w3.org/2000/svg';
export function svg(tag, attrs = {}) {
  const no = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) no.setAttribute(k, v);
  return no;
}

export async function json(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

/** Placar de um cargo: dois candidatos, percentuais dos votos válidos e barra com marca de 50%. */
export function placar(titulo, candidatos, v0, v1) {
  const total = v0 + v1;
  const lado = (i, v) =>
    el('div', { class: 'placar-lado' },
      el('span', { class: 'placar-nome' },
        el('span', { class: `chave s${i}` }),
        `${candidatos[i].candidato} (${candidatos[i].partido})`),
      el('span', { class: 'placar-pct' }, pct(v, total, 2)),
      el('span', { class: 'placar-votos' }, `${fmt(v)} votos`));
  const barra = el('div', { class: 'placar-barra', role: 'img',
    'aria-label': `${candidatos[0].candidato} ${pct(v0, total, 2)}, ${candidatos[1].candidato} ${pct(v1, total, 2)}` });
  if (total) {
    barra.append(
      el('span', { class: 's0', style: `flex: 0 0 calc(${100 * v0 / total}% - 1px)` }),
      el('span', { class: 's1', style: 'flex: 1 1 0' }));
  }
  return el('div', { class: 'placar' },
    el('p', { class: 'placar-titulo', text: titulo }),
    el('div', { class: 'placar-nomes' }, lado(0, v0), lado(1, v1)),
    barra);
}

/** Deixa legível o retorno de uma ferramenta (JSON dentro de texto, às vezes embrulhado). */
export function bonito(valor, limite = 1800) {
  let v = valor;
  for (let i = 0; i < 3 && typeof v === 'string'; i++) {
    try { v = JSON.parse(v); } catch { break; }
    if (Array.isArray(v) && v.length === 1 && v[0] && typeof v[0].text === 'string') v = v[0].text;
  }
  const texto = typeof v === 'string' ? v : JSON.stringify(v, null, 2);
  return texto.length > limite ? texto.slice(0, limite) + '\n… (cortado)' : texto;
}

export function chamada(nome, args) {
  const partes = Object.entries(args || {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`);
  return `${nome}(${partes.join(', ')})`;
}
