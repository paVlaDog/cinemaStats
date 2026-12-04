# Academy Awards (Oscars) dataset

`oscars.tsv` is a tab-separated, community-maintained snapshot of Academy Award nominations and winners. It covers ceremonies 1–98 (honored film years 1927/28–2025), with 12,137 records and the award category, film/film IMDb ID, nominee(s), winner flag, and source detail fields.

## Source and attribution

- Downloaded from [whorwhey/oscar-db `data/oscars.tsv`](https://github.com/whorwhey/oscar-db/blob/main/data/oscars.tsv), snapshot checked 2026-12-04.
- That project describes its source as the [DLu/oscar_data](https://github.com/DLu/oscar_data) community-curated dataset, parsed from the [official Academy Awards database](https://awardsdatabase.oscars.org/), with IMDb identifiers joined in.
- This is not an official Academy file. Verify individual entries against the Academy's database when accuracy matters.

## License

The upstream data project identifies the dataset under the BSD 2-Clause license; see [OSCAR-DATA-BSD-2-CLAUSE.txt](OSCAR-DATA-BSD-2-CLAUSE.txt). The downloaded `OSCAR-DB-MIT-LICENSE.txt` is the license for the intermediate repository's software, not the underlying dataset. IMDb-derived identifiers and fields remain subject to IMDb's terms where applicable.

## Fields

The TSV header lists ceremony, honored year, class, canonical and source category names, film/title ID, nominee names/IDs, winner flag, and citation/details. Pipe characters (`|`) separate multiple works or nominees in a single record.

## TIFF Essential 100

`tiff_essential_100.csv` contains the 100 numbered film entries from TIFF's [The Essential 100](https://www.tiff08.ca/essential/about/essential100/) page, along with director names and IMDb ID crosswalks. TIFF describes this list as the merge of one 100-film list selected by TIFF curators and another selected by TIFF stakeholders. The site page is the source for rank, title, and director; IMDb IDs were matched against the local IMDb table or checked against IMDb title pages. `scripts/import_tiff_essential_100.py` downloads the list and rebuilds the crosswalk. Entries marked `manual` in the CSV use reviewed ID matches.
