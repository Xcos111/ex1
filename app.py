import streamlit as st
import os
from database import (DB as DB_PATH, get_row, import_data, init_db, query_all, query_df, query_one,
                      save_row)
from ui import (b64_file, counter, edit_delete_buttons, field, form_title, heading, html, nav,
                option_index, save_cancel_buttons)

BASE = os.path.dirname(__file__)

PRODUCT_COLUMNS = ('article', 'name', 'unit', 'price', 'supplier', 'manufacturer', 'category',
                   'discount', 'stock', 'description', 'photo')
ORDER_COLUMNS = ('order_number', 'order_articles', 'order_date', 'delivery_date',
                 'pickup_point_id', 'client_name', 'pickup_code', 'status')

ROLES = {'admin': 'Администратор', 'manager': 'Менеджер', 'client': 'Авторизированный клиент', 'guest': 'Гость'}
SORT_LABELS = {'price': 'Цена', 'name': 'Название', 'stock': 'Остаток', 'discount': 'Скидка'}

st.set_page_config(page_title='ВелосипедДрайв', layout='wide')

# Инициализация БД
if not os.path.exists(DB_PATH):
    conn = init_db()
    import_data(conn)
    conn.close()

st.markdown("""<style>
* { font-family: Arial, sans-serif !important; }
.stApp { background: #FFFFFF; }
.hdr { background:#6A5ACD; padding:15px 25px; border-radius:10px; margin-bottom:20px; display:flex; align-items:center; gap:15px; }
.hdr img { height:60px; } .hdr h1 { color:#FFFFFF; margin:0; font-size:28px; }
.card, .card-d, .ocard { border:2px solid #6A5ACD; border-radius:10px; padding:12px; margin-bottom:12px; }
.card, .ocard { background:#FFF; } .card-d { background:#483D8B; color:#FFF; }
.stButton>button { background:#4B0082; color:#fff; border:none; border-radius:8px; }
.stButton>button:hover { background:#6A5ACD; color:#fff; }
div[data-testid="stSidebar"] { background:#6A5ACD; }
</style>""", unsafe_allow_html=True)

# Session state
if 'user' not in st.session_state:
    st.session_state.user = None
if 'page' not in st.session_state:
    st.session_state.page = 'products'


def _header():
    icon = b64_file(os.path.join(BASE, "icon.png"))
    html(f'<div class="hdr"><img src="data:image/png;base64,{icon}"/><h1>ВелосипедДрайв</h1></div>')


def login_screen():
    _header()
    html('<h2 style="color:#4B0082;text-align:center;">Вход в систему</h2>')
    t1, t2 = st.tabs(['Авторизация', 'Гостевой вход'])

    with t1:
        login = st.text_input('Логин (email)')
        pwd = st.text_input('Пароль', type='password')
        if st.button('Войти'):
            result = query_one('SELECT * FROM users WHERE login=? AND password=?', (login, pwd))
            if result:
                st.session_state.user = dict(result)
                st.rerun()
            else:
                st.error('Неверный логин или пароль')

    with t2:
        st.info('Гостевой режим: только просмотр товаров')
        if st.button('Войти как гость'):
            st.session_state.user = {'full_name': 'Гость', 'role': 'guest', 'id': None}
            st.rerun()


def show_products(search=False, sort=False, filt=False, edit=False):
    df = query_df('SELECT * FROM products')

    if df.empty:
        st.warning('Нет товаров')
        return

    # Поиск
    if search:
        query = st.text_input('Поиск')
        if query:
            df = df[df.apply(lambda row: query.lower() in str(row).lower(), axis=1)]

    # Фильтры и сортировка
    col_filter, col_sort = st.columns(2)

    if filt:
        with col_filter:
            cats = ['Все'] + sorted(df['category'].dropna().unique().tolist())
            cat = st.selectbox('Категория', cats)
            if cat != 'Все':
                df = df[df['category'] == cat]

            mans = ['Все'] + sorted(df['manufacturer'].dropna().unique().tolist())
            man = st.selectbox('Производитель', mans)
            if man != 'Все':
                df = df[df['manufacturer'] == man]

    if sort:
        with col_sort:
            sort_col = st.selectbox('Сортировка', list(SORT_LABELS.keys()), format_func=lambda x: SORT_LABELS[x])
            asc = st.radio('Порядок', ['По возрастанию', 'По убыванию'], horizontal=True) == 'По возрастанию'
            df = df.sort_values(sort_col, ascending=asc)

    counter(f'Найдено: {len(df)}')

    # Карточки товаров
    for _, r in df.iterrows():
        disc = float(r['discount'] or 0)
        disc_price = r['price'] * (1 - disc / 100) if disc > 0 else r['price']
        card_class = "card-d" if disc > 15 else "card"

        html(f'<div class="{card_class}">')
        c1, c2, c3 = st.columns([1, 3, 1])

        # Фото
        with c1:
            img_path = os.path.join(BASE, str(r['photo'])) if r['photo'] else os.path.join(BASE, 'picture.png')
            st.image(img_path, use_container_width=True)

        # Информация
        with c2:
            desc = str(r['description'])[:150] + '...' if r['description'] and len(str(r['description'])) > 150 else r['description']
            html(f"<b style='color:#4B0082'>{r['name']}</b><br><b>Артикул:</b> {r['article']}<br><b>Поставщик:</b> {r['supplier']}<br><b>Производитель:</b> {r['manufacturer']}<br><b>Категория:</b> {r['category']}<br><b>Описание:</b> {desc}<br><b>Склад:</b> {r['stock']} {r['unit']}")

        # Цена
        with c3:
            if disc > 0:
                html(f"<div style='text-align:center'><s style='color:red'>{int(r['price'])} р.</s><br><b style='color:#000;font-size:20px'>{int(disc_price)} р.</b><br><span style='background:#4B0082;color:#fff;padding:2px 8px;border-radius:5px'>-{int(disc)}%</span></div>")
            else:
                html(f"<div style='text-align:center'><b style='color:#4B0082;font-size:20px'>{int(r['price'])} р.</b></div>")

        html('</div>')

        # Кнопки для админа
        if edit:
            edit_delete_buttons(r['id'], 'products', 'edit_product_id', 'edit_product', 'p')


def product_form(prod=None):
    form_title(prod, 'товара')

    article = st.text_input('Артикул', value=field(prod, 'article'))
    name = st.text_input('Наименование', value=field(prod, 'name'))
    unit = st.text_input('Ед. изм.', value=field(prod, 'unit', 'шт.'))
    price = st.number_input('Цена', value=float(field(prod, 'price', 0)), min_value=0.0, step=1.0)
    supplier = st.text_input('Поставщик', value=field(prod, 'supplier'))
    manufacturer = st.text_input('Производитель', value=field(prod, 'manufacturer'))

    cats = [r[0] for r in query_all('SELECT DISTINCT category FROM products WHERE category!=""')]

    category = st.selectbox('Категория', cats + ['Другая...'], index=option_index(cats, prod, 'category'))
    if category == 'Другая...':
        category = st.text_input('Новая категория')

    discount = st.number_input('Скидка %', value=float(field(prod, 'discount', 0)), min_value=0.0, max_value=100.0, step=1.0)
    stock = st.number_input('Склад', value=int(field(prod, 'stock', 0)), min_value=0, step=1)
    description = st.text_area('Описание', value=field(prod, 'description'))
    photo = st.text_input('Фото', value=field(prod, 'photo'))

    def save():
        vals = (article, name, unit, price, supplier, manufacturer, category, discount, stock, description, photo)
        save_row('products', PRODUCT_COLUMNS, vals, prod['id'] if prod else None)

    save_cancel_buttons(save, 'products', 'p')


def show_orders(edit=False):
    df = query_df("SELECT o.*, p.address as pa FROM orders o LEFT JOIN pickup_points p ON o.pickup_point_id=p.id")

    if df.empty:
        st.warning('Нет заказов')
        return

    counter(f'Заказов: {len(df)}')

    for _, r in df.iterrows():
        status_color = '#28a745' if r['status'] and 'Завершен' in str(r['status']) else '#ffc107'
        html('<div class="ocard">')

        c1, c2 = st.columns([3, 1])
        with c1:
            addr = r['pa'] or r['pickup_point_id']
            html(f"<b style='color:#4B0082'>Заказ №{r['order_number']}</b><br><b>Артикулы:</b> {r['order_articles']}<br><b>Дата:</b> {r['order_date']}<br><b>Доставка:</b> {r['delivery_date']}<br><b>Пункт:</b> {addr}<br><b>Клиент:</b> {r['client_name']}<br><b>Код:</b> {r['pickup_code']}")
        with c2:
            html(f"<div style='text-align:center;padding:15px'><span style='background:{status_color};color:#fff;padding:5px 15px;border-radius:8px;font-weight:bold'>{r['status']}</span></div>")

        html('</div>')

        if edit:
            edit_delete_buttons(r['id'], 'orders', 'edit_order_id', 'edit_order', 'o')


def order_form(ord=None):
    form_title(ord, 'заказа')

    pps = query_all('SELECT id, address FROM pickup_points')
    clients = query_all("SELECT DISTINCT full_name FROM users WHERE role='client'")

    order_num = st.number_input('Номер', value=int(ord['order_number']) if ord else 1, min_value=1, step=1)
    articles = st.text_input('Артикулы', value=ord['order_articles'] if ord else '')
    order_date = st.date_input('Дата заказа')
    delivery_date = st.date_input('Дата доставки')

    pp_opts = {f"{p['id']}: {p['address']}": p['id'] for p in pps}
    pp_id = pp_opts[st.selectbox('Пункт выдачи', list(pp_opts.keys()))]

    cl_opts = [c['full_name'] for c in clients]
    client = st.selectbox('Клиент', cl_opts, index=option_index(cl_opts, ord, 'client_name'))

    code = st.number_input('Код', value=int(ord['pickup_code']) if ord else 900, min_value=1, step=1)

    statuses = ['Новый', 'Завершен']
    status = st.selectbox('Статус', statuses, index=option_index(statuses, ord, 'status'))

    def save():
        vals = (order_num, articles, str(order_date), str(delivery_date), pp_id, client, code, status)
        save_row('orders', ORDER_COLUMNS, vals, ord['id'] if ord else None)

    save_cancel_buttons(save, 'orders', 'o')


def main():
    user = st.session_state.user
    if not user:
        login_screen()
        return

    role = user['role']
    _header()

    # Sidebar
    with st.sidebar:
        html(f"<div style='padding:10px;color:#FFF'><b>{user['full_name']}</b><br><i>Роль: {ROLES.get(role, role)}</i></div>")
        st.markdown('---')

        if st.button('Товары', key='np', use_container_width=True):
            nav('products')

        if role in ('manager', 'admin'):
            if st.button('Заказы', key='no', use_container_width=True):
                nav('orders')

        if role == 'admin':
            if st.button('+ Товар', key='nap', use_container_width=True):
                nav('add_product')
            if st.button('+ Заказ', key='nao', use_container_width=True):
                nav('add_order')

        st.markdown('---')
        if st.button('Выйти', key='lo', use_container_width=True):
            st.session_state.user = None
            st.session_state.page = 'products'
            st.rerun()

    # Страницы
    page = st.session_state.page
    is_adv = role in ('manager', 'admin')

    if page == 'products':
        heading('Каталог товаров')
        show_products(search=is_adv, sort=is_adv, filt=is_adv, edit=(role == 'admin'))

    elif page == 'orders' and is_adv:
        heading('Заказы')
        show_orders(edit=(role == 'admin'))

    elif page == 'add_product' and role == 'admin':
        product_form()

    elif page == 'edit_product' and role == 'admin':
        prod = get_row('products', st.session_state.get('edit_product_id'))
        if prod:
            product_form(dict(prod))

    elif page == 'add_order' and role == 'admin':
        order_form()

    elif page == 'edit_order' and role == 'admin':
        ord = get_row('orders', st.session_state.get('edit_order_id'))
        if ord:
            order_form(dict(ord))

    else:
        nav('products')


if __name__ == '__main__':
    main()
