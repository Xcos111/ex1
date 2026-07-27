"""Общие UI-утилиты Streamlit (заголовки, навигация, кнопки)."""
import base64
import os

import streamlit as st

from database import delete_row

PURPLE = '#4B0082'


def b64_file(path):
    if os.path.exists(path):
        with open(path, 'rb') as f:
            return base64.b64encode(f.read()).decode()
    return ''


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def heading(text, level=2):
    html(f'<h{level} style="color:{PURPLE}">{text}</h{level}>')


def counter(text):
    html(f'<p style="color:{PURPLE};font-weight:bold;">{text}</p>')


def nav(page):
    st.session_state.page = page
    st.rerun()


def form_title(row, entity):
    heading(f'{"Редактирование" if row else "Добавление"} {entity}', level=3)


def field(row, key, default=''):
    """Значение поля существующей записи либо значение по умолчанию."""
    return row[key] if row and row[key] is not None else default


def option_index(options, row, key):
    """Индекс текущего значения записи в списке опций (0, если его нет)."""
    value = str(field(row, key, '')).strip()
    return options.index(value) if value in options else 0


def edit_delete_buttons(row_id, table, state_key, edit_page, key_prefix):
    """Пара кнопок «Редактировать»/«Удалить» для карточки записи."""
    c1, c2 = st.columns(2)
    with c1:
        if st.button('Редактировать', key=f'e{key_prefix}{row_id}'):
            st.session_state[state_key] = row_id
            nav(edit_page)
    with c2:
        if st.button('Удалить', key=f'd{key_prefix}{row_id}'):
            delete_row(table, row_id)
            st.rerun()


def save_cancel_buttons(on_save, page, key_prefix):
    """Пара кнопок «Сохранить»/«Отмена»; после любого действия переход на page."""
    c1, c2 = st.columns(2)
    with c1:
        if st.button('Сохранить', key=f's{key_prefix}'):
            on_save()
            nav(page)
    with c2:
        if st.button('Отмена', key=f'c{key_prefix}'):
            nav(page)
