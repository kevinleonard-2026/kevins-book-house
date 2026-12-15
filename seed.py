"""First-run data: admin account, categories and (optionally) a few sample books.
On a live site set ADMIN_PASSWORD (and SAMPLE_DATA=0 to skip the sample books) before the first start."""
import os
def seed(c):
    if not c.execute('select 1 from admins').fetchone():
        from modules import hp
        c.execute('insert into admins(name,email,password,role) values(?,?,?,?)',('Kevin','admin@kevins.com',hp(os.environ.get('ADMIN_PASSWORD','admin123')),'owner'))
        for n in ['Fiction','Science','Technology','History','Mystery','Poetry']:c.execute('insert into categories(name) values(?)',(n,))
        if os.environ.get('SAMPLE_DATA','1')!='1':return
        for n,b in [('Maren Ostrow','Crime novelist of the night-edition paperback.'),('Ada Kline','Writes about stars and small machines.')]:c.execute('insert into authors(name,bio) values(?,?)',(n,b))
        for i,(t,d,p,cat,au) in enumerate([('The Hollow Lamp','A retired detective walks one street under one lamp.',12.5,5,1),('Nine Bells for Ada','A bell-ringer counts one stroke too many.',11,5,1),('A Key Under Snow',"Every door the stranger's key opens hides a body.",10,1,1),('Small Machines','A friendly history of computing.',18,3,2),('The Quiet Platform','Two strangers wait for a train cancelled years ago.',9.5,1,1)],1):
            c.execute('insert into books(title,isbn,description,price,category_id,featured) values(?,?,?,?,?,1)',(t,'978000000%04d'%i,d,p,cat))
            c.execute('insert into book_authors values(?,?)',(i,au));c.execute('insert into inventory(book_id,qty) values(?,?)',(i,10))