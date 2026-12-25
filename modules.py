"""Business logic: login, checkout, stock, stats, wishlist, reviews, discounts, receipts and generic CRUD."""
import secrets,base64,hashlib,os
from database import conn,q
import ebooks
HERE=os.path.dirname(os.path.abspath(__file__));KEY=os.path.join(HERE,'secret.key')
if not os.path.exists(KEY):open(KEY,'w').write(os.urandom(16).hex())
SALT=open(KEY).read().strip()
hp=lambda p:'p$'+hashlib.pbkdf2_hmac('sha256',p.encode(),SALT.encode(),120000).hex()
hp_old=lambda p:hashlib.sha256((SALT+p).encode()).hexdigest()
TB=['admins','customers','books','authors','categories','book_authors','suppliers','inventory','sales','sale_items','orders','order_items','reservations','bookings','payments','wishlist','reviews','discounts','wallet_tx','notifications','settings','outbox']
BOOKS="""SELECT b.*,c.name cat,CASE WHEN b.kind='ebook' THEN 9999 ELSE COALESCE(i.qty,0) END qty,COALESCE(i.low_stock,5) low_stock,
(SELECT group_concat(a.name,', ') FROM book_authors ba JOIN authors a ON a.id=ba.author_id WHERE ba.book_id=b.id) authors,
(SELECT group_concat(author_id) FROM book_authors WHERE book_id=b.id) author_ids,
COALESCE((SELECT sum(qty) FROM sale_items WHERE book_id=b.id),0)+COALESCE((SELECT sum(qty) FROM order_items WHERE book_id=b.id),0) sold,
(SELECT round(avg(rating),1) FROM reviews WHERE book_id=b.id AND status='approved') rating,
(SELECT count(*) FROM reviews WHERE book_id=b.id AND status='approved') reviews_n
FROM books b LEFT JOIN categories c ON c.id=b.category_id LEFT JOIN inventory i ON i.book_id=b.id ORDER BY b.id DESC"""
OKCODE="active=1 and (expires is null or expires='' or expires>=date('now'))"
def tok_set(k,kind,uid):
    c=conn();c.execute('insert into sessions(token,kind,uid) values(?,?,?)',(k,kind,uid));c.execute("delete from sessions where created<datetime('now','-30 days')");c.commit();c.close()
def tok_get(t):
    if not t:return None
    r=q("select kind,uid from sessions where token=? and created>datetime('now','-30 days')",(t,),True)
    return (r['kind'],r['uid']) if r else None
DEFAULT_TIERS='0:2,30:5,60:8'
def notify(c,aud,kind,title,body='',link=''):
    c.execute('insert into notifications(audience,kind,title,body,link) values(?,?,?,?,?)',(aud,kind,title,body,link))
def parse_tiers(s):
    out=[]
    for part in (s or '').split(','):
        a,_,p=part.partition(':')
        try:out.append((float(a),float(p)))
        except ValueError:return []
    return sorted(out)
def tiers_text():
    r=q("select value from settings where key='cashback_tiers'",(),True);return r['value'] if r else DEFAULT_TIERS
def pct_for(total):
    pct=0
    for a,p in parse_tiers(tiers_text()) or [(0,0)]:
        if total>=a:pct=p
    return pct
def wallet_add(c,cid,amt,kind,note=''):
    bal=round(c.execute('select coalesce(wallet,0) w from customers where id=?',(cid,)).fetchone()['w']+amt,2)
    c.execute('update customers set wallet=? where id=?',(bal,cid))
    c.execute('insert into wallet_tx(customer_id,amount,kind,note,balance) values(?,?,?,?,?)',(cid,round(amt,2),kind,note,bal))
    return bal
def bought(u,bid):
    return bool(q("select 1 x from order_items oi join orders o on o.id=oi.order_id where o.customer_id=? and oi.book_id=? and o.status!='cancelled'",(u,bid),True))
def handle(m,P,b,token):
    u=tok_get(token);adm=bool(u and u[0]=='a');cus=bool(u and u[0]=='c');t=P[0];i=P[1] if len(P)>1 else None
    ebooks.tick()
    if t=='ebook':return ebooks.handle(m,P,b,u)
    if t=='login':
        tb='admins' if b.get('role')=='admin' else 'customers'
        pw=b['password'];h=hp(pw);r=q(f'select * from {tb} where email=?',(b['email'].lower().strip(),),True)
        if not r or r['password'] not in (h,hp_old(pw)):raise Exception('Wrong email or password')
        if r['password']!=h:
            c=conn();c.execute(f'update {tb} set password=? where id=?',(h,r['id']));c.commit();c.close()
        k=secrets.token_hex(16);tok_set(k,tb[0],r['id']);return {'token':k,'user':{'id':r['id'],'name':r['name']}}
    if t=='upload':
        if not adm:raise PermissionError
        h,d=b['data'].split(',',1);ext=h.split('/')[1].split(';')[0].replace('jpeg','jpg').replace('svg+xml','svg')
        f='static/uploads/%s.%s'%(secrets.token_hex(8),ext);open(os.path.join(HERE,f),'wb').write(base64.b64decode(d));return {'url':'/'+f}
    if t=='me':
        if not cus:raise PermissionError
        o=q("select * from orders where customer_id=? and coalesce(kind,'physical')!='ebook' order by id desc",(u[1],))
        for x in o:x['items']=q('select oi.*,b.title from order_items oi join books b on b.id=oi.book_id where order_id=?',(x['id'],))
        return {'orders':o,'reservations':q('select r.*,b.title,k.pickup_at from reservations r join books b on b.id=r.book_id left join bookings k on k.reservation_id=r.id where customer_id=? order by r.id desc',(u[1],))}
    if t=='notifications':
        aud='admin' if adm else ('c:%d'%u[1] if cus else None)
        if not aud:raise PermissionError
        if m=='GET':return {'items':q('select * from notifications where audience=? order by id desc limit 30',(aud,)),'unread':q('select count(*) n from notifications where audience=? and is_read=0',(aud,),True)['n']}
        c=conn()
        if b.get('all'):c.execute('update notifications set is_read=1 where audience=?',(aud,))
        else:c.execute('update notifications set is_read=1 where id=? and audience=?',(int(b['id']),aud))
        c.commit();c.close();return {'ok':1}
    if t=='enquiry':
        c=conn();notify(c,'admin','enquiry','Enquiry from '+(b.get('name') or 'a visitor')[:60],((b.get('email') or '')+': '+(b.get('message') or ''))[:600],'');c.commit();c.close();return {'ok':1}
    if t=='cashback':
        if m=='GET':return {'tiers':tiers_text()}
        if not adm:raise PermissionError
        s=(b.get('tiers') or '').replace(' ','')
        if not parse_tiers(s):raise Exception('Use the format 0:2,30:5,60:8')
        c=conn();c.execute("insert into settings(key,value) values('cashback_tiers',?) on conflict(key) do update set value=excluded.value",(s,));c.commit();c.close();return {'tiers':s}
    if t=='wallet':
        if i=='adjust':
            if not adm:raise PermissionError
            cid=int(b['customer_id']);amt=round(float(b['amount']),2)
            if amt==0:raise Exception('Amount cannot be zero')
            c=conn();w=c.execute('select coalesce(wallet,0) w from customers where id=?',(cid,)).fetchone()
            if not w:raise Exception('Customer not found')
            if amt<0 and w['w']+amt<-0.001:raise Exception('Not enough balance')
            nb=wallet_add(c,cid,amt,'deposit' if amt>0 else 'adjust',(b.get('note') or '')[:120])
            notify(c,'c:%d'%cid,'wallet','$%.2f added to your e-wallet'%amt if amt>0 else '$%.2f deducted from your e-wallet'%-amt,(b.get('note') or ''),'account')
            c.commit();c.close();return {'balance':nb}
        if i=='list':
            if not adm:raise PermissionError
            return q('select id,name,email,phone,coalesce(wallet,0) balance from customers order by name')
        if i=='tx':
            if not adm:raise PermissionError
            return q('select t.*,c.name customer from wallet_tx t left join customers c on c.id=t.customer_id order by t.id desc limit 60')
        if not cus:raise PermissionError
        w=q('select coalesce(wallet,0) w from customers where id=?',(u[1],),True)
        return {'balance':w['w'],'tx':q('select amount,kind,note,balance,created from wallet_tx where customer_id=? order by id desc limit 12',(u[1],)),'tiers':tiers_text()}
    if t=='wishlist':
        if not cus:raise PermissionError
        if m=='GET':return [x['book_id'] for x in q('select book_id from wishlist where customer_id=?',(u[1],))]
        bid=int(b['book_id']);c=conn()
        if c.execute('select 1 from wishlist where customer_id=? and book_id=?',(u[1],bid)).fetchone():
            c.execute('delete from wishlist where customer_id=? and book_id=?',(u[1],bid));on=False
        else:
            c.execute('insert into wishlist values(?,?)',(u[1],bid));on=True
        c.commit();c.close();return {'on':on}
    if t=='reviews' and i=='book':
        bid=int(P[2]);rows=q("select r.rating,r.comment,r.created,c.name from reviews r join customers c on c.id=r.customer_id where r.book_id=? and r.status='approved' order by r.id desc",(bid,))
        can=False;mine=None
        if cus:can=bought(u[1],bid);mine=q('select rating,comment,status from reviews where customer_id=? and book_id=?',(u[1],bid),True)
        return {'avg':round(sum(x['rating'] for x in rows)/len(rows),1) if rows else 0,'count':len(rows),'items':rows,'can':can,'mine':mine}
    if t=='reviews' and m=='POST' and not adm:
        if not cus:raise PermissionError
        bid=int(b['book_id']);rt=max(1,min(5,int(b['rating'])))
        if not bought(u[1],bid):raise Exception('Only customers who bought this book can review it')
        c=conn();c.execute('delete from reviews where customer_id=? and book_id=?',(u[1],bid))
        c.execute('insert into reviews(book_id,customer_id,rating,comment) values(?,?,?,?)',(bid,u[1],rt,(b.get('comment') or '')[:600]))
        nm=c.execute('select name from customers where id=?',(u[1],)).fetchone()['name'];bt=c.execute('select title from books where id=?',(bid,)).fetchone()['title']
        notify(c,'admin','review','New review: %s'%('★'*rt),'%s on %s: %s'%(nm,bt,(b.get('comment') or '')[:140]),'reviews')
        c.commit();c.close();return {'ok':1}
    if t=='promo':
        if m=='GET':return q(f'select code,percent from discounts where show_cart=1 and {OKCODE}')
        r=q(f'select code,percent from discounts where code=? and {OKCODE}',((b.get('code') or '').upper().strip(),),True)
        if not r:raise Exception('That code is invalid or expired')
        return r
    if t=='receipt':
        kind,rid=P[1],int(P[2])
        if kind not in('orders','sales'):raise Exception('Bad receipt type')
        r=q(f'select * from {kind} where id=?',(rid,),True)
        if not r:raise Exception('Not found')
        if not adm and not(cus and kind=='orders' and r['customer_id']==u[1]):raise PermissionError
        s='order' if kind=='orders' else 'sale'
        it=q(f'select i.qty,i.price,b.title,b.isbn from {s}_items i join books b on b.id=i.book_id where i.{s}_id=?',(rid,))
        cust=q('select name,email,phone,address from customers where id=?',(r['customer_id'],),True) or {}
        pay=q(f'select method,status from payments where {s}_id=?',(rid,),True) or {}
        disc=r.get('discount') or 0
        return {'kind':kind,'id':rid,'created':r['created'],'status':r.get('status',''),'customer':cust,'items':it,'discount':disc,'code':r.get('code') or '','total':r['total'],'subtotal':round(r['total']+disc,2),'payment':pay,'wallet_used':r.get('wallet_used') or 0,'cashback':r.get('cashback') or 0}
    if t=='reserve':
        if not cus:raise PermissionError
        c=conn();r=c.execute('insert into reservations(customer_id,book_id,qty,code) values(?,?,?,?)',(u[1],b['book_id'],int(b['qty']),'KBH-'+secrets.token_hex(3).upper())).lastrowid
        c.execute('insert into bookings(reservation_id,pickup_at,note) values(?,?,?)',(r,b.get('pickup_at'),b.get('note','')))
        nm=c.execute('select name from customers where id=?',(u[1],)).fetchone()['name'];bt=c.execute('select title from books where id=?',(b['book_id'],)).fetchone()['title']
        notify(c,'admin','reservation','New reservation','%s reserved %d x %s'%(nm,int(b['qty']),bt),'reservations')
        c.commit();c.close();return {'id':r}
    if t=='checkout':
        sale=b['kind']=='sales'
        if sale:
            if not adm:raise PermissionError
            cid=b.get('customer_id') or None
        else:
            if not cus:raise PermissionError
            cid=u[1]
        c=conn();rows=[];tot=0
        for it in b['items']:
            n=int(it['qty']);bk=c.execute('select title,price,sale_price,kind from books where id=?',(it['book_id'],)).fetchone();st=c.execute('select qty from inventory where book_id=?',(it['book_id'],)).fetchone()
            if not bk:raise Exception('Unknown book %s'%it['book_id'])
            if bk['kind']=='ebook':raise Exception('E-books are bought with the Buy e-book button on the book page')
            if not st or st[0]<n:raise Exception('Not enough stock for '+bk['title'])
            p=bk['sale_price'] if bk['sale_price'] and 0<bk['sale_price']<bk['price'] else bk['price']
            rows.append((it['book_id'],n,p,bk['title']));tot+=n*p
        code=''if sale else (b.get('code') or '').upper().strip();disc=0
        if code:
            d=c.execute(f'select percent from discounts where code=? and {OKCODE}',(code,)).fetchone()
            if not d:raise Exception('That code is invalid or expired')
            disc=round(tot*d['percent']/100,2)
        fin=round(tot-disc,2);wal=0;cb=0;pct=0
        if not sale:
            bal=c.execute('select coalesce(wallet,0) w from customers where id=?',(cid,)).fetchone()['w']
            if b.get('wallet'):wal=round(min(bal,fin),2)
            pct=pct_for(fin);cb=round((fin-wal)*pct/100,2)
        s='sale' if sale else 'order'
        if sale:oid=c.execute('insert into sales(customer_id,total) values(?,?)',(cid,fin)).lastrowid
        else:oid=c.execute('insert into orders(customer_id,total,discount,code,wallet_used,cashback) values(?,?,?,?,?,?)',(cid,fin,disc,code or None,wal,cb)).lastrowid
        for bid,n,p,ti in rows:
            c.execute(f'insert into {s}_items({s}_id,book_id,qty,price) values(?,?,?,?)',(oid,bid,n,p))
            c.execute('update inventory set qty=qty-? where book_id=?',(n,bid))
            lv=c.execute('select qty,low_stock from inventory where book_id=?',(bid,)).fetchone()
            if lv and lv['qty']<=lv['low_stock']:notify(c,'admin','lowstock','Low stock: '+ti,'%s left'%lv['qty'],'inventory')
        method=b.get('method','cash') if sale else ('e-wallet' if wal>0 and wal>=fin else 'e-wallet + collection' if wal>0 else 'pay on collection')
        c.execute(f'insert into payments({s}_id,amount,method,status) values(?,?,?,?)',(oid,fin,method,'paid' if (sale or wal>=fin) else 'unpaid'))
        if not sale:
            if wal>0:wallet_add(c,cid,-wal,'spend','Order #%s'%oid)
            if cb>0:
                wallet_add(c,cid,cb,'cashback','%s%% cashback on order #%s'%(pct,oid))
                notify(c,'c:%d'%cid,'cashback','You earned $%.2f e-money'%cb,'%s%% cashback on order #%s'%(pct,oid),'account')
            nm=c.execute('select name from customers where id=?',(cid,)).fetchone()['name']
            notify(c,'admin','order','New order #%s'%oid,'%s · $%.2f · %d item(s)'%(nm,fin,sum(r[1] for r in rows)),'orders')
        c.commit();c.close();return {'id':oid,'total':fin,'cashback':cb,'wallet_used':wal}
    if t=='stockin':
        if not adm:raise PermissionError
        c=conn();bid=int(b['book_id']);n=int(b['qty'])
        if c.execute('select 1 from inventory where book_id=?',(bid,)).fetchone():c.execute('update inventory set qty=qty+?,supplier_id=coalesce(?,supplier_id) where book_id=?',(n,b.get('supplier_id') or None,bid))
        else:c.execute('insert into inventory(book_id,qty,supplier_id) values(?,?,?)',(bid,n,b.get('supplier_id') or None))
        c.commit();c.close();return {'ok':1}
    if t=='stats':
        if not adm:raise PermissionError
        one=lambda sql:q(sql,(),True)['v'] or 0
        return {'books':one('select count(*) v from books'),'customers':one('select count(*) v from customers'),'orders':one('select count(*) v from orders'),'sales':one('select count(*) v from sales'),
          'revenue':one('select (select coalesce(sum(total),0) from sales)+(select coalesce(sum(total),0) from orders where status!="cancelled") v'),
          'pending':one('select count(*) v from reservations where status="pending"'),
          'low':q("select b.title,i.qty,i.low_stock from inventory i join books b on b.id=i.book_id where i.qty<=i.low_stock and coalesce(b.kind,'physical')!='ebook' order by i.qty"),
          'top':sorted(q(BOOKS),key=lambda x:-x['sold'])[:8],
          'months':q("select m,sum(t) t from (select substr(created,1,7) m,total t from sales union all select substr(created,1,7),total from orders where status!='cancelled') group by m order by m desc limit 12")}
    if t not in TB:raise Exception('Unknown resource')
    pub=t in('books','authors','categories')
    if m=='GET':
        if not(pub or adm):raise PermissionError
        if t=='books':
            rows=q(BOOKS)
            if not adm:
                for x in rows:x.pop('ebook_file',None)
            return rows
        if t=='orders':return q("select * from orders where coalesce(kind,'physical')!='ebook' order by id desc")
        if t=='authors':
            a=q('select * from authors order by name')
            for x in a:x['books']=q('select b.id,b.title from books b join book_authors ba on ba.book_id=b.id where ba.author_id=?',(x['id'],))
            return a
        return q(f'select * from {t} order by id desc')
    if t=='customers' and m=='POST':
        b['email']=b['email'].lower().strip();b['password']=hp(b['password']);d={k:b.get(k) for k in('name','email','password','phone','address')}
        c=conn();r=c.execute('insert into customers(%s) values(%s)'%(','.join(d),','.join('?'*len(d))),list(d.values())).lastrowid
        notify(c,'admin','customer','New customer: '+(b.get('name') or ''),b['email'],'customers');c.commit();c.close()
        k=secrets.token_hex(16);tok_set(k,'c',r);return {'token':k,'user':{'id':r,'name':b['name']}}
    if not adm:raise PermissionError
    c=conn();cols=[r[1] for r in c.execute(f'pragma table_info({t})') if r[1]!='id']
    d={k:v for k,v in b.items() if k in cols}
    if 'password' in d:
        if d['password']:d['password']=hp(d['password'])
        else:d.pop('password')
    if 'email' in d:d['email']=d['email'].lower().strip()
    if t=='discounts' and 'code' in d:d['code']=(d['code'] or '').upper().strip()
    if 'sale_price' in d and d['sale_price'] in('',None):d['sale_price']=None
    if t=='books' and d.get('ebook_file')=='':d.pop('ebook_file')
    if m=='DELETE':
        if t=='books':c.execute('delete from book_authors where book_id=?',(i,));c.execute('delete from inventory where book_id=?',(i,))
        c.execute(f'delete from {t} where id=?',(i,));c.commit();c.close();return {'ok':1}
    if t=='reservations' and m=='PUT' and d.get('status')=='approved':
        r=c.execute('select * from reservations where id=?',(i,)).fetchone()
        if r['status']!='approved':c.execute('update inventory set qty=qty-? where book_id=?',(r['qty'],r['book_id']))
    if m=='PUT' and t=='orders' and 'status' in d:
        o=c.execute('select * from orders where id=?',(i,)).fetchone()
        if o and o['status']!=d['status'] and o['customer_id']:
            if d['status']=='cancelled':
                if (o['wallet_used'] or 0)>0:wallet_add(c,o['customer_id'],o['wallet_used'],'refund','Order #%s cancelled'%i)
                if (o['cashback'] or 0)>0:wallet_add(c,o['customer_id'],-o['cashback'],'adjust','Cashback reversed, order #%s cancelled'%i)
            notify(c,'c:%d'%o['customer_id'],'order','Order #%s is now %s'%(i,d['status']),'','account')
    if m=='PUT' and t=='reservations' and 'status' in d:
        r=c.execute('select * from reservations where id=?',(i,)).fetchone()
        if r and r['customer_id'] and r['status']!=d['status']:notify(c,'c:%d'%r['customer_id'],'reservation','Reservation %s is %s'%(r['code'] or '#%s'%i,d['status']),'','account')
    if m=='PUT' and t=='reviews' and d.get('status')=='approved':
        r=c.execute('select r.customer_id,b.title from reviews r join books b on b.id=r.book_id where r.id=?',(i,)).fetchone()
        if r:notify(c,'c:%d'%r['customer_id'],'review','Your review of %s was approved'%r['title'],'','account')
    if m=='PUT' and t=='payments' and d.get('status')=='paid':
        p=c.execute('select p.order_id,o.customer_id from payments p join orders o on o.id=p.order_id where p.id=?',(i,)).fetchone()
        if p and p['customer_id']:notify(c,'c:%d'%p['customer_id'],'order','Payment received for order #%s'%p['order_id'],'','account')
    if m=='POST':i=c.execute('insert into %s(%s) values(%s)'%(t,','.join(d),','.join('?'*len(d))),list(d.values())).lastrowid if d else c.execute(f'insert into {t} default values').lastrowid
    elif d:c.execute('update %s set %s where id=?'%(t,','.join(k+'=?' for k in d)),list(d.values())+[i])
    if t=='books':
        if 'author_ids' in b:
            c.execute('delete from book_authors where book_id=?',(i,))
            for a in str(b['author_ids']).split(','):
                if a.strip():c.execute('insert or ignore into book_authors values(?,?)',(i,int(a)))
        if not c.execute('select 1 from inventory where book_id=?',(i,)).fetchone():c.execute('insert into inventory(book_id) values(?)',(i,))
        if b.get('qty') not in(None,''):c.execute('update inventory set qty=? where book_id=?',(int(b['qty']),i))
        if b.get('low_stock') not in(None,''):c.execute('update inventory set low_stock=? where book_id=?',(int(b['low_stock']),i))
    c.commit();c.close();return {'id':i}