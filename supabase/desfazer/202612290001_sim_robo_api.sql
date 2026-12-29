-- Desfaz 202612290001_sim_robo_api.sql. Antes, publicar um main.py que não consulte a coluna competencia,
-- senão a consulta dos alertas falha.
begin;
drop function if exists public.sim_robo_publicar(text, jsonb);
drop table if exists monitor_sim_servico.robos;
drop table if exists public.sim_competencias;
alter table public.sim_monitor_events drop column if exists competencia;
delete from public.sim_monitor_status where monitor_id = 'monitor-sim-api';
commit;
