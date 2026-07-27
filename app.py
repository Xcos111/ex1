import streamlit as st
import os
import pandas as pd
import base64
from html import escape
from database import get_db, init_db, import_data
from security import hash_password, is_hashed, verify_password

BASE = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE, 'velosipeddrive.db')

DELETABLE_TABLES = {'products', 'orders'}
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


def _b64(path):
    if os.path.exists(path):
        with open(path, 'rb') as f:
            return base64.b64encode(f.read()).decode()
    return ''


def _header():
    icon = _b64(os.path.join(BASE, "icon.png"))
    st.markdown(f'<div class="hdr"><img src="data:image/png;base64,{icon}"/><h1>ВелосипедДрайв</h1></div>', unsafe_allow_html=True)


def _nav(page):
    st.session_state.page = page
    st.rerun()


def _esc(value):
    return escape(str(value)) if value is not None else ''


def _del(table, id):
    if table not in DELETABLE_TABLES:
        raise ValueError(f'Unknown table: {table}')
    conn = get_db()
    conn.execute(f'DELETE FROM {table} WHERE id=?', (id,))
    conn.commit()
    conn.close()
    st.rerun()


def login_screen():
    _header()
    st.markdown('<h2 style="color:#4B0082;text-align:center;">Вход в систему</h2>', unsafe_allow_html=True)
    t1, t2 = st.tabs(['Авторизация', 'Гостевой вход'])

    with t1:
        login = st.text_input('Логин (email)')
        pwd = st.text_input('Пароль', type='password')
        if st.button('Войти'):
            conn = get_db()
            result = conn.execute('SELECT * FROM users WHERE login=?', (login,)).fetchone()
            if result and verify_password(pwd, result['password']):
                if not is_hashed(result['password']):
                    conn.execute('UPDATE users SET password=? WHERE id=?', (hash_password(pwd), result['id']))
                    conn.commit()
                user = dict(result)
                user.pop('password', None)
                conn.close()
                st.session_state.user = user
                st.rerun()
            else:
                conn.close()
                st.error('Неверный логин или пароль')

    with t2:
        st.info('Гостевой режим: только просмотр товаров')
        if st.button('Войти как гость'):
            st.session_state.user = {'full_name': 'Гость', 'role': 'guest', 'id': None}
            st.rerun()


def show_products(search=False, sort=False, filt=False, edit=False):
    conn = get_db()
    df = pd.read_sql_query('SELECT * FROM products', conn)
    conn.close()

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

    st.markdown(f'<p style="color:#4B0082;font-weight:bold;">Найдено: {len(df)}</p>', unsafe_allow_html=True)

    # Карточки товаров
    for _, r in df.iterrows():
        disc = float(r['discount'] or 0)
        disc_price = r['price'] * (1 - disc / 100) if disc > 0 else r['price']
        card_class = "card-d" if disc > 15 else "card"

        st.markdown(f'<div class="{card_class}">', unsafe_allow_html=True)
        c1, c2, c3 = st.columns([1, 3, 1])

        # Фото
        with c1:
            img_path = os.path.join(BASE, os.path.basename(str(r['photo']))) if r['photo'] else os.path.join(BASE, 'picture.png')
            st.image(img_path, use_container_width=True)

        # Информация
        with c2:
            desc = str(r['description'])[:150] + '...' if r['description'] and len(str(r['description'])) > 150 else r['description']
            st.markdown(f"<b style='color:#4B0082'>{_esc(r['name'])}</b><br><b>Артикул:</b> {_esc(r['article'])}<br><b>Поставщик:</b> {_esc(r['supplier'])}<br><b>Производитель:</b> {_esc(r['manufacturer'])}<br><b>Категория:</b> {_esc(r['category'])}<br><b>Описание:</b> {_esc(desc)}<br><b>Склад:</b> {_esc(r['stock'])} {_esc(r['unit'])}", unsafe_allow_html=True)

        # Цена
        with c3:
            if disc > 0:
                st.markdown(f"<div style='text-align:center'><s style='color:red'>{int(r['price'])} р.</s><br><b style='color:#000;font-size:20px'>{int(disc_price)} р.</b><br><span style='background:#4B0082;color:#fff;padding:2px 8px;border-radius:5px'>-{int(disc)}%</span></div>", unsafe_allow_html=True)
            else:
                st.markdown(f"<div style='text-align:center'><b style='color:#4B0082;font-size:20px'>{int(r['price'])} р.</b></div>", unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        # Кнопки для админа
        if edit:
            e1, e2 = st.columns(2)
            with e1:
                if st.button('Редактировать', key=f'ep{r["id"]}'):
                    st.session_state['edit_product_id'] = r['id']
                    _nav('edit_product')
            with e2:
                if st.button('Удалить', key=f'dp{r["id"]}'):
                    _del('products', r['id'])


def product_form(prod=None):
    title = "Редактирование" if prod else "Добавление"
    st.markdown(f'<h3 style="color:#4B0082">{title} товара</h3>', unsafe_allow_html=True)

    def val(key, default=''):
        return prod[key] if prod and prod[key] is not None else default

    article = st.text_input('Артикул', value=val('article'))
    name = st.text_input('Наименование', value=val('name'))
    unit = st.text_input('Ед. изм.', value=val('unit', 'шт.'))
    price = st.number_input('Цена', value=float(val('price', 0)), min_value=0.0, step=1.0)
    supplier = st.text_input('Поставщик', value=val('supplier'))
    manufacturer = st.text_input('Производитель', value=val('manufacturer'))

    conn = get_db()
    cats = [r[0] for r in conn.execute('SELECT DISTINCT category FROM products WHERE category!=""').fetchall()]
    conn.close()

    cat_opts = cats + ['Другая...']
    cat_idx = cats.index(prod['category']) if prod and prod['category'] in cats else 0
    category = st.selectbox('Категория', cat_opts, index=cat_idx)
    if category == 'Другая...':
        category = st.text_input('Новая категория')

    discount = st.number_input('Скидка %', value=float(val('discount', 0)), min_value=0.0, max_value=100.0, step=1.0)
    stock = st.number_input('Склад', value=int(val('stock', 0)), min_value=0, step=1)
    description = st.text_area('Описание', value=val('description'))
    photo = st.text_input('Фото', value=val('photo'))

    b1, b2 = st.columns(2)
    with b1:
        if st.button('Сохранить', key='sp'):
            conn = get_db()
            vals = (article, name, unit, price, supplier, manufacturer, category, discount, stock, description, photo)
            if prod:
                conn.execute("UPDATE products SET article=?,name=?,unit=?,price=?,supplier=?,manufacturer=?,category=?,discount=?,stock=?,description=?,photo=? WHERE id=?", vals + (prod['id'],))
            else:
                conn.execute("INSERT INTO products(article,name,unit,price,supplier,manufacturer,category,discount,stock,description,photo) VALUES(?,?,?,?,?,?,?,?,?,?,?)", vals)
            conn.commit()
            conn.close()
            _nav('products')
    with b2:
        if st.button('Отмена', key='cp'):
            _nav('products')


def show_orders(edit=False):
    conn = get_db()
    df = pd.read_sql_query("SELECT o.*, p.address as pa FROM orders o LEFT JOIN pickup_points p ON o.pickup_point_id=p.id", conn)
    conn.close()

    if df.empty:
        st.warning('Нет заказов')
        return

    st.markdown(f'<p style="color:#4B0082;font-weight:bold;">Заказов: {len(df)}</p>', unsafe_allow_html=True)

    for _, r in df.iterrows():
        status_color = '#28a745' if r['status'] and 'Завершен' in str(r['status']) else '#ffc107'
        st.markdown('<div class="ocard">', unsafe_allow_html=True)

        c1, c2 = st.columns([3, 1])
        with c1:
            addr = r['pa'] or r['pickup_point_id']
            st.markdown(f"<b style='color:#4B0082'>Заказ №{_esc(r['order_number'])}</b><br><b>Артикулы:</b> {_esc(r['order_articles'])}<br><b>Дата:</b> {_esc(r['order_date'])}<br><b>Доставка:</b> {_esc(r['delivery_date'])}<br><b>Пункт:</b> {_esc(addr)}<br><b>Клиент:</b> {_esc(r['client_name'])}<br><b>Код:</b> {_esc(r['pickup_code'])}", unsafe_allow_html=True)
        with c2:
            st.markdown(f"<div style='text-align:center;padding:15px'><span style='background:{status_color};color:#fff;padding:5px 15px;border-radius:8px;font-weight:bold'>{_esc(r['status'])}</span></div>", unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        if edit:
            e1, e2 = st.columns(2)
            with e1:
                if st.button('Редактировать', key=f'eo{r["id"]}'):
                    st.session_state['edit_order_id'] = r['id']
                    _nav('edit_order')
            with e2:
                if st.button('Удалить', key=f'do{r["id"]}'):
                    _del('orders', r['id'])


def order_form(ord=None):
    title = "Редактирование" if ord else "Добавление"
    st.markdown(f'<h3 style="color:#4B0082">{title} заказа</h3>', unsafe_allow_html=True)

    conn = get_db()
    pps = conn.execute('SELECT id, address FROM pickup_points').fetchall()
    clients = conn.execute("SELECT DISTINCT full_name FROM users WHERE role='client'").fetchall()
    conn.close()

    order_num = st.number_input('Номер', value=int(ord['order_number']) if ord else 1, min_value=1, step=1)
    articles = st.text_input('Артикулы', value=ord['order_articles'] if ord else '')
    order_date = st.date_input('Дата заказа')
    delivery_date = st.date_input('Дата доставки')

    pp_opts = {f"{p['id']}: {p['address']}": p['id'] for p in pps}
    pp_id = pp_opts[st.selectbox('Пункт выдачи', list(pp_opts.keys()))]

    cl_opts = [c['full_name'] for c in clients]
    cl_idx = cl_opts.index(ord['client_name']) if ord and ord['client_name'] in cl_opts else 0
    client = st.selectbox('Клиент', cl_opts, index=cl_idx)

    code = st.number_input('Код', value=int(ord['pickup_code']) if ord else 900, min_value=1, step=1)

    statuses = ['Новый', 'Завершен']
    st_idx = statuses.index(ord['status'].strip()) if ord and ord['status'] and ord['status'].strip() in statuses else 0
    status = st.selectbox('Статус', statuses, index=st_idx)

    b1, b2 = st.columns(2)
    with b1:
        if st.button('Сохранить', key='so'):
            conn = get_db()
            vals = (order_num, articles, str(order_date), str(delivery_date), pp_id, client, code, status)
            if ord:
                conn.execute("UPDATE orders SET order_number=?,order_articles=?,order_date=?,delivery_date=?,pickup_point_id=?,client_name=?,pickup_code=?,status=? WHERE id=?", vals + (ord['id'],))
            else:
                conn.execute("INSERT INTO orders(order_number,order_articles,order_date,delivery_date,pickup_point_id,client_name,pickup_code,status) VALUES(?,?,?,?,?,?,?,?)", vals)
            conn.commit()
            conn.close()
            _nav('orders')
    with b2:
        if st.button('Отмена', key='co'):
            _nav('orders')


def main():
    user = st.session_state.user
    if not user:
        login_screen()
        return

    role = user['role']
    _header()

    # Sidebar
    with st.sidebar:
        st.markdown(f"<div style='padding:10px;color:#FFF'><b>{_esc(user['full_name'])}</b><br><i>Роль: {_esc(ROLES.get(role, role))}</i></div>", unsafe_allow_html=True)
        st.markdown('---')

        if st.button('Товары', key='np', use_container_width=True):
            _nav('products')

        if role in ('manager', 'admin'):
            if st.button('Заказы', key='no', use_container_width=True):
                _nav('orders')

        if role == 'admin':
            if st.button('+ Товар', key='nap', use_container_width=True):
                _nav('add_product')
            if st.button('+ Заказ', key='nao', use_container_width=True):
                _nav('add_order')

        st.markdown('---')
        if st.button('Выйти', key='lo', use_container_width=True):
            st.session_state.user = None
            st.session_state.page = 'products'
            st.rerun()

    # Страницы
    page = st.session_state.page
    is_adv = role in ('manager', 'admin')

    if page == 'products':
        st.markdown('<h2 style="color:#4B0082">Каталог товаров</h2>', unsafe_allow_html=True)
        show_products(search=is_adv, sort=is_adv, filt=is_adv, edit=(role == 'admin'))

    elif page == 'orders' and is_adv:
        st.markdown('<h2 style="color:#4B0082">Заказы</h2>', unsafe_allow_html=True)
        show_orders(edit=(role == 'admin'))

    elif page == 'add_product' and role == 'admin':
        product_form()

    elif page == 'edit_product' and role == 'admin':
        pid = st.session_state.get('edit_product_id')
        if pid:
            conn = get_db()
            prod = conn.execute('SELECT * FROM products WHERE id=?', (pid,)).fetchone()
            conn.close()
            if prod:
                product_form(dict(prod))

    elif page == 'add_order' and role == 'admin':
        order_form()

    elif page == 'edit_order' and role == 'admin':
        oid = st.session_state.get('edit_order_id')
        if oid:
            conn = get_db()
            ord = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
            conn.close()
            if ord:
                order_form(dict(ord))

    else:
        _nav('products')


if __name__ == '__main__':
    main()
