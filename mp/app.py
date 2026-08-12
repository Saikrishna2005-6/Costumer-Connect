from flask import Flask, render_template, request, redirect, jsonify, send_file
import sqlite3
import pandas as pd

app = Flask(__name__)

# ---------------- DATABASE ----------------
def db():
    return sqlite3.connect("database.db")

def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        username TEXT,
        password TEXT,
        role TEXT)""")

    cur.execute("""CREATE TABLE IF NOT EXISTS products(
        pid INTEGER PRIMARY KEY,
        name TEXT,
        price REAL,
        quantity INTEGER)""")

    cur.execute("""CREATE TABLE IF NOT EXISTS sales(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cname TEXT,
        age INTEGER,
        product TEXT,
        price REAL,
        qty INTEGER,
        total REAL)""")

    cur.execute("INSERT OR IGNORE INTO users VALUES(1,'admin','admin','admin')")
    cur.execute("INSERT OR IGNORE INTO users VALUES(2,'sales','sales1','salesman')")
    cur.execute("INSERT OR IGNORE INTO users VALUES(3,'sales','sales2','salesman')")


    conn.commit()
    conn.close()

init_db()

# ---------------- LOGIN ----------------
@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]

        conn = db()
        cur = conn.cursor()
        cur.execute("SELECT role FROM users WHERE username=? AND password=?", (u,p))
        user = cur.fetchone()
        conn.close()

        if user:
            return redirect("/admin" if user[0]=="admin" else "/salesman")

    return render_template("login.html")

# ---------------- ADMIN ----------------
@app.route("/admin")
def admin():
    conn = db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM products")
    products = cur.fetchall()

    cur.execute("SELECT * FROM sales")
    sales = cur.fetchall()

    cur.execute("SELECT * FROM users")
    users = cur.fetchall()

    conn.close()

    return render_template("admin.html", products=products, sales=sales, users=users)

# ---------------- ADD / UPDATE PRODUCT ----------------
@app.route("/add_product", methods=["POST"])
def add_product():
    try:
        d = request.get_json()

        print("DATA RECEIVED:", d)  # DEBUG

        # Validate input
        if not d or not all(k in d for k in ("pid","name","price","quantity")):
            return jsonify({"msg":"Missing fields"}), 400

        conn = db()
        cur = conn.cursor()

        cur.execute("SELECT * FROM products WHERE pid=?", (d["pid"],))
        existing = cur.fetchone()

        if existing:
            # Update stock
            cur.execute("""
                UPDATE products
                SET quantity = quantity + ?, price=?
                WHERE pid=?
            """, (d["quantity"], d["price"], d["pid"]))
        else:
            # Insert new product
            cur.execute("""
                INSERT INTO products(pid,name,price,quantity)
                VALUES(?,?,?,?)
            """, (d["pid"], d["name"], d["price"], d["quantity"]))

        conn.commit()
        conn.close()

        return jsonify({"msg":"Product Added / Updated"})

    except Exception as e:
        print("ERROR:", e)
        return jsonify({"msg":str(e)})

# ---------------- SALESMAN ----------------
@app.route("/salesman")
def salesman():
    conn = db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products")
    products = cur.fetchall()
    conn.close()
    return render_template("salesman.html", products=products)

# ---------------- BILLING ----------------
@app.route("/bill", methods=["POST"])
def bill():
    try:
        d = request.get_json()

        conn = db()
        cur = conn.cursor()

        cur.execute("SELECT quantity,price FROM products WHERE name=?", (d["product"],))
        p = cur.fetchone()

        if not p:
            return jsonify({"status":"error","msg":"Product not found"})

        available = p[0]
        price = p[1]
        qty = int(d["qty"])

        if available == 0:
            return jsonify({"status":"error","msg":"Out of stock"})

        if qty > available:
            return jsonify({"status":"error","msg":"Not enough stock"})

        total = price * qty

        # Update stock
        cur.execute("UPDATE products SET quantity = quantity - ? WHERE name=?",
                    (qty, d["product"]))

        # Insert sale
        cur.execute("""
            INSERT INTO sales(cname,age,product,price,qty,total)
            VALUES(?,?,?,?,?,?)
        """,(d["cname"], d["age"], d["product"], price, qty, total))

        conn.commit()

        # -------- AUTO EXCEL --------
        df = pd.read_sql_query("SELECT * FROM sales", conn)
        df.to_excel("live_sales.xlsx", index=False)

        conn.close()

        return jsonify({"status":"success","total":total})

    except Exception as e:
        print("ERROR:", e)
        return jsonify({"status":"error","msg":str(e)})

# ---------------- ANALYSIS ----------------
@app.route("/analysis")
def analysis():
    conn = db()
    df = pd.read_sql_query("SELECT * FROM sales", conn)

    if df.empty:
        return jsonify({"msg":"No Data"})

    top_product = df["product"].value_counts().idxmax()
    total_sales = df["total"].sum()

    df["group"] = pd.cut(df["age"], bins=[0,18,35,60,100],
                         labels=["Teen","Young","Adult","Senior"])
    age = df["group"].value_counts().to_dict()

    conn.close()

    return jsonify({
        "top_product": top_product,
        "total_sales": float(total_sales),
        "age": age
    })

# PRODUCT CHART
@app.route("/product_chart")
def product_chart():
    conn = db()
    df = pd.read_sql_query("SELECT product, qty FROM sales", conn)
    data = df.groupby("product")["qty"].sum().to_dict()
    conn.close()
    return jsonify(data)


# ---------------- EXPORT ----------------
@app.route("/export")
def export():
    conn = db()
    df = pd.read_sql_query("SELECT * FROM sales", conn)

    df["date"] = pd.Timestamp.now().date()
    df["month"] = pd.Timestamp.now().month
    df["year"] = pd.Timestamp.now().year

    file = "powerbi_sales.xlsx"
    df.to_excel(file, index=False)

    conn.close()
    return send_file(file, as_attachment=True)

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)