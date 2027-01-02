-- Disposable database only.
-- Run after preceding migrations but BEFORE practice_review_validation.
-- The migration and all fixtures are rolled back together.

begin;

insert into auth.users(id)
values ('f0520000-0000-4000-8000-000000000001');

-- Explicit fixtures avoid depending on changing exercise content.
insert into openflow_internal.practice_answer_catalog
  (exercise_id, answer_kind)
values
  ('review-upgrade-quiz', 'quiz'),
  ('review-upgrade-repair', 'quiz'),
  ('review-upgrade-drill', 'drill');

-- The old guard permits these unknown/drill review rows.
insert into public.practice_reviews
  (learner_id, exercise_id, due_date, streak)
values
  (
    'f0520000-0000-4000-8000-000000000001',
    'review-upgrade-quiz', date '2026-12-01', 2
  ),
  (
    'f0520000-0000-4000-8000-000000000001',
    'review-upgrade-unknown', date '2026-12-02', 3
  ),
  (
    'f0520000-0000-4000-8000-000000000001',
    'review-upgrade-drill', date '2026-12-03', 4
  );

create temporary table review_upgrade_before as
select *
from public.practice_reviews
where learner_id = 'f0520000-0000-4000-8000-000000000001';

\ir ../migrations/202612310001_practice_review_validation.sql

do $$
begin
  -- Compare complete rows in both directions, not just their count.
  if exists (
    select * from review_upgrade_before
    except
    select * from public.practice_reviews
    where learner_id = 'f0520000-0000-4000-8000-000000000001'
  ) or exists (
    select * from public.practice_reviews
    where learner_id = 'f0520000-0000-4000-8000-000000000001'
    except
    select * from review_upgrade_before
  ) then
    raise exception 'Migration changed historical review rows';
  end if;

  if has_function_privilege(
    'authenticated',
    'openflow_internal.reject_assessment_review()',
    'EXECUTE'
  ) or has_function_privilege(
    'anon',
    'openflow_internal.reject_assessment_review()',
    'EXECUTE'
  ) then
    raise exception 'Private review validator is directly executable';
  end if;
end;
$$;

set local role authenticated;
select set_config(
  'request.jwt.claim.sub',
  'f0520000-0000-4000-8000-000000000001',
  true
);

do $$
declare
  invalid record;
begin
  -- Valid historical reviews remain editable.
  update public.practice_reviews
  set streak = 5
  where exercise_id = 'review-upgrade-quiz';

  if not found then
    raise exception 'Valid historical review was not updated';
  end if;

  -- Invalid historical reviews remain readable.
  if (
    select count(*)
    from public.practice_reviews
    where exercise_id in (
      'review-upgrade-unknown',
      'review-upgrade-drill'
    )
  ) <> 2 then
    raise exception 'Historical invalid reviews are no longer readable';
  end if;

  -- Even scheduling-only updates must pass the new guard.
  for invalid in
    select * from (
      values
        ('review-upgrade-unknown', 'Unknown exercise ID'),
        (
          'review-upgrade-drill',
          'Practice review requires a quiz exercise'
        )
    ) as cases(exercise_id, expected_message)
  loop
    begin
      update public.practice_reviews
      set due_date = due_date + 1
      where exercise_id = invalid.exercise_id;

      raise exception 'Invalid legacy review update succeeded: %',
        invalid.exercise_id;
    exception
      when check_violation then
        if sqlerrm is distinct from invalid.expected_message then
          raise exception 'Unexpected validation message: %', sqlerrm;
        end if;
    end;
  end loop;

  -- An owner can correct an invalid ID to an unused registered quiz ID.
  update public.practice_reviews
  set exercise_id = 'review-upgrade-repair'
  where exercise_id = 'review-upgrade-unknown';

  if not exists (
    select from public.practice_reviews
    where exercise_id = 'review-upgrade-repair'
      and due_date = date '2026-12-02'
      and streak = 3
  ) then
    raise exception 'Legacy review correction lost scheduling data';
  end if;

  -- The failed drill update must have left its row unchanged.
  if not exists (
    select from public.practice_reviews
    where exercise_id = 'review-upgrade-drill'
      and due_date = date '2026-12-03'
      and streak = 4
  ) then
    raise exception 'Rejected update changed a historical review';
  end if;
end;
$$;

reset role;
rollback;

select 'PASS: practice_review_validation_upgrade.sql' as result;
