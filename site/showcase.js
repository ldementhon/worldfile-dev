'use strict';

const showcase = document.querySelector('#showcase');
const viewport = document.querySelector('.crossing');
const still = viewport.querySelector('.lineup');
const layer = viewport.querySelector('.stage');
const canvas = layer.querySelector('canvas');
const description = canvas.getAttribute('aria-label');
const toggle = showcase ? showcase.querySelector('.toggle') : layer;
const choices = showcase ? [...showcase.querySelectorAll('.styles button[data-model]')] : [];
const info = showcase?.querySelector('#fox-info');
const reduce = matchMedia('(prefers-reduced-motion: reduce)');

let stage;
let attempted = false;
let lost = false;
let visible = false;
let paused = false;
let selected = null;
let current = null;
let frame;
let previous;
let seconds = 0;

function highlight(index) {
  if (current === index) return;
  choices[current]?.classList.remove('passing');
  choices[index]?.classList.add('passing');
  current = index;
}

function tick(now) {
  if (previous !== undefined) seconds += Math.min(now - previous, 100) / 1000;
  previous = now;
  highlight(stage.draw(seconds, null));
  frame = requestAnimationFrame(tick);
}

function refresh() {
  cancelAnimationFrame(frame);
  previous = undefined;
  const inView = visible && !document.hidden;
  const canDraw = stage && !reduce.matches && !lost;
  const running = !paused && selected === null;
  if (canDraw && !inView) return;
  layer.hidden = !canDraw;
  still.hidden = !!canDraw;
  const label = running ? 'Pause' : 'Resume';
  toggle.querySelector('use').setAttribute('href', running ? '#pause' : '#play');
  if (showcase) {
    toggle.hidden = !canDraw;
    toggle.querySelector('span').textContent = label;
  } else {
    toggle.setAttribute('aria-label', label + ' fox animation');
  }
  if (!canDraw) {
    highlight(null);
    if (selected !== null) {
      const zone = still.scrollWidth / choices.length;
      const zones = Math.round(still.clientWidth / zone);
      still.scrollLeft = zone * Math.round(selected * (choices.length - zones) / (choices.length - 1));
    }
  }
  if (!inView || reduce.matches || lost) return;
  if (!stage) {
    if (!attempted && location.protocol !== 'file:') load();
    return;
  }
  stage.resize();
  highlight(stage.draw(seconds, selected));
  if (running) frame = requestAnimationFrame(tick);
}

async function load() {
  attempted = true;
  try {
    const context = canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'low-power' });
    if (!context) return;
    const { createStage } = await import('./fox-stage.js');
    const urls = showcase ? choices.map(choice => choice.dataset.model) : layer.dataset.models.trim().split(/\s+/);
    stage = await createStage(layer, context, urls);
  } catch {
    // The static lineup and style inspector work without the renderer.
    return;
  }
  refresh();
}

function inspect(index) {
  selected = index;
  canvas.setAttribute('aria-label', index === null ? description : still.querySelector('img').alt);
  choices.forEach((choice, i) => choice.setAttribute('aria-expanded', i === index));
  info.hidden = index === null;
  if (index !== null) {
    const choice = choices[index];
    const filename = choice.dataset.model.split('/').pop();
    const triangles = choice.querySelector('small').textContent;
    info.querySelector('.stats').textContent = [filename, triangles, choice.dataset.texture].join(' · ');
  }
  refresh();
}

// The stationary captions offer the same action by keyboard or touch.
if (showcase) {
  viewport.addEventListener('click', event => {
    const { left, width } = viewport.getBoundingClientRect();
    const x = event.clientX - left;
    const index = still.hidden ? stage.zoneAt(x / width) :
      Math.floor((x + still.scrollLeft) * choices.length / still.scrollWidth);
    choices[index]?.click();
  });

  choices.forEach((choice, index) => {
    choice.disabled = false;
    choice.addEventListener('click', () => inspect(selected === index ? null : index));
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || selected === null) return;
    if (!showcase.contains(event.target) && !(visible && event.target === document.body)) return;
    choices[selected].focus({ preventScroll: true });
    inspect(null);
  });
}

toggle.addEventListener('click', () => {
  paused = selected === null && !paused;
  if (selected !== null) inspect(null);
  else refresh();
});

canvas.addEventListener('webglcontextlost', event => {
  event.preventDefault();
  lost = true;
  refresh();
});
canvas.addEventListener('webglcontextrestored', () => {
  lost = false;
  // Let the renderer restore its resources before drawing a paused frame.
  setTimeout(refresh, 0);
});
reduce.addEventListener('change', refresh);
document.addEventListener('visibilitychange', refresh);
new ResizeObserver(refresh).observe(viewport);
new IntersectionObserver(entries => {
  visible = entries.at(-1).isIntersecting;
  refresh();
}).observe(viewport);
