"""Tests for the small, framework-independent parts of app.py.

app.py is a Streamlit script: importing it executes page-config, CSS and DB
bootstrap at module scope, and every screen is a function that calls the
Streamlit API. To exercise the module without a running Streamlit server we
install a stub `streamlit` module before import and skip the DB bootstrap.
Only genuinely unit-testable logic (the base64 helper and the role/sort label
maps) is asserted here.
"""
import base64
import importlib
import sys
import types

import pytest


class _SessionState(dict):
    """Mimics Streamlit's session_state: dict + attribute access."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __setattr__(self, name, value):
        self[name] = value


def _make_streamlit_stub():
    st = types.ModuleType("streamlit")
    st.session_state = _SessionState()

    def _noop(*args, **kwargs):
        return None

    # Any attribute access returns a no-op callable.
    st.__getattr__ = lambda name: _noop  # type: ignore[attr-defined]
    st.set_page_config = _noop
    st.markdown = _noop
    return st


@pytest.fixture
def app_module(monkeypatch):
    stub = _make_streamlit_stub()
    monkeypatch.setitem(sys.modules, "streamlit", stub)
    # Skip the "create DB if missing" bootstrap during import.
    monkeypatch.setattr("os.path.exists", lambda path: True)
    sys.modules.pop("app", None)
    module = importlib.import_module("app")
    yield module
    sys.modules.pop("app", None)


class TestB64:
    def test_encodes_existing_file(self, app_module, tmp_path, monkeypatch):
        f = tmp_path / "icon.png"
        f.write_bytes(b"\x89PNG-data")
        # Undo the blanket exists=True so the real file check runs.
        monkeypatch.undo()
        stub = _make_streamlit_stub()
        monkeypatch.setitem(sys.modules, "streamlit", stub)
        assert app_module._b64(str(f)) == base64.b64encode(b"\x89PNG-data").decode()

    def test_missing_file_returns_empty_string(self, app_module, monkeypatch):
        monkeypatch.undo()
        stub = _make_streamlit_stub()
        monkeypatch.setitem(sys.modules, "streamlit", stub)
        assert app_module._b64("/no/such/file/here.png") == ""


class TestLabelMaps:
    def test_roles_map(self, app_module):
        assert app_module.ROLES["admin"] == "Администратор"
        assert set(app_module.ROLES) == {"admin", "manager", "client", "guest"}

    def test_sort_labels_map(self, app_module):
        assert set(app_module.SORT_LABELS) == {"price", "name", "stock", "discount"}
        assert app_module.SORT_LABELS["price"] == "Цена"
