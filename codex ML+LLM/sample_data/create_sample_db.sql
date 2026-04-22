DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS employees;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT,
    signup_date TEXT
);

CREATE TABLE employees (
    employee_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    department TEXT
);

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT,
    unit_price REAL
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    employee_id INTEGER,
    order_date TEXT,
    status TEXT,
    FOREIGN KEY(customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY(employee_id) REFERENCES employees(employee_id)
);

CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    FOREIGN KEY(order_id) REFERENCES orders(order_id),
    FOREIGN KEY(product_id) REFERENCES products(product_id)
);

INSERT INTO customers (customer_id, name, city, signup_date) VALUES
(1, 'Alice Johnson', 'New York', '2024-01-15'),
(2, 'Bob Smith', 'Chicago', '2024-02-20'),
(3, 'Carol Lee', 'San Francisco', '2024-03-10'),
(4, 'David Brown', 'Boston', '2024-04-05'),
(5, 'Eva Patel', 'Seattle', '2024-05-12');

INSERT INTO employees (employee_id, name, department) VALUES
(1, 'Maya Singh', 'Sales'),
(2, 'John Carter', 'Sales'),
(3, 'Nina Kim', 'Support');

INSERT INTO products (product_id, product_name, category, unit_price) VALUES
(1, 'Laptop Pro 14', 'Electronics', 1400.00),
(2, 'Wireless Mouse', 'Electronics', 35.00),
(3, 'Office Chair', 'Furniture', 220.00),
(4, 'Standing Desk', 'Furniture', 480.00),
(5, 'Noise-Canceling Headphones', 'Electronics', 180.00);

INSERT INTO orders (order_id, customer_id, employee_id, order_date, status) VALUES
(101, 1, 1, '2025-01-03', 'shipped'),
(102, 2, 2, '2025-01-10', 'shipped'),
(103, 3, 1, '2025-02-02', 'processing'),
(104, 1, 2, '2025-02-18', 'shipped'),
(105, 4, 1, '2025-03-05', 'cancelled'),
(106, 5, 2, '2025-03-19', 'shipped'),
(107, 2, 1, '2025-04-01', 'processing');

INSERT INTO order_items (order_item_id, order_id, product_id, quantity, unit_price) VALUES
(1001, 101, 1, 1, 1400.00),
(1002, 101, 2, 2, 35.00),
(1003, 102, 3, 1, 220.00),
(1004, 103, 4, 1, 480.00),
(1005, 104, 5, 2, 180.00),
(1006, 104, 2, 1, 35.00),
(1007, 106, 1, 1, 1400.00),
(1008, 106, 5, 1, 180.00),
(1009, 107, 2, 3, 35.00);

