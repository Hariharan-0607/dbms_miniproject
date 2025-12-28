from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from threading import Thread
import time

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Replace with secure key

def get_database_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='Hari@2006',
        database='food_delivery5'
    )

def update_order_status_automatically(order_id):
    statuses = [
        ("Order Placed", 0),
        ("Preparing", 5 * 60),        # 5 minutes delay
        ("Out for Delivery", 5 * 60), # 5 minutes delay
        ("Delivered", 5*60)              # final status
    ]
    conn = get_database_connection()
    cursor = conn.cursor()
    for status, delay in statuses:
        cursor.execute("INSERT INTO OrderStatus (order_id, status) VALUES (%s, %s)", (order_id, status))
        conn.commit()
        if delay > 0:
            time.sleep(delay)
    cursor.close()
    conn.close()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        password = request.form['password']
        conn = get_database_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Customer (name, password) VALUES (%s, %s)", (name, password))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Signup successful! Please login.')
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        name = request.form['name']
        password = request.form['password']
        conn = get_database_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM Customer WHERE name=%s AND password=%s", (name, password))
        customer = cursor.fetchone()
        if customer:
            session.clear()
            session['cust_id'] = customer[0]

            return redirect(url_for('customer_dashboard'))
        cursor.execute("SELECT id FROM Admin WHERE name=%s AND password=%s", (name, password))
        admin = cursor.fetchone()
        cursor.close()
        conn.close()
        if admin:
            session.clear()
            session['admin_id'] = admin[0]
            return redirect(url_for('admin_dashboard'))
        flash("Invalid credentials, please try again.")
    return render_template('login.html')

@app.route('/customer_dashboard')
def customer_dashboard():
    if 'cust_id' not in session:
        flash("Please login as a customer.")
        return redirect(url_for('login'))
    conn = get_database_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM Hotels")
    hotels = cursor.fetchall()

    cursor.execute("""
        SELECT id FROM Orders 
        WHERE customer_id=%s ORDER BY order_date DESC LIMIT 1
    """, (session['cust_id'],))
    latest_order = cursor.fetchone()
    latest_order_id = latest_order[0] if latest_order else None
    cursor.close()
    conn.close()

    cart = session.get('cart', {})
    cart_count = sum(item['quantity'] for item in cart.values()) if cart else 0

    return render_template('customer_dashboard.html',
        hotels=hotels,
        latest_order_id=latest_order_id,
        cart_count=cart_count)

@app.route('/order/<int:hotel_id>', methods=['GET'])
def order(hotel_id):
    if 'cust_id' not in session:
        flash("Please log in as a customer.")
        return redirect(url_for('login'))
    conn = get_database_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM Hotels WHERE id=%s", (hotel_id,))
    hotel = cursor.fetchone()
    if not hotel:
        flash("Hotel not found.")
        cursor.close()
        conn.close()
        return redirect(url_for('customer_dashboard'))
    cursor.execute("SELECT id, name, price FROM Menu WHERE hotel_id=%s", (hotel_id,))
    menu_items = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('order.html', hotel_id=hotel_id, hotel_name=hotel[0], menu_items=menu_items)

@app.route('/add_to_cart_bulk', methods=['POST'])
def add_to_cart_bulk():
    if 'cust_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))
    hotel_id = request.form.get('hotel_id')
    try:
        hotel_id = int(hotel_id)
    except (ValueError, TypeError):
        flash('Invalid hotel selected.')
        return redirect(url_for('customer_dashboard'))
    conn = get_database_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price FROM Menu WHERE hotel_id=%s", (hotel_id,))
    menu_items = cursor.fetchall()
    cursor.close()
    conn.close()
    cart = session.get('cart', {}).copy()
    for item in menu_items:
        item_id = str(item[0])
        item_name = item[1]
        item_price = float(item[2])
        qty_str = request.form.get(f'quantity_{item_id}', '0')
        try:
            qty = int(qty_str)
        except ValueError:
            qty = 0
        if qty > 0:
            if item_id in cart:
                cart[item_id]['quantity'] += qty
            else:
                cart[item_id] = {
                    'name': item_name,
                    'price': item_price,
                    'quantity': qty,
                    'hotel_id': hotel_id
                }
    session['cart'] = cart
    flash("Selected items added to cart.")
    return redirect(url_for('customer_dashboard'))

@app.route('/cart')
def cart():
    if 'cust_id' not in session:
        flash("Please log in as a customer.")
        return redirect(url_for('login'))
    cart = session.get('cart', {})
    total = sum(item['price'] * item['quantity'] for item in cart.values())
    return render_template('cart.html', cart=cart, total=total)

@app.route('/remove_from_cart/<int:item_id>')
def remove_from_cart(item_id):
    if 'cust_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))
    cart = session.get('cart', {})
    item_key = str(item_id)
    if item_key in cart:
        del cart[item_key]
        session['cart'] = cart
        flash("Item removed from cart.")
    return redirect(url_for('cart'))

@app.route('/place_order', methods=['POST'])
def place_order():
    if 'cust_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))
    cart = session.get('cart', {})
    if not cart:
        flash("Your cart is empty.")
        return redirect(url_for('customer_dashboard'))
    hotel_ids = {item['hotel_id'] for item in cart.values()}
    if len(hotel_ids) != 1:
        flash("All items in the cart must be from the same hotel.")
        return redirect(url_for('cart'))
    hotel_id = hotel_ids.pop()
    conn = get_database_connection()
    cursor = conn.cursor()
    customer_id = session['cust_id']
    cursor.execute("INSERT INTO Orders (customer_id, hotel_id) VALUES (%s, %s)", (customer_id, hotel_id))
    order_id = cursor.lastrowid
    for item_id_str, item in cart.items():
        cursor.execute(
            "INSERT INTO OrderItems (order_id, menu_item_id, quantity) VALUES (%s, %s, %s)",
            (order_id, int(item_id_str), item['quantity'])
        )
    cursor.execute("INSERT INTO OrderStatus (order_id, status) VALUES (%s, %s)", (order_id, "Order Placed"))
    conn.commit()
    cursor.close()
    conn.close()
    session.pop('cart', None)
    thread = Thread(target=update_order_status_automatically, args=(order_id,))
    thread.daemon = True
    thread.start()
    return redirect(url_for('order_tracking', order_id=order_id))

@app.route('/order_tracking/<int:order_id>')
def order_tracking(order_id):
    if 'cust_id' not in session:
        flash("Please log in first.")
        return redirect(url_for('login'))
    conn = get_database_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT Orders.id, Orders.order_date, Hotels.name
        FROM Orders JOIN Hotels ON Orders.hotel_id = Hotels.id
        WHERE Orders.id = %s AND Orders.customer_id = %s
    """, (order_id, session['cust_id']))
    order_info = cursor.fetchone()
    if not order_info:
        cursor.close()
        conn.close()
        flash("Order not found or unauthorized access.")
        return redirect(url_for('customer_dashboard'))
    order_id, order_date, hotel_name = order_info
    cursor.execute("""
        SELECT Menu.name, OrderItems.quantity, Menu.price
        FROM OrderItems
        JOIN Menu ON OrderItems.menu_item_id = Menu.id
        WHERE OrderItems.order_id = %s
    """, (order_id,))
    items = cursor.fetchall()
    cursor.execute("""
        SELECT status, timestamp FROM OrderStatus
        WHERE order_id = %s ORDER BY timestamp ASC
    """, (order_id,))
    status_updates = cursor.fetchall()
    cursor.close()
    conn.close()
    total = sum(qty * price for _, qty, price in items)
    return render_template('order_tracking.html', order_id=order_id, order_date=order_date,
                           hotel_name=hotel_name, items=items, status_updates=status_updates, total=total)

@app.route('/admin_dashboard')
def admin_dashboard():
    if 'admin_id' not in session:
        flash("Please log in as admin.")
        return redirect(url_for('login'))
    return render_template('admin_dashboard.html')

@app.route('/admin/add_hotel', methods=['GET', 'POST'])
def admin_add_hotel():
    if 'admin_id' not in session:
        flash("Please log in as admin.")
        return redirect(url_for('login'))
    if request.method == 'POST':
        hotel_name = request.form['hotel_name'].strip()
        if not hotel_name:
            flash("Hotel name cannot be empty.")
            return redirect(url_for('admin_add_hotel'))
        conn = get_database_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Hotels (name) VALUES (%s)", (hotel_name,))
        conn.commit()
        cursor.close()
        conn.close()
        flash(f"Hotel '{hotel_name}' added successfully.")
        return redirect(url_for('admin_dashboard'))
    return render_template('add_hotel.html')

@app.route('/admin/add_menu', methods=['GET', 'POST'])
def admin_add_menu():
    if 'admin_id' not in session:
        flash("Please log in as admin.")
        return redirect(url_for('login'))
    conn = get_database_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM Hotels")
    hotels = cursor.fetchall()
    if request.method == 'POST':
        hotel_id = request.form.get('hotel_id')
        menu_name = request.form.get('menu_name', '').strip()
        price = request.form.get('price', '').strip()
        if not menu_name or not price:
            flash("Menu name and price are required.")
            cursor.close()
            conn.close()
            return redirect(url_for('admin_add_menu'))
        try:
            price_val = float(price)
        except ValueError:
            flash("Invalid price format.")
            cursor.close()
            conn.close()
            return redirect(url_for('admin_add_menu'))
        cursor.execute("INSERT INTO Menu (hotel_id, name, price) VALUES (%s, %s, %s)", (hotel_id, menu_name, price_val))
        conn.commit()
        cursor.close()
        conn.close()
        flash(f"Menu item '{menu_name}' added successfully.")
        return redirect(url_for('admin_dashboard'))
    cursor.close()
    conn.close()
    return render_template('add_menu.html', hotels=hotels)
@app.route('/order_status/<int:order_id>')
def order_status(order_id):
    if 'cust_id' not in session:
        flash("Please log in to view order status.")
        return redirect(url_for('login'))

    conn = get_database_connection()
    cursor = conn.cursor()

    # Verify order belongs to logged-in customer
    cursor.execute("SELECT id FROM Orders WHERE id=%s AND customer_id=%s", (order_id, session['cust_id']))
    order = cursor.fetchone()
    if not order:
        cursor.close()
        conn.close()
        flash("Order not found or access denied.")
        return redirect(url_for('customer_dashboard'))

    # Get status history
    cursor.execute("SELECT status, timestamp FROM OrderStatus WHERE order_id=%s ORDER BY timestamp ASC", (order_id,))
    status_history = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('order_status.html', order_id=order_id, status_history=status_history)

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.")
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)
