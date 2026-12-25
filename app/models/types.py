"""Shared column types. Postgres uses BIGINT; SQLite tests need INTEGER PKs."""

from sqlalchemy import BigInteger, Integer

PkType = BigInteger().with_variant(Integer(), "sqlite")
