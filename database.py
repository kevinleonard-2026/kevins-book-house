"""SQLite connection helpers for book_nook.db."""
import sqlite3,os
BASE=os.path.dirname(os.path.abspath(__file__));DB=os.path.join('/tmp' if os.environ.get('VERCEL') else BASE,'book_nook.db')
def conn():
    c=sqlite3.connect(DB);c.row_factory=sqlite3.Row;return c
def q(sql,a=(),one=False):
    c=conn();r=[dict(x) for x in c.execute(sql,a)];c.close()
    return (r[0] if r else None) if one else r
def addcol(c,t,col,typ):
    if col not in [r[1] for r in c.execute(f'pragma table_info({t})')]:c.execute(f'alter table {t} add column {col} {typ}')
def init_db():
    c=conn();c.executescript(open(os.path.join(BASE,'schema.sql')).read())
    for t,col,typ in [('books','sale_price','REAL'),('orders','discount','REAL DEFAULT 0'),('orders','code','TEXT'),('reservations','code','TEXT'),('customers','wallet','REAL DEFAULT 0'),('orders','wallet_used','REAL DEFAULT 0'),('orders','cashback','REAL DEFAULT 0'),
    ('books','kind',"TEXT DEFAULT 'physical'"),('books','ebook_file','TEXT'),('books','delivery_days','REAL DEFAULT 3'),
    ('orders','kind',"TEXT DEFAULT 'physical'"),('orders','tracking_no','TEXT'),('orders','unlock_code','TEXT'),('orders','buyer_name','TEXT'),('orders','buyer_email','TEXT'),('orders','buyer_phone','TEXT'),
    ('orders','delivery_days','REAL'),('orders','stage_override','INTEGER'),('orders','override_at','TEXT'),('orders','notified_stage','INTEGER DEFAULT 0'),('orders','delivered_at','TEXT'),('orders','unlocked_at','TEXT')]:addcol(c,t,col,typ)
    c.execute("update reservations set code='KBH-'||upper(hex(randomblob(3))) where code is null or code=''")
    c.commit()
    from seed import seed
    seed(c);c.commit();c.close()