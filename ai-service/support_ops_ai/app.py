"""Streamlit app entry point."""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.dashboard import render_dashboard

if __name__ == "__main__":
    render_dashboard()
