# Live forecast record

Every forecast in [`forecasts.csv`](forecasts.csv) was committed before its outcome was known.
`Always up` is the accuracy of predicting "up" every time: the bar a useful model has to clear.

| Horizon | Scored | Waiting | Model accuracy | Always up |
|---|---:|---:|---:|---:|
| 1d | 28 | 7 | 25.0% | 14.3% |
| 5d | 0 | 35 | - | - |
| 30d | 0 | 35 | - | - |

Forecasts for different tickers on the same day, and overlapping 5- and 30-day windows, are not
independent, so treat small samples with caution. Not investment advice.
