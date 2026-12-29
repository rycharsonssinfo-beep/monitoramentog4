-- Robô do SIM pela API de Dados Abertos do TCE.
--   1. sim_monitor_events.competencia: mês da entrega ('AAAA-MM'). Aceita vazio: o robô atual segue igual.
--   2. sim_competencias: a situação das entidades, uma linha por competência.
--   3. Escrita só pela função sim_robo_publicar, com a chave que o robô cria no próprio computador. Aqui fica
--      apenas o SHA-256 dela. "pode_alertar" começa falso: sem ele o banco recusa alertas, mesmo com a opção
--      ligada na janela do robô.
-- Desfazer: supabase/desfazer/202612290001_sim_robo_api.sql
begin;

alter table public.sim_monitor_events
    add column competencia text check (competencia ~ '^[0-9]{4}-(0[1-9]|1[0-2])$');

create table public.sim_competencias (
    competencia text primary key check (competencia ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
    registro jsonb not null check (jsonb_typeof(registro) = 'object'),
    lido timestamptz not null,
    atualizado_em timestamptz not null default now()
);
comment on table public.sim_competencias is
    'Situação do SIM por competência, no formato de sim_painel.retrato(). lido: última leitura concluída. atualizado_em: última vez que registro mudou.';
alter table public.sim_competencias enable row level security;
revoke all on public.sim_competencias from public, anon, authenticated;
grant select on public.sim_competencias to anon, authenticated;
create policy "Painel consulta as competencias" on public.sim_competencias
    for select to anon, authenticated using (true);

create table monitor_sim_servico.robos (
    chave_sha256 text primary key check (chave_sha256 ~ '^[0-9a-f]{64}$'),
    nome text not null,
    ativo boolean not null default true,
    pode_alertar boolean not null default false,
    criado_em timestamptz not null default now()
);
alter table monitor_sim_servico.robos enable row level security;
revoke all on monitor_sim_servico.robos from public, anon, authenticated;

create function public.sim_robo_publicar(p_chave text, p_envio jsonb)
returns jsonb language plpgsql security definer set search_path = ''
as $$
declare
    v_robo monitor_sim_servico.robos%rowtype;
    v_escritor uuid;
    v_alertas boolean := coalesce((p_envio ->> 'alertas')::boolean, false);
    v_principal constant text := 'monitor-sim-principal';
    v_monitor text;
    v_eventos jsonb := coalesce(p_envio -> 'eventos', '[]'::jsonb);
    v_registros jsonb := coalesce(p_envio -> 'registros', '[]'::jsonb);
    v_item jsonb;
    v_faltam text[] := '{}';
begin
    select * into v_robo from monitor_sim_servico.robos
        where chave_sha256 = pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(coalesce(p_chave, ''), 'UTF8')), 'hex')
          and ativo;
    if not found then
        raise exception 'ROBO_NAO_AUTORIZADO' using errcode = '42501';
    end if;
    if pg_catalog.jsonb_typeof(p_envio) is distinct from 'object'
       or pg_catalog.jsonb_typeof(v_eventos) <> 'array' or pg_catalog.jsonb_array_length(v_eventos) > 200
       or pg_catalog.jsonb_typeof(v_registros) <> 'array' or pg_catalog.jsonb_array_length(v_registros) > 3
       or pg_catalog.length(p_envio::text) > 200000 then
        raise exception 'DADOS_INVALIDOS';
    end if;
    v_escritor := (p_envio ->> 'escritor')::uuid;
    if v_escritor is null then raise exception 'DADOS_INVALIDOS'; end if;
    if v_alertas and not v_robo.pode_alertar then raise exception 'ALERTAS_NAO_LIBERADOS'; end if;
    if not v_alertas and pg_catalog.jsonb_array_length(v_eventos) > 0 then raise exception 'ALERTAS_DESLIGADOS'; end if;

    -- Mesma trava e mesma reserva do robô atual (monitor_sim_publicar_servico): só um dos dois alerta.
    if v_alertas then
        v_monitor := v_principal;
        perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_principal, 2026));
        if exists (select 1 from public.monitor_dispositivos_lease where monitor = v_principal and expira_em > now())
           or exists (select 1 from monitor_sim_servico.lease
                      where monitor = v_principal and escritor <> v_escritor and expira_em > now()) then
            raise exception 'MONITOR_OCUPADO';
        end if;
        insert into monitor_sim_servico.lease (monitor, escritor, expira_em)
            values (v_principal, v_escritor, now() + interval '3 minutes')
            on conflict (monitor) do update set escritor = excluded.escritor, expira_em = excluded.expira_em;
    else
        v_monitor := 'monitor-sim-api';
        delete from monitor_sim_servico.lease where monitor = v_principal and escritor = v_escritor;
    end if;

    for v_item in select value from pg_catalog.jsonb_array_elements(v_registros) loop
        if v_item ? 'registro' then
            insert into public.sim_competencias as c (competencia, registro, lido)
                values (v_item ->> 'competencia', v_item -> 'registro', (v_item ->> 'lido')::timestamptz)
                on conflict (competencia) do update set lido = excluded.lido, registro = excluded.registro,
                    atualizado_em = case when c.registro - 'lido' is distinct from excluded.registro - 'lido'
                                         then now() else c.atualizado_em end
                where c.lido <= excluded.lido;
        else
            update public.sim_competencias set lido = greatest(lido, (v_item ->> 'lido')::timestamptz)
                where competencia = v_item ->> 'competencia';
            if not found then v_faltam := v_faltam || (v_item ->> 'competencia'); end if;
        end if;
    end loop;

    for v_item in select value from pg_catalog.jsonb_array_elements(v_eventos) loop
        if nullif(btrim(v_item ->> 'municipio'), '') is null then raise exception 'MUNICIPIO_OBRIGATORIO'; end if;
        insert into public.sim_monitor_events (event_id, municipio, orgao, origem, detectado_em, competencia)
            values ((v_item ->> 'event_id')::uuid, left(btrim(v_item ->> 'municipio'), 160),
                    left(coalesce(v_item ->> 'orgao', ''), 160), 'sim_api_tce',
                    least((v_item ->> 'detectado_em')::timestamptz, now()), v_item ->> 'competencia')
            on conflict (event_id) do nothing;
    end loop;

    insert into public.sim_monitor_status (monitor_id, last_heartbeat, status, tce_authenticated, tce_municipio, tce_orgao,
                                           last_event_id, last_error, version, queue_pending, session_started_at)
        values (v_monitor, now(), left(coalesce(p_envio ->> 'status', 'online'), 30),
                true,  -- a API não usa login; TCE sem resposta vai em status = 'sem_tce'
                left(coalesce(p_envio ->> 'ultimo_municipio', ''), 160), left(coalesce(p_envio ->> 'ultimo_orgao', ''), 160),
                left(coalesce(p_envio ->> 'ultimo_evento', ''), 100), left(coalesce(p_envio ->> 'erro', ''), 800),
                left(coalesce(p_envio ->> 'versao', ''), 60), coalesce((p_envio ->> 'fila')::integer, 0),
                (p_envio ->> 'iniciado_em')::timestamptz)
        on conflict (monitor_id) do update set
            last_heartbeat = excluded.last_heartbeat, status = excluded.status,
            tce_authenticated = excluded.tce_authenticated, tce_municipio = excluded.tce_municipio,
            tce_orgao = excluded.tce_orgao, last_event_id = excluded.last_event_id, last_error = excluded.last_error,
            version = excluded.version, queue_pending = excluded.queue_pending, session_started_at = excluded.session_started_at;
    if v_alertas and p_envio ->> 'status' = 'offline' then
        delete from monitor_sim_servico.lease where monitor = v_principal and escritor = v_escritor;
    end if;

    -- "faltam": competências que o banco não tem e o robô precisa mandar inteiras.
    return pg_catalog.jsonb_build_object('ok', true, 'pode_alertar', v_robo.pode_alertar, 'faltam', pg_catalog.to_jsonb(v_faltam));
end;
$$;
revoke all on function public.sim_robo_publicar(text, jsonb) from public, authenticated;
grant execute on function public.sim_robo_publicar(text, jsonb) to anon;

commit;
