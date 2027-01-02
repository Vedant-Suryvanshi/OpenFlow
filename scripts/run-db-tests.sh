#!/usr/bin/env bash
# Execute the same post-migration suites on both disposable CI databases.
set -euo pipefail
if [[ "${OPENFLOW_DISPOSABLE_DB:-}" != 1 || $# -eq 0 ]]; then
  echo "Only run against a fresh disposable database; pass a psql command and OPENFLOW_DISPOSABLE_DB=1." >&2
  exit 1
fi
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for suite in owner_access achievement_evidence study_items daily_mission practice_reviews practice_review_validation practice_review_atomicity catalog_release_check assessment_visibility; do
  echo "Running supabase/tests/$suite.sql"
  "$@" -X -v ON_ERROR_STOP=1 < "supabase/tests/$suite.sql"
done
