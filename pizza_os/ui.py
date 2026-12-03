import streamlit as st
from html import escape


def inject_branding_css():
    st.markdown(
        """
        <style>
        :root { --pizza-red:#C52D26; --pizza-yellow:#F6C453; }
        .stApp { background:#F7F8FA; color:#20252B; }
        [data-testid="stSidebar"] { background:#FFFFFF; border-right:1px solid #E4E7EB; }
        [data-testid="stMainBlockContainer"], .block-container { padding-top:4.5rem; max-width:1440px; }
        h1,h2,h3,h4 { letter-spacing:-.035em; color:#20252B; }
        [data-testid="stMetric"] { background:white; border:1px solid #E3E6EA; border-radius:12px; padding:18px; box-shadow:0 2px 5px #20252B08; }
        [data-testid="stMetricLabel"] { color:#606975; }
        [data-testid="stMetricValue"] { font-weight:650; letter-spacing:-.04em; }
        [data-testid="stSidebar"] [role="radiogroup"] { gap:5px; }
        [data-testid="stSidebar"] [role="radiogroup"] label { padding:10px 12px; border-radius:8px; width:100%; }
        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background:#FFF0E9; color:#A5251F; font-weight:650; }
        [data-testid="stSidebar"] [role="radiogroup"] label:hover { background:#F4F5F6; }
        [data-testid="stSidebar"] .stButton button { justify-content:flex-start; padding:7px 12px; min-height:36px; text-align:left; border:1px solid transparent; background:transparent; color:#343B45; box-shadow:none; }
        [data-testid="stSidebar"] .stButton button p { text-align:left; }
        [data-testid="stSidebar"] .stButton button[kind="primary"] { background:#FFF0E9; color:#A5251F; font-weight:700; border-color:#F7DAD3; border-left:3px solid #C52D26; }
        [data-testid="stSidebar"] .stButton button:hover { background:#F4F5F6; }
        .stButton button, .stDownloadButton button, [data-testid="stFormSubmitButton"] button { border-radius:8px; font-weight:600; }
        .stTabs [data-baseweb="tab-list"] { gap:24px; border-bottom:1px solid #E4E7EB; }
        .stTabs [data-baseweb="tab"] { padding:12px 2px; font-weight:600; }
        [data-testid="stDataFrame"] { border-radius:9px; overflow:hidden; }
        [data-testid="stExpander"] { background:white; border-radius:10px; }
        .pizza-hero { border-bottom:1px solid #E4E7EB; padding:4px 0 22px; margin-bottom:18px; }
        .pizza-small { color:#626B76; font-size:.95rem; line-height:1.5; }
        .pizza-kicker { color:#A5251F; font-weight:700; font-size:.73rem; letter-spacing:.09em; text-transform:uppercase; margin-bottom:8px; }
        .pizza-sidebar-brand { padding:8px 0 24px; }
        .pizza-card { background:white; border:1px solid #E4E7EB; border-radius:12px; padding:18px; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _logo_svg():
    return """
    <svg width="210" height="64" viewBox="0 0 220 64" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="1" y="1" width="218" height="62" rx="20" fill="#FFFFFF" stroke="#FFFFFF"/>
      <g transform="translate(14,10)">
        <path d="M16 2C27.5 2 38.2 7.6 44 16.8C33.8 23.3 24.1 30.6 15.1 38.7C10.2 27.9 7.7 16.2 8 4.4C10.6 2.8 13.3 2 16 2Z" fill="#F4A261"/>
        <path d="M16.5 3.5C26.5 3.5 35.8 8.1 41.3 15.8C32.4 21.6 23.9 27.8 16 34.7C11.9 25.3 9.8 15.1 10 4.8C12.1 4 14.2 3.5 16.5 3.5Z" fill="#FCBF49"/>
        <circle cx="27.5" cy="15.5" r="3.5" fill="#D62828"/>
        <circle cx="20.5" cy="22.5" r="3.2" fill="#D62828"/>
        <circle cx="32.5" cy="24.5" r="3.1" fill="#D62828"/>
        <circle cx="18" cy="11" r="2.6" fill="#D62828"/>
        <path d="M9.5 4.8C18.8 7.5 29 7.5 41.3 15.8" stroke="#FDEFD4" stroke-width="2" stroke-linecap="round"/>
      </g>
      <text x="72" y="29" font-family="Arial, Helvetica, sans-serif" font-size="26" font-weight="700" fill="#D62828">PizzaOS</text>
      <text x="72" y="47" font-family="Arial, Helvetica, sans-serif" font-size="11.5" fill="#7B5B46">Restaurant operations</text>
    </svg>
    """


def render_sidebar_brand():
    st.sidebar.markdown('<div class="pizza-sidebar-brand">'+_logo_svg()+'</div>', unsafe_allow_html=True)


def render_page_hero(title: str, subtitle: str, tag: str | None = None):
    st.title(title, anchor=False)
    st.caption(subtitle)
    st.divider()


def render_section_card(title: str, subtitle: str | None = None):
    subtitle_html = f'<div class="pizza-small">{subtitle}</div>' if subtitle else ''
    st.markdown(f'<div class="pizza-card"><h3 style="margin:0 0 4px 0;">{title}</h3>{subtitle_html}</div>', unsafe_allow_html=True)
