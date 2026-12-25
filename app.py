"""Kevin's Book House - run:  python app.py   then open http://localhost:5000"""
import os
from flask import Flask,render_template,request,jsonify,send_from_directory,send_file
from database import init_db
import modules,ebooks
app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=48*1024*1024
init_db()
@app.route('/')
def index():return render_template('index.html')
@app.route('/admin')
def admin():return render_template('admin.html')
@app.route('/uploads/<path:f>')
def uploads(f):return send_from_directory(getattr(modules,'UP',os.path.join(os.path.dirname(os.path.abspath(__file__)),'static','uploads')),f)
@app.route('/ebook/file')
def ebook_file():
    p=ebooks.file_for(request.args.get('rt',''))
    if not p or not os.path.exists(p):return 'This e-book is not available. Unlock it again from the E-books page.',404
    r=send_file(p,mimetype='application/pdf',as_attachment=False,download_name='ebook.pdf');r.headers['Cache-Control']='no-store';return r
@app.route('/api/<path:p>',methods=['GET','POST','PUT','DELETE'])
def api(p):
    try:return jsonify(modules.handle(request.method,p.strip('/').split('/'),request.get_json(silent=True) or {},request.headers.get('Authorization','')))
    except PermissionError:return jsonify(error='Please log in with the right account'),403
    except Exception as e:return jsonify(error=str(e)),400
if __name__=='__main__':
    print("Kevin's Book House -> http://localhost:5000  (admin: admin@kevins.com / admin123)");app.run(debug=True)