-- Validate future review writes without modifying historical learner rows.
create or replace function openflow_internal.reject_assessment_review()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  kind text;
begin
  if tg_relid <> 'public.practice_reviews'::regclass then
    raise exception 'Unexpected assessment review validation target';
  end if;

  select answer_kind into kind
  from openflow_internal.practice_answer_catalog
  where exercise_id = new.exercise_id;

  if kind is null then
    raise exception 'Unknown exercise ID'
      using errcode = '23514';
  end if;

  if kind = 'assessment' then
    raise exception 'Assessment question cannot create a practice review'
      using errcode = '23514';
  end if;

  if kind <> 'quiz' then
    raise exception 'Practice review requires a quiz exercise'
      using errcode = '23514';
  end if;

  return new;
end;
$$;

revoke all
on function openflow_internal.reject_assessment_review()
from public, anon, authenticated;
