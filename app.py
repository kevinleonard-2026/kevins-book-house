"""Kevin's Book House - run:  python app.py   then open http://localhost:5000"""
import os
from flask import Flask,render_template,request,jsonify
from database import init_db
import modules
BASE=os.path.dirname(os.path.abspath(__file__));os.makedirs(os.path.join(BASE,'static','uploads'),exist_ok=True)
if not os.path.exists(os.path.join(BASE,'secret.key')):open(os.path.join(BASE,'secret.key'),'w').write(os.urandom(16).hex())
app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=16*1024*1024
@app.route('/')
def index():return render_template('index.html')
@app.route('/admin')
def admin():return render_template('admin.html')
@app.route('/api/<path:p>',methods=['GET','POST','PUT','DELETE'])
def api(p):
    try:return jsonify(modules.handle(request.method,p.strip('/').split('/'),request.get_json(silent=True) or {},request.headers.get('Authorization','')))
    except PermissionError:return jsonify(error='Please log in with the right account'),403
    except Exception as e:return jsonify(error=str(e)),400
if __name__=='__main__':
    init_db();print("Kevin's Book House -> http://localhost:5000  (admin: admin@kevins.com / admin123)");app.run(debug=True)