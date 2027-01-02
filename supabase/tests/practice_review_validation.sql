-- Disposable database only. All fixtures and writes are rolled back.
begin;

insert into auth.users(id) values
  ('f0521000-0000-4000-8000-000000000001'),
  ('f0521000-0000-4000-8000-000000000002');

insert into openflow_internal.practice_answer_catalog
  (exercise_id, answer_kind)
values
  ('review-test-quiz', 'quiz'),
  ('review-test-drill', 'drill'),
  ('review-test-assessment', 'assessment');

-- Verify the private helper cannot be invoked directly by clients.
do $$
begin
  if has_function_privilege(
    'anon',
    'openflow_internal.reject_assessment_review()',
    'EXECUTE'
  ) or has_function_privilege(
    'authenticated',
    'openflow_internal.reject_assessment_review()',
    'EXECUTE'
  ) then
    raise exception 'Review guard is directly executable by clients';
  end if;
end;
$$;

-- Verify the function rejects attachment to an unintended table.
create temporary table wrong_review_target (
  exercise_id text
);

create trigger wrong_review_target_guard
before insert on wrong_review_target
for each row
execute function openflow_internal.reject_assessment_review();

do $$
begin
  begin
    insert into wrong_review_target values ('review-test-quiz');
    raise exception 'Review guard accepted the wrong target';
  exception
    when raise_exception then
      if sqlerrm <> 'Unexpected assessment review validation target' then
        raise;
      end if;
  end;
end;
$$;

set local role authenticated;
select set_config(
  'request.jwt.claim.sub',
  'f0521000-0000-4000-8000-000000000001',
  true
);

do $$
declare
  me uuid := auth.uid();
  other uuid := 'f0521000-0000-4000-8000-000000000002';
  invalid record;
  operation text;
begin
  -- Positive INSERT, UPDATE and conflict-upsert paths.
  insert into public.practice_reviews
    (learner_id, exercise_id, due_date, streak)
  values (me, 'review-test-quiz', date '2027-01-01', 0);

  update public.practice_reviews
  set streak = 1
  where exercise_id = 'review-test-quiz';

  insert into public.practice_reviews
    (learner_id, exercise_id, due_date, streak)
  values (me, 'review-test-quiz', date '2027-01-02', 2)
  on conflict (learner_id, exercise_id)
  do update set
    due_date = excluded.due_date,
    streak = excluded.streak;

  for invalid in
    select * from (
      values
        ('review-test-unknown', 'Unknown exercise ID'),
        (
          'review-test-drill',
          'Practice review requires a quiz exercise'
        ),
        (
          'review-test-assessment',
          'Assessment question cannot create a practice review'
        )
    ) as cases(exercise_id, expected_message)
  loop
    foreach operation in array array[
      'insert', 'update', 'upsert-insert', 'upsert-update'
    ]
    loop
      begin
        case operation
          when 'insert' then
            insert into public.practice_reviews
              (learner_id, exercise_id, due_date, streak)
            values (me, invalid.exercise_id, current_date, 0);

          when 'update' then
            update public.practice_reviews
            set exercise_id = invalid.exercise_id
            where exercise_id = 'review-test-quiz';

          when 'upsert-insert' then
            insert into public.practice_reviews
              (learner_id, exercise_id, due_date, streak)
            values (me, invalid.exercise_id, current_date, 0)
            on conflict (learner_id, exercise_id)
            do update set streak = excluded.streak;

          when 'upsert-update' then
            -- INSERT targets a valid existing quiz, then the conflict
            -- UPDATE attempts to replace its ID with an invalid one.
            insert into public.practice_reviews
              (learner_id, exercise_id, due_date, streak)
            values (me, 'review-test-quiz', current_date, 0)
            on conflict (learner_id, exercise_id)
            do update set exercise_id = invalid.exercise_id;
        end case;

        raise exception 'Invalid % accepted for %',
          operation, invalid.exercise_id;
      exception
        when check_violation then
          if sqlerrm is distinct from invalid.expected_message then
            raise exception 'Unexpected error for % / %: %',
              operation, invalid.exercise_id, sqlerrm;
          end if;
      end;
    end loop;
  end loop;

  -- Failed writes must leave the original row unchanged.
  if (select count(*) from public.practice_reviews) <> 1
    or not exists (
      select from public.practice_reviews
      where exercise_id = 'review-test-quiz'
        and due_date = date '2027-01-02'
        and streak = 2
    ) then
    raise exception 'Rejected writes changed saved review data';
  end if;

  begin
    insert into public.practice_reviews
      (learner_id, exercise_id, due_date, streak)
    values (other, 'review-test-quiz', current_date, 0);
    raise exception 'Cross-owner insert accepted';
  exception when insufficient_privilege then
    null;
  end;

  begin
    update public.practice_reviews
    set learner_id = other
    where exercise_id = 'review-test-quiz';
    raise exception 'Owner reassignment accepted';
  exception when insufficient_privilege then
    null;
  end;

  perform set_config('request.jwt.claim.sub', other::text, true);

  if exists (select from public.practice_reviews) then
    raise exception 'Other learner can read first learner reviews';
  end if;

  update public.practice_reviews set streak = 99;
  if found then
    raise exception 'Other learner can update first learner reviews';
  end if;

  -- The second owner can still create their own valid review.
  insert into public.practice_reviews
    (learner_id, exercise_id, due_date, streak)
  values (other, 'review-test-quiz', current_date, 0);
end;
$$;

set local role anon;

do $$
begin
  begin
    perform 1 from public.practice_reviews;
    raise exception 'Anonymous review read accepted';
  exception when insufficient_privilege then
    null;
  end;

  begin
    insert into public.practice_reviews
      (learner_id, exercise_id, due_date, streak)
    values (
      'f0521000-0000-4000-8000-000000000001',
      'review-test-quiz', current_date, 0
    );
    raise exception 'Anonymous review write accepted';
  exception when insufficient_privilege then
    null;
  end;
end;
$$;

reset role;
rollback;

select 'PASS: practice_review_validation.sql' as result;
