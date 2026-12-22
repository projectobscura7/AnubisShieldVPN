import jwt
import uuid
from datetime import datetime, timezone, timedelta

JWT_SECRET_KEY = "CHANGE_ME_WITH_AT_LEAST_24_CHARACTERS"
JWT_ALGORITHM = "HS256"

expire_minutes = 60 * 24 * 30  # 30 days
UTC = timezone.utc
now = datetime.now(UTC)
expires_at = now + timedelta(minutes=expire_minutes)

payload = {
    "typ": "access",
    "jti": uuid.uuid4().hex,
    "sub": "admin-ops",
    "email": "ops@anubisshield.dev",
    "role": "admin",
    "exp": int(expires_at.timestamp()),
    "iat": int(now.timestamp()),
}

token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
print("TOKEN_VALUE=" + token)
print("PREVIEW=" + token[:80] + "...")
