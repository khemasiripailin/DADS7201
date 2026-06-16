import io
import json
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

st.set_page_config(
    page_title="SET50 Social Network | ผู้ถือหุ้นใหญ่จริงจาก SET",
    page_icon="📈",
    layout="wide",
)

DATA_DIR = Path(__file__).parent / "data"
SET50_CSV = DATA_DIR / "set50_constituents_h1_2026.csv"
SET50_SOURCE_PDF = "https://media.set.or.th/set/Documents/2025/Dec/SET50_100_H1_2026.pdf"
SET_CONSTITUENTS_PAGE = "https://www.set.or.th/th/market/information/securities-list/constituents-list-set50-set100"

# ใช้ public endpoint บนโดเมน SET เพื่อดึงข้อมูลผู้ถือหุ้นของแต่ละ symbol
# endpoint นี้เป็น endpoint ที่หน้า Shareholders ของ set.or.th ใช้เรียกข้อมูล JSON
SHAREHOLDER_API = "https://www.set.or.th/api/set/stock/{symbol}/shareholder?lang=th"
SHAREHOLDER_PAGE = "https://www.set.or.th/th/market/product/stock/quote/{symbol}/major-shareholders"

SECTOR_COLOR = {
    "Information & Communication Technology": "#6C63FF",
    "Transportation & Logistics": "#00A6A6",
    "Property Development": "#F77F00",
    "Energy & Utilities": "#2A9D8F",
    "Banking": "#264653",
    "Health Care Services": "#E76F51",
    "Commerce": "#8AB17D",
    "Food & Beverage": "#BC6C25",
    "Electronic Components": "#8338EC",
    "Tourism & Leisure": "#FF006E",
    "Petrochemicals & Chemicals": "#457B9D",
    "Finance & Securities": "#118AB2",
    "Construction Materials": "#7F5539",
    "Packaging": "#606C38",
    "Insurance": "#3A86FF",
}
COMPANY_COLOR_DEFAULT = "#4C78A8"
STAKEHOLDER_COLOR = "#F2C14E"
EDGE_COLOR = "#999999"


def normalize_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).replace(",", "").strip()
    if text in {"", "-", "nan", "None"}:
        return None
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return None


def make_set_session() -> requests.Session:
    """สร้าง session ให้เหมือน browser มากขึ้น เพื่อลดโอกาสโดน block จาก SET"""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "th-TH,th;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": "https://www.set.or.th",
            "Connection": "keep-alive",
        }
    )
    try:
        session.get("https://www.set.or.th/th/home", timeout=15)
    except Exception:
        # ถ้า warm session ไม่ผ่าน ให้ลองยิง API ต่อได้เลย
        pass
    return session


@st.cache_data(ttl=60 * 60, show_spinner=False)
def load_set50_constituents() -> pd.DataFrame:
    return pd.read_csv(SET50_CSV)


def get_first_existing(dct, keys, default=None):
    for key in keys:
        if isinstance(dct, dict) and key in dct and dct[key] not in [None, ""]:
            return dct[key]
    return default


def parse_shareholder_json(symbol: str, company_row: dict, payload: dict, top_n: int) -> pd.DataFrame:
    major = payload.get("majorShareholders") or payload.get("major_shareholders") or []
    rows = []
    for item in major[:top_n]:
        rank = get_first_existing(item, ["sequence", "rank", "no", "order"])
        name = get_first_existing(item, ["name", "shareholderName", "shareholder_name"])
        shares = get_first_existing(item, ["numberOfShare", "number_of_share", "numberOfShares", "shares"])
        percent = get_first_existing(item, ["percentOfShare", "percent_of_share", "percent", "percentShare"])
        nationality = get_first_existing(item, ["nationality", "holderNationality"], "")
        is_nvdr = get_first_existing(item, ["isThaiNvdr", "is_thai_nvdr"], False)

        if not name:
            continue

        rows.append(
            {
                "symbol": symbol,
                "company_name": company_row["company_name"],
                "sector": company_row["sector"],
                "stakeholder_rank": int(rank) if normalize_number(rank) is not None else None,
                "stakeholder_name": str(name).strip(),
                "shares": normalize_number(shares),
                "percent_share": normalize_number(percent),
                "nationality": nationality,
                "is_thai_nvdr": bool(is_nvdr),
                "book_close_date": payload.get("bookCloseDate") or payload.get("book_close_date"),
                "ca_type": payload.get("caType") or payload.get("ca_type"),
                "total_shareholder": normalize_number(payload.get("totalShareholder") or payload.get("total_shareholder")),
                "percent_scriptless": normalize_number(payload.get("percentScriptless") or payload.get("percent_scriptless")),
                "free_float_percent": normalize_number(
                    (payload.get("freeFloat") or {}).get("percentFreeFloat")
                    if isinstance(payload.get("freeFloat"), dict)
                    else None
                ),
                "source_url": SHAREHOLDER_PAGE.format(symbol=symbol),
                "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return pd.DataFrame(rows)


def fetch_one_symbol(session: requests.Session, company_row: dict, top_n: int) -> tuple[pd.DataFrame, str | None]:
    symbol = str(company_row["symbol"]).upper().strip()
    page_url = SHAREHOLDER_PAGE.format(symbol=symbol)
    api_url = SHAREHOLDER_API.format(symbol=symbol)

    headers = {
        "Referer": page_url,
        "Accept": "application/json, text/plain, */*",
    }

    try:
        # เปิดหน้า public ก่อน เพื่อให้ session ได้ cookie/context ของเว็บ SET
        session.get(page_url, headers=headers, timeout=20)
        response = session.get(api_url, headers=headers, timeout=25)
        response.raise_for_status()
        payload = response.json()
        df = parse_shareholder_json(symbol, company_row, payload, top_n)
        if df.empty:
            return df, f"{symbol}: ไม่พบรายชื่อผู้ถือหุ้นใน response จาก SET"
        return df, None
    except json.JSONDecodeError:
        return pd.DataFrame(), f"{symbol}: SET ส่งข้อมูลกลับมาไม่ใช่ JSON"
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", "")
        return pd.DataFrame(), f"{symbol}: HTTP {status} จาก SET"
    except requests.RequestException as exc:
        return pd.DataFrame(), f"{symbol}: เชื่อมต่อ SET ไม่สำเร็จ ({exc.__class__.__name__})"
    except Exception as exc:
        return pd.DataFrame(), f"{symbol}: {exc.__class__.__name__}: {exc}"


@st.cache_data(ttl=60 * 60, show_spinner=False)
def fetch_shareholders_for_symbols(symbols: tuple[str, ...], top_n: int, delay_sec: float) -> tuple[pd.DataFrame, list[str]]:
    set50 = load_set50_constituents()
    selected = set50[set50["symbol"].isin(symbols)].copy()
    session = make_set_session()
    all_rows = []
    errors = []

    for _, row in selected.iterrows():
        df, error = fetch_one_symbol(session, row.to_dict(), top_n)
        if not df.empty:
            all_rows.append(df)
        if error:
            errors.append(error)
        time.sleep(delay_sec)

    if all_rows:
        result = pd.concat(all_rows, ignore_index=True)
    else:
        result = pd.DataFrame()
    return result, errors


def build_network_html(df: pd.DataFrame, physics: bool = True) -> str:
    net = Network(height="720px", width="100%", bgcolor="#FFFFFF", font_color="#222222", directed=False)
    net.barnes_hut(gravity=-18000, central_gravity=0.18, spring_length=160, spring_strength=0.03)
    net.toggle_physics(physics)

    # บริษัท
    company_df = df[["symbol", "company_name", "sector"]].drop_duplicates()
    for _, row in company_df.iterrows():
        symbol = row["symbol"]
        sector = row["sector"]
        company_name = row["company_name"]
        connected = len(df[df["symbol"] == symbol])
        net.add_node(
            f"company::{symbol}",
            label=symbol,
            title=f"{symbol}<br>{company_name}<br>Sector: {sector}",
            group="บริษัท SET50",
            color=SECTOR_COLOR.get(sector, COMPANY_COLOR_DEFAULT),
            size=18 + connected * 2,
            shape="dot",
        )

    # ผู้ถือหุ้น / stakeholder
    stakeholder_df = df.groupby("stakeholder_name", dropna=False).agg(
        total_percent=("percent_share", "sum"),
        connected_companies=("symbol", "nunique"),
    ).reset_index()
    for _, row in stakeholder_df.iterrows():
        name = row["stakeholder_name"]
        connected = int(row["connected_companies"])
        total_percent = row["total_percent"] if pd.notna(row["total_percent"]) else 0
        net.add_node(
            f"stakeholder::{name}",
            label=name[:34] + ("..." if len(name) > 34 else ""),
            title=f"{name}<br>เชื่อมกับบริษัท {connected} แห่ง<br>ผลรวม % หุ้นในกราฟ: {total_percent:.2f}%",
            group="ผู้ถือหุ้นใหญ่",
            color=STAKEHOLDER_COLOR,
            size=14 + min(connected, 10) * 2,
            shape="dot",
        )

    # edges
    for _, row in df.iterrows():
        symbol = row["symbol"]
        name = row["stakeholder_name"]
        percent = row["percent_share"] if pd.notna(row["percent_share"]) else 0
        shares = row["shares"] if pd.notna(row["shares"]) else 0
        rank = row["stakeholder_rank"] if pd.notna(row["stakeholder_rank"]) else "-"
        title = (
            f"{symbol} → {name}<br>อันดับผู้ถือหุ้น: {rank}<br>"
            f"จำนวนหุ้น: {shares:,.0f}<br>% หุ้น: {percent:.2f}%"
        )
        width = max(1, min(12, percent / 4 if percent else 1))
        net.add_edge(
            f"company::{symbol}",
            f"stakeholder::{name}",
            value=max(percent, 0.2),
            width=width,
            title=title,
            color=EDGE_COLOR,
        )

    net.set_options(
        """
        const options = {
          "nodes": {
            "borderWidth": 1,
            "font": {"size": 16, "face": "Tahoma"}
          },
          "edges": {
            "smooth": {"type": "continuous"},
            "font": {"size": 12, "face": "Tahoma"}
          },
          "interaction": {
            "hover": true,
            "tooltipDelay": 80,
            "navigationButtons": true,
            "keyboard": true
          },
          "physics": {
            "enabled": true,
            "stabilization": {"iterations": 200}
          }
        }
        """
    )

    html = net.generate_html(notebook=False)
    return html


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


set50 = load_set50_constituents()

st.title("📈 Social Network Visualization: SET50 กับผู้ถือหุ้นใหญ่ 5 อันดับแรก")
st.caption("เว็บนี้ดึงข้อมูลผู้ถือหุ้นจริงจากเว็บไซต์ตลาดหลักทรัพย์แห่งประเทศไทย (SET) ตอนรันแอป ไม่ใช้ข้อมูลจำลอง")

with st.expander("อ่านก่อนส่งงาน", expanded=True):
    st.markdown(
        f"""
        **การตีความโจทย์ในงานนี้**  
        - บริษัท: ใช้รายชื่อ **SET50 / SET50FF ช่วง 1 ม.ค. 2026 - 30 มิ.ย. 2026** จากเอกสาร SET  
        - Stakeholders 5 ราย: ใช้ **ผู้ถือหุ้นใหญ่ 5 อันดับแรกของแต่ละบริษัท** จากหน้า Shareholders ของ SET  
        - น้ำหนักเส้นในกราฟ: ใช้ **% การถือหุ้น** ซึ่งเป็นค่าจริงจาก SET  
        - แหล่งรายชื่อ SET50: [SET50/SET100 H1 2026 PDF]({SET50_SOURCE_PDF})  
        - หน้า SET50 constituents: [ตลาดหลักทรัพย์แห่งประเทศไทย]({SET_CONSTITUENTS_PAGE})  
        """
    )

with st.sidebar:
    st.header("⚙️ ตั้งค่า")
    top_n = st.slider("จำนวน stakeholder ต่อบริษัท", min_value=1, max_value=10, value=5, help="ตามโจทย์ให้ใช้ 5")
    sectors = sorted(set50["sector"].unique())
    selected_sectors = st.multiselect("เลือก Sector", sectors, default=sectors)
    sector_filtered = set50[set50["sector"].isin(selected_sectors)]
    selected_symbols = st.multiselect(
        "เลือกหุ้น SET50",
        sector_filtered["symbol"].tolist(),
        default=sector_filtered["symbol"].tolist(),
        help="ค่าเริ่มต้นคือครบ 50 บริษัท",
    )
    delay_sec = st.slider("หน่วงเวลาระหว่างเรียกข้อมูล SET (วินาที)", 0.05, 1.00, 0.15, 0.05)
    physics = st.checkbox("เปิด physics ในกราฟ", value=True)
    refresh = st.button("🔄 ดึงข้อมูลใหม่จาก SET", use_container_width=True)

if not selected_symbols:
    st.warning("กรุณาเลือกหุ้นอย่างน้อย 1 ตัว")
    st.stop()

if refresh:
    fetch_shareholders_for_symbols.clear()

with st.spinner("กำลังดึงข้อมูลผู้ถือหุ้นจริงจาก SET... อาจใช้เวลาสักครู่ถ้าเลือกครบ 50 บริษัท"):
    edges_df, errors = fetch_shareholders_for_symbols(tuple(selected_symbols), top_n, delay_sec)

if edges_df.empty:
    st.error("ยังดึงข้อมูลจาก SET ไม่สำเร็จ จึงไม่แสดงกราฟเพื่อหลีกเลี่ยงการใช้ข้อมูลจำลอง")
    st.markdown(
        "ลองกด **ดึงข้อมูลใหม่จาก SET** อีกครั้ง หรือเลือกจำนวนบริษัทให้น้อยลงก่อน หาก SET จำกัดการเรียกข้อมูลชั่วคราว"
    )
    if errors:
        with st.expander("รายละเอียด error"):
            st.write(errors)
    st.stop()

# เรียงและทำความสะอาด
edges_df = edges_df.sort_values(["symbol", "stakeholder_rank"], na_position="last").reset_index(drop=True)
filtered_companies = edges_df["symbol"].nunique()
unique_stakeholders = edges_df["stakeholder_name"].nunique()
edge_count = len(edges_df)
latest_fetch = edges_df["fetched_at"].max()

m1, m2, m3, m4 = st.columns(4)
m1.metric("บริษัทที่ดึงสำเร็จ", f"{filtered_companies} บริษัท")
m2.metric("Stakeholder ไม่ซ้ำ", f"{unique_stakeholders} ราย")
m3.metric("ความสัมพันธ์ในกราฟ", f"{edge_count} เส้น")
m4.metric("ดึงข้อมูลล่าสุด", latest_fetch)

if errors:
    st.warning(f"มีบางบริษัทดึงข้อมูลไม่สำเร็จ {len(errors)} รายการ ดูรายละเอียดด้านล่าง")
    with st.expander("รายละเอียดบริษัทที่ดึงข้อมูลไม่สำเร็จ"):
        for err in errors:
            st.write("-", err)

st.subheader("🌐 กราฟเครือข่ายบริษัท SET50 ↔ ผู้ถือหุ้นใหญ่")
st.caption("โหนดสีตาม sector คือบริษัท SET50, โหนดสีเหลืองคือผู้ถือหุ้นใหญ่/Stakeholder, ความหนาเส้นสะท้อน % การถือหุ้น")
html = build_network_html(edges_df, physics=physics)
components.html(html, height=760, scrolling=False)

st.subheader("📊 สรุปเชิง Network")
left, right = st.columns(2)
with left:
    # ใช้ชื่อคอลัมน์ภาษาอังกฤษภายในก่อน แล้วค่อย rename เป็นภาษาไทย
    # เพื่อเลี่ยงปัญหา Unicode normalization ของตัวอักษรไทยใน Python keyword
    stakeholder_summary = (
        edges_df.groupby("stakeholder_name")
        .agg(
            connected_companies=("symbol", "nunique"),
            total_percent_share=("percent_share", "sum"),
        )
        .sort_values(["connected_companies", "total_percent_share"], ascending=False)
        .reset_index()
        .rename(
            columns={
                "stakeholder_name": "ชื่อ Stakeholder",
                "connected_companies": "จำนวนบริษัทที่เกี่ยวข้อง",
                "total_percent_share": "ผลรวมเปอร์เซ็นต์หุ้นในกราฟ",
            }
        )
    )
    st.markdown("**Stakeholder ที่เชื่อมกับหลายบริษัทที่สุด**")
    st.dataframe(stakeholder_summary.head(15), use_container_width=True, hide_index=True)

with right:
    # ใช้ชื่อคอลัมน์ภาษาอังกฤษภายในก่อน แล้วค่อย rename เป็นภาษาไทย
    sector_summary = (
        edges_df.groupby("sector")
        .agg(
            company_count=("symbol", "nunique"),
            relationship_count=("stakeholder_name", "count"),
            unique_stakeholder_count=("stakeholder_name", "nunique"),
            average_percent_share=("percent_share", "mean"),
        )
        .sort_values("company_count", ascending=False)
        .reset_index()
        .rename(
            columns={
                "sector": "Sector",
                "company_count": "จำนวนบริษัท",
                "relationship_count": "จำนวนความสัมพันธ์",
                "unique_stakeholder_count": "จำนวน Stakeholder ไม่ซ้ำ",
                "average_percent_share": "ค่าเฉลี่ยเปอร์เซ็นต์หุ้น",
            }
        )
    )
    st.markdown("**สรุปตาม Sector**")
    st.dataframe(sector_summary, use_container_width=True, hide_index=True)

st.subheader("🧾 ตารางข้อมูลจริงที่ใช้สร้างกราฟ")
show_cols = [
    "symbol",
    "company_name",
    "sector",
    "stakeholder_rank",
    "stakeholder_name",
    "shares",
    "percent_share",
    "book_close_date",
    "source_url",
]
st.dataframe(edges_df[show_cols], use_container_width=True, hide_index=True)

st.download_button(
    "⬇️ ดาวน์โหลดข้อมูลความสัมพันธ์เป็น CSV",
    data=to_csv_bytes(edges_df),
    file_name="set50_real_shareholder_network_from_set.csv",
    mime="text/csv",
)

with st.expander("ตรวจสอบ Source URL ของแต่ละบริษัท"):
    source_df = edges_df[["symbol", "source_url"]].drop_duplicates().sort_values("symbol")
    st.dataframe(source_df, use_container_width=True, hide_index=True)

st.markdown(
    """
    ---
    **หมายเหตุ:** ถ้า SET จำกัดการเรียกข้อมูลชั่วคราว แอปจะไม่สร้างข้อมูลปลอมแทน แต่จะแสดง error เพื่อให้ตรวจสอบได้ตรงไปตรงมา
    """
)
