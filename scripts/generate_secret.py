"""Print a strong random JWT secret: python scripts/generate_secret.py"""
import secrets

print(secrets.token_urlsafe(48))
