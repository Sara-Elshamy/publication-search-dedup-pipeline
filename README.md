> Independent analysis on public data by Sara Elshamy. Not affiliated with or endorsed by Intuitive Surgical.

# Finding new publications about one product: search, deduplicate, validate

**Question.** If an evidence team wants every new paper about the Ion robotic bronchoscopy system, how much of the work is searching, how much is removing duplicates, and how much is deciding whether a paper is really about Ion?

**Data.** PubMed (NCBI E-utilities) and Europe PMC (REST API), 2018–2026, pulled on December 6, 2026 by `evidence_pipeline.py`. Titles and abstracts only.

## What happened
| Step | Result |
|---|---|
| PubMed query (tight) | 145 records |
| Europe PMC query (broader) | 435 records |
| Raw total | 580 |
| Unique publications after merging | **447** (133 duplicates removed) |
| Duplicates matched by PMID / DOI / exact title / fuzzy title | 128 / 1 / 4 / 0 |
| Included (mentions Ion or shape-sensing + a lung/bronchoscopy context) | **137** |
| Sent to human review | **133** (115 robotic bronchoscopy with no platform named, 18 with no abstract) |
| Excluded | **177** (168 with no lung context at all, 9 about other robotic platforms only) |

## What I learned
1. **Deduplication was the easy part.** 128 of the 133 duplicates shared a PubMed ID. A DOI caught one more and an exact title four more. Fuzzy title matching found nothing extra here. It would matter more for conference abstracts and preprints, which often lack IDs.
2. **Validation was the hard part, because "Ion" is also a chemistry word.** All 177 excluded records came only from the broader Europe PMC query. Most were about ion-doped sensors, ionic skin and mass spectrometry. A keyword search that is broad enough not to miss papers brings in a lot of noise.
3. **No single source or query was enough.** The tighter PubMed query had no noise, but 10 included papers were found only in PubMed and 2 only in Europe PMC. The broader query also surfaced 123 review-queue papers that PubMed's query missed.
4. **A review queue is better than auto-accepting.** 133 papers are about robotic bronchoscopy but never name the platform in the abstract. A rule can't decide those. This is where an LLM step fits: classify each one against a fixed schema (platform, study type, sample size), and return the sentence it relied on so a reviewer can check it in seconds.
5. **Included papers are growing fast:** 8 in 2022, 16 in 2023, 19 in 2024, 31 in 2025 and 59 in 2026 so far. Any manual process will fall further behind each year.

## Limits
- The include rule is a simple regular expression, and I checked it by reading samples, not with a labeled set. The next step is to hand-label about 100 records and measure precision and recall.
- Only two sources were used. Embase, conference abstracts (CHEST, ATS) and ClinicalTrials.gov would add more records and more duplicates without IDs.
- Year counts use publication year, and Europe PMC includes some preprints.

## Files
`evidence_pipeline.py` (search, merge, dedup with union-find, validate) · `outputs/evidence_table.csv` (one row per unique publication, with sources, IDs, status and reason) · `outputs/summary.json`

## Run it
```n python evidence_pipeline.py
```n Python 3 standard library only. Queries NCBI E-utilities and the Europe PMC REST API, then writes `outputs/`.

