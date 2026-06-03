import time
import html
import re
from datetime import datetime, timedelta, date

import requests
import pandas as pd
import streamlit as st
from bs4 import BeautifulSoup

# ── Stałe ────────────────────────────────────────────────────────────────────

STATIONS = {
    1:  "Radio ZET",
    2:  "RMF FM",
    3:  "Eska",
    4:  "RMF MAXX",
    30: "VOX FM",
    51: "Meloradio",
}

TIME_FROM = 8
TIME_TO   = 18
TOP_N     = 20
DELAY     = 1.5

# ── Scraping ─────────────────────────────────────────────────────────────────

def scrape_day(dt: datetime, r: int) -> list[dict]:
    url = "https://www.odsluchane.eu/szukaj.php"
    params = {
        "r":         r,
        "date":      dt.strftime("%d-%m-%Y"),
        "time_from": TIME_FROM,
        "time_to":   TIME_TO,
    }
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "pl-PL,pl;q=0.9",
    }

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        st.warning(f"Błąd dla {dt.strftime('%d.%m.%Y')}: {e}")
        return []

    soup  = BeautifulSoup(resp.text, "html.parser")
    songs = []

    for row in soup.select("table.table tbody tr"):
        if row.find("td", {"colspan": "3"}):
            continue
        cols = row.find_all("td")
        if len(cols) < 2:
            continue
        title_tag = row.find("a", class_="title-link")
        if not title_tag:
            continue

        full_title = html.unescape(title_tag.get_text(strip=True))
        play_time  = cols[0].get_text(strip=True)

        if " - " in full_title:
            artist, title = full_title.split(" - ", 1)
        else:
            artist, title = full_title, ""

        songs.append({
            "date":       dt.strftime("%d-%m-%Y"),
            "time":       play_time,
            "artist":     artist.strip(),
            "title":      title.strip(),
            "full_title": full_title,
        })

    return songs


def scrape_range(date_from: datetime, date_to: datetime, r: int) -> pd.DataFrame:
    total     = (date_to - date_from).days + 1
    all_songs = []
    current   = date_from

    progress_bar = st.progress(0, text="Rozpoczynam pobieranie...")
    status       = st.empty()

    for i in range(total):
        label = f"⏳ Pobieram {current.strftime('%d.%m.%Y')} ({i + 1}/{total})..."
        status.text(label)
        progress_bar.progress((i + 1) / total, text=label)

        songs = scrape_day(current, r=r)
        all_songs.extend(songs)

        current += timedelta(days=1)
        if i < total - 1:
            time.sleep(DELAY)

    progress_bar.empty()
    status.empty()

    return pd.DataFrame(all_songs)

# ── UI ────────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="📻 Radio Ranking", layout="centered")
st.title("📻 Radio Ranking")
st.caption(f"Playlist radiowych • {TIME_FROM}:00–{TIME_TO}:00 • źródło: odsluchane.eu")
st.divider()

# Formularz
station_id = st.selectbox(
    "Rozgłośnia",
    options=list(STATIONS.keys()),
    format_func=lambda x: STATIONS[x],
)

col1, col2 = st.columns(2)
with col1:
    date_from = st.date_input("Data od", value=date.today() - timedelta(days=7))
with col2:
    date_to = st.date_input("Data do", value=date.today())

st.divider()

# Walidacja i uruchomienie
if st.button("🔍 Szukaj", type="primary", use_container_width=True):

    # Walidacja dat
    if date_from > date_to:
        st.error("❌ Data 'od' nie może być późniejsza niż 'do'!")
        st.stop()

    total_days   = (date_to - date_from).days + 1
    station_name = STATIONS[station_id]
    est_minutes  = total_days * DELAY / 60

    st.info(
        f"Scrapuję **{total_days} {'dzień' if total_days == 1 else 'dni'}** "
        f"dla stacji **{station_name}** — "
        f"szacowany czas: **~{est_minutes:.1f} min**"
    )

    # Scraping
    df = scrape_range(
        datetime.combine(date_from, datetime.min.time()),
        datetime.combine(date_to,   datetime.min.time()),
        r=station_id,
    )

    # Wyniki
    if df.empty:
        st.warning("⚠️ Brak danych dla wybranego zakresu.")
        st.stop()

    ranking = (
        df["full_title"]
        .value_counts()
        .reset_index()
        .rename(columns={"full_title": "Piosenka", "count": "Odtworzeń"})
        .head(TOP_N)
    )
    ranking.index += 1

    st.success(f"✅ Pobrano {len(df)} odtworzeń z {total_days} dni!")
    st.subheader(f"🎵 TOP {TOP_N} — {station_name}")
    st.dataframe(ranking, use_container_width=True, height=737)
