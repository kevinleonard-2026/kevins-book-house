"""E-book orders: tracking number, delivery stages over several days, order emails/SMS, unlock code and a private reader."""
import os,re,time,secrets,base64,html as H
from datetime import datetime,timedelta
from database import conn,q
import mailer
HERE=os.path.dirname(os.path.abspath(__file__));PRIV=os.path.join(HERE,'private','ebooks');os.makedirs(PRIV,exist_ok=True)
STAGES=['Order confirmed','Processing','Packed','Shipped','Delivered']
FR=[0,.12,.38,.7,1.0]                          # each stage starts after this share of the delivery days
ALPHA='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'      # no 0/O/1/I so codes are easy to read out
def now():return datetime.utcnow()
def parse(s):return datetime.strptime(str(s)[:19],'%Y-%m-%d %H:%M:%S')
def span(o):return timedelta(days=max(float(o.get('delivery_days') or 3),1e-6))
def stage_of(o):
    if o['status']=='cancelled':return -1
    el=(now()-parse(o['created']))/span(o)
    st=max(i for i,f in enumerate(FR) if el>=f)
    if o.get('stage_override') is not None:st=max(st,int(o['stage_override']))
    return min(st,4)
def est_dt(o):return parse(o['created'])+span(o)
def events(o):
    c=parse(o['created']);st=stage_of(o);ov=o.get('stage_override');oa=parse(o['override_at']) if o.get('override_at') else None;out=[]
    for i in range(5):
        at=c+span(o)*FR[i]
        if oa is not None and ov is not None and i<=int(ov) and oa<at:at=oa
        out.append({'stage':STAGES[i],'at':at.strftime('%d %b %Y, %H:%M UTC'),'done':i<=st,'current':i==st})
    return out
def code(n):return ''.join(secrets.choice(ALPHA) for _ in range(n))
def money(x):return '$%.2f'%float(x or 0)
def mask_email(e):
    if not e or '@' not in e:return ''
    a,d=e.split('@',1);return a[:1]+'***@'+d
def mask_phone(p):return ('******'+p[-3:]) if p and len(p)>4 else (p or '')
def pay_status(oid):
    r=q('select status from payments where order_id=?',(oid,),True);return r['status'] if r else 'unpaid'
def book_of(oid):
    return q('select b.id,b.title,b.cover,b.ebook_file,(select group_concat(a.name,", ") from book_authors ba join authors a on a.id=ba.author_id where ba.book_id=b.id) authors from order_items i join books b on b.id=i.book_id where i.order_id=?',(oid,),True) or {}
# ---------- messages ----------
def confirm_msg(o,bk,paid):
    site=mailer.site_url();link=site+'/#track='+o['tracking_no'];est=est_dt(o).strftime('%d %b %Y')
    sub=money(float(o['total'])+float(o.get('discount') or 0))
    pay='Paid in full' if paid else 'Payment pending: please pay '+money(float(o['total'])-float(o.get('wallet_used') or 0))+'. Your book unlocks once the order is delivered AND payment is confirmed.'
    lines=['Hello %s,'%o['buyer_name'],'','Thank you! Your e-book order is confirmed.','',
      'Order number: #%s'%o['id'],'Tracking number: %s'%o['tracking_no'],'E-book: %s%s'%(bk.get('title',''),' by '+bk['authors'] if bk.get('authors') else ''),
      'Order date: %s'%parse(o['created']).strftime('%d %b %Y, %H:%M UTC'),'Subtotal: %s'%sub]
    if float(o.get('discount') or 0):lines.append('Discount (%s): -%s'%(o.get('code') or '',money(o['discount'])))
    if float(o.get('wallet_used') or 0):lines.append('Paid from e-wallet: -%s'%money(o['wallet_used']))
    lines+=['Total: %s'%money(o['total']),'Payment: %s'%pay,'Name: %s'%o['buyer_name'],'Email: %s'%(o.get('buyer_email') or '-'),'Phone: %s'%(o.get('buyer_phone') or '-'),
      'Estimated delivery: %s'%est,'','Track your order any time: %s'%link,'',
      'YOUR UNLOCK CODE: %s'%o['unlock_code'],'Keep it private. When the status reaches Delivered (and payment is confirmed), open the website,',
      'go to E-books, enter this code and start reading online.','','Kevin\'s Book House']
    text='\n'.join(lines)
    e=H.escape
    rows=[('Order number','#%s'%o['id']),('Tracking number','<b>%s</b>'%e(o['tracking_no'])),('E-book',e(bk.get('title',''))+(' by '+e(bk['authors']) if bk.get('authors') else '')),
      ('Order date',parse(o['created']).strftime('%d %b %Y, %H:%M UTC')),('Subtotal',sub)]
    if float(o.get('discount') or 0):rows.append(('Discount (%s)'%e(o.get('code') or ''),'-'+money(o['discount'])))
    if float(o.get('wallet_used') or 0):rows.append(('Paid from e-wallet','-'+money(o['wallet_used'])))
    rows+=[('Total','<b>%s</b>'%money(o['total'])),('Payment',e(pay)),('Name',e(o['buyer_name'])),('Email',e(o.get('buyer_email') or '-')),('Phone',e(o.get('buyer_phone') or '-')),('Estimated delivery',est)]
    tr=''.join('<tr><td style="padding:7px 0;color:#777;border-bottom:1px solid #eee">%s</td><td style="padding:7px 0;border-bottom:1px solid #eee;text-align:right">%s</td></tr>'%(k,v) for k,v in rows)
    htm=('<div style="font-family:Georgia,serif;max-width:560px;margin:auto;color:#222"><h2 style="font-weight:400;color:#D2372A;margin-bottom:4px">Kevin\'s Book House</h2>'
      '<p>Hello %s, thank you! Your e-book order is confirmed.</p><table style="width:100%%;border-collapse:collapse;font-size:15px">%s</table>'
      '<p style="margin:22px 0 6px"><a href="%s" style="background:#222;color:#fff;padding:11px 20px;border-radius:99px;text-decoration:none">Track your order</a></p>'
      '<div style="margin:22px 0;padding:18px;border:2px dashed #D2372A;text-align:center"><div style="font-size:12px;letter-spacing:.14em;color:#777">YOUR UNLOCK CODE</div>'
      '<div style="font:700 26px monospace;letter-spacing:.1em;margin-top:6px">%s</div><div style="font-size:13px;color:#777;margin-top:8px">Works once the status is Delivered and payment is confirmed.</div></div></div>')%(e(o['buyer_name']),tr,e(link),e(o['unlock_code']))
    s='Kevin\'s Book House: order #%s confirmed. Tracking %s. Unlock code %s (works after delivery). Track: %s'%(o['id'],o['tracking_no'],o['unlock_code'],link)
    return 'Order #%s confirmed - %s'%(o['id'],bk.get('title','your e-book')),text,htm,s
def delivered_msg(o,bk,paid):
    site=mailer.site_url()
    extra='Enter your unlock code on the E-books page to start reading.' if paid else 'Payment is not confirmed yet. Once it is, your code will open the book.'
    text='Hello %s,\n\nGood news: your e-book "%s" (order #%s, tracking %s) is now DELIVERED.\n%s\n\n%s/#track=%s\n\nKevin\'s Book House'%(o['buyer_name'],bk.get('title',''),o['id'],o['tracking_no'],extra,site,o['tracking_no'])
    htm='<div style="font-family:Georgia,serif;max-width:560px;margin:auto"><h2 style="font-weight:400;color:#D2372A">Delivered</h2><p>Hello %s, your e-book <b>%s</b> is now delivered.</p><p>%s</p><p><a href="%s/#track=%s">Open your order</a></p></div>'%(H.escape(o['buyer_name']),H.escape(bk.get('title','')),H.escape(extra),site,H.escape(o['tracking_no']))
    return 'Delivered: %s'%bk.get('title','your e-book'),text,htm,'Kevin\'s Book House: your e-book %s is delivered. Enter your unlock code on the E-books page to read it.'%bk.get('title','')
def deliver_msg(o,fn):
    bk=book_of(o['id']);s,t,h,sm=fn(o,bk,pay_status(o['id'])=='paid')
    mailer.send(o.get('buyer_email'),o.get('buyer_phone'),s,t,h,sm,o['id'])
# ---------- placing an order ----------
def order(b,u):
    import modules as M
    name=(b.get('name') or '').strip()[:80];email=(b.get('email') or '').strip().lower()[:120];phone=(b.get('phone') or '').strip()[:30]
    if not name:raise Exception('Please enter your name')
    if not email and not phone:raise Exception('Enter an email or a phone number so we can send your order details')
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$',email):raise Exception('That email address does not look right')
    cid=u[1] if u and u[0]=='c' else None
    c=conn();bk=c.execute("select * from books where id=? and kind='ebook'",(int(b['book_id']),)).fetchone()
    if not bk:raise Exception('This book is not sold as an e-book')
    if not bk['ebook_file']:raise Exception('This e-book has no file yet. Please try again later')
    p=bk['sale_price'] if bk['sale_price'] and 0<bk['sale_price']<bk['price'] else bk['price']
    cd=(b.get('code') or '').upper().strip();disc=0
    if cd:
        d=c.execute('select percent from discounts where code=? and '+M.OKCODE,(cd,)).fetchone()
        if not d:raise Exception('That code is invalid or expired')
        disc=round(p*d['percent']/100,2)
    fin=round(p-disc,2);wal=0;cb=0;pct=0
    if cid:
        bal=c.execute('select coalesce(wallet,0) w from customers where id=?',(cid,)).fetchone()['w']
        if b.get('wallet'):wal=round(min(bal,fin),2)
        pct=M.pct_for(fin);cb=round((fin-wal)*pct/100,2)
    elif b.get('wallet'):raise Exception('Log in to pay with your e-wallet')
    tn='KBHEB-'+code(10)
    while c.execute('select 1 from orders where tracking_no=?',(tn,)).fetchone():tn='KBHEB-'+code(10)
    uc='EB-'+'-'.join(code(4) for _ in range(3))
    oid=c.execute("insert into orders(customer_id,total,discount,code,wallet_used,cashback,status,kind,tracking_no,unlock_code,buyer_name,buyer_email,buyer_phone,delivery_days) values(?,?,?,?,?,?,'pending','ebook',?,?,?,?,?,?)",
        (cid,fin,disc,cd or None,wal,cb,tn,uc,name,email,phone,bk['delivery_days'] or 3)).lastrowid
    c.execute('insert into order_items(order_id,book_id,qty,price) values(?,?,?,?)',(oid,bk['id'],1,p))
    paid=wal>=fin
    c.execute('insert into payments(order_id,amount,method,status) values(?,?,?,?)',(oid,fin,'e-wallet' if wal>0 and paid else 'e-wallet + pay later' if wal>0 else 'pay later','paid' if paid else 'unpaid'))
    if wal>0:M.wallet_add(c,cid,-wal,'spend','E-book order #%s'%oid)
    if cb>0:
        M.wallet_add(c,cid,cb,'cashback','%s%% cashback on e-book order #%s'%(pct,oid))
        M.notify(c,'c:%d'%cid,'cashback','You earned $%.2f e-money'%cb,'%s%% cashback on order #%s'%(pct,oid),'account')
    M.notify(c,'admin','order','New e-book order #%s'%oid,'%s · %s · %s'%(name,money(fin),bk['title']),'ebook_orders')
    if cid:M.notify(c,'c:%d'%cid,'order','E-book order #%s confirmed'%oid,'Tracking number %s'%tn,'account')
    c.commit();o=dict(c.execute('select * from orders where id=?',(oid,)).fetchone());c.close()
    deliver_msg(o,confirm_msg)
    reach=bool((email and mailer.email_on()) or (phone and mailer.sms_on()))
    return {'id':oid,'tracking_no':tn,'total':fin,'cashback':cb,'paid':paid,'est':est_dt(o).strftime('%d %b %Y'),'sent':reach,'email':email,'phone':phone,'code':None if reach else uc}
# ---------- tracking ----------
_last=[0.0]
def tick(force=False):
    """Moves orders along and sends the 'delivered' message. Runs at most once a minute, whenever the site is used."""
    if not force and time.time()-_last[0]<60:return
    _last[0]=time.time()
    import modules as M
    for o in q("select * from orders where kind='ebook' and status!='cancelled' and coalesce(notified_stage,0)<4"):
        st=stage_of(o)
        if st>int(o.get('notified_stage') or 0):
            c=conn();c.execute('update orders set notified_stage=?'+(",delivered_at=datetime('now')" if st==4 else '')+' where id=?',(st,o['id']))
            if o['customer_id']:M.notify(c,'c:%d'%o['customer_id'],'order','E-book order #%s: %s'%(o['id'],STAGES[st]),'Tracking number %s'%o['tracking_no'],'account')
            c.commit();c.close()
            if st==4:deliver_msg(o,delivered_msg)
def view(o):
    st=stage_of(o);bk=book_of(o['id']);paid=pay_status(o['id'])=='paid'
    if st==-1:note='This order was cancelled.'
    elif st<4:note='Your e-book is on its way. When the status says Delivered you can unlock it with the code we sent you.'
    elif paid:note='Delivered! Enter your unlock code below to start reading.'
    else:note='Delivered, but payment is not confirmed yet. Your code will work as soon as it is.'
    return {'tracking_no':o['tracking_no'],'status':'Cancelled' if st==-1 else STAGES[st],'stage':st,'cancelled':st==-1,'events':events(o) if st!=-1 else [],
      'est':est_dt(o).strftime('%d %b %Y'),'created':parse(o['created']).strftime('%d %b %Y, %H:%M UTC'),
      'book':{'title':bk.get('title',''),'authors':bk.get('authors') or '','cover':bk.get('cover') or ''},'total':o['total'],'discount':o['discount'] or 0,'wallet_used':o['wallet_used'] or 0,
      'payment':'Paid' if paid else 'Pending','buyer':{'name':o['buyer_name'],'contact':mask_email(o['buyer_email']) or mask_phone(o['buyer_phone'])},
      'can_unlock':st==4 and paid,'note':note}
def track(no):
    o=q("select * from orders where kind='ebook' and tracking_no=?",(re.sub(r'\s','',no or '').upper(),),True)
    if not o:raise Exception('We could not find that tracking number. Check it and try again.')
    tick(True);o=q('select * from orders where id=?',(o['id'],),True);return view(o)
def mine(u):return [view(o) for o in q("select * from orders where kind='ebook' and customer_id=? order by id desc",(u[1],))]
# ---------- unlocking and reading ----------
def unlock(b):
    import modules as M
    raw=re.sub(r'[^A-Z0-9]','',(b.get('code') or '').upper())
    if len(raw)<8:raise Exception('Enter the unlock code from your order email')
    o=q("select * from orders where kind='ebook' and replace(unlock_code,'-','')=?",(raw,),True)
    if not o:raise Exception('That code is not valid. Check the email or message we sent you.')
    st=stage_of(o)
    if st==-1:raise Exception('This order was cancelled.')
    if st<4:raise Exception('Not delivered yet. Status: %s. Expected by %s.'%(STAGES[st],est_dt(o).strftime('%d %b %Y')))
    if pay_status(o['id'])!='paid':raise Exception('Delivered, but payment is not confirmed yet. Please pay the shop or wait for confirmation.')
    c=conn();c.execute("update orders set unlocked_at=coalesce(unlocked_at,datetime('now')) where id=?",(o['id'],));c.commit();c.close()
    rt=secrets.token_urlsafe(24);M.tok_set(rt,'r',o['id']);bk=book_of(o['id'])
    return {'rt':rt,'title':bk.get('title',''),'authors':bk.get('authors') or ''}
def file_for(rt):
    import modules as M
    t=M.tok_get(rt)
    if not t or t[0]!='r':return None
    bk=book_of(t[1])
    if not bk.get('ebook_file'):return None
    return os.path.join(PRIV,os.path.basename(bk['ebook_file']))
# ---------- admin ----------
def upload(b):
    data=b.get('data') or ''
    if ',' not in data:raise Exception('No file received')
    raw=base64.b64decode(data.split(',',1)[1])
    if raw[:4]!=b'%PDF':raise Exception('Please upload a PDF file')
    if len(raw)>25*1024*1024:raise Exception('That file is over 25 MB')
    name=secrets.token_hex(10)+'.pdf';open(os.path.join(PRIV,name),'wb').write(raw);return {'file':name}
def admin_list():
    tick(True);out=[]
    for o in q("select * from orders where kind='ebook' order by id desc"):
        st=stage_of(o);bk=book_of(o['id'])
        out.append({'id':o['id'],'tracking':o['tracking_no'],'code':o['unlock_code'],'ebook':bk.get('title',''),'buyer':o['buyer_name'],'contact':o['buyer_email'] or o['buyer_phone'] or '',
          'stage':'Cancelled' if st==-1 else STAGES[st],'paid':pay_status(o['id']),'total':o['total'],'created':o['created'][:16],'est':est_dt(o).strftime('%d %b %Y')})
    return out
def action(b):
    import modules as M
    o=q("select * from orders where kind='ebook' and id=?",(int(b['id']),),True)
    if not o:raise Exception('Order not found')
    a=b.get('action');c=conn();msg='Done'
    if a in('advance','deliver'):
        if o['status']=='cancelled':raise Exception('This order is cancelled')
        new=4 if a=='deliver' else min(4,stage_of(o)+1)
        c.execute("update orders set stage_override=?,override_at=datetime('now') where id=?",(new,o['id']));msg='Stage: '+STAGES[new]
    elif a=='paid':
        c.execute("update payments set status='paid' where order_id=?",(o['id'],))
        if o['customer_id']:M.notify(c,'c:%d'%o['customer_id'],'order','Payment received for e-book order #%s'%o['id'],'','account')
        msg='Payment marked as received'
    elif a=='resend':
        c.commit();c.close();deliver_msg(o,confirm_msg);return {'msg':'Confirmation sent again'}
    elif a=='cancel':
        if o['status']!='cancelled':
            c.execute("update orders set status='cancelled' where id=?",(o['id'],))
            if o['customer_id']:
                if (o['wallet_used'] or 0)>0:M.wallet_add(c,o['customer_id'],o['wallet_used'],'refund','E-book order #%s cancelled'%o['id'])
                if (o['cashback'] or 0)>0:M.wallet_add(c,o['customer_id'],-o['cashback'],'adjust','Cashback reversed, order #%s cancelled'%o['id'])
                M.notify(c,'c:%d'%o['customer_id'],'order','E-book order #%s was cancelled'%o['id'],'','account')
        msg='Order cancelled'
    else:raise Exception('Unknown action')
    c.commit();c.close();return {'msg':msg}
def handle(m,P,b,u):
    sub=P[1] if len(P)>1 else '';adm=bool(u and u[0]=='a');cus=bool(u and u[0]=='c')
    if sub=='order' and m=='POST':return order(b,u)
    if sub=='track':return track(P[2] if len(P)>2 else '')
    if sub=='unlock' and m=='POST':return unlock(b)
    if sub=='mine':
        if not cus:raise PermissionError
        return mine(u)
    if not adm:raise PermissionError
    if sub=='upload' and m=='POST':return upload(b)
    if sub=='orders':return admin_list()
    if sub=='action' and m=='POST':return action(b)
    raise Exception('Unknown e-book request')