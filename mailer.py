"""Sends order emails (SMTP) and text messages (Twilio). Every message is also saved in the 'outbox' table,
so you can see what was sent, what failed and what could not be sent because email/SMS is not set up yet."""
import os,smtplib,ssl,threading,base64,urllib.request,urllib.parse
from email.message import EmailMessage
from database import conn
HERE=os.path.dirname(os.path.abspath(__file__))
ENV=os.path.join(HERE,'.env')                      # optional file with KEY=value lines (keep it out of GitHub)
if os.path.exists(ENV):
    for _l in open(ENV,encoding='utf-8'):
        _l=_l.strip()
        if _l and not _l.startswith('#') and '=' in _l:
            _k,_v=_l.split('=',1);os.environ.setdefault(_k.strip(),_v.strip().strip('"\''))
def email_on():return bool(os.environ.get('SMTP_HOST') and os.environ.get('SMTP_USER') and os.environ.get('SMTP_PASS'))
def sms_on():return bool(os.environ.get('TWILIO_SID') and os.environ.get('TWILIO_TOKEN') and os.environ.get('TWILIO_FROM'))
def site_url():return os.environ.get('SITE_URL','http://localhost:5000').rstrip('/')
def log(channel,to,subject,body,status,order_id):
    c=conn();c.execute('insert into outbox(channel,to_addr,subject,body,status,order_id) values(?,?,?,?,?,?)',(channel,to,subject,body,status,order_id));c.commit();c.close()
def _email(to,subject,text,html):
    msg=EmailMessage();msg['Subject']=subject;msg['From']=os.environ.get('MAIL_FROM') or os.environ['SMTP_USER'];msg['To']=to
    msg.set_content(text)
    if html:msg.add_alternative(html,subtype='html')
    host=os.environ['SMTP_HOST'];port=int(os.environ.get('SMTP_PORT','587'));ctx=ssl.create_default_context()
    if port==465:
        with smtplib.SMTP_SSL(host,port,context=ctx,timeout=20) as s:s.login(os.environ['SMTP_USER'],os.environ['SMTP_PASS']);s.send_message(msg)
    else:
        with smtplib.SMTP(host,port,timeout=20) as s:s.starttls(context=ctx);s.login(os.environ['SMTP_USER'],os.environ['SMTP_PASS']);s.send_message(msg)
def _sms(to,text):
    sid=os.environ['TWILIO_SID'];tok=os.environ['TWILIO_TOKEN']
    data=urllib.parse.urlencode({'To':to,'From':os.environ['TWILIO_FROM'],'Body':text}).encode()
    req=urllib.request.Request('https://api.twilio.com/2010-04-01/Accounts/%s/Messages.json'%sid,data=data)
    req.add_header('Authorization','Basic '+base64.b64encode(('%s:%s'%(sid,tok)).encode()).decode())
    urllib.request.urlopen(req,timeout=20).read()
def send(email,phone,subject,text,html,sms,order_id=None,wait=None):
    """Send to the email and/or the phone number. Runs in the background so the order page stays fast."""
    def job():
        if email:
            if email_on():
                try:_email(email,subject,text,html);log('email',email,subject,text,'sent',order_id)
                except Exception as e:log('email',email,subject,text,'failed: '+str(e)[:140],order_id)
            else:log('email',email,subject,text,'not configured',order_id)
        if phone:
            if sms_on():
                try:_sms(phone,sms);log('sms',phone,subject,sms,'sent',order_id)
                except Exception as e:log('sms',phone,subject,sms,'failed: '+str(e)[:140],order_id)
            else:log('sms',phone,subject,sms,'not configured',order_id)
    if wait is None:wait=os.environ.get('MAIL_WAIT')=='1'
    if wait:job()
    else:threading.Thread(target=job,daemon=True).start()