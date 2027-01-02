-- Disposable database only.
-- Inject a review-write failure to verify the RPC transaction boundary.
-- The test trigger, function, users and writes are all rolled back.

begin;

insert into auth.users(id)
values ('f0522000-0000-4000-8000-000000000001');

-- Test-only failure injection. This is not part of the migration.
create function pg_temp.fail_review_write()
returns trigger
language plpgsql
as $$
begin
  if new.exercise_id = 'sql-null'
     and current_setting('openflow_test.fail_review', true) = 'on' then
    raise exception 'Injected review write failure'
      using errcode = '23514';
  end if;

  return new;
end;
$$;

create trigger test_review_write_failure
before insert or update on public.practice_reviews
for each row execute function pg_temp.fail_review_write();

set local role authenticated;

select set_config(
  'request.jwt.claim.sub',
  'f0522000-0000-4000-8000-000000000001',
  true
);

do $$
declare
  me uuid := auth.uid();
  answer_before jsonb;
  review_before jsonb;
  evidence_before jsonb;
begin
  perform set_config('openflow_test.fail_review', 'on', true);

  -- A first missed answer would normally create answer, evidence and review.
  begin
    perform public.record_practice_quiz(me, 'sql-null', 1, false);
    raise exception 'Injected review failure did not occur';
  exception when check_violation then
    if sqlerrm <> 'Injected review write failure' then
      raise;
    end if;
  end;

  if exists (
    select from public.practice_answers
    where exercise_id = 'sql-null'
  ) or exists (
    select from public.practice_reviews
    where exercise_id = 'sql-null'
  ) or exists (
    select from public.achievement_evidence
    where exercise_id = 'sql-null'
  ) then
    raise exception 'Failed RPC left partial progress';
  end if;

  -- Establish valid existing progress without failure injection.
  perform set_config('openflow_test.fail_review', 'off', true);
  perform public.record_practice_quiz(me, 'sql-null', 1, false);

  -- Make the review due so the next RPC actually attempts a review write.
  update public.practice_reviews
  set due_date = current_date - 1
  where exercise_id = 'sql-null';

  select to_jsonb(a) into answer_before
  from public.practice_answers a
  where exercise_id = 'sql-null';

  select to_jsonb(r) into review_before
  from public.practice_reviews r
  where exercise_id = 'sql-null';

  select to_jsonb(e) into evidence_before
  from public.achievement_evidence e
  where exercise_id = 'sql-null';

  if answer_before is null
     or review_before is null
     or evidence_before is null then
    raise exception 'Atomicity fixture was not established';
  end if;

  perform set_config('openflow_test.fail_review', 'on', true);

  begin
    perform public.record_practice_quiz(me, 'sql-null', 2, false);
    raise exception 'Existing review update did not fail';
  exception when check_violation then
    if sqlerrm <> 'Injected review write failure' then
      raise;
    end if;
  end;

  if answer_before is distinct from (
    select to_jsonb(a)
    from public.practice_answers a
    where exercise_id = 'sql-null'
  ) or review_before is distinct from (
    select to_jsonb(r)
    from public.practice_reviews r
    where exercise_id = 'sql-null'
  ) or evidence_before is distinct from (
    select to_jsonb(e)
    from public.achievement_evidence e
    where exercise_id = 'sql-null'
  ) then
    raise exception 'Failed RPC changed existing progress';
  end if;
end;
$$;

reset role;
rollback;

select 'PASS: practice_review_atomicity.sql' as result;
