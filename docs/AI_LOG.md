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

### Entry 5
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI
- **Project area:** code
- **Prompt (verbatim or short summary):** Asked for notebook cells that reconcile the final dataset with the pinned values and produce five report tables (alignment, sensitivity, correlations/VIF, ADF, TTF month-end), plus an ADF lag-length robustness check and a `Change %` cross-check.
- **What the AI returned (one line):** Code cells using the production functions, with assertions against the pinned values.
- **What we did with it:** modified. The `adfuller` unpacking was changed to `*_` after an error.
- **How we verified it:** Assertions passed (2,036 / 1,425 / 611 rows, 95 flags). Correlations matched an independent audit recomputation. The `Change %` check gave a maximum difference of 0.005.
- **Was it wrong or unsuitable? (Y/N):** Y. The code unpacked six return values from `adfuller`, which returns five when the lag length is fixed. This was found when the cell raised an error and fixed by accepting extra return values.

### Entry 6
- **Member:** Preetham Fernandes
- **Tool:** Perplexity AI 
- **Project area:** code, theory
- **Prompt (verbatim or short summary):** Asked for exploratory analysis cells (descriptive statistics, Ljung-Box, ARCH-LM, six figures) and for a review of the justification for each lag count in a proposed lag table.
- **What the AI returned (one line):** Code for the tables and figures and a row-by-row assessment of the lag table (one row removed, the ADF wording changed).
- **What we did with it:** modified. The lag table was corrected and the ACF figures were checked with exact computed values.
- **How we verified it:** Read each table and figure against the data and computed the exact ACF values and band exceedances in code.
- **Was it wrong or unsuitable? (Y/N):** Y. The AI expected a slowly decaying ACF of squared returns and described the 2022 price peak as "about 88". The plots showed a moderate decay of about two weeks and a peak near 97, so the report text follows the figures.


## Candidate "AI was wrong" cases (fill honestly as they come up)
- First version of the data layer (Entry 2): no staleness limit on forward-filled prices, no bounds on the evaluation window, and no check that the committed snapshot stayed reproducible. Found in the audit of the data layer; fixed in Entry 3, with a test for each fix.
- `adfuller` unpacking error with fixed lags (Entry 5): found when the cell raised an error; fixed by accepting extra return values.
- Expected slowly decaying ACF of squared returns and misstated the 2022 price peak (Entry 6): found by comparing the statement with the figures and computed ACF values; report text follows the data.

## Final declaration (to paste into the report appendix)
We confirm that the design, the analysis and the conclusions in this project are our own work, that all numbers were produced by us with the code submitted, and that our use of AI tools is fully and accurately described above.
## Member 4 — integration assistance (draft entry, review before signing)

- **Tool:** ChatGPT (code generation, integration review, debugging and report
  drafting), 15 December 2026.
- **Representative prompt:** “this is my group project. help me complete
  deliverables given in the image”; followed by “the other members in my team
  have complete their parts. I need to complete my part now.”
- **Inputs:** the three group branch ZIPs and assignment brief. The supplied
  models/evaluation branches were identical.
- **What the AI produced:** Streamlit page implementation, a shared evaluation
  adapter, portable worker initialization, a standalone refitting CLI, tests,
  README and draft application report/video walkthrough. No new econometric
  specifications or invented results.
- **Verification performed in the assistance environment:** installed the
  pinned direct dependencies; ran the complete forecasting engine (611
  origins × 5 horizons, 24,360 records, selected models had no convergence
  failures); compared outputs with the supplied forecast cache; ran the
  original and added automated tests. The original model selection sweep
  reported a failure for the unused ARIMA(3,0,3) candidate on Linux Python
  3.12.16; the fixed selected ARIMA(2,0,0) converged at every forecasting
  origin. The model-owner review remains pending.
- **Example of an unsuitable initial AI suggestion:** earlier architecture
  suggested using a new root `app.py` and novel `forecasting.py/evaluation.py`
  interfaces before inspecting source. Actual completed code already used
  `app/streamlit_app.py` and `Forecast evaluation/`; the integration follows
  these instead. Earlier suggestion of a minimum 250 selected evaluation
  rows also failed to account for the longer-horizon loss of h−1 targets;
  the app uses 250+h−1 and checks actual aligned pairs.
- **Member action still required:** personally run/review the code, review the
  output and report wording with the group, record the live demo, and describe
  what you accepted/modified/rejected in the signed AI statement. This entry
  records AI assistance, not a claim that the member personally conducted the
  tests or already approved these changes.
