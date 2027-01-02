# OpenFlow maintenance

## Dependency updates

Dependabot checks npm and GitHub Actions on Mondays at 09:00 India time.
Patch and minor updates share a PR per ecosystem. Major updates stay separate.
Version update PRs are capped at three for npm and two for Actions. Review each
group's changelog and lockfile changes. If a group fails, isolate the failing
dependency before accepting the others.

## Reviewing a pull request

1. Open the latest Checks run. Review the contributor report and verify the
   proposed merge against current main. A skipped or stale check is inconclusive.
2. For exercise changes, check the solution, distractors, examples and teaching
   value. For interface changes, check the preview on narrow and wide screens.
3. Inspect dependency changes, authentication, database permissions and workflow
   changes manually. Separate deployment authorization issues from code failures.
4. Confirm the right issue and contributor before applying program labels.
   Dependency bot PRs are maintenance work and do not earn program points.
5. After merging, check the new main commit's verification job and deployment.
   If either fails, investigate before merging further changes.

These files do not grant automatic merge permission or configure branch protection.

## Runtime and verification

The application uses Node.js 26, documented in `.nvmrc` and `package.json`.
CI reads the same version file and production should use the same major version.
Keep the lockfile, runtime configuration and documentation aligned when upgrading.
Run all Node test suites (`node --test tests/*.test.mjs`) and the existing Python,
typecheck, build and browser checks before shipping a change.

The required database-access job starts a fresh Supabase database, compares the
exact migration versions, synchronizes the current trusted catalogue, and runs
`scripts/run-db-tests.sh`. The PostgreSQL/PostgREST workflow exercises the full
ordered migration chain, legacy-progress upgrade and direct API writes.
The shared post-migration suite includes daily missions and their revision,
ownership and payload-shape checks. All SQL fixtures run only in disposable
databases, never against production or a persistent learner database.

## Database migration ledger

Apply new migrations in ascending filename order. A fresh database can apply
every repository migration. For an existing database, inspect its ledger first:

```sql
select version, name from supabase_migrations.schema_migrations order by version;
```

The version is the numeric filename prefix. A migration applied through another
tool or the SQL editor may have a different ledger version or no recorded
version even if the schema already contains its changes. A matching count or name
alone does not prove that the SQL is equivalent.

Before starting a local database or proposing a migration, run:

```sh
python3 -I scripts/check_migration_history.py
```

The required database-access job now runs this offline structural check before
starting Supabase. A repeated numeric version is rejected even when the two SQL
filenames differ. The post-start exact-version check remains required.

For an existing deployment, export only the migration ledger (not learner data)
from a trusted administrative read-only session into a private, untracked JSON
file. For example, the following SELECT produces the array accepted by the
preflight's optional comparison mode:

```sql
select coalesce(json_agg(json_build_object(
  'version', version, 'name', name, 'statements', statements
) order by version), '[]'::json)
from supabase_migrations.schema_migrations;
```

Save the JSON result as a local file; do not commit it. Then run:

```sh
python3 -I scripts/check_migration_history.py --ledger /private/path/migration-ledger.json
```

The comparison prints versions, names and evidence status only, not SQL. It
exits nonzero for version drift, missing or extra entries, name mismatches,
missing statement history, or non-identical SQL text (including statement-split
exports that require manual comparison). Even exact SQL text is not proof that
the actual deployed schema is equivalent. A nonzero result is a release stop,
not authorization to repair a ledger. New forward migrations must be explicitly
reviewed before application; the strict comparison is not a migration runner.

If versions differ, stop before automated schema deployment. Compare the recorded
migration SQL and actual schema with the repository revision in a disposable
clone or staging environment. Back up the live database, verify the proposed
ledger reconciliation and obtain maintainer approval before any repair. Never
blindly replay an existing migration, delete ledger entries or run a database
push against a mismatched history. Keep the historical migration files immutable;
use reviewed forward migrations for actual schema changes.

Catalogue updates are a separate, additive synchronization step. Follow the
[production release gate](practice-answer-validation.md#production-release-gate)
for the exact trusted release commit. Do not bypass the guard or use privileged
credentials in CI.
