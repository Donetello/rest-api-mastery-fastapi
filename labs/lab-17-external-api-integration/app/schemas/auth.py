from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TokenPair(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "access_token": "example-access-token",
                    "refresh_token": "example-refresh-token",
                    "token_type": "bearer",
                    "expires_in": 900,
                }
            ]
        }
    )

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # seconds until the access token expires


class RefreshRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"refresh_token": "example-refresh-token"}]
        },
    )

    # The shape of the value secrets.token_urlsafe makes: anything else is a 422 straight away.
    refresh_token: str = Field(max_length=200, pattern=r"^[A-Za-z0-9_-]+$")
