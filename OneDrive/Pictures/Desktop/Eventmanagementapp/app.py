from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import csv
from flask import Response

import razorpay
import uuid
import qrcode
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from flask import send_file
import os
import smtplib
from email.message import EmailMessage
def send_ticket_email(receiver_email, pdf_path):

    sender_email = "harshithareddy328@gmail.com"
    app_password = "ygpw kedu lcyq phuq"

    msg = EmailMessage()
    msg["Subject"] = "Your Event Ticket 🎟"
    msg["From"] = sender_email
    msg["To"] = receiver_email

    msg.set_content("Thank you for registering. Your ticket is attached.")

    with open(pdf_path, "rb") as f:
        file_data = f.read()
        file_name = pdf_path.split("/")[-1]

    msg.add_attachment(file_data,
                       maintype="application",
                       subtype="pdf",
                       filename=file_name)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(sender_email, app_password)
        smtp.send_message(msg)

RAZORPAY_KEY_ID = "rzp_test_SMdGDN4ZKwKDXF"
RAZORPAY_KEY_SECRET = "Yy9kRfC7niQvOq4xf4dHVGYd"

client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

app = Flask(__name__)
app.secret_key = "supersecretkey"

# -------------------------
# DATABASE INITIALIZATION
# -------------------------
def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            password TEXT,
            role TEXT
        )
    ''')

    # Events table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            date TEXT,
            venue TEXT,
            price INTEGER
        )
    ''')

   
    
    # Event Registrations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS event_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER,
            user_id INTEGER,
            name TEXT,
            phone TEXT,
            email TEXT,
            college TEXT,
            payment_status TEXT,
            ticket_id TEXT,
            qr_path TEXT,
            check_in_status TEXT
        )
    ''')

    conn.commit()
    conn.close()

# -------------------------
# HOME PAGE
# -------------------------
@app.route("/")
def home():
    return render_template("index.html")

# -------------------------
# REGISTER
# -------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])
        role = request.form["role"]

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                (name, email, password, role)
            )
            conn.commit()
        except:
            conn.close()
            return "User already exists!"

        conn.close()
        return redirect(url_for("login"))

    return render_template("register.html")

# -------------------------
# LOGIN
# -------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["role"] = user[4]

            if user[4] == "admin":
                return redirect(url_for("admin_dashboard"))
            else:
                return redirect(url_for("user_dashboard"))

        return "Invalid credentials"

    return render_template("login.html")

# -------------------------
# ADMIN DASHBOARD
# -------------------------
@app.route("/admin")
def admin_dashboard():

    if "role" not in session or session["role"] != "admin":
        return redirect(url_for("login"))

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Total Events
    cursor.execute("SELECT COUNT(*) FROM events")
    total_events = cursor.fetchone()[0]

    # Total Users
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    # Total Registrations
    cursor.execute("SELECT COUNT(*) FROM event_registrations")
    total_registrations = cursor.fetchone()[0]

    # Total Revenue (only paid)
    cursor.execute("""
        SELECT SUM(e.price)
        FROM event_registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.payment_status = 'paid'
    """)
    total_revenue = cursor.fetchone()[0]

    if total_revenue is None:
        total_revenue = 0

    conn.close()

    return render_template("admin.html",
                           total_events=total_events,
                           total_users=total_users,
                           total_registrations=total_registrations,
                           total_revenue=total_revenue)


# -------------------------
# USER DASHBOARD
# -------------------------
@app.route("/user")
def user_dashboard():
    if "role" in session and session["role"] == "user":
        return render_template("user.html")
    return "Access Denied"


# -------------------------
# LOGOUT
# -------------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# -------------------------
# CREATE EVENT (ADMIN ONLY)
# -------------------------
@app.route("/create_event", methods=["GET", "POST"])
def create_event():
    if "role" not in session or session["role"] != "admin":
        return "Access Denied"

    if request.method == "POST":
        title = request.form["title"]
        date = request.form["date"]
        venue = request.form["venue"]
        price = request.form["price"]

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO events (title, date, venue, price) VALUES (?, ?, ?, ?)",
            (title, date, venue, price)
        )
        conn.commit()
        conn.close()

        return redirect(url_for("admin_dashboard"))

    return render_template("create_event.html")

# -------------------------
# VIEW EVENTS (USER)
# -------------------------
@app.route("/events")
def view_events():

    if "role" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("""
        SELECT e.id, e.title, e.date, e.venue, e.price,
               COUNT(r.id) as registration_count
        FROM events e
        LEFT JOIN event_registrations r ON e.id = r.event_id
        GROUP BY e.id
    """)

    events = cursor.fetchall()
    conn.close()

    return render_template("events.html", events=events)

# -------------------------
# REGISTER FOR EVENT
# -------------------------
@app.route("/register_event/<int:event_id>", methods=["GET", "POST"])
def register_event(event_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Get event details
    cursor.execute("SELECT id, title, date, venue, price FROM events WHERE id=?", (event_id,))
    event = cursor.fetchone()

    if request.method == "POST":

        # Check if already registered
        cursor.execute(
            "SELECT * FROM event_registrations WHERE event_id=? AND user_id=?",
            (event_id, user_id)
        )
        existing = cursor.fetchone()

        if existing:
            conn.close()
            flash("⚠ You already registered for this event.")
            return redirect(url_for("view_events"))

        phone = request.form["phone"]
        college = request.form["college"]

        # Store registration temporarily in session
        session["temp_registration"] = {
            "event_id": event_id,
            "phone": phone,
            "college": college
        }

        # 🔥 Create Razorpay Order
        amount = event[4] * 100  # convert ₹ to paise

        order = client.order.create({
            "amount": amount,
            "currency": "INR",
            "payment_capture": 1
        })

        session["razorpay_order_id"] = order["id"]

        conn.close()

        return render_template("payment.html",
                               order_id=order["id"],
                               amount=amount,
                               razorpay_key=RAZORPAY_KEY_ID)

    conn.close()
    return render_template("register_event.html", event=event)

# -------------------------
# VIEW ALL REGISTRATIONS (ADMIN)
# -------------------------
@app.route("/admin_registrations")
def admin_registrations():

    if "role" not in session or session["role"] != "admin":
        return redirect(url_for("login"))

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("""
        SELECT e.title,
               r.name,
               r.phone,
               r.email,
               r.college,
               r.payment_status
        FROM event_registrations r
        JOIN events e ON r.event_id = e.id
    """)

    registrations = cursor.fetchall()
    conn.close()

    return render_template("admin_registrations.html", registrations=registrations)


# -------------------------
# PAYMENT PAGE
# -------------------------
@app.route("/payment", methods=["GET", "POST"])
def payment():

    if "temp_registration" not in session:
        return redirect(url_for("view_events"))

    temp = session["temp_registration"]
    event_id = temp["event_id"]
    user_id = session["user_id"]

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    # Get event details
    cursor.execute("SELECT title, price FROM events WHERE id=?", (event_id,))
    event = cursor.fetchone()

    if request.method == "POST":

        # Get user details
        cursor.execute("SELECT name, email FROM users WHERE id=?", (user_id,))
        user_data = cursor.fetchone()

        cursor.execute(
            """INSERT INTO event_registrations
            (event_id, user_id, name, phone, email, college, payment_status)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                event_id,
                user_id,
                user_data[0],
                temp["phone"],
                user_data[1],
                temp["college"],
                "paid"
            )
        )

        conn.commit()
        conn.close()

        session.pop("temp_registration", None)

        flash("✅ Payment Successful! Registration Confirmed.")
        return redirect(url_for("view_events"))

    conn.close()
    return render_template("payment.html", event=event)


# -------------------------
# EXPORT REGISTRATIONS (ADMIN)
# -------------------------
@app.route("/export_registrations")
def export_registrations():

    if "role" not in session or session["role"] != "admin":
        return redirect(url_for("login"))

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("""
        SELECT e.title,
               r.name,
               r.phone,
               r.email,
               r.college,
               r.payment_status
        FROM event_registrations r
        JOIN events e ON r.event_id = e.id
    """)

    registrations = cursor.fetchall()
    conn.close()

    def generate():
        data = []
        header = ["Event", "Name", "Phone", "Email", "College", "Payment Status"]
        data.append(header)

        for row in registrations:
            data.append(row)

        for row in data:
            yield ",".join(str(item) for item in row) + "\n"

    return Response(generate(),
                    mimetype="text/csv",
                    headers={"Content-Disposition":
                             "attachment;filename=registrations_report.csv"})

# -------------------------
# PAYMENT SUCCESS
# -------------------------
@app.route("/payment_success", methods=["POST"])
def payment_success():

    payment_id = request.form.get("razorpay_payment_id")
    order_id = request.form.get("razorpay_order_id")
    signature = request.form.get("razorpay_signature")

    params_dict = {
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": signature
    }

    try:
        client.utility.verify_payment_signature(params_dict)

    except Exception as e:
        print("Signature error:", e)
        return "Payment Verification Failed"

    temp_data = session.get("temp_registration")
    user_id = session["user_id"]

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("SELECT name, email FROM users WHERE id=?", (user_id,))
    user = cursor.fetchone()

    name = user[0]
    email = user[1]

    phone = temp_data["phone"]
    college = temp_data["college"]
    event_id = temp_data["event_id"]

    ticket_id = "TCKT-" + str(uuid.uuid4())[:8]

    qr_path = f"static/qr/{ticket_id}.png"

    qr = qrcode.make(str(ticket_id).strip())
    qr.save(qr_path)

    cursor.execute("""
        INSERT INTO event_registrations
        (event_id, user_id, name, phone, email, college, payment_status, ticket_id, qr_path, check_in_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        event_id,
        user_id,
        name,
        phone,
        email,
        college,
        "Paid",
        ticket_id,
        qr_path,
        "Not Checked In"
    ))

    conn.commit()
    conn.close()

    session.pop("temp_registration", None)

    return render_template("payment_success.html", ticket_id=ticket_id)
    
    
# -------------------------
# DOWNLOAD TICKET PDF
# -------------------------
@app.route("/download_ticket/<ticket_id>")
def download_ticket(ticket_id):

    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()

    cursor.execute("""
        SELECT e.title, e.date, e.venue,
               r.name, r.email, r.ticket_id, r.qr_path
        FROM event_registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.ticket_id=?
    """, (ticket_id,))

    ticket = cursor.fetchone()
    conn.close()

    if not ticket:
        return "Ticket not found"

    event_title = ticket[0]
    event_date = ticket[1]
    venue = ticket[2]
    name = ticket[3]
    email = ticket[4]
    ticket_id = ticket[5]
    qr_path = ticket[6]

    pdf_path = f"static/{ticket_id}.pdf"

    c = canvas.Canvas(pdf_path, pagesize=letter)

    c.setFont("Helvetica-Bold", 22)
    c.drawString(200, 750, "Event Ticket")

    c.setFont("Helvetica", 14)
    c.drawString(50, 680, f"Event: {event_title}")
    c.drawString(50, 650, f"Date: {event_date}")
    c.drawString(50, 620, f"Venue: {venue}")

    c.drawString(50, 580, f"Name: {name}")
    c.drawString(50, 550, f"Email: {email}")

    c.drawString(50, 510, f"Ticket ID: {ticket_id}")

    # Add QR Code
    if os.path.exists(qr_path):
        c.drawImage(qr_path, 400, 550, width=150, height=150)

    c.setFont("Helvetica", 10)
    c.drawString(50, 450, "Please show this ticket at the event entrance.")

    c.save()
    send_ticket_email(email, pdf_path)

    return send_file(pdf_path, as_attachment=True)


# -------------------------
# TICKET VERIFICATION
# -------------------------
@app.route("/verify_ticket/<ticket_id>")
def verify_ticket(ticket_id):

    ticket_id = ticket_id.strip()
    print("Scanned ticket:", ticket_id)

    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT check_in_status
        FROM event_registrations
        WHERE ticket_id = ?
    """, (ticket_id,))

    ticket = cursor.fetchone()

    if ticket is None:
        conn.close()
        return "❌ Invalid Ticket"

    status = ticket[0]

    # If already used
    if status == "Checked In":
        conn.close()
        return "⚠ Ticket Already Used"

    # First scan → allow entry
    cursor.execute("""
        UPDATE event_registrations
        SET check_in_status = 'Checked In'
        WHERE ticket_id = ?
    """, (ticket_id,))

    conn.commit()
    conn.close()

    return "✅ Entry Allowed"
# -------------------------
# SCAN PAGE
# -------------------------
@app.route("/scan")
def scan_page():
    return render_template("scan_ticket.html")



@app.route("/check")
def check():
    return "CHECK WORKING"






if __name__ == "__main__":
    init_db()
    app.run(debug=True)
    
    
