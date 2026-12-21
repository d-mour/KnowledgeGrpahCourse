import {placeAt, tableLayout} from './table-layout.js';

const party = document.querySelector('#party');
const turn = document.querySelector('#turn');
const layer = document.querySelector('#layer');
const turnControl = document.querySelector('#turnControl');
const canvas = document.querySelector('#canvas');
const roster = document.querySelector('#roster');
const ballots = document.querySelector('#ballots');
const status = document.querySelector('#status');
const svgNamespace = 'http://www.w3.org/2000/svg';
let parties = {};
let selectedSeat = null;
const decimal = new Intl.NumberFormat('ru', { maximumFractionDigits: 2 });

function draw() {
  const table = parties[party.value];
  if (!table) return;
  const {clientWidth: width, clientHeight: height} = canvas;
  const {point, seatRadius} = tableLayout(width, height);
  canvas.toggleAttribute('data-compact', seatRadius < 39);
  canvas.replaceChildren();
  roster.replaceChildren();
  ballots.replaceChildren();

  const svg = document.createElementNS(svgNamespace, 'svg');
  svg.setAttribute('class', 'ballot-edges');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('aria-hidden', 'true');
  svg.innerHTML = '<defs><marker id="arrow" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="5" markerHeight="5" orient="auto"><path d="M1 1L7 4L1 7" style="stroke:context-stroke"/></marker></defs>';
  canvas.append(svg);
  const names = new Map(table.seats.map(seat => [seat.position, seat.nick]));
  const isVote = layer.value === 'votes';
  turnControl.hidden = !isVote;
  const links = isVote
    ? table.votes.filter(vote => `${vote.day}:${vote.round}` === turn.value)
    : table.links;
  for (const link of links) {
    const {x: x1, y: y1} = point(link.from);
    const {x: x2, y: y2} = point(link.to);
    const length = Math.hypot(x2 - x1, y2 - y1);
    const path = document.createElementNS(svgNamespace, 'path');
    if (length === 0) {
      path.setAttribute('d', `M ${x1 - 13} ${y1 - seatRadius} C ${x1 - 45} ${y1 - 65}, ${x1 + 45} ${y1 - 65}, ${x1 + 13} ${y1 - seatRadius}`);
    } else {
      const offset = (seatRadius + 5) / length;
      const bend = 12 / length;
      path.setAttribute('d', `M ${x1 + (x2-x1)*offset} ${y1 + (y2-y1)*offset} Q ${(x1+x2)/2 + (y2-y1)*bend} ${(y1+y2)/2 - (x2-x1)*bend} ${x2 - (x2-x1)*offset} ${y2 - (y2-y1)*offset}`);
    }
    if (isVote) path.setAttribute('marker-end', 'url(#arrow)');
    else path.classList.add('pair-edge');
    const related = [link.from, link.to].includes(selectedSeat);
    if (related) path.classList.add('selected');
    svg.append(path);

    const button = document.createElement('button');
    button.className = 'edgeChip';
    const label = `${names.get(link.from)} ${isVote ? '→' : '↔'} ${names.get(link.to)}`;
    button.textContent = isVote ? label :
      `${label} · ${decimal.format(link.score)} · туров: ${link.support}`;
    button.setAttribute('aria-pressed', String(related));
    button.onclick = () => selectSeat(link.from, ballots, button.textContent);
    ballots.append(button);
  }

  for (const seat of table.seats) {
    const marker = document.createElement('button');
    marker.className = 'player occupied';
    marker.textContent = seat.position;
    marker.title = seat.nick;
    marker.setAttribute('aria-label', `Место ${seat.position}, ${seat.nick}`);
    marker.setAttribute('aria-pressed', String(selectedSeat === seat.position));
    marker.onclick = () => selectSeat(seat.position, canvas, marker.getAttribute('aria-label'));
    placeAt(marker, point(seat.position));
    canvas.append(marker);

    const item = document.createElement('div');
    item.className = 'seatitem';
    item.textContent = `${seat.position} · ${seat.nick}`;
    roster.append(item);
  }
  const judge = document.createElement('div');
  judge.className = 'judge';
  judge.textContent = 'СУДЬЯ';
  placeAt(judge, point(0));
  canvas.append(judge);
  if (isVote) {
    status.textContent = links.length ? `Голосов в туре: ${links.length}. Стрелка идёт к кандидату.`
      : 'В этом туре нет голосов с установленным кандидатом.';
  } else {
    status.textContent = links.length
      ? 'До пяти пар с наибольшей оценкой. Модель обучена на другом синтетическом протоколе.'
      : 'Нет пар с достаточным результатом модели для отображения.';
  }
}

function selectSeat(position, container, label) {
  selectedSeat = selectedSeat === position ? null : position;
  draw();
  const button = [...container.querySelectorAll('button')].find(
    item => (item.getAttribute('aria-label') || item.textContent) === label
  );
  button?.focus();
}

function loadTurns() {
  selectedSeat = null;
  const rounds = new Map(parties[party.value].votes.map(
    vote => [`${vote.day}:${vote.round}`, `День ${vote.day} · тур ${vote.round}`]
  ));
  turn.replaceChildren(...[...rounds].map(([value, name]) => new Option(name, value)));
  turn.disabled = !rounds.size;
  draw();
}

party.onchange = loadTurns;
turn.onchange = draw;
layer.onchange = draw;
new ResizeObserver(draw).observe(canvas);
try {
  const response = await fetch('/api/parties');
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  parties = await response.json();
  party.replaceChildren(...Object.keys(parties).map((id, index) => new Option(`Пример ${index + 1} · ${id}`, id)));
  if (party.value) loadTurns();
  else status.textContent = 'В графе нет рассадок.';
} catch (error) {
  status.textContent = `Не удалось прочитать граф: ${error.message}`;
}
