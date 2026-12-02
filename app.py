import pandas as pd
import streamlit as st
from streamlit_calendar import calendar

st.set_page_config(layout="wide")

# Compact CSS
st.markdown("""
<style>
.block-container {
    padding-top: 0.7rem;
}
</style>
""", unsafe_allow_html=True)

EXCLUDED_PETUGAS = ["Cthbot", "Caritahub Superadmin"]

# Odoo export header depends on user language (EN / ID).
# Normalize everything to the Indonesian names the app uses.
COLUMN_ALIASES = {
    "created on": "Dibuat pada",
    "dibuat pada": "Dibuat pada",
    "last updated by": "Terakhir Diperbarui oleh",
    "terakhir diperbarui oleh": "Terakhir Diperbarui oleh",
}
REQUIRED_COLS = ["Dibuat pada", "Terakhir Diperbarui oleh"]


@st.cache_data
def load_data(file):
    df = pd.read_excel(file)

    df.columns = df.columns.astype(str).str.strip()
    df = df.rename(columns=lambda c: COLUMN_ALIASES.get(c.lower(), c))

    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        st.error(
            f"Kolom wajib tidak ditemukan: {missing}. "
            f"Kolom di file: {list(df.columns)}"
        )
        st.stop()

    df['Dibuat pada'] = pd.to_datetime(df['Dibuat pada'], errors='coerce')
    df = df.dropna(subset=['Dibuat pada'])

    df['tanggal'] = df['Dibuat pada'].dt.date
    df['tahun'] = df['Dibuat pada'].dt.year
    df['bulan'] = df['Dibuat pada'].dt.month
    df['minggu'] = df['Dibuat pada'].dt.isocalendar().week

    df['Terakhir Diperbarui oleh'] = (
        df['Terakhir Diperbarui oleh']
        .astype(str)
        .str.strip()
        .str.title()
    )

    df = df[~df['Terakhir Diperbarui oleh'].isin(EXCLUDED_PETUGAS)]

    return df


def get_all_petugas(df):
    return sorted(df['Terakhir Diperbarui oleh'].dropna().unique())


def build_global_events(df, all_petugas):
    total_petugas = len(all_petugas)

    daily = (
        df.groupby('tanggal')['Terakhir Diperbarui oleh']
        .nunique()
        .reset_index(name='jumlah')
    )

    events = []

    for _, row in daily.iterrows():
        if row['jumlah'] == total_petugas:
            color = "#2ecc71"
        elif row['jumlah'] > 0:
            color = "#f1c40f"
        else:
            color = "#e74c3c"

        events.append({
            "title": f"{row['jumlah']}/{total_petugas}",
            "start": str(row['tanggal']),
            "color": color
        })

    return events, total_petugas


def build_individual_events(df, petugas):
    df_petugas = df[df['Terakhir Diperbarui oleh'] == petugas]

    dates = df_petugas['tanggal'].unique()

    events = [
        {
            "title": "✔",
            "start": str(date),
            "color": "#2ecc71"
        }
        for date in dates
    ]

    return events


def get_clicked_date(state):
    """Extract 'YYYY-MM-DD' from calendar callback (dateClick / eventClick)."""
    if not state:
        return None
    cb = state.get("callback")
    if cb == "dateClick":
        raw = state["dateClick"].get("date")
    elif cb == "eventClick":
        raw = state["eventClick"]["event"].get("start")
    else:
        return None
    if not raw:
        return None
    # calendar runs with timeZone=UTC, so the first 10 chars are the real date
    return pd.to_datetime(raw[:10]).date()


def show_day_detail(df, all_petugas, selected_date):
    df_day = df[df['tanggal'] == selected_date]

    aktif = (
        df_day.groupby('Terakhir Diperbarui oleh')
        .size()
        .reset_index(name='Jumlah Aktivitas')
        .sort_values('Jumlah Aktivitas', ascending=False)
        .reset_index(drop=True)
    )
    aktif.index = aktif.index + 1
    tidak_aktif = sorted(set(all_petugas) - set(aktif['Terakhir Diperbarui oleh']))

    st.subheader(f"📅 {selected_date.strftime('%d %B %Y')}")
    k1, k2 = st.columns(2)
    k1.metric("Aktif", f"{len(aktif)}/{len(all_petugas)}")
    k2.metric("Tidak Aktif", len(tidak_aktif))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**✅ Petugas Aktif**")
        if aktif.empty:
            st.info("Tidak ada petugas aktif di tanggal ini.")
        else:
            st.dataframe(
                aktif.rename(columns={'Terakhir Diperbarui oleh': 'Petugas'}),
                use_container_width=True,
            )
    with col2:
        st.markdown("**❌ Petugas Tidak Aktif**")
        if tidak_aktif:
            st.dataframe(
                pd.DataFrame({'Petugas': tidak_aktif}, index=range(1, len(tidak_aktif) + 1)),
                use_container_width=True,
            )
        else:
            st.success("Semua petugas aktif 🎉")


def ranking_petugas(df):
    rank = (
        df.groupby('Terakhir Diperbarui oleh')['tanggal']
        .nunique()
        .reset_index(name='Hari Aktif')
        .sort_values(by='Hari Aktif', ascending=False)
    )
    return rank


# SIDEBAR IMPORT
with st.sidebar:
    st.header("📂 Data Source")
    uploaded_file = st.file_uploader("Import Excel", type=["xlsx"])
    st.caption("""Upload hanya sekali.
Dashboard akan fokus ke data.""")


st.title("📊 Monitoring Petugas")

if uploaded_file:

    df = load_data(uploaded_file)
    all_petugas = get_all_petugas(df)

    events, total_petugas = build_global_events(df, all_petugas)

    today = pd.Timestamp.today().date()
    today_count = df[df['tanggal'] == today]['Terakhir Diperbarui oleh'].nunique()

    # KPI
    c1, c2, c3 = st.columns(3)
    c1.metric("Total", total_petugas)
    c2.metric("Hari Ini", today_count)
    compliance = (today_count/total_petugas*100) if total_petugas else 0
    c3.metric("Compliance", f"{compliance:.0f}%")

    view = st.segmented_control(
        "",
        ["Global", "Individu", "Ranking"],
        default="Global"
    )

    magnify = st.toggle("🔎 Magnifier", value=False)
    calendar_height = 520 if not magnify else 850

    if view == "Global":

        state = calendar(
            events=events,
            options={
                "initialView": "dayGridMonth",
                "height": calendar_height,
                "timeZone": "UTC",
            },
            callbacks=["dateClick", "eventClick"],
            key="global_calendar"
        )

        clicked = get_clicked_date(state)
        if clicked:
            st.session_state["selected_date"] = clicked

        selected_date = st.session_state.get("selected_date")
        if selected_date:
            show_day_detail(df, all_petugas, selected_date)
        else:
            st.caption("👆 Klik tanggal di kalender untuk lihat daftar petugas aktif.")

    elif view == "Individu":

        petugas = st.radio(
            "",
            all_petugas,
            horizontal=True
        )

        individual_events = build_individual_events(df, petugas)

        calendar(
            events=individual_events,
            options={
                "initialView": "dayGridMonth",
                "height": calendar_height
            },
            key="individual_calendar"
        )

    else:

        colA, colB, colC = st.columns(3)

        selected_year = colA.selectbox(
            "Tahun",
            sorted(df['tahun'].unique()),
            index=len(sorted(df['tahun'].unique()))-1
        )

        df_filtered = df[df['tahun'] == selected_year]

        selected_month = colB.selectbox(
            "Bulan",
            ["Semua"] + list(range(1,13))
        )

        if selected_month != "Semua":
            df_filtered = df_filtered[df_filtered['bulan'] == selected_month]

        selected_week = colC.selectbox(
            "Minggu",
            ["Semua"] + sorted(df_filtered['minggu'].unique())
        )

        if selected_week != "Semua":
            df_filtered = df_filtered[df_filtered['minggu'] == selected_week]

        rank_df = ranking_petugas(df_filtered)

        st.dataframe(rank_df, use_container_width=True, height=520)

else:
    st.info("⬅️ Upload Excel dari sidebar untuk mulai dashboard.")