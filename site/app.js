'use strict';

const $ = (selector, parent = document) => parent.querySelector(selector);

// Keep bookmarks from the original one-page guide working.
if ($('#showcase')) {
  function followBookmark() {
    const id = location.hash.slice(1);
    if (!id || document.getElementById(id)) return;
    if (id === 'spec') location.replace('specification.html');
    else if (id === 'examples') location.replace('examples.html#manifests');
    else if (['discovery', 'assets', 'coordinates', 'budgets', 'animations', 'validation',
      'codes', 'uploads', 'extensions'].includes(id)) location.replace('specification.html#' + id);
    else if (['manifests', 'open-plaza', 'ps1-surreal', 'static-only', 'garden-furniture', 'daily-runway',
      'repair', 'responses', 'rejected', 'passed', 'contributing', 'lantern', 'prance-party', 'quirks',
      'moderation', 'quickstart', 'fixtures'].includes(id)) location.replace('examples.html#' + id);
  }
  followBookmark();
  window.addEventListener('hashchange', followBookmark);
}

for (const toggle of document.querySelectorAll('.menu, #chapter-menu')) {
  const expanded = () => toggle.getAttribute('aria-expanded') === 'true';
  const close = () => toggle.setAttribute('aria-expanded', 'false');
  toggle.hidden = false;
  toggle.onclick = () => toggle.setAttribute('aria-expanded', !expanded());
  document.addEventListener('click', event => {
    if (expanded() && !toggle.contains(event.target)) close();
  });
  document.addEventListener('focusin', event => {
    if (expanded() && !toggle.parentElement.contains(event.target)) close();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && expanded()) {
      close();
      toggle.focus();
    }
  });
}

const bounds = $('#bounds-switch');
if (bounds) {
  bounds.hidden = false;
  bounds.onclick = () => {
    bounds.setAttribute('aria-pressed', !$('.model').classList.toggle('unmarked'));
  };
}

// Tokenize text only. A remote show's prose never becomes markup.
function highlightJSON(code, json) {
  const tokens = /"(?:\\.|[^"\\])*"(:?)|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi;
  const fragment = document.createDocumentFragment();
  let offset = 0;
  for (const match of json.matchAll(tokens)) {
    const token = document.createElement('span');
    const text = match[0];
    token.className = match[1] ? 'key' : text[0] === '"' ? 'string' : 'literal';
    token.textContent = text;
    fragment.append(json.slice(offset, match.index), token);
    offset = match.index + text.length;
  }
  fragment.append(json.slice(offset));
  code.replaceChildren(fragment);
}

const example = $('#example-code');
if (example) highlightJSON(example, example.textContent);

const count = new Intl.NumberFormat('en-US');
const explanations = {
  'open-plaza': 'The plaza keeps the fox’s idle, walk and emote clips. If you upload a static model, the game supplies the motion.',
  'ps1-surreal': 'The fox has room for 466 more triangles. This Hex Bump profile uses nearest sampling and welcomes unlit materials.',
  avatar: 'Mosswood strips the fox’s three clips and supplies its own walk. Select Garden furniture to check the lantern instead.',
  garden_furniture: 'The lantern fits with 172 triangles to spare. Try Handheld to check the same file against a smaller budget.',
  handheld: 'The lantern exceeds both limits. It’s also 1.14 m tall, more than twice the 0.5 m maximum for a handheld prop.',
  cottage: 'The village caps the cost of a cottage but leaves its dimensions open. The entrance should face +Z.'
};

function compare(id, label, actual, limit, unit = '') {
  const meter = $('#' + id);
  const over = actual > limit;
  meter.hidden = actual === undefined;
  $('#' + label).textContent = count.format(limit) + unit;
  $('#' + id + '-value').textContent = meter.hidden ? 'Up to ' : count.format(actual) + ' / ';
  meter.previousElementSibling.classList.toggle('over', over);
  if (meter.hidden) return;
  meter.max = Math.max(limit, 1);
  meter.value = Math.min(actual, limit);
  meter.setAttribute('aria-valuetext', count.format(actual) + ' of ' + count.format(limit) + unit +
    (over ? ', over budget' : ''));
}

function describe(data, tab, isLive, code) {
  const village = tab.id === 'static-only';
  const choice = $('#asset-choice');
  const extra = data.extensions?.['party.prance'];
  const show = extra?.show;
  if (tab.id === 'daily-runway') {
    const limits = data.assets?.avatar?.budgets;
    if (![show?.dayKey, show?.themeName, show?.prompt].every(value => typeof value === 'string' && value.trim()) ||
        !Number.isInteger(limits?.max_triangles) || !Number.isInteger(limits?.max_texture_dimension)) {
      throw Error('Missing runway details or avatar limits');
    }
  }
  $('#asset-picker').hidden = !village;
  choice.value = village && location.hash === '#garden-furniture' ? 'garden_furniture' : 'avatar';

  function update() {
    const id = choice.value;
    const { budgets, animations, placement } = data.assets[id];
    const fox = id === 'avatar';
    const sample = fox ? { triangles: 1534, edge: 64 } :
      id === 'cottage' ? null : { triangles: 1328, edge: 256 };
    $('#prop-preview').hidden = !sample || fox;
    compare('mesh', 'tris', sample?.triangles, budgets.max_triangles);
    compare('edge', 'pixels', sample?.edge, budgets.max_texture_dimension, ' px');
    $('#clips').textContent = !animations || animations.uploaded_clips === 'strip' ? 'Removed' :
      animations.required || animations.supported_clips.some(c => c.required) ? 'Required' : 'Optional';
    $('#ritual').hidden = !fox;
    $('#roll').textContent = extra?.quirk_ritual?.length ? 'Requested' : 'None';
    $('#placement').hidden = fox;
    $('#placement dd').textContent = placement?.type === 'floor' ? 'Floor' : 'Free';
    $('#manifest-note').textContent = show ?
      [isLive ? 'Live show' : 'Snapshot', show.dayKey, show.themeName, show.prompt].join(' · ') :
      explanations[village ? id : tab.id];
  }
  // Reveal the entry without replacing the full, copyable manifest.
  function reveal() {
    const pre = code.parentElement;
    const key = [...code.querySelectorAll('.key')].find(el => el.textContent === JSON.stringify(choice.value) + ':');
    if (key) pre.scrollTop += key.getBoundingClientRect().top - pre.getBoundingClientRect().top - 5;
  }

  update();
  if (choice.value !== 'avatar') reveal();
  choice.onchange = () => {
    if (location.hash === '#garden-furniture' && choice.value !== 'garden_furniture') {
      history.replaceState(history.state, '', '#static-only');
    }
    update();
    reveal();
  };
}

function explainReport(data) {
  const error = data.errors[0];
  const ground = $('#ground');
  const reduce = $('#reduce');
  ground.hidden = !data.valid && error.code !== 'GROUNDING_OUT_OF_RANGE';
  ground.classList.toggle('buried', !data.valid);
  reduce.hidden = !ground.hidden;
  if (data.valid) {
    return 'The fox’s feet now sit at ground level. The server kept idle, walk and emote, but discarded an extra clip named “Walk”. Clip names are case-sensitive.';
  }
  if (!ground.hidden) {
    const offset = Math.abs(error.actual);
    $('b', ground).textContent = '+' + offset + ' m';
    return `The fox’s feet sit ${Math.round(offset * 100)} cm below ground. Move the geometry +${offset} m along Y, then export the GLB again.`;
  }
  const texture = error.code === 'MAX_TEXTURE_DIMENSION_EXCEEDED';
  const unit = texture ? ' px' : ' tris';
  reduce.classList.toggle('texture', texture);
  reduce.firstElementChild.textContent = count.format(error.actual) + unit;
  reduce.lastElementChild.textContent = count.format(error.limit) + unit;
  return texture
    ? `Resize the texture so its longest edge is at most ${count.format(error.limit)} px. Keep the aspect ratio to avoid stretching the artwork.`
    : `Remove at least ${count.format(error.actual - error.limit)} triangles. Lower the subdivision level or simplify dense meshes before exporting.`;
}

function viewer(root) {
  const list = $('.choices', root);
  const tabs = [...list.children];
  const panel = $('.panel', root);
  const raw = $('.raw', panel);
  const copy = $('.copy', panel);
  const code = $('pre code', panel);
  const note = $('.note', panel);
  const manifest = root.id === 'manifests';
  const cases = root.querySelectorAll('.cases a');
  const live = $('#live-show', root);
  const runwayURL = $('#runway-note a', root)?.href;
  const summary = $('.budget, .diagram', panel);
  const linked = () => {
    const target = location.hash && document.getElementById(location.hash.slice(1));
    return target && tabs.find(tab => tab.contains(target));
  };
  let failure = cases[0]?.href;
  let request;
  list.setAttribute('role', 'tablist');
  panel.setAttribute('role', 'tabpanel');
  panel.hidden = false;

  async function select(tab, url = tab.id === 'rejected' ? failure : tab.href) {
    // A second visit to the same fragment won't trigger hashchange. Keep a
    // deep link in sync without scrolling or adding a history entry per tab.
    const current = linked();
    if (current && current !== tab) history.replaceState(history.state, '', '#' + tab.id);
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    const isLive = url === runwayURL;
    for (const item of tabs) {
      item.setAttribute('aria-selected', item === tab);
      item.tabIndex = item === tab ? 0 : -1;
    }
    panel.setAttribute('aria-labelledby', tab.id);
    if (manifest) {
      $('#prop-preview').hidden = true;
      $('#runway-note').hidden = tab.id !== 'daily-runway';
      live.onclick = () => select(tab, isLive ? tab.href : runwayURL);
    } else {
      for (const item of cases) item.setAttribute('aria-current', item.href === url);
    }
    panel.classList.remove('failed');
    summary.inert = true;
    panel.setAttribute('aria-busy', 'true');
    raw.href = url;
    $('.file', panel).textContent = isLive ? 'Live · worldfile.json' : url.split('/').pop();
    copy.disabled = true;
    code.textContent = 'Loading…';
    note.textContent = '';
    let data;
    try {
      // A slow live show should fall back. Switching tabs should just cancel.
      const fetchSignal = isLive && AbortSignal.any && AbortSignal.timeout
        ? AbortSignal.any([signal, AbortSignal.timeout(8000)]) : signal;
      const result = await fetch(url, { signal: fetchSignal, cache: 'no-store', credentials: 'omit' });
      if (!result.ok) throw Error(result.status);
      data = await result.json();
      if (signal.aborted) return;
      highlightJSON(code, JSON.stringify(data, null, 2));
      code.parentElement.scrollTop = 0;
      if (manifest) {
        describe(data, tab, isLive, code);
        live.textContent = isLive ? 'Return to snapshot' : 'Load today’s show';
      } else {
        note.textContent = explainReport(data);
      }
      panel.removeAttribute('aria-busy');
      summary.inert = false;
      copy.disabled = false;
    } catch {
      if (signal.aborted) return;
      if (isLive) {
        await select(tab);
        if (!copy.disabled && raw.href === tab.href) {
          const reason = data === undefined ? 'Live show unavailable.' : 'The live manifest doesn’t match this draft.';
          note.prepend(reason + ' Showing the saved example. ');
        }
      } else {
        panel.removeAttribute('aria-busy');
        panel.classList.add('failed');
        code.textContent = 'Could not load this example. Open the raw file or select the tab to retry.';
      }
    }
  }

  tabs.forEach((tab, index) => {
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panel.id);
    tab.onclick = event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(tab);
    };
    tab.onkeydown = event => {
      const move = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: tabs.length - 1, ' ': index };
      if (!Object.hasOwn(move, event.key)) return;
      event.preventDefault();
      const next = tabs[(move[event.key] + tabs.length) % tabs.length];
      next.focus();
      next.click();
    };
  });
  window.addEventListener('hashchange', () => {
    const tab = linked();
    if (tab) select(tab);
  });
  if (!manifest) {
    for (const item of cases) {
      item.onclick = event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        failure = item.href;
        select(tabs[0]);
      };
    }
  }
  select(linked() || tabs[0]);
}
// On file: URLs the tabs remain ordinary links to the local JSON files.
if (location.protocol !== 'file:') {
  document.querySelectorAll('#manifests, #responses').forEach(viewer);
}

for (const button of document.querySelectorAll('[data-copy]')) {
  const label = $('span', button);
  const original = label.textContent;
  const code = document.getElementById(button.dataset.copy);
  button.hidden = false;
  let timer;
  button.onclick = async () => {
    let copied = false;
    try {
      await navigator.clipboard.writeText(code.textContent);
      copied = true;
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(code);
      copied = document.execCommand?.('copy');
      if (copied) selection.removeAllRanges();
    }
    label.textContent = copied ? 'Copied' : 'Selected';
    $('use', button).setAttribute('href', copied ? '#done' : '#copy');
    $('#feedback').textContent = copied ? 'Copied to clipboard.' : 'Text selected. Use your device’s copy command.';
    clearTimeout(timer);
    timer = setTimeout(() => {
      label.textContent = original;
      $('use', button).setAttribute('href', '#copy');
      $('#feedback').textContent = '';
    }, 1800);
  };
}

const chapterMenu = $('#chapter-menu');
if (chapterMenu) {
  const contents = [...document.querySelectorAll('#chapter-links a')];
  const chapters = contents.map(link => $(link.hash));
  let active;

  function markSection() {
    // The final chapter can be shorter than the viewport.
    const atEnd = Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight;
    const current = atEnd ? chapters.length - 1 :
      Math.max(0, chapters.findLastIndex(section => section.getBoundingClientRect().top <= 150));
    if (active === current) return;
    active = current;
    $('span', chapterMenu).textContent = contents[current].textContent;
    contents.forEach((link, index) => {
      if (index === current) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  window.addEventListener('scroll', markSection, { passive: true });
  window.addEventListener('resize', markSection);
  markSection();
}
