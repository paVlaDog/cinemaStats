const films = window.FILMS || [];
const list = document.querySelector('#film-list');
const yearNav = document.querySelector('#year-nav');
const genreNav = document.querySelector('#genre-nav');
const sort = document.querySelector('#sort-select');
const years = [...new Set(films.map(f => f.year))].sort((a,b) => b-a);
const genres = [...new Set(films.flatMap(f => f.genres || []))].sort((a,b) => a.localeCompare(b,'ru'));
let activeGenre = '';
document.querySelector('#film-count').textContent = String(films.length).padStart(2,'0');
yearNav.innerHTML = `<a class="year-chip active" href="#all">Все годы</a>` + years.map(y => `<a class="year-chip" href="#year-${y}">${y}</a>`).join('');
genreNav.innerHTML = `<button class="genre-chip active" type="button" data-genre="">Все</button>` + genres.map(g => `<button class="genre-chip" type="button" data-genre="${g}">${g}</button>`).join('');
function render() {
  const filtered = films.filter(f => !activeGenre || (f.genres || []).includes(activeGenre));
  const grouped = {};
  for (const f of [...filtered].sort((a,b) => sort.value === 'year' ? b.year-a.year : b[sort.value]-a[sort.value])) (grouped[f.year] ||= []).push(f);
  list.innerHTML = Object.keys(grouped).sort((a,b) => b-a).map(year => `<section class="year-group" id="year-${year}"><div class="year-heading"><h2>${year}</h2><span>${String(grouped[year].length).padStart(2,'0')} ФИЛЬМОВ</span></div><div class="cards">${grouped[year].map((f,i) => `<article class="film-card"><div class="rank">${String(i+1).padStart(2,'0')}</div><div class="film-main"><p class="original">${f.original}</p><h3>${f.title}</h3><div class="film-tags">${(f.genres || []).map(g => `<span>${g}</span>`).join('')}</div><p class="awards">✳ &nbsp;${f.awards}</p><div class="metrics"><div><span>ЗРИТЕЛИ</span><strong>${f.audience.toFixed(1)}<small> / 10</small></strong></div><div><span>КРИТИКИ</span><strong>${f.critics.toFixed(1)}<small> / 10</small></strong></div><div class="popularity"><span>ИЗВЕСТНОСТЬ</span><div class="bar"><i style="width:${f.popularity}%"></i></div></div></div></div><div class="score"><span>ВАЖНОСТЬ</span><strong>${f.score}</strong><small>из 100</small></div></article>`).join('')}</div></section>`).join('') || '<p class="empty">По этому жанру пока нет фильмов.</p>';
}
sort.addEventListener('change', render);
genreNav.addEventListener('click', e => { const button=e.target.closest('button[data-genre]'); if(!button)return; activeGenre=button.dataset.genre; genreNav.querySelectorAll('button').forEach(b=>b.classList.toggle('active',b===button)); render(); });
yearNav.addEventListener('click', e => { if (!e.target.matches('a')) return; yearNav.querySelectorAll('a').forEach(a => a.classList.toggle('active',a===e.target)); });
render();
