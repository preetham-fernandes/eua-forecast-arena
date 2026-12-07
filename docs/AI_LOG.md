# AI Use Log

## Entry template (copy for each use)
- **Member:**
- **Tool:**
- **Project area:** code | theory | writing | data
- **Prompt (verbatim or short summary):**
- **What the AI returned (one line):**
- **What we did with it:** used as is | modified | rejected
- **How we verified it:**
- **Was it wrong or unsuitable? (Y/N):** if Y, what was wrong, how we found out, what we did instead

## Entries
### Entry 1
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI 
- **Project area:** data
- **Prompt (verbatim or short summary):** Asked for candidate explanatory variables for EUA returns, with free daily sources of at least five years, and for a first check of source coverage and timing.
- **What the AI returned (one line):** Four candidates (Brent from FRED, VIX from FRED, TTF gas from Yahoo, Euro STOXX 50 from Yahoo) with source identifiers and timing caveats. Coal (API2) and German power were tentatively excluded.
- **What we did with it:** modified. [fill in: what you changed]
- **How we verified it:** Downloaded the series and checked coverage, last dates and calendar overlap in `notebooks/01_data_source_checks.ipynb`. [fill in: any manual checks on the provider sites]
- **Was it wrong or unsuitable? (Y/N):** N. The AI stated that its evidence on source availability was incomplete, so the checks above were needed.

### Entry 2
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI 
- **Project area:** code
- **Prompt (verbatim or short summary):** Asked for `src/forecastlab/data.py`, `config.py` and `tests/test_data.py`: log returns, one-day lagged regressors, forward-fill onto the EUA calendar, TTF month-end flag, 70/30 split.
- **What the AI returned (one line):** A first working version of the data pipeline and 55 tests.
- **What we did with it:** modified. [fill in: your own edits]
- **How we verified it:** Ran the tests. An independent recomputation test rebuilds the EUA returns from the raw file, and a no-network test confirms `load_data()` works offline. [fill in: any manual checks]
- **Was it wrong or unsuitable? (Y/N):** Y. A later audit found the first version incomplete: it had no staleness limit on forward-filled prices, no bounds on the evaluation window, and no safeguard that the committed snapshot stays reproducible. See Entry 3 and the case below.

### Entry 3
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI 
- **Project area:** code
- **Prompt (verbatim or short summary):** Asked for changes to resolve the audit findings, with tests for each.
- **What the AI returned (one line):** A 7-day staleness limit, a fixed model-selection cutoff (2024-07-15) with evaluation bounds of 250 to 611 rows, strict validation of raw data, an offline snapshot with metadata checks, and an explicit atomic refresh. The test suite grew to 96 tests.
- **What we did with it:** used as is, then committed to the `data` branch. The one change we noted was the untidy `missing_markers=("."),` test argument, which should be `(".",)`.
- **How we verified it:** `python -m pytest tests/test_data.py -v` gave 96 passed. Row counts (2,036; 1,425 estimation; 611 evaluation) and the TTF flag count (95) were checked by running the code.
- **Was it wrong or unsuitable? (Y/N):** N for this change.

### Entry 4
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI 
- **Project area:** writing
- **Prompt (verbatim or short summary):** Asked for drafts of `docs/conventions.md`, `docs/data_dictionary.md` and new rows for `docs/decisions.md`.
- **What the AI returned (one line):** Draft text for the three documents, with one placeholder (`[CONFIRM: 95]`) and an open item for forecast horizons.
- **What we did with it:** modified. Section 9 of `conventions.md` was reviewed and approved as written. [fill in: any other edits]
- **How we verified it:** The flagged-row count was confirmed by running the code (95). Units were checked against FRED series pages, Investing.com and Yahoo Finance pages. [fill in: the figures in conventions.md section 6 and 7 checked against the notebook outputs]
- **Was it wrong or unsuitable? (Y/N):** N so far. The Yahoo STOXX currency label conflicted with other providers, so the dictionary records "index points" and notes the conflict.

## Candidate "AI was wrong" cases (fill honestly as they come up)
- First version of the data layer (Entry 2): no staleness limit on forward-filled prices, no bounds on the evaluation window, and no check that the committed snapshot stayed reproducible. Found in the audit of the data layer; fixed in Entry 3, with a test for each fix.

## Final declaration (to paste into the report appendix)
We confirm that the design, the analysis and the conclusions in this project are our own work, that all numbers were produced by us with the code submitted, and that our use of AI tools is fully and accurately described above.