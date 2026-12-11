# Forecast evaluation summary (expanding window)

Evaluation window: 611 trading days, target dates 2024-07-16 to 2026-12-01. Horizons: 1, 2, 3, 4, 5.
Models are re-estimated at every forecast origin on all data up to the origin.
Headline benchmarks: Random walk (zero return) (mean race), Rolling 20-day variance (variance race). Ratios > 1 mean the model loses.

## Mean race

| h | label | n | RMSE | MAE | RMSE_ratio_vs_zero_mean | MAE_ratio_vs_zero_mean | DM_RMSE_vs_zero_mean | DM_p_RMSE_vs_zero_mean |
|---|---|---|---|---|---|---|---|---|
| 1 | OLS | 611 | 1.7240 | 1.3054 | 1.0041 | 0.9985 | 0.7257 | 0.4683 |
| 1 | ARIMA(2,0,0) | 611 | 1.7242 | 1.3136 | 1.0042 | 1.0048 | 1.3408 | 0.1805 |
| 1 | Random walk (zero return) | 611 | 1.7170 | 1.3074 | 1.0000 | 1.0000 | nan | nan |
| 1 | Historical mean | 611 | 1.7174 | 1.3090 | 1.0003 | 1.0012 | 0.1868 | 0.8519 |
| 2 | OLS | 610 | 1.7187 | 1.3103 | 1.0003 | 1.0013 | 0.1879 | 0.8510 |
| 2 | ARIMA(2,0,0) | 610 | 1.7256 | 1.3199 | 1.0043 | 1.0086 | 1.6343 | 0.1027 |
| 2 | Random walk (zero return) | 610 | 1.7182 | 1.3086 | 1.0000 | 1.0000 | nan | nan |
| 2 | Historical mean | 610 | 1.7187 | 1.3103 | 1.0003 | 1.0013 | 0.1879 | 0.8510 |
| 3 | OLS | 609 | 1.7175 | 1.3086 | 1.0002 | 1.0011 | 0.1084 | 0.9137 |
| 3 | ARIMA(2,0,0) | 609 | 1.7173 | 1.3086 | 1.0000 | 1.0012 | 0.0337 | 0.9732 |
| 3 | Random walk (zero return) | 609 | 1.7172 | 1.3071 | 1.0000 | 1.0000 | nan | nan |
| 3 | Historical mean | 609 | 1.7175 | 1.3086 | 1.0002 | 1.0011 | 0.1084 | 0.9137 |
| 4 | OLS | 608 | 1.7187 | 1.3098 | 1.0001 | 1.0011 | 0.0855 | 0.9319 |
| 4 | ARIMA(2,0,0) | 608 | 1.7187 | 1.3097 | 1.0001 | 1.0009 | 0.0722 | 0.9424 |
| 4 | Random walk (zero return) | 608 | 1.7185 | 1.3084 | 1.0000 | 1.0000 | nan | nan |
| 4 | Historical mean | 608 | 1.7187 | 1.3098 | 1.0001 | 1.0011 | 0.0855 | 0.9319 |
| 5 | OLS | 607 | 1.7201 | 1.3116 | 1.0001 | 1.0010 | 0.0801 | 0.9362 |
| 5 | ARIMA(2,0,0) | 607 | 1.7201 | 1.3116 | 1.0001 | 1.0009 | 0.0604 | 0.9519 |
| 5 | Random walk (zero return) | 607 | 1.7199 | 1.3103 | 1.0000 | 1.0000 | nan | nan |
| 5 | Historical mean | 607 | 1.7201 | 1.3116 | 1.0001 | 1.0010 | 0.0801 | 0.9362 |

Diebold-Mariano tests (RMSE loss, HLN-corrected, HAC variance):

| h | model_a | model_b | d_mean | hln_stat | p_two_sided | conclusion |
|---|---|---|---|---|---|---|
| 1 | ols | zero_mean | 0.0240 | 0.7257 | 0.4683 | zero_mean more accurate (not significant at 5%) |
| 1 | ols | hist_mean | 0.0225 | 0.6862 | 0.4929 | hist_mean more accurate (not significant at 5%) |
| 1 | arima | zero_mean | 0.0247 | 1.3408 | 0.1805 | zero_mean more accurate (not significant at 5%) |
| 1 | arima | hist_mean | 0.0232 | 1.4008 | 0.1618 | hist_mean more accurate (not significant at 5%) |
| 1 | ols | arima | -0.0007 | -0.0193 | 0.9846 | ols more accurate (not significant at 5%) |
| 2 | ols | zero_mean | 0.0015 | 0.1879 | 0.8510 | zero_mean more accurate (not significant at 5%) |
| 2 | ols | hist_mean | 0.0000 | nan | nan | identical forecasts (test undefined) |
| 2 | arima | zero_mean | 0.0254 | 1.6343 | 0.1027 | zero_mean more accurate (not significant at 5%) |
| 2 | arima | hist_mean | 0.0239 | 1.6353 | 0.1025 | hist_mean more accurate (not significant at 5%) |
| 2 | ols | arima | -0.0239 | -1.6353 | 0.1025 | ols more accurate (not significant at 5%) |
| 3 | ols | zero_mean | 0.0009 | 0.1084 | 0.9137 | zero_mean more accurate (not significant at 5%) |
| 3 | ols | hist_mean | 0.0000 | nan | nan | identical forecasts (test undefined) |
| 3 | arima | zero_mean | 0.0003 | 0.0337 | 0.9732 | zero_mean more accurate (not significant at 5%) |
| 3 | arima | hist_mean | -0.0006 | -0.3209 | 0.7484 | arima more accurate (not significant at 5%) |
| 3 | ols | arima | 0.0006 | 0.3209 | 0.7484 | arima more accurate (not significant at 5%) |
| 4 | ols | zero_mean | 0.0007 | 0.0855 | 0.9319 | zero_mean more accurate (not significant at 5%) |
| 4 | ols | hist_mean | 0.0000 | nan | nan | identical forecasts (test undefined) |
| 4 | arima | zero_mean | 0.0006 | 0.0722 | 0.9424 | zero_mean more accurate (not significant at 5%) |
| 4 | arima | hist_mean | -0.0001 | -0.1066 | 0.9151 | arima more accurate (not significant at 5%) |
| 4 | ols | arima | 0.0001 | 0.1066 | 0.9151 | arima more accurate (not significant at 5%) |
| 5 | ols | zero_mean | 0.0007 | 0.0801 | 0.9362 | zero_mean more accurate (not significant at 5%) |
| 5 | ols | hist_mean | 0.0000 | nan | nan | identical forecasts (test undefined) |
| 5 | arima | zero_mean | 0.0005 | 0.0604 | 0.9519 | zero_mean more accurate (not significant at 5%) |
| 5 | arima | hist_mean | -0.0002 | -0.8596 | 0.3904 | arima more accurate (not significant at 5%) |
| 5 | ols | arima | 0.0002 | 0.8596 | 0.3904 | arima more accurate (not significant at 5%) |

## Variance race

| h | label | n | RMSE_var | QLIKE | RMSE_var_ratio_vs_rolling_var | QLIKE_ratio_vs_rolling_var | DM_QLIKE_vs_rolling_var | DM_p_QLIKE_vs_rolling_var |
|---|---|---|---|---|---|---|---|---|
| 1 | GARCH(1,1)-t | 611 | 5.2764 | 2.0615 | 1.0147 | 0.9830 | -0.7456 | 0.4562 |
| 1 | Historical variance | 611 | 6.7190 | 2.3765 | 1.2922 | 1.1333 | 3.3510 | 0.0009 |
| 1 | Rolling 20-day variance | 611 | 5.1997 | 2.0970 | 1.0000 | 1.0000 | nan | nan |
| 1 | EWMA (0.94) | 611 | 5.1719 | 2.0421 | 0.9947 | 0.9738 | -2.1441 | 0.0324 |
| 2 | GARCH(1,1)-t | 610 | 5.2832 | 2.0668 | 1.0147 | 0.9779 | -0.7409 | 0.4590 |
| 2 | Historical variance | 610 | 6.7189 | 2.3771 | 1.2904 | 1.1248 | 2.7251 | 0.0066 |
| 2 | Rolling 20-day variance | 610 | 5.2069 | 2.1134 | 1.0000 | 1.0000 | nan | nan |
| 2 | EWMA (0.94) | 610 | 5.1681 | 2.0441 | 0.9925 | 0.9672 | -1.8594 | 0.0634 |
| 3 | GARCH(1,1)-t | 609 | 5.3078 | 2.0761 | 1.0171 | 0.9877 | -0.4843 | 0.6283 |
| 3 | Historical variance | 609 | 6.7251 | 2.3768 | 1.2887 | 1.1307 | 3.0785 | 0.0022 |
| 3 | Rolling 20-day variance | 609 | 5.2184 | 2.1020 | 1.0000 | 1.0000 | nan | nan |
| 3 | EWMA (0.94) | 609 | 5.1761 | 2.0526 | 0.9919 | 0.9765 | -2.1322 | 0.0334 |
| 4 | GARCH(1,1)-t | 608 | 5.3435 | 2.0914 | 1.0184 | 0.9903 | -0.4159 | 0.6776 |
| 4 | Historical variance | 608 | 6.7251 | 2.3775 | 1.2818 | 1.1257 | 3.0501 | 0.0024 |
| 4 | Rolling 20-day variance | 608 | 5.2467 | 2.1120 | 1.0000 | 1.0000 | nan | nan |
| 4 | EWMA (0.94) | 608 | 5.1988 | 2.0712 | 0.9909 | 0.9807 | -2.0782 | 0.0381 |
| 5 | GARCH(1,1)-t | 607 | 5.3413 | 2.0932 | 1.0187 | 0.9973 | -0.1114 | 0.9113 |
| 5 | Historical variance | 607 | 6.7245 | 2.3782 | 1.2826 | 1.1331 | 3.2602 | 0.0012 |
| 5 | Rolling 20-day variance | 607 | 5.2430 | 2.0989 | 1.0000 | 1.0000 | nan | nan |
| 5 | EWMA (0.94) | 607 | 5.1856 | 2.0658 | 0.9890 | 0.9842 | -1.3560 | 0.1756 |

Diebold-Mariano tests (QLIKE loss, HLN-corrected, HAC variance):

| h | model_a | model_b | d_mean | hln_stat | p_two_sided | conclusion |
|---|---|---|---|---|---|---|
| 1 | garch | hist_var | -0.3150 | -7.2662 | 0.0000 | garch more accurate (significant at 5%) |
| 1 | garch | rolling_var | -0.0356 | -0.7456 | 0.4562 | garch more accurate (not significant at 5%) |
| 1 | garch | ewma_var | 0.0193 | 0.6680 | 0.5044 | ewma_var more accurate (not significant at 5%) |
| 2 | garch | hist_var | -0.3103 | -7.4514 | 0.0000 | garch more accurate (significant at 5%) |
| 2 | garch | rolling_var | -0.0466 | -0.7409 | 0.4590 | garch more accurate (not significant at 5%) |
| 2 | garch | ewma_var | 0.0227 | 0.7112 | 0.4773 | ewma_var more accurate (not significant at 5%) |
| 3 | garch | hist_var | -0.3007 | -7.2787 | 0.0000 | garch more accurate (significant at 5%) |
| 3 | garch | rolling_var | -0.0259 | -0.4843 | 0.6283 | garch more accurate (not significant at 5%) |
| 3 | garch | ewma_var | 0.0235 | 0.6671 | 0.5050 | ewma_var more accurate (not significant at 5%) |
| 4 | garch | hist_var | -0.2861 | -6.7236 | 0.0000 | garch more accurate (significant at 5%) |
| 4 | garch | rolling_var | -0.0206 | -0.4159 | 0.6776 | garch more accurate (not significant at 5%) |
| 4 | garch | ewma_var | 0.0203 | 0.5279 | 0.5978 | ewma_var more accurate (not significant at 5%) |
| 5 | garch | hist_var | -0.2850 | -7.0638 | 0.0000 | garch more accurate (significant at 5%) |
| 5 | garch | rolling_var | -0.0057 | -0.1114 | 0.9113 | garch more accurate (not significant at 5%) |
| 5 | garch | ewma_var | 0.0274 | 0.6939 | 0.4880 | ewma_var more accurate (not significant at 5%) |
