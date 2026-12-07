import os
import random
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .database import get_connection, init_db

app = FastAPI(title="Ziyofat — Kafe va Restoran Buyurtma Tizimi", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
IMAGES_DIR = os.path.join(FRONTEND_DIR, "images")


@app.on_event("startup")
def startup():
    init_db()


class SettingsPatch(BaseModel):
    restaurant_name: Optional[str] = None
    restaurant_subtitle: Optional[str] = None
    work_hours: Optional[str] = None
    admin_pin: Optional[str] = None


class PinVerify(BaseModel):
    pin: str


class MenuItemCreate(BaseModel):
    category_slug: str = "milliy"
    name: str
    description: str = ""
    price: int
    prep_time_min: int = 15
    calories: int = 450
    image_url: str = "/images/osh.jpg"
    is_popular: bool = True
    tags: str = "Yangi"


class MenuItemPatch(BaseModel):
    price: Optional[int] = None
    is_available: Optional[bool] = None
    is_popular: Optional[bool] = None


class OrderItemIn(BaseModel):
    menu_item_id: int
    quantity: int
    modifiers: str = ""


class OrderCreate(BaseModel):
    order_type: str
    table_id: Optional[int] = None
    customer_name: str
    customer_phone: str
    delivery_address: str = ""
    payment_method: str = "Naqd"
    promo_code: str = ""
    notes: str = ""
    items: List[OrderItemIn]


class OrderStatusPatch(BaseModel):
    status: str


class TablePatch(BaseModel):
    status: str


class ReservationCreate(BaseModel):
    table_id: int
    customer_name: str
    customer_phone: str
    guests: int
    res_date: str
    res_time: str
    notes: str = ""


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Ziyofat API v2"}


@app.get("/api/settings")
def get_settings():
    conn = get_connection()
    rows = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings WHERE key != 'admin_pin'").fetchall()}
    conn.close()
    return rows


@app.patch("/api/settings")
def update_settings(payload: SettingsPatch):
    conn = get_connection()
    cur = conn.cursor()
    for field in ("restaurant_name", "restaurant_subtitle", "work_hours", "admin_pin"):
        val = getattr(payload, field)
        if val is not None and val.strip():
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (field, val.strip()))
    conn.commit()
    rows = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings WHERE key != 'admin_pin'").fetchall()}
    conn.close()
    return rows


@app.post("/api/admin/verify-pin")
def verify_pin(payload: PinVerify):
    conn = get_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = 'admin_pin'").fetchone()
    conn.close()
    expected = row["value"] if row else "1234"
    if payload.pin.strip() != expected:
        raise HTTPException(status_code=401, detail="PIN-kod noto'g'ri")
    return {"verified": True}


@app.get("/api/menu")
def get_menu(category: Optional[str] = Query(default=None), q: Optional[str] = Query(default=None)):
    conn = get_connection()
    categories = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY sort_order").fetchall()]

    sql = """
        SELECT m.*, c.slug AS category_slug, c.name AS category_name
        FROM menu_items m
        JOIN categories c ON m.category_id = c.id
        WHERE 1=1
    """
    params = []
    if category and category != "all":
        sql += " AND c.slug = ?"
        params.append(category)
    if q:
        sql += " AND (LOWER(m.name) LIKE ? OR LOWER(m.description) LIKE ? OR LOWER(m.tags) LIKE ?)"
        like = f"%{q.strip().lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY m.is_popular DESC, m.id ASC"

    items = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return {"categories": categories, "items": items}


@app.post("/api/menu", status_code=201)
def create_menu_item(payload: MenuItemCreate):
    if payload.price <= 0 or len(payload.name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Taom nomi va narxi to'g'ri kiritilishi shart")
    conn = get_connection()
    cur = conn.cursor()
    cat = cur.execute("SELECT id FROM categories WHERE slug = ?", (payload.category_slug,)).fetchone()
    if not cat:
        conn.close()
        raise HTTPException(status_code=404, detail="Kategoriya topilmadi")
    cur.execute(
        """
        INSERT INTO menu_items (category_id, name, description, price, prep_time_min, calories, image_url, is_popular, is_available, tags)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            cat["id"],
            payload.name.strip(),
            payload.description.strip(),
            payload.price,
            payload.prep_time_min,
            payload.calories,
            payload.image_url,
            1 if payload.is_popular else 0,
            payload.tags,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    item = dict(cur.execute("SELECT m.*, c.slug AS category_slug FROM menu_items m JOIN categories c ON m.category_id = c.id WHERE m.id = ?", (new_id,)).fetchone())
    conn.close()
    return item


@app.patch("/api/menu/{item_id}")
def patch_menu_item(item_id: int, payload: MenuItemPatch):
    conn = get_connection()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Taom topilmadi")

    price = payload.price if (payload.price is not None and payload.price > 0) else row["price"]
    is_available = (1 if payload.is_available else 0) if payload.is_available is not None else row["is_available"]
    is_popular = (1 if payload.is_popular else 0) if payload.is_popular is not None else row["is_popular"]

    cur.execute(
        "UPDATE menu_items SET price = ?, is_available = ?, is_popular = ? WHERE id = ?",
        (price, is_available, is_popular, item_id),
    )
    conn.commit()
    updated = dict(cur.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone())
    conn.close()
    return updated


@app.get("/api/tables")
def get_tables():
    conn = get_connection()
    tables = [dict(r) for r in conn.execute("SELECT * FROM tables ORDER BY id").fetchall()]
    conn.close()
    return {"tables": tables}


@app.patch("/api/tables/{table_id}")
def update_table(table_id: int, payload: TablePatch):
    if payload.status not in ("available", "occupied", "reserved"):
        raise HTTPException(status_code=400, detail="Noto'g'ri stol holati")
    conn = get_connection()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM tables WHERE id = ?", (table_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Stol topilmadi")
    cur.execute("UPDATE tables SET status = ? WHERE id = ?", (payload.status, table_id))
    conn.commit()
    updated = dict(cur.execute("SELECT * FROM tables WHERE id = ?", (table_id,)).fetchone())
    conn.close()
    return updated


@app.get("/api/orders")
def get_orders():
    conn = get_connection()
    orders = [
        dict(r)
        for r in conn.execute(
            """
            SELECT o.*, t.table_number
            FROM orders o
            LEFT JOIN tables t ON o.table_id = t.id
            ORDER BY o.id DESC
            """
        ).fetchall()
    ]
    for o in orders:
        o["items"] = [
            dict(i)
            for i in conn.execute(
                """
                SELECT oi.*, c.slug AS category_slug
                FROM order_items oi
                LEFT JOIN menu_items m ON oi.menu_item_id = m.id
                LEFT JOIN categories c ON m.category_id = c.id
                WHERE oi.order_id = ?
                """,
                (o["id"],),
            ).fetchall()
        ]
    conn.close()
    return {"orders": orders}


@app.post("/api/orders", status_code=201)
def create_order(payload: OrderCreate):
    if payload.order_type not in ("dine_in", "delivery", "pickup"):
        raise HTTPException(status_code=400, detail="Noto'g'ri buyurtma turi")
    if not payload.items:
        raise HTTPException(status_code=400, detail="Savat bo'sh")

    conn = get_connection()
    cur = conn.cursor()

    if payload.order_type == "dine_in":
        if not payload.table_id:
            conn.close()
            raise HTTPException(status_code=400, detail="Zalda buyurtma uchun stol tanlanishi shart")
        tbl = cur.execute("SELECT * FROM tables WHERE id = ?", (payload.table_id,)).fetchone()
        if not tbl:
            conn.close()
            raise HTTPException(status_code=404, detail="Tanlangan stol topilmadi")

    subtotal = 0
    resolved_items = []
    for item in payload.items:
        if item.quantity <= 0:
            continue
        menu_row = cur.execute("SELECT * FROM menu_items WHERE id = ?", (item.menu_item_id,)).fetchone()
        if not menu_row:
            conn.close()
            raise HTTPException(status_code=404, detail=f"Menyu taomi #{item.menu_item_id} topilmadi")
        if not menu_row["is_available"]:
            conn.close()
            raise HTTPException(status_code=400, detail=f"{menu_row['name']} hozircha mavjud emas")
        line_total = menu_row["price"] * item.quantity
        subtotal += line_total
        resolved_items.append((menu_row["id"], menu_row["name"], menu_row["price"], item.quantity, item.modifiers, line_total))

    service_fee = int(round(subtotal * 0.10)) if payload.order_type == "dine_in" else 0
    delivery_fee = 15000 if payload.order_type == "delivery" and subtotal < 200000 else 0
    discount = int(round(subtotal * 0.10)) if payload.promo_code.strip().upper() == "ZIYOFAT10" else 0
    total = max(0, subtotal + service_fee + delivery_fee - discount)

    order_code = f"#Z-{random.randint(1050, 9999)}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cur.execute(
        """
        INSERT INTO orders
        (order_code, order_type, table_id, customer_name, customer_phone, delivery_address, payment_method, subtotal, service_fee, delivery_fee, discount, total, status, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
        """,
        (
            order_code,
            payload.order_type,
            payload.table_id,
            payload.customer_name,
            payload.customer_phone,
            payload.delivery_address,
            payload.payment_method,
            subtotal,
            service_fee,
            delivery_fee,
            discount,
            total,
            payload.notes,
            now,
        ),
    )
    order_id = cur.lastrowid

    for r_item in resolved_items:
        cur.execute(
            "INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, modifiers, line_total) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (order_id, *r_item),
        )

    if payload.order_type == "dine_in" and payload.table_id:
        cur.execute("UPDATE tables SET status = 'occupied' WHERE id = ?", (payload.table_id,))

    conn.commit()
    created = dict(cur.execute("SELECT o.*, t.table_number FROM orders o LEFT JOIN tables t ON o.table_id = t.id WHERE o.id = ?", (order_id,)).fetchone())
    created["items"] = [
        dict(i) for i in cur.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    ]
    conn.close()
    return created


@app.patch("/api/orders/{order_id}/status")
def update_order_status(order_id: int, payload: OrderStatusPatch):
    if payload.status not in ("pending", "preparing", "ready", "completed", "cancelled"):
        raise HTTPException(status_code=400, detail="Noto'g'ri buyurtma holati")
    conn = get_connection()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")

    cur.execute("UPDATE orders SET status = ? WHERE id = ?", (payload.status, order_id))
    if payload.status in ("completed", "cancelled") and row["table_id"]:
        cur.execute("UPDATE tables SET status = 'available' WHERE id = ?", (row["table_id"],))

    conn.commit()
    updated = dict(cur.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone())
    conn.close()
    return updated


@app.get("/api/reservations")
def get_reservations():
    conn = get_connection()
    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT r.*, t.table_number, t.zone
            FROM reservations r
            JOIN tables t ON r.table_id = t.id
            ORDER BY r.id DESC
            """
        ).fetchall()
    ]
    conn.close()
    return {"reservations": rows}


@app.post("/api/reservations", status_code=201)
def create_reservation(payload: ReservationCreate):
    conn = get_connection()
    cur = conn.cursor()
    tbl = cur.execute("SELECT * FROM tables WHERE id = ?", (payload.table_id,)).fetchone()
    if not tbl:
        conn.close()
        raise HTTPException(status_code=404, detail="Stol topilmadi")
    if payload.guests > tbl["capacity"]:
        conn.close()
        raise HTTPException(status_code=400, detail=f"Ushbu stol maksimal {tbl['capacity']} kishi uchun mo'ljallangan")

    res_code = f"BR-{random.randint(300, 999)}"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute(
        """
        INSERT INTO reservations (res_code, table_id, customer_name, customer_phone, guests, res_date, res_time, status, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?)
        """,
        (res_code, payload.table_id, payload.customer_name, payload.customer_phone, payload.guests, payload.res_date, payload.res_time, payload.notes, now),
    )
    cur.execute("UPDATE tables SET status = 'reserved' WHERE id = ?", (payload.table_id,))
    res_id = cur.lastrowid
    conn.commit()
    created = dict(cur.execute("SELECT r.*, t.table_number, t.zone FROM reservations r JOIN tables t ON r.table_id = t.id WHERE r.id = ?", (res_id,)).fetchone())
    conn.close()
    return created


if os.path.isdir(IMAGES_DIR):
    app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")


@app.get("/")
def serve_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Ziyofat API v2 ishlamoqda"}
