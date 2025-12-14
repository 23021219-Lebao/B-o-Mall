from flask import Flask, render_template, request, session, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import json
import os
import random

app = Flask(__name__)
app.secret_key = 'bao_mall_super_vip_secret_key_2025'

# --- CẤU HÌNH ---
UPLOAD_FOLDER = 'static/avatars'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- HÀM HỖ TRỢ ---
def load_json(filename, default_data=[]):
    if not os.path.exists(filename):
        save_json(filename, default_data)
        return default_data
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return default_data

def save_json(filename, data):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- FILTER TIỀN TỆ (QUAN TRỌNG) ---
@app.template_filter('vnd')
def format_vnd(value):
    try: 
        return "{:,.0f}".format(value).replace(",", ".") + " đ"
    except: 
        return "0 đ"

# --- CLASS USER ---
class User(UserMixin):
    def __init__(self, id, email, name, password, role='user', created_at=None, avatar=None):
        self.id = id
        self.email = email
        self.name = name
        self.password = password
        self.role = role
        self.created_at = created_at
        self.avatar = avatar

@login_manager.user_loader
def load_user(user_id):
    users = load_json('users.json', [])
    user_data = next((u for u in users if u['id'] == user_id), None)
    if user_data:
        return User(
            user_data['id'], user_data['email'], user_data['name'], 
            user_data['password'], user_data.get('role', 'user'), 
            user_data.get('created_at'), user_data.get('avatar')
        )
    return None

# ================= ROUTES TÀI KHOẢN =================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email').strip().lower()
        users = load_json('users.json', [])
        if any(u['email'] == email for u in users):
            flash('Email trùng!', 'danger')
            return redirect(url_for('register'))
        new_user = {
            "id": str(random.randint(100000, 999999)),
            "email": email, "name": request.form.get('name'),
            "password": request.form.get('password'), "role": "user", "is_locked": False,
            "created_at": (datetime.now() + timedelta(hours=7)).strftime('%d/%m/%Y %H:%M:%S'), "avatar": None
        }
        users.append(new_user)
        save_json('users.json', users)
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email').strip().lower()
        users = load_json('users.json', [])
        user_data = next((u for u in users if u['email'] == email), None)
        if user_data and user_data['password'] == request.form.get('password'):
            if user_data.get('is_locked', False):
                flash('Tài khoản bị khóa!', 'danger')
                return redirect(url_for('login'))
            login_user(User(**{k:v for k,v in user_data.items() if k in ['id','email','name','password','role','created_at','avatar']}))
            if user_data.get('role') == 'admin': return redirect(url_for('admin_dashboard'))
            return redirect(url_for('index'))
        flash('Sai thông tin!', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    join_date = current_user.created_at if current_user.created_at else "Thành viên lâu năm"
    all_orders = load_json('orders.json', [])
    my_orders = [o for o in all_orders if o.get('user_id') == current_user.id]
    return render_template('profile.html', join_date=join_date, orders=my_orders)

@app.route('/upload_avatar', methods=['POST'])
@login_required
def upload_avatar():
    file = request.files.get('avatar')
    if file and allowed_file(file.filename):
        filename = f"avatar_{current_user.id}.{secure_filename(file.filename).rsplit('.', 1)[1].lower()}"
        if not os.path.exists(os.path.join(app.root_path, UPLOAD_FOLDER)): os.makedirs(os.path.join(app.root_path, UPLOAD_FOLDER))
        file.save(os.path.join(app.root_path, UPLOAD_FOLDER, filename))
        users = load_json('users.json', [])
        for u in users:
            if u['id'] == current_user.id: u['avatar'] = filename; break
        save_json('users.json', users)
    return redirect(url_for('profile'))

# ================= ROUTES BÁN HÀNG =================
@app.route('/')
def index():
    products = load_json('products.json', [])
    keyword = request.args.get('q', '').lower()
    cat = request.args.get('cat', '')
    filtered = [p for p in products if (not cat or p.get('cat')==cat) and (not keyword or keyword in p.get('name','').lower())]
    return render_template('index.html', products=filtered, cart_qty=sum(i['quantity'] for i in session.get('cart', {}).values()), keyword=keyword, current_cat=cat)

@app.route('/product/<int:p_id>')
def product_detail(p_id):
    products = load_json('products.json', [])
    product = next((p for p in products if p['id'] == p_id), None)
    if not product: return "Lỗi SP"
    return render_template('detail.html', p=product, cart_qty=sum(i['quantity'] for i in session.get('cart', {}).values()), related=random.sample([p for p in products if p.get('cat')==product.get('cat') and p['id']!=p_id], min(4, len([p for p in products if p.get('cat')==product.get('cat') and p['id']!=p_id]))), reviews=[r for r in load_json('reviews.json', []) if r['product_id']==p_id])

@app.route('/add_to_cart', methods=['POST'])
def add_to_cart():
    try:
        products = load_json('products.json', [])
        p_id = int(request.form.get('product_id'))
        qty = int(request.form.get('quantity', 1))
        color = request.form.get('color', 'Tiêu chuẩn')
        size_name = request.form.get('size', 'Tiêu chuẩn')

        product = next((p for p in products if p['id'] == p_id), None)
        if not product: return redirect('/')

        final_price = product['price']
        if 'sizes' in product:
            for s in product['sizes']:
                if isinstance(s, dict) and s['name'] == size_name:
                    final_price = s['price']
                    break

        cart = session.get('cart', {})
        cart_key = f"{p_id}_{color}_{size_name}"
        if cart_key in cart: cart[cart_key]['quantity'] += qty
        else: cart[cart_key] = {'id': p_id, 'name': product['name'], 'price': final_price, 'img': product['img'], 'color': color, 'size': size_name, 'quantity': qty}
        session['cart'] = cart

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return {'status': 'success', 'total_qty': sum(i['quantity'] for i in cart.values()), 'item_qty': cart[cart_key]['quantity'], 'p_name': product['name']}
        return redirect(url_for('view_cart') if request.form.get('redirect') else '/')
    except: return redirect('/')

@app.route('/add/<int:product_id>')
def quick_add(product_id):
    products = load_json('products.json', [])
    p = next((x for x in products if x['id'] == product_id), None)
    if p:
        cart = session.get('cart', {})
        def_size = p.get('sizes', [{'name': 'Tiêu chuẩn', 'price': p['price']}])[0]
        size_name = def_size['name'] if isinstance(def_size, dict) else def_size
        price = def_size['price'] if isinstance(def_size, dict) else p['price']
        
        key = f"{product_id}_Tiêu chuẩn_{size_name}"
        if key in cart: cart[key]['quantity'] += 1
        else: cart[key] = {'id': product_id, 'name': p['name'], 'price': price, 'img': p['img'], 'color': "Tiêu chuẩn", 'size': size_name, 'quantity': 1}
        session['cart'] = cart
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return {'status': 'success', 'total_qty': sum(i['quantity'] for i in cart.values()), 'item_qty': cart[key]['quantity'], 'p_name': p['name']}
    return redirect('/')

@app.route('/cart')
def view_cart():
    cart = session.get('cart', {})
    total = sum(i['price'] * i['quantity'] for i in cart.values())
    
    voucher = session.get('voucher', None)
    discount_amount = 0
    
    # --- TÍNH TOÁN GIẢM GIÁ (% và VNĐ) ---
    if voucher and voucher.get('code'):
        val = voucher.get('discount', 0)
        v_type = voucher.get('type', 'amount')
        
        if v_type == 'percent':
            discount_amount = (total * val) / 100
        else:
            discount_amount = val
    # -------------------------------------

    final_total = max(0, total - discount_amount)
    
    return render_template('cart.html', 
                           cart=cart, 
                           total=total, 
                           cart_qty=sum(i['quantity'] for i in cart.values()), 
                           voucher=voucher, 
                           discount_amount=discount_amount,
                           final_total=final_total)

@app.route('/update_cart/<cart_key>/<action>')
def update_cart(cart_key, action):
    cart = session.get('cart', {})
    if cart_key in cart:
        cart[cart_key]['quantity'] += 1 if action == 'inc' else -1
        if cart[cart_key]['quantity'] <= 0: del cart[cart_key]
    session['cart'] = cart
    return redirect(url_for('view_cart'))

@app.route('/clear')
def clear_cart(): session.pop('cart', None); session.pop('voucher', None); return redirect(url_for('view_cart'))

# --- LOGIC ÁP DỤNG VOUCHER ---
@app.route('/apply_voucher', methods=['POST'])
def apply_voucher():
    if not current_user.is_authenticated:
        flash('Vui lòng đăng nhập để sử dụng mã!', 'warning')
        return redirect(url_for('login'))

    code_input = request.form.get('voucher_code', '').strip().upper()
    vouchers = load_json('vouchers.json', [])
    found = next((v for v in vouchers if v['code'] == code_input), None)
    
    if found:
        # 1. Check Tổng
        if found.get('used', 0) >= found.get('limit', 100):
            flash(f'Mã {found["code"]} đã hết lượt!', 'danger')
            session['voucher'] = None
            return redirect(url_for('view_cart'))

        # 2. Check Cá nhân
        user_limit = found.get('user_limit', 1) 
        used_by_list = found.get('used_by', [])
        if used_by_list.count(current_user.id) >= user_limit:
            flash(f'Bạn đã dùng mã này {used_by_list.count(current_user.id)}/{user_limit} lần!', 'danger')
            session['voucher'] = None
        else:
            # LƯU ĐỦ THÔNG TIN VÀO SESSION
            session['voucher'] = {
                'code': found['code'], 
                'discount': found['discount'], 
                'type': found.get('type', 'amount') # <-- QUAN TRỌNG
            }
            flash(f'Áp dụng thành công!', 'success')
    else:
        flash('Mã không tồn tại!', 'danger')
        session['voucher'] = None
        
    return redirect(url_for('view_cart'))

# --- THANH TOÁN (CHECKOUT) ---
@app.route('/checkout', methods=['POST'])
@login_required 
def checkout():
    cart = session.get('cart', {})
    if not cart: return "Giỏ trống"
    
    current_voucher = session.get('voucher') 
    sub_total = sum(i['price'] * i['quantity'] for i in cart.values())
    
    discount_amount = 0
    voucher_code_used = None

    if current_voucher and current_voucher.get('code'):
        voucher_code_used = current_voucher['code']
        val = current_voucher.get('discount', 0)
        v_type = current_voucher.get('type', 'amount')
        
        if v_type == 'percent':
            discount_amount = (sub_total * val) / 100
        else:
            discount_amount = val

    final_total = max(0, sub_total - discount_amount)

    # Trừ tồn kho
    products = load_json('products.json', [])
    for item in cart.values():
        for p in products:
            if p['id'] == item['id']: p['sold'] = p.get('sold', 0) + item['quantity']
    save_json('products.json', products)

    # Lưu đơn hàng
    new_order = {
        'id': f"DH-{random.randint(10000, 99999)}", 
        'customer': current_user.name, 
        'user_id': current_user.id, 
        'phone': request.form.get('customer_phone', ''), 
        'time': (datetime.now() + timedelta(hours=7)).strftime('%d/%m/%Y %H:%M'), 
        'items': list(cart.values()), 
        'sub_total': sub_total, 
        'discount': discount_amount, 
        'voucher_code': voucher_code_used,
        'total': final_total, 
        'status': 'Mới'
    }
    
    orders = load_json('orders.json', [])
    orders.insert(0, new_order)
    save_json('orders.json', orders)

    # Cập nhật Voucher đã dùng
    if voucher_code_used:
        vouchers = load_json('vouchers.json', [])
        for v in vouchers:
            if v['code'] == voucher_code_used:
                v['used'] = v.get('used', 0) + 1
                if 'used_by' not in v: v['used_by'] = []
                v['used_by'].append(current_user.id)
                break
        save_json('vouchers.json', vouchers)

    session.pop('cart', None)
    session.pop('voucher', None)
    
    return render_template('review_order.html', order=new_order)

@app.route('/submit_reviews', methods=['POST'])
@login_required
def submit_reviews():
    products = load_json('products.json', [])
    reviews = load_json('reviews.json', [])
    for k, v in request.form.items():
        if k.startswith('rating_'):
            try:
                pid = int(k.split('_')[1])
                cmt = request.form.get(f'comment_{pid}', '').strip()
                if cmt: reviews.insert(0, {"product_id": pid, "customer": current_user.name, "user_id": current_user.id, "star": int(v), "comment": cmt, "date": (datetime.now()+timedelta(hours=7)).strftime('%d/%m/%Y')})
                p = next((x for x in products if x['id'] == pid), None)
                if p:
                    cur_v, cur_r = p.get('vote_count', 0), p.get('rating', 5.0)
                    # Tính điểm sao trung bình mới
                    new_rating = round((cur_r * cur_v + int(v)) / (cur_v + 1), 1)
                    p['rating'] = new_rating
                    p['vote_count'] = cur_v + 1
            except: pass
    save_json('products.json', products); save_json('reviews.json', reviews)
    return render_template('order_success.html', order_id=request.form.get('order_id'))

# ================= ROUTES ADMIN =================
@app.route('/admin/dashboard')
@login_required
def admin_dashboard(): 
    if current_user.role != 'admin': return redirect('/')
    return render_template('admin_dashboard.html', products=load_json('products.json', []))

@app.route('/admin/vouchers', methods=['GET', 'POST'])
@login_required
def admin_vouchers():
    if current_user.role != 'admin': return redirect(url_for('index'))
    vouchers = load_json('vouchers.json', [])
    if request.method == 'POST':
        code = request.form.get('code', '').strip().upper()
        discount = int(request.form.get('discount', 0))
        d_type = request.form.get('type', 'amount') # Lấy loại giảm giá
        limit = int(request.form.get('limit', 100))
        user_limit = int(request.form.get('user_limit', 1))
        desc = request.form.get('desc', '')
        
        if not any(v['code'] == code for v in vouchers):
            vouchers.insert(0, {
                'code': code, 'discount': discount, 'type': d_type,
                'limit': limit, 'user_limit': user_limit, 
                'used': 0, 'desc': desc, 'used_by': []
            })
            save_json('vouchers.json', vouchers)
        return redirect(url_for('admin_vouchers'))
    return render_template('admin_vouchers.html', vouchers=vouchers)

@app.route('/admin/voucher/delete/<code>')
@login_required
def delete_voucher(code):
    if current_user.role != 'admin': return redirect(url_for('index'))
    vouchers = load_json('vouchers.json', [])
    vouchers = [v for v in vouchers if v['code'] != code]
    save_json('vouchers.json', vouchers)
    return redirect(url_for('admin_vouchers'))

@app.route('/admin/add', methods=['GET', 'POST'])
@login_required
def admin_add():
    if current_user.role != 'admin': return redirect('/')
    if request.method == 'POST':
        products = load_json('products.json', [])
        sizes_raw = request.form.get('sizes', '').split(',')
        sizes_final = []
        base_price = int(request.form.get('price', 0))
        for s in sizes_raw:
            s = s.strip()
            if ':' in s: 
                parts = s.split(':')
                try: sizes_final.append({"name": parts[0].strip(), "price": int(parts[1])})
                except: pass
            elif s: sizes_final.append({"name": s, "price": base_price})
        
        imgs_raw = request.form.get('images', '').split(',')
        images_list = [i.strip() for i in imgs_raw if i.strip()] or [request.form.get('img')]

        new_p = {
            "id": 101 if not products else max(p['id'] for p in products) + 1,
            "name": request.form.get('name'), 
            "price": base_price,
            "old_price": int(request.form.get('old_price', 0)), 
            "cat": request.form.get('cat'),
            "img": request.form.get('img'), "images": images_list,
            "desc": request.form.get('desc', ''), 
            "rating": 5.0, "sold": 0, "vote_count": 0,
            "colors": [c.strip() for c in request.form.get('colors', '').split(',') if c.strip()] or ["Tiêu chuẩn"],
            "sizes": sizes_final or [{"name": "Tiêu chuẩn", "price": base_price}]
        }
        products.insert(0, new_p)
        save_json('products.json', products)
        return redirect(url_for('admin_dashboard'))
    return render_template('admin_add.html')

@app.route('/admin/edit/<int:p_id>', methods=['GET', 'POST'])
@login_required
def admin_edit(p_id):
    if current_user.role != 'admin': return redirect('/')
    products = load_json('products.json', [])
    p = next((x for x in products if x['id'] == p_id), None)
    if not p: return "Không tìm thấy"
    if request.method == 'POST':
        p['name'] = request.form.get('name'); p['cat'] = request.form.get('cat'); p['img'] = request.form.get('img')
        p['desc'] = request.form.get('desc', ''); p['price'] = int(request.form.get('price', 0)); p['old_price'] = int(request.form.get('old_price', 0))
        p['colors'] = [c.strip() for c in request.form.get('colors', '').split(',') if c.strip()]
        save_json('products.json', products)
        return redirect(url_for('admin_dashboard'))
    return render_template('admin_edit.html', p=p)

@app.route('/admin/delete/<int:p_id>')
@login_required
def admin_delete(p_id):
    if current_user.role != 'admin': return redirect('/')
    products = load_json('products.json', [])
    products = [p for p in products if p['id'] != p_id]
    save_json('products.json', products)
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users')
@login_required
def admin_users(): return render_template('admin_users.html', users=load_json('users.json', [])) if current_user.role=='admin' else redirect('/')

@app.route('/admin/user/toggle_lock/<user_id>')
@login_required
def toggle_lock_user(user_id):
    if current_user.role != 'admin': return redirect('/')
    users = load_json('users.json', [])
    for u in users:
        if u['id'] == user_id and u['id'] != 'admin': u['is_locked'] = not u.get('is_locked', False)
    save_json('users.json', users)
    return redirect(url_for('admin_users'))

@app.route('/admin/orders')
@login_required
def view_orders(): return render_template('admin_orders.html', orders=load_json('orders.json', [])) if current_user.role=='admin' else redirect('/')

@app.route('/admin/order/update/<order_id>/<status>')
@login_required
def update_order_status(order_id, status):
    if current_user.role != 'admin': return redirect(url_for('index'))
    orders = load_json('orders.json', [])
    for order in orders:
        if order['id'] == order_id: order['status'] = status; break
    save_json('orders.json', orders)
    return redirect(url_for('view_orders'))

@app.route('/admin/order/delete/<order_id>')
@login_required
def delete_order(order_id):
    if current_user.role != 'admin': return redirect(url_for('index'))
    orders = load_json('orders.json', [])
    orders = [o for o in orders if o['id'] != order_id]
    save_json('orders.json', orders)
    return redirect(url_for('view_orders'))

@app.route('/admin/reviews')
@login_required
def admin_reviews():
    if current_user.role != 'admin': return redirect(url_for('index'))
    return render_template('admin_reviews.html', reviews=load_json('reviews.json', []), product_map={p['id']: p['name'] for p in load_json('products.json', [])})

@app.route('/admin/review/delete/<int:review_index>')
@login_required
def delete_review(review_index):
    if current_user.role != 'admin': return redirect(url_for('index'))
    reviews = load_json('reviews.json', [])
    products = load_json('products.json', [])
    if 0 <= review_index < len(reviews):
        target_p_id = reviews[review_index]['product_id']
        reviews.pop(review_index)
        save_json('reviews.json', reviews)
        # Tính lại sao
        remaining_reviews = [r for r in reviews if r['product_id'] == target_p_id]
        for p in products:
            if p['id'] == target_p_id:
                if remaining_reviews:
                    p['rating'] = round(sum(r['star'] for r in remaining_reviews) / len(remaining_reviews), 1)
                    p['vote_count'] = len(remaining_reviews)
                else:
                    p['rating'] = 5.0; p['vote_count'] = 0
                break
        save_json('products.json', products)
    return redirect(url_for('admin_reviews'))

@app.route('/admin/reset_reviews')
@login_required
def reset_reviews():
    if current_user.role != 'admin': return redirect(url_for('index'))
    save_json('reviews.json', [])
    products = load_json('products.json', [])
    for p in products: p['rating'] = 5.0; p['vote_count'] = 0
    save_json('products.json', products)
    flash('Đã Reset toàn bộ đánh giá!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reset_metrics')
@login_required
def reset_metrics():
    if current_user.role != 'admin': return redirect(url_for('index'))
    products = load_json('products.json', [])
    for p in products: p['sold'] = 0; p['rating'] = 5.0; p['vote_count'] = 0
    save_json('products.json', products); save_json('orders.json', []); save_json('reviews.json', [])
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)