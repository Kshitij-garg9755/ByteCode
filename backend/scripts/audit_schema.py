"""Read-only Alembic metadata drift report for the configured database."""
import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from alembic.migration import MigrationContext
from alembic.autogenerate import compare_metadata
from app.database import Base, engine
from app import models  # noqa: F401

with engine.connect() as connection:
    context = MigrationContext.configure(connection, opts={"compare_type": True, "compare_server_default": True})
    diffs = compare_metadata(context, Base.metadata)
if not diffs:
    print("Schema matches current ORM metadata.")
else:
    counts = Counter(str(item[0]) for item in diffs)
    print(f"Schema drift: {len(diffs)} differences")
    for kind, count in sorted(counts.items()):
        print(f"{kind}: {count}")
    for item in diffs:
        print(repr(item))
