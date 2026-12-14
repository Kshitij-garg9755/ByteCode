import os
from pathlib import Path
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

SECRET = os.getenv("JWT_SECRET", "")
if not SECRET and os.getenv("ENVIRONMENT", "development").lower() in {"production", "prod"}:
    raise RuntimeError("Set a unique JWT_SECRET before running CampusPrep in production")
if not SECRET:
    SECRET = "campusprep-local-demo-secret-change-before-deployment"
ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    try:
        return pwd_context.verify(password, password_hash)
    except (ValueError, TypeError):
        return False

def create_token(user_id: int, college_id: int, role: str) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "720")))
    return jwt.encode({"sub": str(user_id), "college_id": college_id, "role": role, "exp": expiry}, SECRET, algorithm=ALGORITHM)

def read_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise ValueError("Invalid or expired access token") from exc
