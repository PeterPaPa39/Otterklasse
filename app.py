import os, sqlite3, secrets, zipfile, io, shutil
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, send_file, abort, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UPLOADS = DATA / "uploads"
DB = DATA / "otterklasse.db"
DATA.mkdir(exist_ok=True); UPLOADS.mkdir(exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("OTTER_SECRET", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
ALLOWED = {"jpg","jpeg","png","webp","gif","heic"}

def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init():
    c=db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'parent', active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS albums(
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS photos(
      id INTEGER PRIMARY KEY AUTOINCREMENT, album_id INTEGER NOT NULL, filename TEXT NOT NULL,
      original_name TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(album_id) REFERENCES albums(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS messages(
      id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS comments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, message_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
      body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY(message_id) REFERENCES messages(id) ON DELETE CASCADE,
      FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    admin=os.environ.get("OTTER_ADMIN_EMAIL","admin@otterklasse.local")
    pw=os.environ.get("OTTER_ADMIN_PASSWORD","ChangeMe123!")
    if c.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]==0:
        c.execute("INSERT INTO users(email,password,role) VALUES(?,?,?)",(admin,generate_password_hash(pw),"admin"))
    c.commit(); c.close()

def login_required(f):
    @wraps(f)
    def w(*a,**kw):
        if not session.get("uid"): return redirect(url_for("login"))
        return f(*a,**kw)
    return w

def admin_required(f):
    @wraps(f)
    def w(*a,**kw):
        if session.get("role")!="admin": abort(403)
        return f(*a,**kw)
    return w

@app.get("/")
@login_required
def home():
    c=db()
    albums=c.execute("SELECT a.*, COUNT(p.id) n FROM albums a LEFT JOIN photos p ON p.album_id=a.id GROUP BY a.id ORDER BY a.created_at DESC").fetchall()
    msg=c.execute("SELECT * FROM messages ORDER BY created_at DESC LIMIT 10").fetchall()
    comments=c.execute("SELECT c.*, u.email FROM comments c JOIN users u ON u.id=c.user_id ORDER BY c.created_at ASC").fetchall()
    c.close()
    return render_template("home.html",albums=albums,messages=msg,comments=comments,admin=session.get("role")=="admin")

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form["email"].strip().lower(); pw=request.form["password"]
        c=db(); u=c.execute("SELECT * FROM users WHERE email=? AND active=1",(email,)).fetchone(); c.close()
        if u and check_password_hash(u["password"],pw):
            session["uid"]=u["id"]; session["role"]=u["role"]; session["email"]=u["email"]
            return redirect(url_for("home"))
        flash("Hibás e-mail-cím vagy jelszó.")
    return render_template("login.html")

@app.get("/logout")
def logout(): session.clear(); return redirect(url_for("login"))

@app.get("/album/<int:aid>")
@login_required
def album(aid):
    c=db(); a=c.execute("SELECT * FROM albums WHERE id=?",(aid,)).fetchone()
    photos=c.execute("SELECT * FROM photos WHERE album_id=? ORDER BY created_at DESC",(aid,)).fetchall(); c.close()
    if not a: abort(404)
    return render_template("album.html",album=a,photos=photos,admin=session.get("role")=="admin")

@app.post("/admin/album")
@login_required
@admin_required
def create_album():
    name=request.form["name"].strip()
    if name:
        c=db(); c.execute("INSERT INTO albums(name) VALUES(?)",(name,)); c.commit(); c.close()
    return redirect(url_for("home"))

@app.post("/admin/album/<int:aid>/upload")
@login_required
@admin_required
def upload(aid):
    c=db()
    if not c.execute("SELECT id FROM albums WHERE id=?",(aid,)).fetchone(): abort(404)
    folder=UPLOADS/str(aid); folder.mkdir(parents=True,exist_ok=True)
    for f in request.files.getlist("photos"):
        if not f or not f.filename: continue
        ext=f.filename.rsplit(".",1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED: continue
        stored=secrets.token_hex(12)+"."+ext
        f.save(folder/stored)
        c.execute("INSERT INTO photos(album_id,filename,original_name) VALUES(?,?,?)",(aid,stored,secure_filename(f.filename)))
    c.commit(); c.close(); return redirect(url_for("album",aid=aid))

@app.get("/photo/<int:pid>")
@login_required
def photo(pid):
    c=db(); p=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone(); c.close()
    if not p: abort(404)
    path=UPLOADS/str(p["album_id"])/p["filename"]
    return send_file(path,as_attachment=False,download_name=p["original_name"])

@app.get("/photo/<int:pid>/download")
@login_required
def download_photo(pid):
    c=db(); p=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone(); c.close()
    if not p: abort(404)
    return send_file(UPLOADS/str(p["album_id"])/p["filename"],as_attachment=True,download_name=p["original_name"])

@app.get("/album/<int:aid>/download")
@login_required
def download_album(aid):
    c=db(); a=c.execute("SELECT * FROM albums WHERE id=?",(aid,)).fetchone()
    ps=c.execute("SELECT * FROM photos WHERE album_id=?",(aid,)).fetchall(); c.close()
    if not a: abort(404)
    mem=io.BytesIO()
    with zipfile.ZipFile(mem,"w",zipfile.ZIP_DEFLATED) as z:
        for p in ps:
            path=UPLOADS/str(aid)/p["filename"]
            if path.exists(): z.write(path,p["original_name"])
    mem.seek(0)
    return send_file(mem,as_attachment=True,download_name=f'{a["name"]}.zip',mimetype="application/zip")

@app.post("/admin/photo/<int:pid>/delete")
@login_required
@admin_required
def delete_photo(pid):
    c=db(); p=c.execute("SELECT * FROM photos WHERE id=?",(pid,)).fetchone()
    if p:
        path=UPLOADS/str(p["album_id"])/p["filename"]
        if path.exists(): path.unlink()
        c.execute("DELETE FROM photos WHERE id=?",(pid,)); c.commit()
    c.close(); return redirect(request.referrer or url_for("home"))

@app.post("/admin/album/<int:aid>/delete")
@login_required
@admin_required
def delete_album(aid):
    c=db(); ps=c.execute("SELECT * FROM photos WHERE album_id=?",(aid,)).fetchall()
    for p in ps:
        path=UPLOADS/str(aid)/p["filename"]
        if path.exists(): path.unlink()
    c.execute("DELETE FROM photos WHERE album_id=?",(aid,)); c.execute("DELETE FROM albums WHERE id=?",(aid,)); c.commit(); c.close()
    shutil.rmtree(UPLOADS/str(aid),ignore_errors=True)
    return redirect(url_for("home"))

@app.post("/admin/message")
@login_required
@admin_required
def message():
    body=request.form["body"].strip()
    if body:
        c=db(); c.execute("INSERT INTO messages(body) VALUES(?)",(body,)); c.commit(); c.close()
    return redirect(url_for("home"))

@app.post("/admin/message/<int:mid>/delete")
@login_required
@admin_required
def delete_message(mid):
    c=db(); c.execute("DELETE FROM messages WHERE id=?",(mid,)); c.commit(); c.close()
    return redirect(url_for("home"))

@app.post("/message/<int:mid>/comment")
@login_required
def add_comment(mid):
    body=request.form["body"].strip()
    c=db()
    if not c.execute("SELECT id FROM messages WHERE id=?",(mid,)).fetchone():
        c.close(); abort(404)
    if body:
        c.execute("INSERT INTO comments(message_id,user_id,body) VALUES(?,?,?)",(mid,session["uid"],body))
        c.commit()
    c.close()
    return redirect(url_for("home"))

@app.post("/admin/comment/<int:cid>/delete")
@login_required
@admin_required
def delete_comment(cid):
    c=db(); c.execute("DELETE FROM comments WHERE id=?",(cid,)); c.commit(); c.close()
    return redirect(url_for("home"))

@app.route("/admin/users",methods=["GET","POST"])
@login_required
@admin_required
def users():
    c=db()
    if request.method=="POST":
        email=request.form["email"].strip().lower(); pw=request.form["password"]
        try:
            c.execute("INSERT INTO users(email,password,role) VALUES(?,?,?)",(email,generate_password_hash(pw),"parent")); c.commit()
        except sqlite3.IntegrityError: flash("Ez az e-mail-cím már létezik.")
    us=c.execute("SELECT id,email,active FROM users WHERE role='parent' ORDER BY email").fetchall(); c.close()
    return render_template("users.html",users=us)

@app.post("/admin/users/<int:uid>/toggle")
@login_required
@admin_required
def toggle_user(uid):
    c=db(); c.execute("UPDATE users SET active=1-active WHERE id=? AND role='parent'",(uid,)); c.commit(); c.close()
    return redirect(url_for("users"))

if __name__=="__main__":
    init(); app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
