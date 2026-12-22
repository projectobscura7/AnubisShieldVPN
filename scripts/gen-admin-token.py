import sys
sys.path.insert(0, ".")
from app.config import settings
from app.security import create_access_token

token = create_access_token(
    subject="admin",
    email="ops@anubisshield.dev",
    secret_key=settings.jwt_secret_key,
    algorithm=settings.jwt_algorithm,
    expire_minutes=60 * 24 * 30,
)

import os
os.environ["ANUBIS_ADMIN_TOKEN"] = token

print("TOKEN_VALUE=" + token)
print("TOKEN_PREVIEW=" + token[:60] + "...")
