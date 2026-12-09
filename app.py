import os
import sqlite3
import hashlib
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__, static_folder='static')
DB_FILE = 'coffee_shop.db'

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def init_db():
    conn = get_db()
    cur = conn.cursor()

    # 1. สร้างตารางทั้งหมด
    cur.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            card_uid TEXT UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            department TEXT,
            role TEXT DEFAULT 'user',
            is_active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS categories (
            category_id INTEGER PRIMARY KEY,
            category_name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY,
            category_id INTEGER,
            product_name TEXT NOT NULL,
            base_price REAL NOT NULL,
            description TEXT,
            image_url TEXT,
            is_available INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS product_options (
            option_id INTEGER PRIMARY KEY,
            option_group TEXT NOT NULL,
            option_name TEXT NOT NULL,
            extra_price REAL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            queue_number TEXT NOT NULL,
            user_id TEXT NOT NULL,
            order_type TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            note TEXT,
            total_price REAL NOT NULL,
            order_status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS order_items (
            order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            selected_options TEXT,
            note TEXT
        );
    ''')

    # 2. เพิ่มข้อมูลพนักงานทดสอบ (ถ้ายังไม่มี)
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO users (user_id, card_uid, password_hash, full_name, department, role, is_active) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                ('590123', 'CARD-590123', hash_pw('1234'), 'สมชาย ใจดี', 'ฝ่ายวิศวกรรมและบำรุงรักษา', 'user', 1),
                ('590999', 'CARD-590999', hash_pw('5678'), 'สุดา รักงาน', 'ฝ่ายบริหารทั่วไป', 'barista', 1)
            ]
        )

    # 3. เพิ่มหมวดหมู่ เมนู และตัวเลือกตั้งต้น (ถ้ายังไม่มี)
    cur.execute("SELECT COUNT(*) FROM categories")
    if cur.fetchone()[0] == 0:
        cur.executemany("INSERT INTO categories VALUES (?, ?)", [
            (1, 'กาแฟ'), (2, 'ชา'), (3, 'นม & โกโก้'), (4, 'โซดา')
        ])
        cur.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?)", [
            (101, 1, 'อเมริกาโน่ (Americano)', 45, 'เอสเพรสโซ่ช็อตเข้มข้น หอมกรุ่น', '', 1),
            (102, 1, 'ลาเต้ (Latte)', 50, 'กาแฟเอสเพรสโซ่ผสมนมสดนุ่มละมุน', '', 1),
            (201, 2, 'ชาไทยเย็น', 45, 'ชาไทยสูตรเข้มข้น หอมมัน', '', 1),
            (301, 3, 'โกโก้เข้มข้น', 50, 'โกโก้แท้รสเข้ม หวานมันกำลังดี', '', 1),
            (401, 4, 'แดงมะนาวโซดา', 40, 'เปรี้ยวซ่าสดชื่น ดับกระหาย', '', 0)
        ])
        cur.executemany("INSERT INTO product_options VALUES (?, ?, ?, ?)", [
            (1, 'type', 'ร้อน', 0), (2, 'type', 'เย็น', 5), (3, 'type', 'ปั่น', 10),
            (11, 'sweetness', 'ไม่หวาน (0%)', 0), (12, 'sweetness', 'หวานน้อย (50%)', 0), (13, 'sweetness', 'หวานปกติ (100%)', 0),
            (21, 'topping', 'เพิ่มช็อตกาแฟ', 15), (22, 'topping', 'ไข่มุกบราวน์ชูการ์', 10), (23, 'topping', 'วิปครีม', 10)
        ])

    conn.commit()
    conn.close()

# เรียกสร้าง/ตรวจสอบตารางทันทีเมื่อโหลดแอป (รองรับทั้งรันตรงและรันผ่าน Gunicorn)
init_db()

# --- เสิร์ฟหน้าเว็บ HTML ---
@app.route('/')
def serve_index():
    return send_from_directory('static', 'index.html')

@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

# --- API 1: Login ด้วย User ID + Password ---
@app.route('/api/auth/login', methods=['POST'])
def api_login():
    data = request.get_json() or {}
    user_id = str(data.get('user_id', '')).strip()
    password = str(data.get('password', ''))

    conn = get_db()
    user = conn.execute(
        "SELECT user_id, full_name, department, role, is_active FROM users WHERE user_id = ? AND password_hash = ?",
        (user_id, hash_pw(password))
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"success": False, "message": "รหัสผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"}), 401
    if user['is_active'] != 1:
        return jsonify({"success": False, "message": "บัญชีผู้ใช้นี้ถูกระงับการใช้งาน"}), 403

    return jsonify({"success": True, "user": dict(user)})

# --- API 2: Login ด้วยการแตะบัตร ---
@app.route('/api/auth/card-login', methods=['POST'])
def api_card_login():
    data = request.get_json() or {}
    card_uid = str(data.get('card_uid', '')).strip().upper()

    conn = get_db()
    user = conn.execute(
        "SELECT user_id, full_name, department, role, is_active FROM users WHERE UPPER(card_uid) = ?",
        (card_uid,)
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"success": False, "message": f"ไม่พบรหัสบัตร {card_uid} ในระบบ"}), 401
    if user['is_active'] != 1:
        return jsonify({"success": False, "message": "บัญชีผู้ใช้นี้ถูกระงับการใช้งาน"}), 403

    return jsonify({"success": True, "user": dict(user)})

# --- API 3: ดึงรายการหมวดหมู่ เมนู และตัวเลือก ---
@app.route('/api/menu', methods=['GET'])
def api_menu():
    conn = get_db()
    categories = [dict(r) for r in conn.execute("SELECT * FROM categories").fetchall()]
    products = [dict(r) for r in conn.execute("SELECT * FROM products").fetchall()]
    options = [dict(r) for r in conn.execute("SELECT * FROM product_options").fetchall()]
    conn.close()
    return jsonify({"categories": categories, "products": products, "options": options})

# --- API 4: บันทึกคำสั่งซื้อลง Database ---
@app.route('/api/orders', methods=['POST'])
def api_create_order():
    data = request.get_json() or {}
    items = data.get('items', [])
    if not items:
        return jsonify({"success": False, "message": "ไม่มีรายการสินค้าในตะกร้า"}), 400

    conn = get_db()
    cur = conn.cursor()

    # สร้างเลขคิว เช่น Q001, Q002
    count = cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0] + 1
    queue_number = f"Q{count:03d}"

    cur.execute(
        """INSERT INTO orders (queue_number, user_id, order_type, payment_method, note, total_price)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            queue_number,
            data.get('user_id'),
            data.get('order_type', 'pickup'),
            data.get('payment_method', 'promptpay'),
            data.get('note', ''),
            data.get('total_price', 0)
        )
    )
    order_id = cur.lastrowid

    for item in items:
        cur.execute(
            """INSERT INTO order_items (order_id, product_id, quantity, unit_price, selected_options, note)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                order_id,
                item.get('product_id'),
                item.get('quantity', 1),
                item.get('unit_price', 0),
                item.get('selected_options', ''),
                item.get('note', '')
            )
        )

    conn.commit()
    conn.close()
    return jsonify({"success": True, "order_id": order_id, "queue_number": queue_number})

# --- API 5: ดึงรายการออเดอร์ทั้งหมดสำหรับหน้าบาริสต้า ---
@app.route('/api/orders', methods=['GET'])
def api_get_orders():
    conn = get_db()
    orders_rows = conn.execute("""
        SELECT o.*, u.full_name, u.department
        FROM orders o
        LEFT JOIN users u ON o.user_id = u.user_id
        ORDER BY o.order_id ASC
    """).fetchall()

    result = []
    for o in orders_rows:
        order_dict = dict(o)
        items_rows = conn.execute("""
            SELECT oi.*, p.product_name
            FROM order_items oi
            LEFT JOIN products p ON oi.product_id = p.product_id
            WHERE oi.order_id = ?
        """, (o['order_id'],)).fetchall()
        order_dict['items'] = [dict(i) for i in items_rows]
        result.append(order_dict)

    conn.close()
    return jsonify({"orders": result})

# --- API 6: อัปเดตสถานะออเดอร์ ---
@app.route('/api/orders/<int:order_id>/status', methods=['PATCH'])
def api_update_order_status(order_id):
    data = request.get_json() or {}
    new_status = data.get('status')
    if new_status not in ('pending', 'preparing', 'ready', 'completed', 'cancelled'):
        return jsonify({"success": False, "message": "สถานะไม่ถูกต้อง"}), 400

    conn = get_db()
    conn.execute("UPDATE orders SET order_status = ? WHERE order_id = ?", (new_status, order_id))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "order_id": order_id, "status": new_status})

if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    print(f"Database ready! เปิดเบราว์เซอร์ไปที่ http://127.0.0.1:{port}")
    app.run(host='0.0.0.0', port=port, debug=False)