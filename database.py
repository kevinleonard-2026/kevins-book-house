"""SQLite connection helpers for book_nook.db."""
import sqlite3,os
BASE=os.path.dirname(os.path.abspath(__file__));DB=os.path.join(BASE,'book_nook.db')
def conn():
    c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c
def q(sql,a=(),one=False):
    c=conn();r=[dict(x) for x in c.execute(sql,a)];c.close()
    return (r[0] if r else None) if one else r
def addcol(c,t,col,typ):
    if col not in [r[1] for r in c.execute(f'pragma table_info({t})')]:c.execute(f'alter table {t} add column {col} {typ}')
def init_db():
    c=conn();c.executescript(open(os.path.join(BASE,'schema.sql')).read())
    for t,col,typ in [('books','sale_price','REAL'),('orders','discount','REAL DEFAULT 0'),('orders','code','TEXT'),('reservations','code','TEXT'),('customers','wallet','REAL DEFAULT 0'),('orders','wallet_used','REAL DEFAULT 0'),('orders','cashback','REAL DEFAULT 0')]:addcol(c,t,col,typ)
    c.execute("update reservations set code='KBH-'||upper(hex(randomblob(3))) where code is null or code=''")
    c.commit()
    from seed import seed
    seed(c);c.commit();c.close()