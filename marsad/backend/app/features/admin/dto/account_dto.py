import uuid
from datetime import datetime

from pydantic import Field, SecretStr, field_validator

from app.features.admin.enums.admin_enums import PlatformAccountKind
from app.features.admin.models.platform_admin import DISPLAY_NAME_LENGTH
from app.features.admin.validators import check_new_password, normalise_email, tidy_display_name
from app.shared.dto import APIModel

# Passwords travel as SecretStr: a validation error never echoes one back.


class AccountResponse(APIModel):
    """One Platform Admin account as every account sees it. No password material, ever."""

    id: uuid.UUID
    email: str
    display_name: str | None
    kind: PlatformAccountKind
    added_by: str | None = Field(
        default=None, description="Name or email of the account that added this one"
    )
    created_at: datetime
    last_login_at: datetime | None
    password_changed_at: datetime | None
    is_you: bool = False


class PartnerCreateRequest(APIModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=DISPLAY_NAME_LENGTH)
    password: SecretStr = Field(max_length=256)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalise_email(value)

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str) -> str:
        name = tidy_display_name(value)
        if name is None:
            raise ValueError("must not be blank")
        return name

    @field_validator("password")
    @classmethod
    def _password(cls, value: SecretStr) -> SecretStr:
        check_new_password(value.get_secret_value())
        return value


class AccountUpdateRequest(APIModel):
    """Your own name and email. Changing the email (how you sign in) needs your password."""

    display_name: str | None = Field(default=None, max_length=DISPLAY_NAME_LENGTH)
    email: str | None = Field(default=None, min_length=3, max_length=320)
    current_password: SecretStr | None = Field(default=None, max_length=256)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        return None if value is None else normalise_email(value)

    @field_validator("display_name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return tidy_display_name(value)


class PasswordChangeRequest(APIModel):
    current_password: SecretStr = Field(min_length=1, max_length=256)
    new_password: SecretStr = Field(max_length=256)

    @field_validator("new_password")
    @classmethod
    def _password(cls, value: SecretStr) -> SecretStr:
        check_new_password(value.get_secret_value())
        return value
