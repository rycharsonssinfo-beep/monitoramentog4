-- v3.56.0: o Monitor passa a receber G4Flex e entregas do SIM por Realtime,
-- em vez de consultar o PostgREST a cada 3 s / 15 s.
-- As políticas de RLS existentes continuam valendo para o Realtime:
--   g4flex_monitor_atual: SELECT para authenticated
--   sim_monitor_events:   SELECT para anon
alter publication supabase_realtime add table public.g4flex_monitor_atual;
alter publication supabase_realtime add table public.sim_monitor_events;

-- Rollback:
-- alter publication supabase_realtime drop table public.g4flex_monitor_atual;
-- alter publication supabase_realtime drop table public.sim_monitor_events;
