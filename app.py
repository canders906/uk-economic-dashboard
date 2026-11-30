"""United Kingdom economic dashboard for FINC 470."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="United Kingdom economic monitor", layout="wide")
snapshot = json.loads((ROOT / "snapshot.json").read_text())
series = {item["id"]: item for item in snapshot["series"]}
titles = {"IHYQ": "Real GDP growth", "D7G7": "Consumer price inflation",
          "MGSX": "Unemployment rate", "AUSS": "Sterling against the dollar"}

def format_value(key, value):
    return f"${value:.4f} per £1" if key == "AUSS" else f"{value:.1f}%"

def movement(key, rising, falling):
    prev, last = series[key]["points"][-2:]
    delta = last["value"] - prev["value"]
    return rising if delta > 0 else falling if delta < 0 else "held steady"

st.title("United Kingdom economic monitor")
st.write("Is UK output growing as inflation eases? How are unemployment and sterling moving alongside them?")
stamp = pd.Timestamp(snapshot["refreshed_at"])
st.caption(f"Last successful data refresh: {stamp:%d %B %Y at %H:%M:%S} UTC · Scheduled daily at 10:37 UTC")
gdp = series["IHYQ"]["points"][-1]
change = "grew" if gdp["value"] > 0 else "contracted" if gdp["value"] < 0 else "was unchanged"
st.info(f"Real output {change} in {gdp['period']}. Annual inflation {movement('D7G7', 'rose', 'eased')}, "
        f"unemployment {movement('MGSX','rose','fell')}, and the pound {movement('AUSS','strengthened','weakened')} "
        "against the dollar in their latest readings. The observation periods differ across indicators.")
window = st.radio("Chart history", ["Recent years", "Since 2015"], horizontal=True)
for i, (key, name) in enumerate(titles.items()):
    if i % 2 == 0:
        columns = st.columns(2)
    item = series[key]
    points = pd.DataFrame(item["points"])
    prior, last = item["points"][-2:]
    delta = last["value"] - prior["value"]
    change_text = f"{delta:+.4f} USD/GBP" if key == "AUSS" else f"{delta:+.1f} percentage points"
    with columns[i % 2].container(border=True):
        st.subheader(name)
        st.metric(f"Latest observation · {last['period']}", format_value(key, last["value"]))
        st.caption(f"{change_text} vs. {prior['period']} · {item['frequency']}")
        points["date"] = pd.to_datetime(points["date"])
        chart = points if window == "Since 2015" else points[points.date.dt.year >= points.date.max().year - 3]
        units = "US dollars per £1" if key == "AUSS" else "Percent"
        st.line_chart(chart.set_index("date")["value"], x_label="Observation period end", y_label=units)
        st.write(item["method"])
        st.markdown(f"[Office for National Statistics · {key}]({item['url']})")
        with st.expander("View observations"):
            st.dataframe(points[["period","value"]].iloc[::-1].rename(columns={"period":"Observation","value":units}),hide_index=True)
st.caption("The full sample begins in 2015 and includes the pandemic and inflation surge. Recent years start in January three calendar years before each latest reading.")
with st.expander("Data checks and successful refresh log"):
    st.text((ROOT / "verification.log").read_text())
