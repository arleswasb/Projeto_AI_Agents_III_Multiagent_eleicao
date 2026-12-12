// Seção 1: mapa da apuração com linha do tempo, camadas e detalhe por município.
import { el, svg, json, fmt, pct, placar } from './util.js';

const LARGURA = 800;

export async function iniciarMapa(resumo, municipios) {
  const [geo, apuracao] = await Promise.all([json('data/rn.geojson'), json('data/apuracao.json')]);
  const porIbge = new Map(municipios.map((m) => [m.ibge, m]));
  const cands = { gov: resumo.cargos.Governador.candidatos, pres: resumo.cargos.Presidente.candidatos };

  const CAMADAS = [
    { id: 'gov', rotulo: 'Governador', tipo: 'div' },
    { id: 'pres', rotulo: 'Presidente', tipo: 'div' },
    { id: 'cruzado', rotulo: 'Voto cruzado', tipo: 'seq', limites: [0, 25, 50, 75],
      valor: (m) => (m.analisadas ? 100 * m.cruzadas / m.analisadas : 0),
      titulo: 'Seções em que presidente e governador vencedores são de lados opostos' },
    { id: 'abst', rotulo: 'Abstenção', tipo: 'seq', valor: (m) => 100 * m.abst / m.aptos,
      titulo: 'Eleitores aptos que não compareceram' },
  ];
  // Abstenção: limites pelos quintis dos próprios municípios.
  const abst = municipios.map(CAMADAS[3].valor).sort((a, b) => a - b);
  CAMADAS[3].limites = [0.2, 0.4, 0.6, 0.8].map((q) => Math.round(abst[Math.floor(q * abst.length)] * 10) / 10);

  const estado = { camada: 'gov', passo: apuracao.passos.length - 1, foco: null, tocando: null, velocidade: 2, modo: 'territorio' };

  // ---- projeção plana (o RN é pequeno o bastante para dispensar projeção cartográfica)
  let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
  const aneis = (g) => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates);
  for (const f of geo.features) for (const pol of aneis(f.geometry)) for (const [lon, lat] of pol[0]) {
    minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon);
    minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
  }
  const k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180);
  const escala = LARGURA / ((maxLon - minLon) * k);
  const altura = Math.ceil((maxLat - minLat) * escala);
  const px = ([lon, lat]) => `${((lon - minLon) * k * escala).toFixed(1)},${((maxLat - lat) * escala).toFixed(1)}`;

  const mapa = document.getElementById('mapa');
  mapa.setAttribute('viewBox', `0 0 ${LARGURA} ${altura}`);
  mapa.setAttribute('role', 'group');
  const caminhos = new Map(), centros = new Map();
  for (const f of geo.features) {
    const m = porIbge.get(String(f.properties.ibge));
    if (!m) continue;
    const d = aneis(f.geometry).map((pol) => pol.map((anel) => 'M' + anel.map(px).join('L') + 'Z').join('')).join('');
    const p = svg('path', { d, tabindex: 0, role: 'button', 'aria-label': m.nome });
    interativo(p, m);
    mapa.append(p);
    caminhos.set(m.ibge, p);
    // Centro do maior polígono do município, em pixels, para ancorar a bolha.
    let melhor = null;
    for (const pol of aneis(f.geometry)) {
      let area = 0, sx = 0, sy = 0;
      const pts = pol[0].map(([lon, lat]) => [(lon - minLon) * k * escala, (maxLat - lat) * escala]);
      for (let i = 0; i < pts.length - 1; i++) {
        const c = pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1];
        area += c; sx += (pts[i][0] + pts[i + 1][0]) * c; sy += (pts[i][1] + pts[i + 1][1]) * c;
      }
      if (area && (!melhor || Math.abs(area) > melhor.a)) melhor = { a: Math.abs(area), x: sx / (3 * area), y: sy / (3 * area) };
    }
    centros.set(m.ibge, melhor);
  }
  function interativo(no, m) {
    no.addEventListener('click', () => focar(m.ibge));
    no.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); focar(m.ibge); } });
    no.addEventListener('pointermove', (e) => dica(e, m));
    no.addEventListener('pointerleave', () => { dicaEl.hidden = true; });
    no.addEventListener('focus', () => dica(null, m, no));
    no.addEventListener('blur', () => { dicaEl.hidden = true; });
  }

  // ---- bolhas: área proporcional aos eleitores aptos, afastadas até não se sobreporem
  const totalAptos = municipios.reduce((t, m) => t + m.aptos, 0);
  const kr = Math.sqrt(0.26 * LARGURA * altura / (Math.PI * totalAptos));
  const nos = [...caminhos.keys()].map((ibge) => {
    const c = centros.get(ibge), m = porIbge.get(ibge);
    return { ibge, m, x0: c.x, y0: c.y, x: c.x, y: c.y, r: Math.max(2.5, kr * Math.sqrt(m.aptos)) };
  });
  // 400 voltas puxando cada bolha para o seu município; depois 300 só separando, até não restar sobreposição.
  for (let volta = 0; volta < 700; volta++) {
    if (volta < 400) for (const n of nos) { n.x += (n.x0 - n.x) * 0.03; n.y += (n.y0 - n.y) * 0.03; }
    for (let i = 0; i < nos.length; i++) for (let j = i + 1; j < nos.length; j++) {
      const a = nos[i], b = nos[j];
      let dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01;
      const falta = a.r + b.r + 1.2 - d;
      if (falta <= 0) continue;
      dx /= d; dy /= d;
      // A bolha menor cede mais espaço que a maior.
      const pa = b.r / (a.r + b.r), pb = a.r / (a.r + b.r);
      a.x -= dx * falta * pa; a.y -= dy * falta * pa;
      b.x += dx * falta * pb; b.y += dy * falta * pb;
    }
    // Nenhuma bolha sai do quadro do mapa.
    for (const n of nos) {
      n.x = Math.min(LARGURA - n.r - 1, Math.max(n.r + 1, n.x));
      n.y = Math.min(altura - n.r - 1, Math.max(n.r + 1, n.y));
    }
  }
  const bolhas = new Map();
  const camadaBolhas = svg('g', { class: 'bolhas' });
  for (const n of nos.sort((a, b) => b.r - a.r)) {
    const c = svg('circle', { cx: n.x.toFixed(1), cy: n.y.toFixed(1), r: n.r.toFixed(1), tabindex: -1, role: 'button', 'aria-label': n.m.nome });
    c.style.setProperty('--dx', (n.x0 - n.x).toFixed(1) + 'px');
    c.style.setProperty('--dy', (n.y0 - n.y).toFixed(1) + 'px');
    c.style.transitionDelay = Math.round(n.x0 / LARGURA * 350) + 'ms';
    interativo(c, n.m);
    camadaBolhas.append(c);
    bolhas.set(n.ibge, c);
  }
  const titulo = (nome) => nome.toLowerCase().replace(/(^|[\s-])(\p{L})/gu, (_, a, b) => a + b.toUpperCase()).replace(/ (D[aeo]s?) /g, (x) => x.toLowerCase());
  for (const n of nos.filter((x) => x.r > x.m.nome.length * 3.3)) {
    const t = svg('text', { x: n.x.toFixed(1), y: (n.y + 4).toFixed(1), 'text-anchor': 'middle', class: 'bolha-nome' });
    t.textContent = titulo(n.m.nome);
    camadaBolhas.append(t);
  }
  mapa.append(camadaBolhas);
  const modoEl = document.getElementById('mapa-modo');
  for (const [id, rotulo] of [['territorio', 'Território'], ['eleitorado', 'Eleitorado']]) {
    modoEl.append(el('button', { type: 'button', text: rotulo, 'aria-pressed': String(id === 'territorio'),
      onclick: () => {
        estado.modo = id;
        const emBolhas = id === 'eleitorado';
        mapa.classList.toggle('em-bolhas', emBolhas);
        for (const b of modoEl.children) b.setAttribute('aria-pressed', String(b.textContent === rotulo));
        for (const p of caminhos.values()) p.setAttribute('tabindex', emBolhas ? -1 : 0);
        for (const c of bolhas.values()) c.setAttribute('tabindex', emBolhas ? 0 : -1);
        legenda();
      } }));
  }

  // ---- valores no instante escolhido
  function parcial(ibge) {
    const serie = apuracao.municipios[ibge];
    let achado = null;
    if (serie) for (const linha of serie) { if (linha[0] <= estado.passo) achado = linha; else break; }
    return achado; // [i, g0, g1, p0, p1, secoes] ou null
  }
  const par = (linha, camada) => (camada === 'gov' ? [linha[1], linha[2]] : [linha[3], linha[4]]);

  function classeSeq(camada, v) {
    let c = 1;
    for (const lim of camada.limites) if (v > lim) c++;
    return c;
  }
  function cor(m) {
    const linha = parcial(m.ibge);
    if (!linha) return 'var(--neutro)';
    const camada = CAMADAS.find((c) => c.id === estado.camada);
    if (camada.tipo === 'seq') return `var(--seq-${classeSeq(camada, camada.valor(m))})`;
    const [a, b] = par(linha, camada.id);
    if (a + b === 0) return 'var(--neutro)';
    const margem = 100 * (a - b) / (a + b);
    const grau = Math.abs(margem) < 5 ? 1 : Math.abs(margem) < 15 ? 2 : 3;
    return `var(--polo-${margem >= 0 ? 0 : 1}-${grau})`;
  }
  const calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const recebidas = new Map();
  // Destino comum: quem recebe boletins no mesmo instante pisca junto.
  function pintar(pulsar = false) {
    for (const [ibge, p] of caminhos) {
      const bolha = bolhas.get(ibge);
      p.style.fill = bolha.style.fill = cor(porIbge.get(ibge));
      const n = parcial(ibge)?.[5] ?? 0;
      if (pulsar && !calmo && n > (recebidas.get(ibge) ?? 0)) {
        (estado.modo === 'eleitorado' ? bolha : p).animate([{ filter: document.documentElement.dataset.tema === 'claro' ? 'brightness(0.55) saturate(1.8)' : 'brightness(2.6) saturate(1.3)' }, { filter: 'brightness(1)' }], { duration: 700, easing: 'ease-out' });
      }
      recebidas.set(ibge, n);
    }
  }

  // ---- dica (hover e foco)
  const dicaEl = document.getElementById('mapa-dica');
  const area = dicaEl.parentElement;
  function linhaDica(rotulo, valor, chave) {
    return el('div', { class: 'linha' },
      el('span', {}, chave != null && el('span', { class: `chave s${chave}` }), rotulo), el('span', {}, valor));
  }
  function dica(evento, m, alvo) {
    const linha = parcial(m.ibge);
    const camada = CAMADAS.find((c) => c.id === estado.camada);
    dicaEl.replaceChildren(el('b', { text: m.nome }));
    if (!linha) dicaEl.append(el('div', { class: 'linha' }, el('span', { text: 'Nenhum boletim recebido até aqui' })));
    else if (camada.tipo === 'div') {
      const [a, b] = par(linha, camada.id);
      const c = cands[camada.id];
      dicaEl.append(
        linhaDica(c[0].candidato, `${pct(a, a + b)} · ${fmt(a)}`, 0),
        linhaDica(c[1].candidato, `${pct(b, a + b)} · ${fmt(b)}`, 1),
        linhaDica('Seções recebidas', `${linha[5]} de ${m.secoes}`));
    } else if (camada.id === 'cruzado') {
      dicaEl.append(linhaDica('Seções com voto cruzado', `${m.cruzadas} de ${m.analisadas}`),
        linhaDica('Proporção', pct(m.cruzadas, m.analisadas)));
    } else {
      dicaEl.append(linhaDica('Abstenção', pct(m.abst, m.aptos)), linhaDica('Não compareceram', `${fmt(m.abst)} de ${fmt(m.aptos)}`));
    }
    dicaEl.hidden = false;
    const caixa = area.getBoundingClientRect();
    let x, y;
    if (evento) { x = evento.clientX - caixa.left + 14; y = evento.clientY - caixa.top + 14; }
    else { const r = alvo.getBoundingClientRect(); x = r.left - caixa.left + r.width / 2; y = r.bottom - caixa.top + 6; }
    x = Math.min(x, caixa.width - dicaEl.offsetWidth - 4);
    y = Math.min(y, caixa.height - dicaEl.offsetHeight - 4);
    dicaEl.style.left = Math.max(4, x) + 'px';
    dicaEl.style.top = Math.max(4, y) + 'px';
  }

  // ---- camadas e legenda
  const camadasEl = document.getElementById('mapa-camadas');
  for (const c of CAMADAS) {
    camadasEl.append(el('button', { type: 'button', text: c.rotulo, 'aria-pressed': String(c.id === estado.camada),
      onclick: () => {
        estado.camada = c.id;
        for (const b of camadasEl.children) b.setAttribute('aria-pressed', String(b.textContent === c.rotulo));
        pintar(); legenda();
      } }));
  }
  const amostra = (cor) => el('span', { class: 'amostra', style: `background:${cor}` });
  function legenda() {
    legendaCores();
    if (estado.modo === 'eleitorado') {
      document.getElementById('mapa-legenda').prepend(el('span', { class: 'item' },
        el('span', { class: 'amostra', style: 'border-radius:50%;width:12px;height:12px;border:1.5px solid var(--tinta-2)' }),
        `Área da bolha = eleitores aptos (a maior, ${nos[0].m.nome}, tem ${fmt(nos[0].m.aptos)})`));
    }
  }
  function legendaCores() {
    const camada = CAMADAS.find((c) => c.id === estado.camada);
    const alvo = document.getElementById('mapa-legenda');
    if (camada.tipo === 'div') {
      const c = cands[camada.id];
      alvo.replaceChildren(
        el('span', { class: 'item' }, `${c[0].candidato} à frente`,
          el('span', { class: 'rampa' }, [3, 2, 1].map((g) => amostra(`var(--polo-0-${g})`)))),
        el('span', { class: 'item' },
          el('span', { class: 'rampa' }, [1, 2, 3].map((g) => amostra(`var(--polo-1-${g})`))), `${c[1].candidato} à frente`),
        el('span', { class: 'item' }, 'Tom mais forte = vantagem maior (até 5, até 15, acima de 15 pontos)'),
        el('span', { class: 'item' }, amostra('var(--neutro)'), 'ainda sem boletim'));
    } else {
      const lims = camada.limites.map((l) => l.toLocaleString('pt-BR'));
      const faixas = camada.id === 'cruzado'
        ? ['nenhuma', `até ${lims[1]}%`, `até ${lims[2]}%`, `até ${lims[3]}%`, `acima de ${lims[3]}%`]
        : [`até ${lims[0]}%`, `até ${lims[1]}%`, `até ${lims[2]}%`, `até ${lims[3]}%`, `acima de ${lims[3]}%`];
      alvo.replaceChildren(el('span', { class: 'item', text: camada.titulo + ':' }),
        ...faixas.map((f, i) => el('span', { class: 'item' }, amostra(`var(--seq-${i + 1})`), f)),
        el('span', { class: 'item' }, amostra('var(--neutro)'), 'ainda sem boletim'));
    }
  }

  // ---- linha do tempo
  const slider = document.getElementById('tempo-slider');
  const botao = document.getElementById('tempo-play');
  slider.max = apuracao.passos.length - 1;
  slider.value = estado.passo;
  function relogio() {
    const [g0, g1, p0, p1, n] = apuracao.estado[estado.passo];
    document.getElementById('tempo-hora').textContent = apuracao.passos[estado.passo];
    document.getElementById('tempo-secoes').textContent = `${fmt(n)} de ${fmt(resumo.secoes)} seções (${pct(n, resumo.secoes)})`;
    slider.setAttribute('aria-valuetext', `${apuracao.passos[estado.passo]}, ${fmt(n)} seções recebidas`);
    document.getElementById('mapa-selo').replaceChildren(el('b', { text: apuracao.passos[estado.passo] }), `${pct(n, resumo.secoes)} das seções recebidas`);
    document.getElementById('tempo-placares').replaceChildren(
      placar('Governador', cands.gov, g0, g1), placar('Presidente', cands.pres, p0, p1));
  }
  function irPara(passo) {
    const avancou = passo > estado.passo;
    estado.passo = passo;
    slider.value = passo;
    relogio(); pintar(avancou); corrida();
  }
  function parar() {
    clearInterval(estado.tocando);
    estado.tocando = null;
    botao.textContent = '▶ Reproduzir';
  }
  botao.addEventListener('click', () => {
    botao.classList.remove('chamando');
    if (estado.tocando) return parar();
    if (estado.passo >= apuracao.passos.length - 1) irPara(0);
    botao.textContent = '❚❚ Pausar';
    agendar();
  });
  // Um passo da apuração (2 minutos da noite) dura 340 ms em 1×.
  function agendar() {
    clearInterval(estado.tocando);
    estado.tocando = setInterval(() => {
      if (estado.passo >= apuracao.passos.length - 1) return parar();
      irPara(estado.passo + 1);
    }, 340 / estado.velocidade);
  }
  const velEl = document.getElementById('tempo-velocidade');
  for (const v of [0.5, 1, 2, 4]) {
    const rotulo = v.toLocaleString('pt-BR') + '×';
    velEl.append(el('button', { type: 'button', text: rotulo, 'aria-pressed': String(v === estado.velocidade),
      onclick: () => {
        estado.velocidade = v;
        for (const b of velEl.children) b.setAttribute('aria-pressed', String(b.textContent === rotulo));
        if (estado.tocando) agendar();
      } }));
  }
  slider.addEventListener('input', () => { parar(); irPara(Number(slider.value)); });
  document.getElementById('tempo-nota').textContent =
    `Último boletim às ${apuracao.passos.at(-1)}. Passe o mouse no gráfico para ler cada instante; clique para levar o mapa até lá.`;

  // ---- a corrida: fatia do candidato 0 nos votos válidos para governador, ao longo da noite
  const C = { w: 600, h: 210, l: 40, r: 74, t: 14, b: 26, y0: 50, y1: 55 };
  const minutos = apuracao.passos.map((h) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3)));
  const t0 = 19 * 60, t1 = minutos.at(-1);
  const cx = (i) => C.l + (Math.max(t0, minutos[i]) - t0) / (t1 - t0) * (C.w - C.l - C.r);
  const fatia = (i) => { const [a, b] = apuracao.estado[i]; return 100 * a / (a + b); };
  const cy = (v) => C.t + (C.y1 - Math.min(C.y1, Math.max(C.y0, v))) / (C.y1 - C.y0) * (C.h - C.t - C.b);
  const traco = (ate) => { let d = ''; for (let i = 1; i <= ate; i++) d += `${d ? 'L' : 'M'}${cx(i).toFixed(1)},${cy(fatia(i)).toFixed(1)}`; return d; };
  const grafico = document.getElementById('corrida');
  grafico.setAttribute('viewBox', `0 0 ${C.w} ${C.h}`);
  grafico.setAttribute('aria-label', `Fatia de ${cands.gov[0].candidato} nos votos válidos para governador ao longo da apuração: de cerca de 54% às 19h para ${fatia(minutos.length - 1).toFixed(2).replace('.', ',')}% no fim.`);
  const defs = svg('defs'); const grad = svg('linearGradient', { id: 'corrida-grad', x1: 0, y1: 0, x2: 0, y2: 1 });
  grad.append(svg('stop', { offset: '0', 'stop-color': 'var(--polo-0)', 'stop-opacity': 0.38 }), svg('stop', { offset: '1', 'stop-color': 'var(--polo-0)', 'stop-opacity': 0 }));
  defs.append(grad); grafico.append(defs);
  for (let v = C.y0; v <= C.y1; v++) {
    grafico.append(svg('line', { class: v === 50 ? 'empate' : 'grade-l', x1: C.l, x2: C.w - C.r, y1: cy(v), y2: cy(v) }));
    if (v % 2 === 0) { const t = svg('text', { x: C.l - 6, y: cy(v) + 4, 'text-anchor': 'end' }); t.textContent = v + '%'; grafico.append(t); }
  }
  const rEmp = svg('text', { x: C.w - C.r + 6, y: cy(50) + 4 }); rEmp.textContent = 'empate'; grafico.append(rEmp);
  for (let m = t0; m <= t1; m += 30) {
    const t = svg('text', { x: C.l + (m - t0) / (t1 - t0) * (C.w - C.l - C.r), y: C.h - 6, 'text-anchor': 'middle' });
    t.textContent = `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; grafico.append(t);
  }
  const futura = svg('path', { class: 'linha-futura', d: traco(minutos.length - 1) });
  const areaC = svg('path', { class: 'area' }), linhaC = svg('path', { class: 'linha' });
  const mira = svg('line', { class: 'mira', y1: C.t, y2: C.h - C.b, visibility: 'hidden' });
  const pontoC = svg('circle', { class: 'ponto-c', r: 5 }), valorC = svg('text', { class: 'valor' });
  grafico.append(futura, areaC, linhaC, mira, pontoC, valorC);
  document.getElementById('corrida-sub').textContent =
    `Fatia de ${cands.gov[0].candidato} nos votos válidos para governador, a cada boletim recebido. Abaixo da linha de empate, ${cands.gov[1].candidato} estaria na frente.`;
  function corrida() {
    const p = Math.max(1, estado.passo);
    const some = estado.passo < 1 ? 'hidden' : 'visible';
    for (const no of [areaC, linhaC, pontoC, valorC]) no.setAttribute('visibility', some);
    const d = traco(p);
    linhaC.setAttribute('d', d);
    areaC.setAttribute('d', `${d}L${cx(p).toFixed(1)},${cy(50)}L${cx(1).toFixed(1)},${cy(50)}Z`);
    pontoC.setAttribute('cx', cx(p)); pontoC.setAttribute('cy', cy(fatia(p)));
    valorC.setAttribute('x', cx(p) + 9); valorC.setAttribute('y', cy(fatia(p)) + (fatia(p) < 51.2 ? -8 : 4));
    valorC.textContent = fatia(p).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '%';
  }
  const dicaC = document.getElementById('corrida-dica');
  const passoEm = (e) => {
    const r = grafico.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width * C.w;
    let melhor = 1;
    for (let i = 1; i < minutos.length; i++) if (Math.abs(cx(i) - x) < Math.abs(cx(melhor) - x)) melhor = i;
    return melhor;
  };
  grafico.addEventListener('pointermove', (e) => {
    const i = passoEm(e), [a, b, , , n] = apuracao.estado[i];
    mira.setAttribute('x1', cx(i)); mira.setAttribute('x2', cx(i)); mira.setAttribute('visibility', 'visible');
    dicaC.replaceChildren(el('b', { text: apuracao.passos[i] }),
      linhaDica(cands.gov[0].candidato, `${pct(a, a + b, 2)} · ${fmt(a)}`, 0),
      linhaDica(cands.gov[1].candidato, `${pct(b, a + b, 2)} · ${fmt(b)}`, 1),
      linhaDica('Diferença', `${fmt(a - b)} votos`), linhaDica('Seções recebidas', fmt(n)));
    dicaC.hidden = false;
    const r = grafico.getBoundingClientRect();
    const xPx = cx(i) / C.w * r.width;
    dicaC.style.left = Math.max(4, Math.min(r.width - dicaC.offsetWidth - 4, xPx + 12)) + 'px';
    dicaC.style.top = '4px';
  });
  grafico.addEventListener('pointerleave', () => { dicaC.hidden = true; mira.setAttribute('visibility', 'hidden'); });
  grafico.addEventListener('click', (e) => { parar(); irPara(passoEm(e)); });

  // ---- município em foco e tabela de seções
  const painel = document.getElementById('municipio-painel');
  const secoesEl = document.getElementById('secoes-painel');
  function focar(ibge) {
    estado.foco = estado.foco === ibge ? null : ibge;
    mapa.classList.toggle('com-foco', !!estado.foco);
    for (const [id, p] of caminhos) { p.classList.toggle('foco', id === estado.foco); bolhas.get(id).classList.toggle('foco', id === estado.foco); }
    secoesEl.hidden = true;
    if (!estado.foco) {
      painel.replaceChildren(el('p', { class: 'vazio', text: 'Clique num município do mapa para ver seus números e suas seções.' }));
      return;
    }
    const m = porIbge.get(ibge);
    const tile = (v, r) => el('div', {}, el('b', { text: v }), el('span', { text: r }));
    painel.replaceChildren(
      el('div', { class: 'mun-titulo' }, el('h3', { text: m.nome }),
        el('button', { class: 'botao', type: 'button', text: 'Fechar', onclick: () => focar(ibge) })),
      el('div', { class: 'mun-tiles' },
        tile(fmt(m.secoes), m.zonas > 1 ? `seções em ${m.zonas} zonas` : 'seções'),
        tile(fmt(m.aptos), 'eleitores aptos'),
        tile(pct(m.comp, m.aptos), 'comparecimento'),
        tile(`${m.cruzadas} de ${m.analisadas}`, 'seções com voto cruzado')),
      el('div', { class: 'placares compacto' },
        placar('Governador', cands.gov, m.gov[0], m.gov[1]), placar('Presidente', cands.pres, m.pres[0], m.pres[1])),
      el('p', { class: 'nota' }, 'Resultado final do município. '),
      el('button', { class: 'botao', type: 'button', text: `Ver as ${m.secoes} seções`, onclick: () => abrirSecoes(m) }));
  }

  async function abrirSecoes(m) {
    const dados = await json(`data/secoes/${m.ibge}.json`);
    const c = Object.fromEntries(dados.colunas.map((nome, i) => [nome, i]));
    const COLS = [
      { r: 'Zona', v: (l) => l[c.zona] }, { r: 'Seção', v: (l) => l[c.secao] },
      { r: 'Aptos', v: (l) => l[c.aptos], f: fmt },
      { r: 'Abstenção', v: (l) => l[c.abst] / l[c.aptos], f: (x) => pct(x, 1) },
      { r: `Gov.: ${cands.gov[0].candidato} × ${cands.gov[1].candidato}`, v: (l) => l[c.g0] - l[c.g1], par: ['g0', 'g1'] },
      { r: `Pres.: ${cands.pres[0].candidato} × ${cands.pres[1].candidato}`, v: (l) => l[c.p0] - l[c.p1], par: ['p0', 'p1'] },
      { r: 'Voto cruzado', v: (l) => l[c.cruzada], f: (x) => (x ? 'sim' : '–') },
      { r: 'Boletim recebido', v: (l) => l[c.recebido] },
    ];
    let ordem = { col: 1, dir: 1 };
    const tabela = el('table', { class: 'tabela' });
    function desenhar() {
      const linhas = [...dados.linhas].sort((a, b) => {
        const x = COLS[ordem.col].v(a), y = COLS[ordem.col].v(b);
        return (x < y ? -1 : x > y ? 1 : 0) * ordem.dir;
      });
      const cab = el('tr', {}, COLS.map((col, i) => el('th', { 'aria-sort': ordem.col === i ? (ordem.dir > 0 ? 'ascending' : 'descending') : null },
        el('button', { type: 'button', text: col.r + (ordem.col === i ? (ordem.dir > 0 ? ' ▲' : ' ▼') : ''),
          onclick: () => { ordem = { col: i, dir: ordem.col === i ? -ordem.dir : (i < 2 ? 1 : -1) }; desenhar(); } }))));
      const corpo = linhas.map((l) => el('tr', {}, COLS.map((col) => {
        if (col.par) {
          const a = l[c[col.par[0]]], b = l[c[col.par[1]]];
          return el('td', {}, `${fmt(a)} × ${fmt(b)}`,
            el('span', { class: 'mini-barra', 'aria-hidden': 'true' },
              el('i', { class: 's0', style: `flex:${a} 1 0` }), el('i', { class: 's1', style: `flex:${b} 1 0` })));
        }
        const v = col.v(l);
        return el('td', { text: col.f ? col.f(v) : v });
      })));
      tabela.replaceChildren(el('thead', {}, cab), el('tbody', {}, corpo));
    }
    desenhar();
    secoesEl.replaceChildren(
      el('div', { class: 'mun-titulo' }, el('h3', { text: `${m.nome}: ${m.secoes} seções` }),
        el('span', { class: 'nota', text: 'Clique num cabeçalho para ordenar.' })),
      el('div', { class: 'rolagem', style: 'margin-top:12px' }, tabela));
    secoesEl.hidden = false;
    secoesEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  // ---- a noite em capítulos: cada trecho de texto, ao chegar ao meio da tela, põe o mapa num estado
  const passoDe = (hora) => Math.max(0, apuracao.passos.indexOf(hora));
  const fatiaEm = (i) => { const [a, b] = apuracao.estado[i]; return pct(a, a + b); };
  const ordenados = [...municipios].sort((a, b) => b.aptos - a.aptos);
  const tres = ordenados.slice(0, 3);
  const nomeBonito = (n) => n.toLowerCase().replace(/(^|[\s-])(\p{L})/gu, (_, a, b) => a + b.toUpperCase());
  const doLado1 = municipios.filter((m) => m.gov[1] > m.gov[0]);
  const mossoro = municipios.find((m) => m.nome === 'MOSSORÓ') || tres[1];
  const vc = resumo.votoCruzado, gov = resumo.cargos.Governador;
  const [c0, c1] = cands.gov.map((c) => c.candidato);
  const fim = apuracao.passos.length - 1;
  const CAPITULOS = [
    { hora: '19:02', titulo: 'Duas horas de silêncio, depois os primeiros boletins',
      texto: [`As urnas fecham às 17h, mas até as 19h só cinco seções tinham chegado. Às 19:02 são `, ['b', `${fmt(apuracao.estado[passoDe('19:02')][4])} seções`], ` de ${fmt(resumo.secoes)}: pontos soltos num mapa ainda escuro.`],
      passo: passoDe('19:02'), camada: 0, modo: 0, foco: null },
    { hora: '20:02', titulo: 'Um terço das urnas e um mapa de uma cor só',
      texto: [`Uma hora depois, ${c0} tem `, ['b', fatiaEm(passoDe('20:02'))], ` dos votos válidos para governador e lidera na maior parte do território. Olhando só o mapa, parece decidido.`],
      passo: passoDe('20:02'), camada: 0, modo: 0, foco: null },
    { hora: '20:22', titulo: 'Vinte minutos que apertam a disputa',
      texto: [`Entram os boletins das cidades grandes e a vantagem cai para `, ['b', fatiaEm(passoDe('20:22'))], `. Daqui em diante ela só encolhe, sem nunca cruzar a linha do empate.`],
      passo: passoDe('20:22'), camada: 0, modo: 0, foco: null },
    { hora: apuracao.passos[fim], titulo: 'O território engana: onde estavam os eleitores',
      texto: [`${c0} venceu em ${municipios.length - doLado1.length} dos ${municipios.length} municípios. Mas os ${doLado1.length} em que ${c1} ficou à frente reúnem `, ['b', `${pct(doLado1.reduce((t, m) => t + m.aptos, 0), totalAptos)} do eleitorado`], `. Só ${tres.map((m) => nomeBonito(m.nome)).join(', ').replace(/, ([^,]*)$/, ' e $1')} somam ${pct(tres.reduce((t, m) => t + m.aptos, 0), totalAptos)}.`],
      passo: fim, camada: 0, modo: 1, foco: null },
    { hora: apuracao.passos[fim], titulo: 'Dois vencedores na mesma urna',
      texto: [`Em `, ['b', `${pct(vc.secoes_cruzadas, vc.secoes_analisadas)} das seções`], `, o mais votado para presidente e o mais votado para governador são de lados opostos. Em ${nomeBonito(mossoro.nome)}, isso acontece em ${mossoro.cruzadas} das ${mossoro.analisadas} seções analisadas.`],
      passo: fim, camada: 2, modo: 0, foco: mossoro.ibge },
    { hora: apuracao.passos[fim], titulo: `${fmt(gov.diferenca_votos)} votos`,
      texto: [`É a diferença final entre ${c0} e ${c1}, em ${fmt(gov.votos_validos)} votos válidos: `, ['b', `${pct(gov.candidatos[0].votos, gov.votos_validos, 2)} a ${pct(gov.candidatos[1].votos, gov.votos_validos, 2)}`], `. Daqui para baixo o mapa é seu: troque a camada, volte no tempo, abra um município.`],
      passo: fim, camada: 0, modo: 0, foco: null },
  ];
  let tween = null;
  function animarAte(alvo) {
    parar(); clearInterval(tween);
    if (calmo || alvo === estado.passo) return irPara(alvo);
    // Guiado pelo relógio, não pela contagem de quadros: chega em 0,8 s mesmo se o navegador atrasar os quadros.
    const de = estado.passo, inicio = performance.now();
    tween = setInterval(() => {
      const f = Math.min(1, (performance.now() - inicio) / 800);
      const proximo = Math.round(de + (alvo - de) * f);
      if (proximo !== estado.passo) irPara(proximo);
      if (f >= 1) clearInterval(tween);
    }, 28);
  }
  function aplicar(cap) {
    botao.classList.remove('chamando');
    if (estado.camada !== CAMADAS[cap.camada].id) camadasEl.children[cap.camada].click();
    if ((estado.modo === 'eleitorado') !== !!cap.modo) modoEl.children[cap.modo].click();
    if (estado.foco !== cap.foco) focar(cap.foco ?? estado.foco);
    animarAte(cap.passo);
  }
  const capsEl = document.getElementById('capitulos');
  const vigia = new IntersectionObserver((entradas) => {
    for (const e of entradas) {
      e.target.classList.toggle('ativo', e.isIntersecting);
      if (e.isIntersecting) aplicar(CAPITULOS[Number(e.target.dataset.i)]);
    }
  }, { rootMargin: '-48% 0px -48% 0px' });
  CAPITULOS.forEach((cap, i) => {
    const li = el('li', { class: 'capitulo', 'data-i': i },
      el('p', { class: 'capitulo-num', text: `${i + 1} de ${CAPITULOS.length} · ${cap.hora}` }),
      el('h3', { text: cap.titulo }),
      el('p', {}, cap.texto.map((t) => (Array.isArray(t) ? el(t[0], { text: t[1] }) : t))));
    capsEl.append(li);
    vigia.observe(li);
  });

  legenda(); relogio(); pintar(); corrida();
  // A página abre com a noite acontecendo; quem pediu menos movimento vê o resultado final parado.
  if (calmo) botao.classList.add('chamando');
  else { irPara(0); setTimeout(() => { if (!estado.tocando && estado.passo === 0) botao.click(); }, 700); }
}
