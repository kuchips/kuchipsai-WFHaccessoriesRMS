# Copyright 2026 Google LLC
# Licensed under the Apache License, Version 2.0 (the "License");

import sqlite3
import os
import uuid

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kuchips.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema and seeds default data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS employees (
        email TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        department TEXT NOT NULL,
        is_active INTEGER DEFAULT 1
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS inventory (
        item_type TEXT PRIMARY KEY,
        stock_count INTEGER NOT NULL CHECK (stock_count >= 0),
        unit_cost REAL NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS requests (
        request_id TEXT PRIMARY KEY,
        employee_email TEXT NOT NULL,
        item_type TEXT NOT NULL,
        request_type TEXT NOT NULL,
        reason TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (employee_email) REFERENCES employees(email),
        FOREIGN KEY (item_type) REFERENCES inventory(item_type)
    )
    """)

    # Seed Employees
    employees_data = [
        ("sanjay@kuchips.com", "Sanjay Kuchipudi", "Engineering"),
        ("alice@kuchips.com", "Alice Smith", "Product Management"),
        ("bob@kuchips.com", "Bob Jones", "Sales & Marketing"),
        ("jane@kuchips.com", "Jane Doe", "Human Resources")
    ]
    cursor.executemany("""
        INSERT OR IGNORE INTO employees (email, name, department)
        VALUES (?, ?, ?)
    """, employees_data)

    # Seed Inventory (Note: 'mouse' is seeded with 0 to test out-of-stock flows)
    inventory_data = [
        ("monitor", 5, 299.99),
        ("laptop", 2, 1249.99),
        ("keyboard", 10, 49.99),
        ("mouse", 0, 24.99),
        ("mouse_pad", 15, 14.99),
        ("earphones", 8, 79.99)
    ]
    cursor.executemany("""
        INSERT OR IGNORE INTO inventory (item_type, stock_count, unit_cost)
        VALUES (?, ?, ?)
    """, inventory_data)

    conn.commit()
    conn.close()

# Database helper functions

def employee_exists(email: str) -> bool:
    conn = get_db_connection()
    row = conn.execute("SELECT 1 FROM employees WHERE email = ? AND is_active = 1", (email,)).fetchone()
    conn.close()
    return row is not None

def get_employee(email: str) -> dict:
    conn = get_db_connection()
    row = conn.execute("SELECT email, name, department FROM employees WHERE email = ? AND is_active = 1", (email,)).fetchone()
    conn.close()
    return dict(row) if row else None

def get_inventory_stock(item_type: str) -> int:
    conn = get_db_connection()
    row = conn.execute("SELECT stock_count FROM inventory WHERE item_type = ?", (item_type.lower(),)).fetchone()
    conn.close()
    return row["stock_count"] if row else -1

def get_all_inventory() -> list:
    conn = get_db_connection()
    rows = conn.execute("SELECT item_type, stock_count, unit_cost FROM inventory").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def create_request(email: str, item_type: str, request_type: str, reason: str) -> dict:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Verify employee exists
    cursor.execute("SELECT name FROM employees WHERE email = ?", (email,))
    emp = cursor.fetchone()
    if not emp:
        conn.close()
        return {"status": "error", "message": f"Employee email '{email}' is not registered."}

    # Verify inventory item exists and check stock
    item_type_lower = item_type.lower()
    cursor.execute("SELECT stock_count FROM inventory WHERE item_type = ?", (item_type_lower,))
    inv = cursor.fetchone()
    if not inv:
        conn.close()
        return {"status": "error", "message": f"Accessory type '{item_type}' is not supported."}
    
    stock = inv["stock_count"]
    
    # Generate new request ID
    req_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"
    
    try:
        # If stock > 0, we decrement it upon request submission
        # If stock is 0, we can still submit but it is marked as backordered or pending check
        if stock > 0:
            cursor.execute("UPDATE inventory SET stock_count = stock_count - 1 WHERE item_type = ?", (item_type_lower,))
            status = "approved"
        else:
            status = "backordered"
            
        cursor.execute("""
            INSERT INTO requests (request_id, employee_email, item_type, request_type, reason, status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (req_id, email, item_type_lower, request_type, reason, status))
        
        conn.commit()
        return {
            "status": "success",
            "request_id": req_id,
            "employee_email": email,
            "item_type": item_type_lower,
            "request_type": request_type,
            "request_status": status,
            "message": f"Request successfully submitted. Status is '{status}'."
        }
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": f"Failed to submit request: {str(e)}"}
    finally:
        conn.close()

def get_employee_requests(email: str) -> list:
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT request_id, item_type, request_type, reason, status, created_at
        FROM requests
        WHERE employee_email = ?
        ORDER BY created_at DESC
    """, (email,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# Initialize DB on import if not exists
if not os.path.exists(DB_PATH):
    init_db()
