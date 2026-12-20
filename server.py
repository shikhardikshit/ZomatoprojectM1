"""ASGI entrypoint for Vercel. Local development still uses `streamlit run`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))  # Use this copy, so settings find data/ beside it

import streamlit as st

app = st.App(ROOT / "app" / "streamlit_app.py")
