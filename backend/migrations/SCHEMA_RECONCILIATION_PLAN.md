# Legacy schema reconciliation plan

## Current state reviewed

The live SQLite database is at `0004_coding_judge`. The current models describe
tenant-scoped user, assessment, question, submission, progress, and proctoring
records. Legacy tables predate those constraints and were not rebuilt when the
initial migration used `metadata.create_all()`.

Observed differences include:

- `users.branch`, `users.semester`, and `users.batch` are narrower than the ORM
  declarations; `users.updated_at` is nullable and the branch/batch/semester
  composite tenant foreign keys are missing.
- `questions.topic` is `VARCHAR(80)` rather than `VARCHAR(100)`; legacy
  `questions.updated_at` is nullable. The table remains a compatibility table
  with nullable `college_id` for shared catalog rows.
- `assessment_questions.college_id` is nullable and its unique key and FKs do
  not enforce the model's campus scope. Existing rows need a college backfill
  from their parent assessment before that column can become required.
- `assessments.updated_at`, `assessment_attempts.created_at` and
  `assessment_attempts.updated_at`, and some other legacy timestamps are
  nullable although the current models require values.
- SQLite reflection does not consistently retain names for old unique/FK
  constraints, so Alembic reports differences even where the column set looks
  correct. Compare semantic column sets and actions, not constraint names only.

## Safe migration sequence for zero drift

1. **Snapshot and inventory:** take a SQLite backup (or MySQL snapshot), record
   row counts, inspect duplicate `(college_id,email)`, duplicate
   `(college_id,roll_number)`, orphan references, and nulls in fields that will
   become required. Stop if any preflight query returns a conflict.
2. **Backfill:** derive `assessment_questions.college_id` from `assessments`;
   derive normalized branch/batch/semester reference rows from existing string
   fields only where a deterministic match exists. Backfill missing timestamps
   from `created_at` or the migration timestamp. Do not invent tenant ownership
   for ambiguous rows.
3. **Rebuild legacy SQLite tables:** use Alembic batch operations to rebuild
   `users`, `questions`, `assessment_questions`, `assessments`, and
   `assessment_attempts` with explicit ORM-equivalent types, nullability,
   indexes, unique keys, and tenant FKs. Recreate indexes after copy and verify
   row counts and `PRAGMA foreign_key_check` before committing each rebuild.
4. **MySQL/PostgreSQL deployment sequence:** create the destination schema from
   current metadata (`alembic upgrade head`) and import a reconciled SQLite
   source, or apply engine-specific online DDL in small steps. Add nullable
   columns and indexes first, backfill, then enforce `NOT NULL` and composite
   constraints. Revision `0005` verifies a clean server schema and refuses to
   run a SQLite-style rebuild when legacy server drift is detected.
5. **Verification:** run `alembic upgrade head`, `alembic check`, metadata-vs-
   inspector comparison, FK checks, and API smoke checks on a restored copy.
   Keep the snapshot until application reads/writes pass.

## Why the current revisions are additive

Revisions `0002` through `0004` add compatibility fields and new feature tables
without dropping or rewriting user data. They do not claim zero drift. A
constraint/type normalization revision should follow the preflight and backup
steps above; it must not be generated blindly from `alembic check` on the live
database.
