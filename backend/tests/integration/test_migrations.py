"""Migrations must build exactly the schema the models describe.

If someone changes a model and forgets to create a migration, `alembic check` finds the
difference and this test fails (a mechanical guardrail instead of a code-review reminder).
"""

from alembic.config import Config

from alembic import command
from app.core.config import BACKEND_DIR


def test_migrations_match_the_models(tmp_path):
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    command.upgrade(config, "head")
    command.check(config)  # raises if models and migrations differ
    command.downgrade(config, "base")
