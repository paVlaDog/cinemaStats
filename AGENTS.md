# CinemaStats

## Назначение

Статический русскоязычный каталог для изучения важного кино по годам и подготовки к кино-викторинам.

## Архитектура

GitHub Pages отдаёт `index.html`, `styles.css`, `app.js`, словарь интерфейсных переводов `translations.js`, ручные названия `data/title_overrides_ru.json`, favicon и `data.js`; сайт не обращается к API. Экспорт публикует русские переводы TMDb с кириллицей и проверенные переопределения, сохраняя исходное название под ними. Полные исходные таблицы, TMDb токен и кэши остаются локальными и исключены из Git.

Пользователь подтвердил личное некоммерческое назначение и выбрал публичный GitHub Pages. Сохранять на странице атрибуцию IMDb и TMDb, не рекламировать сайт и не рассылать ссылку без запроса пользователя. Oscar TSV — сторонний набор по официальному архиву, а не файл Академии; пропуски не заполнять догадками.

## Формула и запуск

Важность = `(3 + sign(x - 7) * (x - 7)^2) * 1.5` + `(log10(numVotes) - log10(5000)) * 2` + премиальный бонус, где `x` — рейтинг IMDb и `sign(0) = 0`. Best Picture: победа +1, номинация +0,2; прочие категории: победа +0,1, номинация +0,02; включение в TIFF Essential 100 +2 один раз. Снимок списка и crosswalk: `data/awards/tiff_essential_100.csv`; повторно скачать и сопоставить: `python scripts/import_tiff_essential_100.py`. `scripts/build_film_importance.py` сохраняет формулу для будущих пересборок полной локальной таблицы. Пересчитать текущую локальную таблицу без повторного чтения крупных IMDb-выгрузок: `python scripts/recalculate_local_scores.py`. Обновить оценки в `data.js`, сохранив текущий список IMDb ID: `python scripts/export_top_films.py --preserve-existing-catalog`. Обычный экспорт без этого флага заново выбирает до 20 фильмов в год.

Собрать таблицу: `python scripts/build_film_importance.py`. Сформировать топ: `python scripts/export_top_films.py`. Для TMDb записать API Read Access Token в `data/local/tmdb_access_token.txt` или задать `TMDB_ACCESS_TOKEN`; запустить `python scripts/enrich_tmdb_details.py`, затем повторить экспорт. Русские варианты и список исключений получить командой `python scripts/enrich_tmdb_titles_ru.py`; оба результата находятся в игнорируемом `data/local/`. Проверенные ручные названия хранить в `data/title_overrides_ru.json`. Открыть `index.html` или использовать GitHub Pages.
