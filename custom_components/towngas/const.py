"""Constants for the Towngas integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "towngas"
NAME = "港华燃气"

BASE_URL = "https://suzhou.towngasvcc.com"
CLIENT_ID = "db196d62f7d211e8a9b2fa163e955d28"

CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_ORG_CODE = "org_code"
CONF_SUBS_CODE = "subs_code"
CONF_ACCOUNT_NAME = "account_name"

DEFAULT_ORG_CODE = "SU0105"
DEFAULT_SCAN_INTERVAL = timedelta(minutes=30)
DEFAULT_HISTORY_LIMIT = 12

CODE_CHECK_ROUTERS = 0x11A2
CODE_QUERY_BILLS = 0xDBC
CODE_QUERY_SUBS = 0xDB1
CODE_OAUTH_TOKEN = 0x05DE
