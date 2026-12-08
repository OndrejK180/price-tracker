import pandas as pd
import streamlit as st
from sqlalchemy import text

from db import get_engine

st.set_page_config(page_title="E-commerce Price Tracker", layout="wide")


@st.cache_resource
def engine():
    """Jedno spojení pro celou aplikaci, nevytváří se při každém kliknutí."""
    return get_engine()


@st.cache_data(ttl=3600)
def nacti(sql: str) -> pd.DataFrame:
    """Výsledek dotazu se na hodinu uloží do paměti, databáze se tak šetří."""
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn)


st.title("E-commerce Price Tracker")
st.caption("Samsung telefony na Datart.cz | cenový index je like-for-like (100 = první den)")

idx = nacti("SELECT * FROM v_price_index ORDER BY den")
daily = nacti("SELECT * FROM v_daily_summary ORDER BY den")

posledni = idx.iloc[-1]
predchozi = idx.iloc[-2]
snapshot = daily.iloc[-1]
PRAH_DNI = 3  # po kolika dnech bez snapshotu se zobrazí upozornění

dnes = pd.Timestamp.now(tz="Europe/Prague").tz_localize(None).normalize()
posledni_den = pd.Timestamp(daily["den"].max())
stari_dnu = (dnes - posledni_den).days
if stari_dnu > PRAH_DNI:
    st.warning(
        f"Poslední snapshot je z {posledni_den.day}. {posledni_den.month}. {posledni_den.year} "
        f"(před {stari_dnu} dny). Sběr dat běží na lokálním počítači a nemusí být spuštěn "
        "každý den, údaje proto nemusí odpovídat aktuálním cenám."
    )

c1, c2, c3, c4 = st.columns(4)
c1.metric("Sledovaných produktů", int(snapshot["produktu"]))
c2.metric(
    "Index (průměr)",
    f"{float(posledni['index_prum']):.1f}",
    delta=f"{float(posledni['index_prum']) - float(predchozi['index_prum']):+.1f}",
    delta_color="off",
)
c3.metric(
    "Index (medián)",
    f"{float(posledni['index_median']):.1f}",
    delta=f"{float(posledni['index_median']) - float(predchozi['index_median']):+.1f}",
    delta_color="off",
)
c4.metric("Poslední snapshot: zlevnilo / zdražilo", f"{int(snapshot['zlevnilo'])} / {int(snapshot['zdrazilo'])}")

st.caption(f"Data k {pd.Timestamp(posledni['den']).strftime('%d. %m. %Y')}")

st.subheader("Vývoj cenového indexu")
graf = idx.copy()
graf["den"] = pd.to_datetime(graf["den"])
graf = graf.set_index("den")[["index_prum", "index_median"]].astype(float)
graf = graf.rename(columns={"index_prum": "Průměr", "index_median": "Medián"})
import altair as alt

dlouha = graf.reset_index().melt("den", var_name="Ukazatel", value_name="Index")
y_min = float(dlouha["Index"].min()) - 3
y_max = max(105.0, float(dlouha["Index"].max()) + 2)

cara = (
    alt.Chart(dlouha)
    .mark_line(point=True)
    .encode(
        x=alt.X("den:T", title=None, axis=alt.Axis(format="%-d. %-m.")),
        y=alt.Y(
            "Index:Q",
            scale=alt.Scale(domain=[y_min, y_max]),
            title="Index (100 = 10. 10. 2026)",
        ),
        color=alt.Color("Ukazatel:N", title=None),
        tooltip=[
            alt.Tooltip("den:T", title="Den", format="%d. %m. %Y"),
            alt.Tooltip("Ukazatel:N", title="Ukazatel"),
            alt.Tooltip("Index:Q", title="Index", format=".1f"),
        ],
    )
)
referencni = (
    alt.Chart(pd.DataFrame({"y": [100]}))
    .mark_rule(strokeDash=[4, 4], color="gray")
    .encode(y="y:Q")
)
st.altair_chart(cara + referencni, use_container_width=True)
st.caption(
    "Index počítá jen produkty, které existovaly od prvního dne (100 = 10. 10. 2026). "
    "Osa y nezačíná na nule, aby byly vidět menší změny. "
    "Body jsou skutečné snapshoty; dny bez snapshotu v datech chybí a čára je přes ně spojena, "
    "takže skok mezi dvěma body mohl nastat kdykoli mezi nimi."
)

st.subheader("Kolik produktů změnilo cenu")
zm = daily.copy()
zm["den"] = pd.to_datetime(zm["den"])
zm = zm.sort_values("den").reset_index(drop=True)
zm["od"] = zm["den"].shift(1)
zm = zm[zm["od"].notna()]  # první snapshot nemá s čím srovnávat

zm["Zlevnilo"] = zm["zlevnilo"].fillna(0).astype(int)
zm["Zdražilo"] = -zm["zdrazilo"].fillna(0).astype(int)  # záporné = pod osou
dlouha_zm = zm.melt(
    id_vars=["den", "od"],
    value_vars=["Zlevnilo", "Zdražilo"],
    var_name="Směr",
    value_name="Počet",
)
dlouha_zm["Produktů"] = dlouha_zm["Počet"].abs()
dlouha_zm["Mezi snapshoty"] = (
    dlouha_zm["od"].dt.strftime("%-d. %-m.") + " → " + dlouha_zm["den"].dt.strftime("%-d. %-m.")
)

sloupce = (
    alt.Chart(dlouha_zm)
    .mark_bar(size=6)
    .encode(
        x=alt.X("den:T", title=None, axis=alt.Axis(format="%-d. %-m.")),
        y=alt.Y("Počet:Q", title="Počet produktů (nahoru zlevnilo, dolů zdražilo)"),
        color=alt.Color(
            "Směr:N",
            title=None,
            scale=alt.Scale(domain=["Zlevnilo", "Zdražilo"], range=["#2a9d8f", "#e76f51"]),
        ),
        tooltip=[
            alt.Tooltip("Mezi snapshoty:N", title="Mezi snapshoty"),
            alt.Tooltip("Směr:N", title="Směr"),
            alt.Tooltip("Produktů:Q", title="Počet produktů"),
        ],
    )
)
nula = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="gray").encode(y="y:Q")
st.altair_chart(sloupce + nula, use_container_width=True)
st.caption(
    "Sloupec patří ke dni druhého snapshotu a počítá produkty, jejichž cena se změnila "
    "oproti předchozímu snapshotu (najetím myši uvidíš rozmezí). "
    "Přesný den změny neznáme. Příčiny změn z dat určit nelze."
)

from pathlib import Path

from summary import build_summary

st.subheader("Textové shrnutí")


@st.cache_data(ttl=3600)
def shrnuti() -> str:
    daily_desc = nacti("SELECT * FROM v_daily_summary ORDER BY den DESC LIMIT 30")
    index_row = nacti("SELECT * FROM v_price_index ORDER BY den DESC LIMIT 1").iloc[0]
    baseline = nacti("SELECT MIN(den) AS den FROM v_price_daily").iloc[0]["den"]
    hist = nacti(
        """
        SELECT v.product_id, d.name, v.den, v.price_czk
        FROM v_price_daily v
        JOIN dim_products d USING (product_id)
        WHERE v.den >= (SELECT MAX(den) - 7 FROM v_price_daily)
        """
    )
    return build_summary(daily_desc, index_row, hist, baseline)


st.text(shrnuti())

st.subheader("AI shrnutí (volitelný modul)")
slozka = Path(__file__).parent
ai_soubor = slozka / "latest_ai_insights.txt"
vzor = slozka / "examples" / "ai_insights_sample.txt"
if ai_soubor.exists():
    st.text(ai_soubor.read_text(encoding="utf-8"))
else:
    st.info(
        "AI modul není v této instalaci zapnutý (chybí API klíč), proto se žádný "
        "text nevygeneroval. Šablonové shrnutí výše funguje bez AI."
    )
    if vzor.exists():
        with st.expander("Ukázka, jak by výstup modulu vypadal (psáno ručně, ne z API)"):
            st.text(vzor.read_text(encoding="utf-8"))