"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-07-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tables are created by SQLAlchemy metadata on startup (create_all).
    # This revision marks the baseline for future Alembic migrations.
    # Generate a full autogenerate after first run:
    #   alembic revision --autogenerate -m "sync"
    pass


def downgrade() -> None:
    pass
