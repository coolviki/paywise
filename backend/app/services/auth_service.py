import logging
import re
import time
from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session
import httpx
from jose import jwt, JWTError
from ..models.user import User
from ..schemas.user import UserCreate, TokenResponse, UserResponse
from ..core.security import create_access_token
from ..core.config import settings

logger = logging.getLogger(__name__)


CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
DEFAULT_CERTS_TTL = 3600  # used when Google's response has no max-age
MIN_REFETCH_SECONDS = 60  # so tokens with made-up key ids can't make us hammer Google
CLOCK_SKEW_SECONDS = 60


class SigningKeysUnavailable(Exception):
    """Google's public keys couldn't be fetched, so no token can be checked right now."""


class AuthService:
    _certs: dict = {}
    _certs_expire_at: float = 0
    _certs_fetched_at: float = 0

    @classmethod
    async def _fetch_certs(cls) -> None:
        now = time.time()
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(CERTS_URL)
                response.raise_for_status()
                certs = response.json()
        except (httpx.HTTPError, ValueError) as e:
            raise SigningKeysUnavailable(str(e)) from e
        max_age = re.search(r"max-age=(\d+)", response.headers.get("cache-control", ""))
        cls._certs = certs
        cls._certs_fetched_at = now
        cls._certs_expire_at = now + (int(max_age.group(1)) if max_age else DEFAULT_CERTS_TTL)

    @classmethod
    async def _get_cert(cls, kid: str) -> Optional[str]:
        """Google's certificate for a key id. Google rotates these, so they are refetched
        when they expire, or when a token names a key we haven't seen."""
        now = time.time()
        if now >= cls._certs_expire_at:
            await cls._fetch_certs()
        elif kid not in cls._certs and now - cls._certs_fetched_at > MIN_REFETCH_SECONDS:
            await cls._fetch_certs()
        return cls._certs.get(kid)

    @classmethod
    async def verify_google_token(cls, id_token: str) -> Optional[dict]:
        """Verify a Firebase ID token and return the user's details, or None if it isn't valid.

        Checks Google's signature, expiry, and that it was issued for our Firebase project
        (https://firebase.google.com/docs/auth/admin/verify-id-tokens), and that it is a
        Google sign-in with a verified email, because accounts are matched by email.
        Raises SigningKeysUnavailable if Google's keys can't be fetched."""
        project_id = settings.firebase_project_id
        try:
            header = jwt.get_unverified_header(id_token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str):
                return None
            cert = await cls._get_cert(kid)
            if not cert:
                return None
            claims = jwt.decode(
                id_token,
                cert,
                algorithms=["RS256"],
                audience=project_id,
                issuer=f"https://securetoken.google.com/{project_id}",
                options={"require_exp": True, "require_iat": True, "require_aud": True,
                         "require_iss": True, "require_sub": True, "leeway": CLOCK_SKEW_SECONDS},
            )
        except JWTError as e:
            logger.warning("Rejected sign-in token: %s", e)
            return None

        email = claims.get("email")
        provider = (claims.get("firebase") or {}).get("sign_in_provider")
        latest = time.time() + CLOCK_SKEW_SECONDS
        if (not claims["sub"] or claims["iat"] > latest or claims.get("auth_time", 0) > latest
                or not email or claims.get("email_verified") is not True or provider != "google.com"):
            logger.warning("Rejected sign-in token: claims not acceptable")
            return None

        return {
            "sub": claims["sub"],
            "email": email,
            "name": claims.get("name") or email.split("@")[0],
            "picture": claims.get("picture"),
        }

    @staticmethod
    def get_user_by_email(db: Session, email: str) -> Optional[User]:
        """Get user by email."""
        return db.query(User).filter(User.email == email).first()

    @staticmethod
    def get_user_by_id(db: Session, user_id: str) -> Optional[User]:
        """Get user by ID."""
        return db.query(User).filter(User.id == user_id).first()

    @staticmethod
    def create_user(db: Session, user_data: UserCreate) -> User:
        """Create a new user."""
        user = User(
            email=user_data.email,
            name=user_data.name,
            profile_picture=user_data.profile_picture,
            auth_provider=user_data.auth_provider,
            auth_provider_id=user_data.auth_provider_id,
            last_login=datetime.utcnow(),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def update_last_login(db: Session, user: User) -> User:
        """Update user's last login time."""
        user.last_login = datetime.utcnow()
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    async def authenticate_google(db: Session, id_token: str) -> Optional[TokenResponse]:
        """Authenticate user with Google ID token."""
        token_info = await AuthService.verify_google_token(id_token)

        if not token_info:
            return None

        email = token_info.get("email")
        if not email:
            return None

        user = AuthService.get_user_by_email(db, email)

        if user:
            user = AuthService.update_last_login(db, user)
        else:
            user_data = UserCreate(
                email=email,
                name=token_info.get("name", email.split("@")[0]),
                profile_picture=token_info.get("picture"),
                auth_provider="google",
                auth_provider_id=token_info.get("sub"),
            )
            user = AuthService.create_user(db, user_data)

        access_token = create_access_token(data={"sub": str(user.id)})

        return TokenResponse(
            access_token=access_token,
            user=UserResponse.model_validate(user),
        )
