# United Kingdom economic monitor

A Streamlit dashboard for GDP growth, consumer price inflation, unemployment and the US dollar price of sterling. Each chart shows its source, observation period, units, frequency and calculation.

## Run

Install requirements.txt, then run `streamlit run app.py`. Streamlit Community Cloud uses branch `main` and entry point `app.py`.

## Refresh and verification

GitHub Actions runs `python refresh.py` daily at 10:37 UTC and also supports manual runs. The script compares the latest value and observation period in each ONS feed to the separately retrieved official HTML table. Only a successful set of checks is committed. Streamlit then serves the updated snapshot and log. A refresh can succeed even when the observations are unchanged.
