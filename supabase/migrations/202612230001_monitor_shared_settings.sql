-- v3.59.0: contas sem perfil de gestão recebem também as opções que valem para todos os perfis
-- (faixas e agenda, alerta de entrega do SIM e chave dos portais), que passaram a ser gravadas em monitor_profiles.
-- Assinatura, permissões e regra de acesso aos perfis continuam as mesmas. O painel funciona antes e depois desta mudança.
begin;

create or replace function monitor_profile_private.profiles_for_account()
returns jsonb language sql stable security definer
set search_path = ''
as $$
    with account as (
        select case
            when raw_app_meta_data ->> 'monitor_ss_profile' in
                ('suporte', 'ti', 'desenvolvimento', 'gestao', 'gestor', 'visualizador')
            then raw_app_meta_data ->> 'monitor_ss_profile'
            else 'visualizador'
        end as access_type
        from auth.users
        where id = (select auth.uid())
          and raw_app_meta_data -> 'monitor_ss_managed' = 'true'::jsonb
          and raw_app_meta_data -> 'monitor_ss_active' is distinct from 'false'::jsonb
          and raw_app_meta_data -> 'monitor_ss_force_password_change' is distinct from 'true'::jsonb
          and (banned_until is null or banned_until <= pg_catalog.now())
    ), visible as (
        select mp.settings ->> 'default_profile_id' as requested_default,
               entries.key, entries.value
        from public.monitor_profiles mp
        cross join account
        cross join lateral pg_catalog.jsonb_each(mp.settings -> 'profiles') as entries
        where mp.id = 1
          and (
              account.access_type = 'gestao'
              or entries.value ->> 'available_to' is null
              or (
                  pg_catalog.jsonb_typeof(entries.value -> 'available_to') = 'array'
                  and (entries.value -> 'available_to') ? account.access_type
              )
          )
    ), shared as (
        select coalesce(pg_catalog.jsonb_object_agg(entries.key, entries.value), '{}'::jsonb) as settings
        from public.monitor_profiles mp
        cross join account
        cross join lateral pg_catalog.jsonb_each(mp.settings) as entries
        where mp.id = 1
          and entries.key in ('ticker', 'sim_alerts', 'portais')
    )
    select (select settings from shared) || pg_catalog.jsonb_build_object(
        'profiles', coalesce(pg_catalog.jsonb_object_agg(key, value - 'available_to'), '{}'::jsonb),
        'default_profile_id', coalesce(
            max(key) filter (where key = requested_default),
            (array_agg(key order by value ->> 'nome', key))[1]
        )
    )
    from visible
$$;

commit;

-- Rollback: executar de novo o corpo de profiles_for_account() que está em 202611260002_monitor_profile_access.sql,
-- com "create or replace function". Nenhum dado é alterado.
