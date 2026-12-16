"""Smoke and interaction tests for Streamlit (no network/browser needed)."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]


def assert_ok(app):
    assert not list(app.exception), list(app.exception)
    assert not list(app.error), list(app.error)


def test_navigation_and_window_controls():
    app=AppTest.from_file(str(ROOT/"app/streamlit_app.py"),default_timeout=90).run()
    assert_ok(app)
    assert any(m.value=="2,036" for m in app.metric)
    for page in ("Data explorer","Volatility arena","Methodology","Return arena"):
        app.sidebar.radio[0].set_value(page).run()
        assert_ok(app)
    assert any(m.value=="611" for m in app.metric)
    app.sidebar.slider[0].set_value(250).run()
    assert_ok(app)
    assert any(m.value=="250" for m in app.metric)
    app.sidebar.select_slider[0].set_value(5).run()
    assert_ok(app)
    assert app.sidebar.slider[0].value==254
    assert any(m.label=="Aligned pairs" and m.value=="250" for m in app.metric)
    app.sidebar.slider[0].set_value(500).run()
    assert_ok(app)
    assert any(m.label=="Aligned pairs" and m.value=="496" for m in app.metric)
