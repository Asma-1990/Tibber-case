import os

from snowflake.sqlalchemy import URL
from sqlalchemy import create_engine


# Snowflake connection from environment variables (see README.md).
# Login with SNOWFLAKE_PASSWORD, or with a key pair: SNOWFLAKE_PRIVATE_KEY (PEM text)
# and SNOWFLAKE_PRIVATE_KEY_PASSPHRASE if the key is encrypted.
def snowflake_engine():
    connect_args = {}
    private_key = os.environ.get("SNOWFLAKE_PRIVATE_KEY")
    if private_key:
        from cryptography.hazmat.primitives import serialization

        passphrase = os.environ.get("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE") or None
        key = serialization.load_pem_private_key(
            private_key.encode(), password=passphrase.encode() if passphrase else None
        )
        connect_args["private_key"] = key.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

    url = URL(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ.get("SNOWFLAKE_PASSWORD", ""),
        role=os.environ["SNOWFLAKE_ROLE"],
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        database=os.environ["SNOWFLAKE_DATABASE"],
        schema=os.environ["SNOWFLAKE_SCHEMA"],
    )
    return create_engine(url, connect_args=connect_args)
