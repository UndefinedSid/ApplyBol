import os
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="ApplyBol Telemetry & Eval Dashboard", layout="wide")

st.title("ApplyBol — AI/ML & DevOps Telemetry Dashboard")
st.caption("Live Voice Onboarding Latency, Stage-1 ML vs Stage-2 LLM Routing, and Portal Benchmark")

default_db = os.getenv("DATABASE_URL", "sqlite:///../backend/applybol.db")
db_url = st.sidebar.text_input("Database URL", value=default_db)

engine = create_engine(db_url, pool_pre_ping=True)


def load_table(table_name: str) -> pd.DataFrame:
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(f"SELECT * FROM {table_name} ORDER BY created_at DESC LIMIT 200"), conn)
    except Exception:
        return pd.DataFrame()


onboard_df = load_table("voice_onboarding_logs")
mapping_df = load_table("form_mapping_logs")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Voice Onboard Runs", len(onboard_df))
col2.metric(
    "Avg ASR Latency (ms)",
    f"{onboard_df['asr_latency_ms'].mean():.1f}" if not onboard_df.empty else "0.0",
)
col3.metric("Form Mapping Runs", len(mapping_df))
col4.metric(
    "Avg Mapping Latency (ms)",
    f"{mapping_df['mapping_latency_ms'].mean():.1f}" if not mapping_df.empty else "0.0",
)

st.divider()

left, right = st.columns(2)
with left:
    st.subheader("Stage-1 ML vs Stage-2 LLM Field Routing")
    if not mapping_df.empty:
        totals = pd.DataFrame(
            {
                "Stage": ["Stage 1 (TF-IDF ML)", "Stage 2 (LLM Tailored)"],
                "Fields Mapped": [
                    int(mapping_df["ml_mapped_count"].sum()),
                    int(mapping_df["llm_mapped_count"].sum()),
                ],
            }
        ).set_index("Stage")
        st.bar_chart(totals)
        st.dataframe(mapping_df, use_container_width=True)
    else:
        st.info("No form mapping telemetry yet. Run `/api/v1/form/map` or `pytest` to populate logs.")

with right:
    st.subheader("Voice Onboarding Latency Logs")
    if not onboard_df.empty:
        st.line_chart(onboard_df[["asr_latency_ms", "extraction_latency_ms"]])
        st.dataframe(onboard_df, use_container_width=True)
    else:
        st.info("No voice onboarding telemetry yet. Run `/api/v1/onboard/voice` to populate logs.")
