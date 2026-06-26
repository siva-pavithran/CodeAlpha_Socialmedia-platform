from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3, os, datetime

app = Flask(__name__)
app.secret_key = "change_this_secret"

DB_NAME = "social.db"

# ---------- DB helpers ----------

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    # users (profiles)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        email TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        bio TEXT,
        created_at TEXT
    );
    """)

    # posts
    cur.execute("""
    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );
    """)

    # comments
    cur.execute("""
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (post_id) REFERENCES posts(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    );
    """)

    # likes (user likes post)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS likes (
        user_id INTEGER NOT NULL,
        post_id INTEGER NOT NULL,
        PRIMARY KEY (user_id, post_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (post_id) REFERENCES posts(id)
    );
    """)

    # follows (user follows user)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS follows (
        follower_id INTEGER NOT NULL,
        followed_id INTEGER NOT NULL,
        PRIMARY KEY (follower_id, followed_id),
        FOREIGN KEY (follower_id) REFERENCES users(id),
        FOREIGN KEY (followed_id) REFERENCES users(id)
    );
    """)

    conn.commit()
    conn.close()

def current_user():
    if "user_id" in session:
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        conn.close()
        return user
    return None

# ---------- routes ----------

@app.route("/")
def index():
    user = current_user()
    conn = get_db()
    posts = conn.execute("""
        SELECT posts.*, users.username,
               (SELECT COUNT(*) FROM likes WHERE likes.post_id = posts.id) AS like_count
        FROM posts
        JOIN users ON posts.user_id = users.id
        ORDER BY posts.created_at DESC
    """).fetchall()
    conn.close()
    return render_template("feed.html", user=user, posts=posts)

@app.route("/register", methods=["GET", "POST"])
def register():
    message = ""
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]
        bio = request.form.get("bio", "")
        created_at = datetime.datetime.now().isoformat(timespec="seconds")

        try:
            conn = get_db()
            conn.execute(
                "INSERT INTO users(username,email,password,bio,created_at) VALUES(?,?,?,?,?)",
                (username, email, password, bio, created_at),
            )
            conn.commit()
            conn.close()
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            message = "Username or email already taken"

    return render_template("register.html", message=message)

@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE email=? AND password=?",
            (email, password),
        ).fetchone()
        conn.close()

        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("index"))
        else:
            message = "Invalid email or password"

    return render_template("login.html", message=message)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/user/<int:user_id>")
def profile(user_id):
    viewer = current_user()
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        conn.close()
        return "User not found", 404

    posts = conn.execute(
        "SELECT * FROM posts WHERE user_id=? ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()

    follower_count = conn.execute(
        "SELECT COUNT(*) AS c FROM follows WHERE followed_id=?",
        (user_id,),
    ).fetchone()["c"]

    following_count = conn.execute(
        "SELECT COUNT(*) AS c FROM follows WHERE follower_id=?",
        (user_id,),
    ).fetchone()["c"]

    is_following = False
    if viewer:
        row = conn.execute(
            "SELECT 1 FROM follows WHERE follower_id=? AND followed_id=?",
            (viewer["id"], user_id),
        ).fetchone()
        is_following = row is not None

    conn.close()

    return render_template(
        "profile.html",
        profile_user=user,
        posts=posts,
        follower_count=follower_count,
        following_count=following_count,
        is_following=is_following,
        viewer=viewer,
    )

@app.route("/follow/<int:user_id>", methods=["POST"])
def follow(user_id):
    viewer = current_user()
    if not viewer or viewer["id"] == user_id:
        return redirect(url_for("profile", user_id=user_id))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO follows(follower_id, followed_id) VALUES(?,?)",
            (viewer["id"], user_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        pass
    conn.close()
    return redirect(url_for("profile", user_id=user_id))

@app.route("/unfollow/<int:user_id>", methods=["POST"])
def unfollow(user_id):
    viewer = current_user()
    if not viewer:
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute(
        "DELETE FROM follows WHERE follower_id=? AND followed_id=?",
        (viewer["id"], user_id),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("profile", user_id=user_id))

@app.route("/post/create", methods=["POST"])
def create_post():
    user = current_user()
    if not user:
        return redirect(url_for("login"))

    content = request.form.get("content", "").strip()
    if content:
        conn = get_db()
        conn.execute(
            "INSERT INTO posts(user_id, content, created_at) VALUES(?,?,?)",
            (user["id"], content, datetime.datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        conn.close()
    return redirect(url_for("index"))

@app.route("/comment/add/<int:post_id>", methods=["POST"])
def add_comment(post_id):
    user = current_user()
    if not user:
        return redirect(url_for("login"))

    content = request.form.get("content", "").strip()
    if content:
        conn = get_db()
        conn.execute(
            "INSERT INTO comments(post_id, user_id, content, created_at) VALUES(?,?,?,?)",
            (post_id, user["id"], content, datetime.datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        conn.close()
    return redirect(url_for("view_post", post_id=post_id))

@app.route("/like/<int:post_id>", methods=["POST"])
def like(post_id):
    user = current_user()
    if not user:
        return redirect(url_for("login"))

    conn = get_db()
    exists = conn.execute(
        "SELECT 1 FROM likes WHERE user_id=? AND post_id=?",
        (user["id"], post_id),
    ).fetchone()
    if not exists:
        conn.execute(
            "INSERT INTO likes(user_id, post_id) VALUES(?,?)",
            (user["id"], post_id),
        )
        conn.commit()
    conn.close()
    return redirect(url_for("view_post", post_id=post_id))

@app.route("/unlike/<int:post_id>", methods=["POST"])
def unlike(post_id):
    user = current_user()
    if not user:
        return redirect(url_for("login"))

    conn = get_db()
    conn.execute(
        "DELETE FROM likes WHERE user_id=? AND post_id=?",
        (user["id"], post_id),
    )
    conn.commit()
    conn.close()
    return redirect(url_for("view_post", post_id=post_id))

@app.route("/post/<int:post_id>")
def view_post(post_id):
    user = current_user()
    conn = get_db()
    post = conn.execute("""
        SELECT posts.*, users.username,
               (SELECT COUNT(*) FROM likes WHERE likes.post_id = posts.id) AS like_count
        FROM posts
        JOIN users ON posts.user_id = users.id
        WHERE posts.id=?
    """, (post_id,)).fetchone()

    if not post:
        conn.close()
        return "Post not found", 404

    comments = conn.execute("""
        SELECT comments.*, users.username
        FROM comments
        JOIN users ON comments.user_id = users.id
        WHERE comments.post_id=?
        ORDER BY comments.created_at ASC
    """, (post_id,)).fetchall()

    liked = False
    if user:
        row = conn.execute(
            "SELECT 1 FROM likes WHERE user_id=? AND post_id=?",
            (user["id"], post_id),
        ).fetchone()
        liked = row is not None

    conn.close()
    return render_template("post.html", post=post, comments=comments, user=user, liked=liked)

if __name__ == "__main__":
    if not os.path.exists(DB_NAME):
        init_db()
    else:
        init_db()
    app.run(debug=True)