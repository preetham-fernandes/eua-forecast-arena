## **Member 1 — Data Acquisition and Exploratory Data Analysis**

- Identify the target financial asset and explanatory variables.
- Collect historical financial data from reliable sources.
- Clean, align and preprocess the data.
- Calculate returns and create lagged explanatory variables.
- Perform descriptive statistical analysis.
- Conduct stationarity tests (ADF).
- Analyse correlations, fat tails and volatility clustering.
- Document data sources, transformations and economic rationale.
- Write the Data section of the report.

**Final deliverable:** Clean, validated dataset and exploratory analysis.

## **Member 2 — Econometric Model Development**

**Dependency:** Member 1's deliverable.

- Develop the OLS regression model.
- Develop the ARIMA model.
- Develop the GARCH model.
- Select and justify model specifications.
- Estimate model parameters.
- Implement residual diagnostics, autocorrelation, ARCH effects and normality tests.
- Develop naive benchmarks for return and variance forecasting.
- Create reusable model estimation and forecasting functions.
- Write the Models section of the report.

**Final deliverable:** Tested econometric models and benchmark functions.

## **Member 3 — Out-of-Sample Forecasting and Evaluation**

**Dependency:** Members 1 and 2's deliverables.

- Implement the rolling or expanding window forecasting mechanism.
- Implement one-step and longer-horizon forecasting.
- Generate out-of-sample forecasts for all models and benchmarks.
- Calculate RMSE, MAE and QLIKE.
- Calculate relative loss ratios.
- Implement the Diebold–Mariano test with HAC correction.
- Calculate cumulative loss differentials.
- Generate model scoreboards and evaluation results.
- Develop a unified forecasting and evaluation pipeline.
- Interpret the statistical results.
- Write the Forecasting Design and Results sections of the report.

**Final deliverable:** Complete, validated econometric backend with configurable forecasting parameters.

## **Member 4 — Application Development and System Integration**

**Dependency:** Members 1, 2 and 3's deliverables.

- Design and develop the Streamlit application.
- Integrate the data, models and evaluation pipeline.
- Develop the interactive data explorer.
- Develop the return forecasting dashboard.
- Develop the volatility forecasting dashboard.
- Implement interactive evaluation window and forecast horizon controls.
- Create charts, scoreboards and statistical results panels.
- Implement input validation and error handling.
- Develop the standalone `reproduce.py` script using the shared backend.
- Prepare `requirements.txt` and `README.md`.
- Perform end-to-end testing and verify reproducibility.
- Write the Application section of the report.

**Final deliverable:** Fully functional and reproducible interactive application.

## **Collective Responsibilities — All Four Members**

- Finalise the project topic and methodology before development begins.
- Agree on data formats, function interfaces and forecasting conventions.
- Review and validate each member's deliverables before handover.
- Compile and proofread the final report.
- Prepare the executive summary and limitations.
- Prepare the contribution and AI-use statements.
- Record the video presentation.
- Verify and submit all required deliverables.