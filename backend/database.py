import sqlite3
import os
from datetime import datetime

DB_PATH = "/tmp/ziyofat.db" if os.environ.get("VERCEL") else os.path.join(os.path.dirname(__file__), "ziyofat.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            icon TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            price INTEGER NOT NULL,
            prep_time_min INTEGER DEFAULT 15,
            calories INTEGER DEFAULT 450,
            rating REAL DEFAULT 4.8,
            image_url TEXT NOT NULL,
            is_popular INTEGER DEFAULT 0,
            is_available INTEGER DEFAULT 1,
            tags TEXT DEFAULT '',
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_number TEXT UNIQUE NOT NULL,
            zone TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'available'
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_code TEXT UNIQUE NOT NULL,
            order_type TEXT NOT NULL,
            table_id INTEGER,
            customer_name TEXT NOT NULL,
            customer_phone TEXT NOT NULL,
            delivery_address TEXT DEFAULT '',
            payment_method TEXT NOT NULL,
            subtotal INTEGER NOT NULL,
            service_fee INTEGER DEFAULT 0,
            delivery_fee INTEGER DEFAULT 0,
            discount INTEGER DEFAULT 0,
            total INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (table_id) REFERENCES tables(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            menu_item_id INTEGER,
            item_name TEXT NOT NULL,
            unit_price INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            modifiers TEXT DEFAULT '',
            line_total INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
            FOREIGN KEY (menu_item_id) REFERENCES menu_items(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            res_code TEXT UNIQUE NOT NULL,
            table_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            customer_phone TEXT NOT NULL,
            guests INTEGER NOT NULL,
            res_date TEXT NOT NULL,
            res_time TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'confirmed',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (table_id) REFERENCES tables(id) ON DELETE CASCADE
        );
        """
    )

    default_settings = [
        ("restaurant_name", "Ziyofat"),
        ("restaurant_subtitle", "Kafe & Restoran"),
        ("work_hours", "09:00 – 23:30"),
        ("admin_pin", "1234"),
    ]
    cur.executemany("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", default_settings)

    existing = cur.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    if existing == 0:
        categories = [
            ("milliy", "Milliy taomlar", "utensils", 1),
            ("grill", "Kabob & Grill", "flame", 2),
            ("pitsa", "Pitsa & Burger", "pizza", 3),
            ("qahva", "Qahva & Shirinlik", "coffee", 4),
            ("ichimlik", "Ichimliklar", "cup-soda", 5),
        ]
        cur.executemany(
            "INSERT INTO categories (slug, name, icon, sort_order) VALUES (?, ?, ?, ?)",
            categories,
        )

        cat_map = {
            row["slug"]: row["id"]
            for row in cur.execute("SELECT id, slug FROM categories").fetchall()
        }

        menu_items = [
            (cat_map["milliy"], "Toshkent To'y Palovi", "Lazer guruch, mol go'shti, sariq sabzi, no'xat, mayiz va bedana tuxumi bilan an'anaviy osh.", 58000, 15, 720, 4.9, "/images/osh.jpg", 1, 1, "Halol,Bestseller"),
            (cat_map["milliy"], "Samarqandcha Zig'ir Osh", "Zig'ir yog'ida tayyorlangan, qatlamli suzma va sarimsoq bilan tortiladigan maxsus Samarqand oshi.", 62000, 18, 760, 4.9, "/images/osh.jpg", 1, 1, "Halol,Chef tavsiyasi"),
            (cat_map["milliy"], "Qozon Kabob (Qo'zi)", "Yumshoq qo'zi qovurg'alari, tillarang kartoshka, piyoz va yangi ko'katlar bilan.", 89000, 25, 810, 4.8, "/images/shashlik.jpg", 0, 1, "Halol"),
            (cat_map["grill"], "Qo'zi Go'shtli Shashlik", "Ko'mirda pishirilgan sersuv qo'zi shashlik, sumaxli piyoz va tandir lavash bilan.", 42000, 18, 540, 4.9, "/images/shashlik.jpg", 1, 1, "Halol,Bestseller"),
            (cat_map["grill"], "G'ijduvoncha Qiyma Shashlik", "Maxsus ziravorlar bilan marinadlangan nozik qiyma kabob (2 six).", 36000, 15, 490, 4.8, "/images/shashlik.jpg", 0, 1, "Halol"),
            (cat_map["pitsa"], "Neapolitan Margarita Pitsa", "O'tinli pechda pishirilgan xamir, San Marzano pomidor sousi, motsarella va rayhon.", 79000, 16, 680, 4.8, "/images/pitsa.jpg", 1, 1, "Vegetarian,O'tinli pech"),
            (cat_map["pitsa"], "Qazi & Pepperoni Pitsa", "Milliy qazi, pepperoni, motsarella pishlog'i va achchiq jalapeno sousi.", 96000, 18, 840, 4.9, "/images/pitsa.jpg", 1, 1, "Halol,Chef tavsiyasi"),
            (cat_map["pitsa"], "Double Smash Burger", "Brioche bulochka, ikkita mol go'shti kotleti, chedder pishlog'i va qarsildoq fri.", 68000, 14, 790, 4.8, "/images/burger.jpg", 1, 1, "Halol,Bestseller"),
            (cat_map["qahva"], "Karamelli Latte & Medovik", "Arabica espresso, ipakdek sut ko'pigi va klassik asalli Medovik torti to'plami.", 54000, 8, 460, 4.9, "/images/qahva.jpg", 1, 1, "Kafe to'plami"),
            (cat_map["qahva"], "Klassik Cappuccino", "100% Braziliya Arabica donalaridan tayyorlangan muvozanatli kappuchino (300 ml).", 28000, 5, 140, 4.8, "/images/qahva.jpg", 0, 1, "Specialty"),
            (cat_map["ichimlik"], "Moxito Limonad (1 L)", "Yangi yalpiz, laym sharbati, jigarrang shakar va muzdek gazlangan suv.", 35000, 5, 160, 4.9, "/images/qahva.jpg", 0, 1, "Yangi"),
            (cat_map["ichimlik"], "Ko'k Choy (Limon va Asal)", "Choynakda damlangan oliy navli ko'k choy, limon bo'laklari va tog' asali.", 18000, 5, 60, 4.7, "/images/osh.jpg", 0, 1, "Issiq"),
        ]
        cur.executemany(
            """
            INSERT INTO menu_items
            (category_id, name, description, price, prep_time_min, calories, rating, image_url, is_popular, is_available, tags)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            menu_items,
        )

        tables = [
            ("Z-1", "Asosiy Zal", 2, "available"),
            ("Z-2", "Asosiy Zal", 4, "occupied"),
            ("Z-3", "Asosiy Zal", 4, "available"),
            ("Z-4", "Asosiy Zal", 6, "reserved"),
            ("T-1", "Yozgi Terrasa", 2, "available"),
            ("T-2", "Yozgi Terrasa", 4, "available"),
            ("T-3", "Yozgi Terrasa", 4, "occupied"),
            ("T-4", "Yozgi Terrasa", 6, "available"),
            ("VIP-1", "VIP Kabina", 8, "available"),
            ("VIP-2", "VIP Kabina", 12, "reserved"),
        ]
        cur.executemany(
            "INSERT INTO tables (table_number, zone, capacity, status) VALUES (?, ?, ?, ?)",
            tables,
        )

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            """
            INSERT INTO orders
            (order_code, order_type, table_id, customer_name, customer_phone, payment_method, subtotal, service_fee, delivery_fee, discount, total, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("#Z-1041", "dine_in", 2, "Azizbek Karimov", "+998 90 123 45 67", "Karta", 142000, 14200, 0, 0, 156200, "preparing", "Piyozsiz tayyorlansin", now),
        )
        o1_id = cur.lastrowid
        cur.executemany(
            "INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, modifiers, line_total) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (o1_id, 1, "Toshkent To'y Palovi", 58000, 1, "Achchiq qalampir", 58000),
                (o1_id, 4, "Qo'zi Go'shtli Shashlik", 42000, 2, "Qo'shimcha lavash", 84000),
            ],
        )

        cur.execute(
            """
            INSERT INTO orders
            (order_code, order_type, table_id, customer_name, customer_phone, delivery_address, payment_method, subtotal, service_fee, delivery_fee, discount, total, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("#Z-1042", "delivery", None, "Madina Rustamova", "+998 93 555 11 22", "Chilonzor 9-kvartal, 14-uy", "Payme", 147000, 0, 15000, 0, 162000, "pending", "Eshik oldida qo'ng'iroq qiling", now),
        )
        o2_id = cur.lastrowid
        cur.executemany(
            "INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, modifiers, line_total) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (o2_id, 6, "Neapolitan Margarita Pitsa", 79000, 1, "", 79000),
                (o2_id, 8, "Double Smash Burger", 68000, 1, "O'rtacha pishgan", 68000),
            ],
        )

        cur.execute(
            """
            INSERT INTO reservations
            (res_code, table_id, customer_name, customer_phone, guests, res_date, res_time, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("BR-201", 4, "Sardorbek Aliyev", "+998 99 777 88 99", 5, "2026-12-08", "19:30", "confirmed", "Tug'ilgan kun uchun bezak", now),
        )

    conn.commit()
    conn.close()
