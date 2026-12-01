from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import sqlite3
import secrets

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import BaseModel, Field

DB_PATH = os.getenv("DB_PATH", "social_app.db")
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE-THIS-TO-A-LONG-RANDOM-SECRET")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

app = FastAPI(title="Social Media API", description="A simple Facebook-like backend")

# During development, this allows a local HTML/CSS/JS frontend to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace "*" with your frontend domain.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(post_id, user_id),
            FOREIGN KEY(post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
        db.commit()


@app.on_event("startup")
def startup():
    init_db()


def now():
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 200_000)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def create_token(user_id: int):
    expires = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm=ALGORITHM)


def current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Login required")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    with connect() as db:
        user = db.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return dict(user)


class RegisterInput(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginInput(BaseModel):
    email: str
    password: str


class PostInput(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


class CommentInput(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


@app.get("/")
def home():
    return {"message": "Social Media API is running", "docs": "/docs"}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/register", status_code=201)
def register(data: RegisterInput):
    username = data.username.strip()
    email = data.email.strip().lower()
    if not username or not email:
        raise HTTPException(status_code=400, detail="Username and email are required")

    try:
        with connect() as db:
            cursor = db.execute(
                "INSERT INTO users (username, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (username, email, hash_password(data.password), now()),
            )
            db.commit()
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username or email already exists")

    return {"message": "Account created", "user_id": user_id}


@app.post("/api/login")
def login(data: LoginInput):
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (data.email.strip().lower(),)).fetchone()

    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    return {
        "access_token": create_token(user["id"]),
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"], "email": user["email"]},
    }


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.post("/api/posts", status_code=201)
def create_post(data: PostInput, user=Depends(current_user)):
    content = data.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Post cannot be empty")
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO posts (user_id, content, created_at) VALUES (?, ?, ?)",
            (user["id"], content, now()),
        )
        db.commit()
        post_id = cursor.lastrowid
    return {"id": post_id, "user_id": user["id"], "username": user["username"], "content": content}


@app.get("/api/posts")
def list_posts():
    with connect() as db:
        rows = db.execute("""
            SELECT p.id, p.content, p.created_at, u.id AS user_id, u.username,
                   (SELECT COUNT(*) FROM likes l WHERE l.post_id = p.id) AS likes_count,
                   (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comments_count
            FROM posts p
            JOIN users u ON u.id = p.user_id
            ORDER BY p.id DESC
        """).fetchall()
    return [dict(row) for row in rows]


@app.delete("/api/posts/{post_id}")
def delete_post(post_id: int, user=Depends(current_user)):
    with connect() as db:
        post = db.execute("SELECT user_id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            raise HTTPException(status_code=404, detail="Post not found")
        if post["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="You can delete only your own posts")
        db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        db.commit()
    return {"message": "Post deleted"}


@app.post("/api/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, data: CommentInput, user=Depends(current_user)):
    content = data.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Comment cannot be empty")
    with connect() as db:
        exists = db.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Post not found")
        cursor = db.execute(
            "INSERT INTO comments (post_id, user_id, content, created_at) VALUES (?, ?, ?, ?)",
            (post_id, user["id"], content, now()),
        )
        db.commit()
        comment_id = cursor.lastrowid
    return {"id": comment_id, "post_id": post_id, "username": user["username"], "content": content}


@app.get("/api/posts/{post_id}/comments")
def list_comments(post_id: int):
    with connect() as db:
        exists = db.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Post not found")
        rows = db.execute("""
            SELECT c.id, c.post_id, c.content, c.created_at, u.id AS user_id, u.username
            FROM comments c JOIN users u ON u.id = c.user_id
            WHERE c.post_id = ? ORDER BY c.id ASC
        """, (post_id,)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/posts/{post_id}/like")
def like_post(post_id: int, user=Depends(current_user)):
    with connect() as db:
        exists = db.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Post not found")
        try:
            db.execute(
                "INSERT INTO likes (post_id, user_id, created_at) VALUES (?, ?, ?)",
                (post_id, user["id"], now()),
            )
            db.commit()
            liked = True
        except sqlite3.IntegrityError:
            # A user can like a post only once.
            liked = False
        count = db.execute("SELECT COUNT(*) AS n FROM likes WHERE post_id = ?", (post_id,)).fetchone()["n"]
    return {"post_id": post_id, "liked": liked, "likes_count": count}


@app.delete("/api/posts/{post_id}/like")
def unlike_post(post_id: int, user=Depends(current_user)):
    with connect() as db:
        exists = db.execute("SELECT id FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Post not found")
        db.execute("DELETE FROM likes WHERE post_id = ? AND user_id = ?", (post_id, user["id"]))
        db.commit()
        count = db.execute("SELECT COUNT(*) AS n FROM likes WHERE post_id = ?", (post_id,)).fetchone()["n"]
    return {"post_id": post_id, "liked": False, "likes_count": count}
