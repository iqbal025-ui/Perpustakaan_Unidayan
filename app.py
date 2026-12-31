# Perpustakaan Unidayan - Flask + SQLite
# Jalankan: pip install flask  ->  python app.py  ->  buka http://127.0.0.1:5000
# Akun demo: admin / admin  |  anggota: saskia, dian, anggi, anggun, sania (sandi: nama + 123)
import sqlite3
from datetime import date, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "rahasia"
DENDA_PER_HARI = 1000

SKEMA = """
CREATE TABLE IF NOT EXISTS admin (id_admin INTEGER PRIMARY KEY, nama TEXT, username TEXT UNIQUE, password TEXT);
CREATE TABLE IF NOT EXISTS anggota (id_anggota INTEGER PRIMARY KEY, nama TEXT, username TEXT UNIQUE, password TEXT, alamat TEXT);
CREATE TABLE IF NOT EXISTS buku (id_buku INTEGER PRIMARY KEY, judul TEXT, penulis TEXT, stok INTEGER);
CREATE TABLE IF NOT EXISTS peminjaman (id_pinjam INTEGER PRIMARY KEY, id_anggota INTEGER, tanggal_pinjam TEXT, jatuh_tempo TEXT);
CREATE TABLE IF NOT EXISTS detail_peminjaman (id_detail INTEGER PRIMARY KEY, id_pinjam INTEGER, id_buku INTEGER, tanggal_kembali TEXT, denda INTEGER DEFAULT 0);
"""
DAFTAR_PINJAM = """SELECT p.*, d.*, a.nama, b.judul FROM peminjaman p
    JOIN detail_peminjaman d USING(id_pinjam) JOIN anggota a USING(id_anggota) JOIN buku b USING(id_buku)"""


def sql(perintah, args=()):
    """Jalankan SQL; SELECT mengembalikan daftar baris, INSERT mengembalikan id baru."""
    koneksi = sqlite3.connect("perpus.db")
    koneksi.row_factory = sqlite3.Row
    hasil = koneksi.execute(perintah, args)
    data = hasil.fetchall() if perintah.lstrip().upper().startswith("SELECT") else hasil.lastrowid
    koneksi.commit()
    koneksi.close()
    return data


def siapkan():
    sqlite3.connect("perpus.db").executescript(SKEMA)
    if not sql("SELECT * FROM admin"):
        sql("INSERT INTO admin(nama,username,password) VALUES (?,?,?)", ("Admin", "admin", generate_password_hash("admin")))
        for nama, user in [("Saskia Darmin", "saskia"), ("Dian", "dian"), ("Anggi", "anggi"),
                           ("Anggun", "anggun"), ("Sania", "sania")]:
            sql("INSERT INTO anggota(nama,username,password,alamat) VALUES (?,?,?,?)",
                (nama, user, generate_password_hash(user + "123"), "Kolaka"))
        for buku in [("Basis Data", "Andi", 3), ("Pemrograman Python", "Sari", 2), ("Jaringan Komputer", "Rudi", 1)]:
            sql("INSERT INTO buku(judul,penulis,stok) VALUES (?,?,?)", buku)


def khusus(role):
    def bungkus(f):
        @wraps(f)
        def cek(*a, **k):
            return f(*a, **k) if session.get("role") == role else redirect("/")
        return cek
    return bungkus


def denda(jatuh_tempo):
    return max((date.today() - date.fromisoformat(jatuh_tempo)).days, 0) * DENDA_PER_HARI


@app.template_filter("rp")
def rp(angka):
    return f"Rp{angka:,}".replace(",", ".")


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        for role in ("admin", "anggota"):
            u = sql(f"SELECT * FROM {role} WHERE username=?", (request.form["username"],))
            if u and check_password_hash(u[0]["password"], request.form["password"]):
                session.clear()
                session.update(role=role, id=u[0][f"id_{role}"])
                return redirect("/admin" if role == "admin" else "/buku")
        flash("Username atau kata sandi salah")
    return render_template("login.html")


@app.route("/daftar", methods=["GET", "POST"])
def daftar():
    if request.method == "POST":
        f = request.form
        try:
            sql("INSERT INTO anggota(nama,username,password,alamat) VALUES (?,?,?,?)",
                (f["nama"], f["username"], generate_password_hash(f["password"]), f["alamat"]))
            flash("Pendaftaran berhasil, silakan login")
            return redirect("/")
        except sqlite3.IntegrityError:
            flash("Username sudah dipakai")
    return render_template("daftar.html")


@app.route("/keluar")
def keluar():
    session.clear()
    return redirect("/")


@app.route("/buku")
@khusus("anggota")
def buku():
    q = f"%{request.args.get('q', '')}%"
    return render_template("buku.html", buku=sql("SELECT * FROM buku WHERE judul LIKE ? OR penulis LIKE ?", (q, q)))


@app.route("/pinjam/<int:id>", methods=["POST"])
@khusus("anggota")
def pinjam(id):
    b = sql("SELECT * FROM buku WHERE id_buku=?", (id,))
    if not b or b[0]["stok"] < 1:
        flash("Buku tidak tersedia")
        return redirect("/buku")
    hari = date.today()
    no = sql("INSERT INTO peminjaman(id_anggota,tanggal_pinjam,jatuh_tempo) VALUES (?,?,?)",
             (session["id"], str(hari), str(hari + timedelta(days=7))))
    sql("INSERT INTO detail_peminjaman(id_pinjam,id_buku) VALUES (?,?)", (no, id))
    sql("UPDATE buku SET stok=stok-1 WHERE id_buku=?", (id,))
    flash("Buku berhasil dipinjam selama 7 hari")
    return redirect("/pinjaman")


@app.route("/pinjaman")
@khusus("anggota")
def pinjaman():
    return render_template("pinjaman.html", data=sql(DAFTAR_PINJAM + " WHERE p.id_anggota=?", (session["id"],)))


@app.route("/admin")
@khusus("admin")
def admin():
    data = sql(DAFTAR_PINJAM + " WHERE d.tanggal_kembali IS NULL")
    return render_template("admin.html", data=data, denda=denda)


@app.route("/admin/kembali/<int:id>", methods=["POST"])
@khusus("admin")
def kembali(id):
    d = sql(DAFTAR_PINJAM + " WHERE d.id_detail=? AND d.tanggal_kembali IS NULL", (id,))
    if d:
        biaya = denda(d[0]["jatuh_tempo"])
        if biaya and "lunas" not in request.form:
            flash("Centang 'denda dibayar' dulu")
        else:
            sql("UPDATE detail_peminjaman SET tanggal_kembali=?, denda=? WHERE id_detail=?", (str(date.today()), biaya, id))
            sql("UPDATE buku SET stok=stok+1 WHERE id_buku=?", (d[0]["id_buku"],))
            flash("Buku sudah dikembalikan")
    return redirect("/admin")


@app.route("/admin/buku", methods=["GET", "POST"])
@khusus("admin")
def admin_buku():
    if request.method == "POST":
        f = request.form
        data = (f["judul"], f["penulis"], int(f["stok"]))
        if f.get("id"):
            sql("UPDATE buku SET judul=?, penulis=?, stok=? WHERE id_buku=?", data + (f["id"],))
        else:
            sql("INSERT INTO buku(judul,penulis,stok) VALUES (?,?,?)", data)
        flash("Data buku disimpan")
        return redirect("/admin/buku")
    return render_template("admin_buku.html", buku=sql("SELECT * FROM buku"))


@app.route("/admin/anggota", methods=["GET", "POST"])
@khusus("admin")
def admin_anggota():
    if request.method == "POST":
        f = request.form
        sql("UPDATE anggota SET nama=?, alamat=? WHERE id_anggota=?", (f["nama"], f["alamat"], f["id"]))
        flash("Data anggota disimpan")
        return redirect("/admin/anggota")
    return render_template("admin_anggota.html", anggota=sql("SELECT * FROM anggota"))


@app.route("/admin/hapus/<tabel>/<int:id>", methods=["POST"])
@khusus("admin")
def hapus(tabel, id):
    if tabel in ("buku", "anggota"):
        if sql(f"SELECT 1 FROM ({DAFTAR_PINJAM}) WHERE id_{tabel}=?", (id,)):
            flash("Tidak bisa dihapus karena ada riwayat peminjaman")
        else:
            sql(f"DELETE FROM {tabel} WHERE id_{tabel}=?", (id,))
        return redirect(f"/admin/{tabel}")
    return redirect("/admin")


@app.route("/admin/laporan")
@khusus("admin")
def laporan():
    dari = request.args.get("dari") or "0000-01-01"
    sampai = request.args.get("sampai") or "9999-12-31"
    data = sql(DAFTAR_PINJAM + " WHERE p.tanggal_pinjam BETWEEN ? AND ?", (dari, sampai))
    return render_template("laporan.html", data=data, total=sum(r["denda"] for r in data))


if __name__ == "__main__":
    siapkan()
    app.run(debug=True)
