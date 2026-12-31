# Live forecast record

Every forecast in [`forecasts.csv`](forecasts.csv) was committed before its outcome was known.
`Always up` is the accuracy of predicting "up" every time: the bar a useful model has to clear.

| Horizon | Scored | Waiting | Model accuracy | Always up |
|---|---:|---:|---:|---:|
| 1d | 21 | 7 | 23.8% | 14.3% |
| 5d | 0 | 28 | - | - |
| 30d | 0 | 28 | - | - |

Forecasts for different tickers on the same day, and overlapping 5- and 30-day windows, are not
independent, so treat small samples with caution. Not investment advice.
