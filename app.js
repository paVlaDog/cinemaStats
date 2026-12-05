const films = Array.isArray(window.FILMS) ? window.FILMS : [];
const list = document.querySelector('#film-list');
const groupToggle = document.querySelector('#group-toggle');
let ungrouped = false;
const filterPanel = document.querySelector('.advanced-filters-panel');
const advancedFilters = filterPanel.closest('details');
document.addEventListener('click', event => {
  if (advancedFilters.open && !advancedFilters.contains(event.target)) advancedFilters.open = false;
}, true);
const sortSelect = document.querySelector('#sort-by');
const fromYear = document.querySelector('#year-from');
const toYear = document.querySelector('#year-to');
const fromYearValue = document.querySelector('#year-from-value');
const toYearValue = document.querySelector('#year-to-value');
const yearSelectedRange = document.querySelector('#year-range-selected');
const importanceSlider = document.querySelector('#importance-slider');
const importanceValue = document.querySelector('#importance-value');
const importanceSelectedRange = document.querySelector('#importance-range-selected');
const years = [...new Set(films.map(f => Number(f.year)).filter(Number.isInteger))].sort((a, b) => a - b);
const translations = window.CINEMA_TRANSLATIONS || {};
const genreLabel = genre => translations.genres?.[genre] || genre;
const awardCategoryLabel = category => {
  let label = translations.awardCategories?.[category] || translations.oscarCategories?.[category] || category || 'Премия «Оскар»';
  if (label !== 'Лучший фильм') label = label.replace(/^Лучш(?:ий|ая|ее|ие)\s+/, '');
  const compactLabels = [
    [/^мужская роль$/i, 'Актёр'],
    [/^мужская роль второго плана$/i, 'Актёр второго плана'],
    [/^женская роль$/i, 'Актриса'],
    [/^женская роль второго плана$/i, 'Актриса второго плана'],
    [/^анимационный полнометражный фильм$/i, 'Мультфильм'],
    [/^операторская работа/i, 'Оператор'],
    [/^режиссура/i, 'Режиссёр'],
    [/^звук$/i, 'Звуковой монтаж'],
    [/^работа художника-постановщика/i, 'Художник-постановщик'],
  ];
  for (const [pattern, replacement] of compactLabels) {
    if (pattern.test(label)) {
      label = label.replace(pattern, replacement);
      break;
    }
  }
  return label.charAt(0).toLocaleUpperCase('ru-RU') + label.slice(1);
};
const bestPictureCategories = new Set([
  'BEST PICTURE', 'BEST MOTION PICTURE', 'OUTSTANDING MOTION PICTURE',
  'OUTSTANDING PICTURE', 'OUTSTANDING PRODUCTION',
]);
const actingCategoryOrder = new Map([
  ['ACTOR', 4], ['ACTOR IN A LEADING ROLE', 4], ['ACTOR IN A SUPPORTING ROLE', 5],
  ['ACTRESS', 6], ['ACTRESS IN A LEADING ROLE', 6], ['ACTRESS IN A SUPPORTING ROLE', 7],
]);
function awardCategoryOrder(award) {
  const category = String(award.category || '').trim().toUpperCase();
  if (category === 'TIFF TOP 100') return -1;
  if (bestPictureCategories.has(category)) return 0;
  if (category === 'ANIMATED FEATURE FILM') return 1;
  if (category === 'FOREIGN LANGUAGE FILM' || category === 'INTERNATIONAL FEATURE FILM') return 2;
  if (category.startsWith('DIRECTING')) return 3;
  return actingCategoryOrder.get(category) ?? 10;
}
function compareAwards(a, b) {
  return awardCategoryOrder(a) - awardCategoryOrder(b)
    || awardCategoryLabel(a.category).localeCompare(awardCategoryLabel(b.category), 'ru')
    || String(a.category || '').localeCompare(String(b.category || ''), 'en')
    || Number(a.ceremony || 0) - Number(b.ceremony || 0)
    || Number(b.result === 'winner') - Number(a.result === 'winner');
}
const selectedFilters = Object.fromEntries(['genre', 'country', 'director', 'actor'].map(type => [type, new Set()]));
let activeSort = 'importance';

function filmSortValue(film) {
  if (activeSort === 'rating') return Number(film.imdb_rating || 0);
  if (activeSort === 'popularity') return Number(film.score_components?.popularity || 0);
  if (activeSort === 'awards') return Number(film.score_components?.awards || 0);
  return Number(film.importance || 0);
}
function compareFilms(a, b) {
  return filmSortValue(b) - filmSortValue(a)
    || Number(b.importance || 0) - Number(a.importance || 0)
    || String(a.title_ru || a.title || '').localeCompare(String(b.title_ru || b.title || ''), 'ru');
}

const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));
const formatNumber = value => new Intl.NumberFormat('ru-RU').format(value);
const formatUSD = value => new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
const regionNames = typeof Intl.DisplayNames === 'function'
  ? new Intl.DisplayNames(['ru-RU'], { type: 'region' })
  : null;
function countryLabel(country) {
  const code = String(country?.code || '').toUpperCase();
  if (regionNames && code) {
    try {
      const localized = regionNames.of(code);
      if (localized && localized !== code) return localized;
    } catch { /* Fall back to the source name for unsupported region codes. */ }
  }
  return country?.name || code;
}
if (years.length) {
  const minYear = years[0];
  const maxYear = years.at(-1);
  for (const slider of [fromYear, toYear]) {
    slider.min = String(minYear);
    slider.max = String(maxYear);
    slider.disabled = false;
  }
  fromYear.value = String(minYear);
  toYear.value = String(maxYear);
  for (const input of [fromYearValue, toYearValue]) {
    input.min = String(minYear);
    input.max = String(maxYear);
  }
}
const importanceValues = films.map(film => Number(film.importance)).filter(Number.isFinite);
const minImportance = importanceValues.length ? Math.floor(Math.min(...importanceValues) * 100) / 100 : 0;
const maxImportance = importanceValues.length ? Math.ceil(Math.max(...importanceValues) * 100) / 100 : 10;
importanceSlider.min = String(minImportance);
importanceSlider.max = String(maxImportance);
importanceValue.min = String(minImportance);
importanceValue.max = String(maxImportance);
const defaultImportance = Math.min(maxImportance, Math.max(minImportance, 17));
importanceSlider.value = String(defaultImportance);
importanceValue.value = defaultImportance.toFixed(2);
const filterDefinitions = {
  genre: { values: film => film.genres || [], label: genreLabel },
  country: { values: film => (film.production_countries || []).map(countryLabel).filter(Boolean), label: value => value },
  director: { values: film => (film.director || '').split(',').map(name => name.trim()).filter(Boolean), label: value => value },
  actor: { values: film => film.cast || [], label: value => value },
};
const filterOptions = Object.fromEntries(Object.entries(filterDefinitions).map(([type, definition]) => {
  const counts = new Map();
  films.forEach(film => new Set(definition.values(film)).forEach(value => counts.set(value, (counts.get(value) || 0) + 1)));
  return [type, [...counts].sort((a, b) => b[1] - a[1] || definition.label(a[0]).localeCompare(definition.label(b[0]), 'ru'))];
}));
function drawFilter(type) {
  const section = filterPanel.querySelector(`[data-filter="${type}"]`);
  const definition = filterDefinitions[type];
  const query = section.querySelector('input').value.trim().toLocaleLowerCase('ru');
  const selected = selectedFilters[type];
  const matching = filterOptions[type].filter(([value]) => !selected.has(value) && (!query || `${definition.label(value)} ${value}`.toLocaleLowerCase('ru').includes(query)));
  const chip = (value, isSelected) => `<button type="button" class="genre-chip${isSelected ? ' active' : ''}" data-filter-value="${escapeHTML(value)}" aria-pressed="${isSelected}">${escapeHTML(definition.label(value))}${isSelected ? ' ×' : ''}</button>`;
  section.querySelector('.selected-filters').innerHTML = [...selected].map(value => chip(value, true)).join('');
  const options = section.querySelector('.filter-options');
  const shown = type === 'director' || type === 'actor' ? matching.slice(0, 100) : matching;
  options.innerHTML = shown.length ? shown.map(([value]) => chip(value, false)).join('') : '<span class="filter-empty">Ничего не найдено</span>';
  if (shown.length < matching.length) options.insertAdjacentHTML('beforeend', '<span class="filter-empty">Уточните поиск, чтобы увидеть больше имён</span>');
  const more = section.querySelector('.show-options');
  if (more) {
    const expanded = more.getAttribute('aria-expanded') === 'true';
    options.classList.toggle('show-all', expanded || Boolean(query));
    more.hidden = Boolean(query) || options.scrollHeight <= options.clientHeight && !expanded;
    more.textContent = expanded ? 'Свернуть' : 'Показать все …';
  }
}
Object.keys(filterDefinitions).forEach(drawFilter);
filterPanel.closest('details').addEventListener('toggle', event => {
  if (event.target.open) requestAnimationFrame(() => Object.keys(filterDefinitions).forEach(drawFilter));
});
window.addEventListener('resize', () => {
  if (filterPanel.closest('details').open) requestAnimationFrame(() => Object.keys(filterDefinitions).forEach(drawFilter));
});
filterPanel.addEventListener('input', event => {
  const section = event.target.closest('.filter-section');
  if (section) drawFilter(section.dataset.filter);
});
filterPanel.addEventListener('click', event => {
  const section = event.target.closest('.filter-section');
  if (event.target.id === 'clear-filters') {
    Object.values(selectedFilters).forEach(selected => selected.clear());
    Object.keys(filterDefinitions).forEach(drawFilter);
    render();
    return;
  }
  if (!section) return;
  const type = section.dataset.filter;
  const button = event.target.closest('button[data-filter-value]');
  if (button) {
    const selected = selectedFilters[type];
    selected.has(button.dataset.filterValue) ? selected.delete(button.dataset.filterValue) : selected.add(button.dataset.filterValue);
    drawFilter(type);
    render();
  } else if (event.target.closest('.show-options')) {
    const more = section.querySelector('.show-options');
    more.setAttribute('aria-expanded', String(more.getAttribute('aria-expanded') !== 'true'));
    drawFilter(type);
  }
});

function renderAwards(awards = []) {
  if (!awards.length) return '';
  return `<div class="awards-block"><button type="button" class="reveal-button" data-reveal="awards" aria-expanded="false">Награды</button><ul class="awards">${[...awards].sort(compareAwards).map(award => {
    const winner = award.result === 'winner';
    const selected = award.result === 'selected';
    const category = awardCategoryLabel(award.category);
    const status = winner ? 'Победа' : selected ? 'В списке' : 'Номинация';
    const style = selected ? 'award-tiff' : winner ? 'award-winner' : 'award-nomination';
    const label = `${status}: ${category}`;
    return `<li class="award-chip ${style}" title="${escapeHTML(label)}"><span aria-label="${escapeHTML(label)}">${escapeHTML(category)}</span></li>`;
  }).join('')}<li class="more-item" hidden><button type="button" class="more-button" data-reveal="awards" aria-label="Показать все награды">...</button></li></ul></div>`;
}

function renderCard(film) {
  const displayTitle = film.title_ru || film.title || 'Без названия';
  const rawPosterPath = typeof film.poster_path === 'string' ? film.poster_path : '';
  const posterPath = /^\/[a-zA-Z0-9._/-]+$/.test(rawPosterPath) && !rawPosterPath.includes('..') ? rawPosterPath : '';
  const posterUrl = posterPath ? `https://image.tmdb.org/t/p/w342${posterPath}` : 'assets/poster-placeholder.svg';
  const originalTitleHTML = film.original_title && film.original_title !== displayTitle
    ? `<p class="original">${escapeHTML(film.original_title)}</p>`
    : '';
  const importance = Number.isFinite(Number(film.importance)) ? Number(film.importance).toFixed(2) : '—';
  const scoreComponents = film.score_components;
  const awardDetails = scoreComponents ? `Оскар: ${Number(scoreComponents.oscar_award_base || 0).toFixed(2)} × ${Number(scoreComponents.award_multiplier ?? 1).toLocaleString('ru-RU')}; TIFF: ${Number(scoreComponents.tiff_bonus || 0).toFixed(2)}` : '';
  const scoreParts = scoreComponents ? `<p class="score-breakdown" title="${escapeHTML(awardDetails)}">IMDb ${Number(scoreComponents.rating || 0).toFixed(1)} · популярность ${Number(scoreComponents.popularity || 0).toFixed(2)} · награды ${Number(scoreComponents.awards || 0).toFixed(2)}</p>` : '';
  return `<article class="film-card">
    <div class="film-card-head">
      <img class="film-poster${posterPath ? '' : ' is-placeholder'}" src="${escapeHTML(posterUrl)}" alt="Постер фильма «${escapeHTML(displayTitle)}»" data-poster-source="${posterPath ? 'tmdb' : 'fallback'}" loading="lazy" decoding="async" width="78" height="117">
      <div class="film-heading"><h3>${escapeHTML(displayTitle)}</h3><p class="film-year">${[film.year, ...(film.production_countries || []).map(countryLabel)].filter(Boolean).map(escapeHTML).join(', ')}</p>${originalTitleHTML}</div>
    </div>
    <dl class="credits">
      ${film.genres?.length ? `<div><dt>Жанры</dt><dd>${film.genres.map(genre => escapeHTML(genreLabel(genre))).join(', ')}</dd></div>` : ''}
      ${film.director ? `<div><dt>Режиссёр</dt><dd>${escapeHTML(film.director)}</dd></div>` : ''}
      ${film.cast?.length ? `<div class="cast-block"><dt><button type="button" class="reveal-button" data-reveal="cast" aria-expanded="false">В ролях</button></dt><dd class="cast-list">${film.cast.map(name => `<span class="cast-name">${escapeHTML(name)}</span>`).join('')}<button type="button" class="more-button cast-more" data-reveal="cast" aria-label="Показать всех актёров" hidden>…</button></dd></div>` : ''}
      ${Number(film.revenue_usd) > 0 ? `<div><dt>Сборы · TMDb</dt><dd>${escapeHTML(formatUSD(Number(film.revenue_usd)))}</dd></div>` : ''}
    </dl>
    ${renderAwards(film.awards)}
    ${film.imdb_rating != null || film.imdb_votes != null ? `<div class="rating"><strong>${film.imdb_rating == null ? '—' : Number(film.imdb_rating).toFixed(1)}</strong><span>IMDb</span><small>${film.imdb_votes == null ? 'число голосов неизвестно' : `${formatNumber(film.imdb_votes)} оценок`}</small></div>` : ''}
    <div class="importance"><div class="importance-head"><button type="button" class="reveal-button" data-reveal="score" aria-expanded="false">Культовость</button><strong>${importance}</strong></div><div class="score-content" hidden>${scoreParts || '<p class="score-breakdown">Нет данных о составляющих.</p>'}</div></div>
  </article>`;
}

function fitCast(card) {
  const box = card.querySelector('.cast-list');
  if (!box) return;
  const names = [...box.querySelectorAll('.cast-name')];
  const more = box.querySelector('.cast-more');
  names.forEach(name => { name.hidden = false; });
  more.hidden = true;
  if (box.classList.contains('expanded') || !names.length) return;
  if (box.scrollWidth <= box.clientWidth) return;
  more.hidden = false;
  while (box.scrollWidth > box.clientWidth) {
    const last = names.findLast(name => !name.hidden);
    if (!last) break;
    last.hidden = true;
  }
}
function fitAwards(card) {
  const box = card.querySelector('.awards');
  if (!box) return;
  const awards = [...box.querySelectorAll('.award-chip')];
  const more = box.querySelector('.more-item');
  awards.forEach(award => { award.hidden = false; });
  more.hidden = true;
  if (box.classList.contains('expanded') || !awards.length) return;
  const rows = [...new Set(awards.map(award => award.offsetTop))];
  if (rows.length <= 3) return;
  const thirdLine = rows[2];
  more.hidden = false;
  while (awards.some(award => !award.hidden && award.offsetTop > thirdLine) || more.offsetTop > thirdLine) {
    const last = awards.findLast(award => !award.hidden);
    if (!last) break;
    last.hidden = true;
  }
}
function fitLists() {
  list.querySelectorAll('.film-card').forEach(card => { fitCast(card); fitAwards(card); });
}
window.addEventListener('resize', () => requestAnimationFrame(fitLists));
if (document.fonts) document.fonts.ready.then(() => requestAnimationFrame(fitLists));

list.addEventListener('click', event => {
  const button = event.target.closest('button[data-reveal]');
  if (!button) return;
  const card = button.closest('.film-card');
  const container = card.parentElement;
  const type = button.dataset.reveal;
  const expanded = card.querySelector(`.reveal-button[data-reveal="${type}"]`).getAttribute('aria-expanded') !== 'true';
  const top = card.offsetTop;
  const cards = [...container.children].filter(item => item.classList.contains('film-card') && (container.classList.contains('film-rail') || item.offsetTop === top));
  for (const item of cards) {
    const control = item.querySelector(`button[data-reveal="${type}"]`);
    if (!control) continue;
    control.setAttribute('aria-expanded', String(expanded));
    if (type === 'cast') { item.querySelector('.cast-list').classList.toggle('expanded', expanded); fitCast(item); }
    if (type === 'awards') { item.querySelector('.awards').classList.toggle('expanded', expanded); fitAwards(item); }
    if (type === 'score') item.querySelector('.score-content').hidden = !expanded;
  }
});

list.addEventListener('error', event => {
  const image = event.target;
  if (!(image instanceof HTMLImageElement) || image.dataset.posterSource !== 'tmdb') return;
  image.dataset.posterSource = 'fallback';
  image.src = 'assets/poster-placeholder.svg';
  image.alt = `Постер фильма «${image.closest('.film-card')?.querySelector('h3')?.textContent || 'Без названия'}» не загрузился`;
  image.classList.add('is-placeholder');
}, true);

function render() {
  const lower = Number(fromYear.value);
  const upper = Number(toYear.value);
  const importanceFloor = Number(importanceSlider.value);
  const filtered = films.filter(film => {
    const year = Number(film.year);
    return year >= lower && year <= upper && Number(film.importance) >= importanceFloor
      && Object.entries(selectedFilters).every(([type, selected]) => !selected.size || filterDefinitions[type].values(film).some(value => selected.has(value)));
  });
  if (ungrouped && filtered.length) {
    list.innerHTML = `<div class="film-grid">${filtered.sort(compareFilms).map(film => renderCard(film)).join('')}</div>`;
    requestAnimationFrame(fitLists);
    return;
  }
  const grouped = new Map();
  for (const film of filtered) (grouped.get(film.year) || grouped.set(film.year, []).get(film.year)).push(film);
  const yearsToShow = [...grouped.keys()].sort((a, b) => Number(b) - Number(a));
  list.innerHTML = yearsToShow.map(year => {
    const yearFilms = grouped.get(year).sort(compareFilms);
    return `<section class="year-band" aria-labelledby="year-${escapeHTML(year)}">
      <header class="year-heading"><h2 id="year-${escapeHTML(year)}">${escapeHTML(year)}</h2><span>${yearFilms.length} ${yearFilms.length === 1 ? 'ФИЛЬМ' : 'ФИЛЬМОВ'}</span></header>
      <div class="film-rail" tabindex="0" aria-label="Фильмы ${escapeHTML(year)}, прокручивайте по горизонтали">${yearFilms.map(renderCard).join('')}</div>
    </section>`;
  }).join('') || `<p class="empty">${films.length ? 'По выбранным условиям фильтров фильмов нет.' : 'Публичный каталог пока не загружен. Сначала выберем источник данных, условия которого разрешают публикацию на сайте.'}</p>`;
  requestAnimationFrame(fitLists);
}

function syncYearRange(changedControl) {
  let lower = Number(fromYear.value);
  let upper = Number(toYear.value);
  if (lower > upper) {
    if (changedControl === 'from') {
      upper = lower;
      toYear.value = String(upper);
    } else {
      lower = upper;
      fromYear.value = String(lower);
    }
  }
  fromYearValue.value = String(lower);
  toYearValue.value = String(upper);
  const min = Number(fromYear.min);
  const span = Number(fromYear.max) - min || 1;
  const start = ((lower - min) / span) * 100;
  const end = ((upper - min) / span) * 100;
  yearSelectedRange.style.left = `${start}%`;
  yearSelectedRange.style.width = `${end - start}%`;
}
function syncImportanceRange() {
  importanceValue.value = Number(importanceSlider.value).toFixed(2);
  const min = Number(importanceSlider.min);
  const span = Number(importanceSlider.max) - min || 1;
  const start = ((Number(importanceSlider.value) - min) / span) * 100;
  importanceSelectedRange.style.left = `${start}%`;
  importanceSelectedRange.style.width = `${100 - start}%`;
}
function clampNumber(value, min, max, fallback) {
  return Math.min(max, Math.max(min, Number.isFinite(value) ? value : fallback));
}

let renderFrame = 0;
function scheduleRender() {
  if (renderFrame) return;
  renderFrame = requestAnimationFrame(() => {
    renderFrame = 0;
    render();
  });
}

for (const slider of [fromYear, toYear]) {
  slider.addEventListener('input', () => {
    syncYearRange(slider === fromYear ? 'from' : 'to');
    scheduleRender();
  });
}
fromYearValue.addEventListener('change', () => {
  fromYear.value = String(clampNumber(Number(fromYearValue.value), Number(fromYear.min), Number(toYear.value), Number(fromYear.value)));
  syncYearRange('from');
  render();
});
toYearValue.addEventListener('change', () => {
  toYear.value = String(clampNumber(Number(toYearValue.value), Number(fromYear.value), Number(toYear.max), Number(toYear.value)));
  syncYearRange('to');
  render();
});
importanceSlider.addEventListener('input', () => {
  syncImportanceRange();
  scheduleRender();
});
importanceValue.addEventListener('change', () => {
  importanceSlider.value = String(clampNumber(Number(importanceValue.value), minImportance, maxImportance, minImportance));
  syncImportanceRange();
  render();
});
groupToggle.addEventListener('click', () => {
  ungrouped = !ungrouped;
  groupToggle.setAttribute('aria-pressed', String(ungrouped));
  groupToggle.textContent = ungrouped ? 'Разбить по годам' : 'Не разбивать на годы';
  render();
});
sortSelect.addEventListener('change', () => {
  activeSort = sortSelect.value;
  render();
});
render();
syncYearRange();
syncImportanceRange();
