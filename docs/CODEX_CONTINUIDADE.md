# Continuidade no Codex — Monitor Grupo S&S

> Revisado em 03/12/2026. Documento de transição para continuar o desenvolvimento **somente no GitHub e no Supabase**, sem operar os robôs instalados no Windows.

## 1. Onde começar

| Item | Referência |
|---|---|
| Repositório | [rycharsonssinfo-beep/monitoramentog4](https://github.com/rycharsonssinfo-beep/monitoramentog4) |
| Branch base | `main` |
| Último PR funcional incorporado na revisão | [#53](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/53): filtro de equipe G4Flex por perfil |
| Commit conferido na branch `main` | [`78c08cd`](https://github.com/rycharsonssinfo-beep/monitoramentog4/commit/78c08cd44a47cabdf7dac49d0a545e057d132b7e) |
| Supabase (referência de projeto, **não é chave**) | `gtkeacejcplkrhpbmkoj` |
| Tabela G4Flex confirmada | `public.g4flex_monitor_atual` |
| Documentação do relatório | `docs/G4FLEX_INDICADORES.md` |
| Instruções do agente | `AGENTS.md` |

A versão atual é a que estiver em `main` no momento da tarefa. O SHA acima serve apenas como marco de transição, **não** como instrução para voltar versões.

## 2. Objetivo e restrições desta etapa

O usuário desenvolve o Monitor Grupo S&S, aplicação web Streamlit que agrega indicadores de G4Flex e outros sistemas/serviços municipais.

**Escopo atual**: evoluir a interface web e, com confirmação explícita, investigar/propor mudanças no Supabase. **Não** acessar, modificar, iniciar, parar ou compilar os robôs Python/`.exe` que executam na máquina Windows do usuário. Não tocar na pasta de sessão nem nas credenciais do coletor.

**Requisitos de qualidade**:
- Preservar os demais módulos de monitoramento, login, permissões e notificações.
- Evitar novas requisições ao G4Flex/Veículos/Portais ou polling desnecessário.
- Priorizar alterações em módulos fonte de `scripts/` e sincronização com `main.py`.
- Criar PRs verificáveis, com testes e notas de implantação; não publicar em `main` automaticamente sem a autorização do usuário.

## 3. Mudanças incorporadas à main

| PR | Mudança principal |
|---:|---|
| [#9](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/9) | Mascote PNG exclusivo e borda verde no alerta de recuperação dos portais |
| [#10](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/10) | Cores de situação do atendente: pausa amarela; atribuição vermelha; ligação roxa preservada, Lista/Cards |
| [#11](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/11) | Filtro de apresentação para ocultar Cislena Cisne, Marla Lima e Emanuela Costa na tela G4Flex (não remove dados do banco) |
| [#12](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/12) | Tooltip preparado para exibir `filas_logadas`, distinto da primeira fila e da conversa atual |
| [#13](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/13) | Nova tela de Indicadores: KPI instantâneo, matriz horária, gráfico, ranking |
| [#14](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/14) | Melhorias no tooltip e correção de duplicidade do botão Indicadores |
| [#15](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/15) | Estado explícito **Aguardando captura** quando não há filas por atendente |
| [#16](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/16) | Ranking de filas e botão **Relatório do dia** com impressão/Salvar como PDF |
| [#17](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/17) | Logomarca oficial PNG no relatório, melhorias visuais A4 paisagem, textos **Resumo dos atendimentos** e **Soma dos atendimentos** |
| [#19](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/19) a [#21](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/21), [#30](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/30) a [#35](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/35), [#37](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/37) | Recuperação e ajustes no login, identidade visual com monitor em órbitas e abertura da Visão geral após login manual |
| [#22](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/22) a [#27](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/27), [#36](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/36), [#38](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/38) | Redesign da Central de Configurações, navegação pelos painéis, Visão geral, Diagnóstico simplificado e histórico de comunicados |
| [#28](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/28) a [#29](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/29), [#52](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/52) | Ajustes na interface de Portais, otimizações de consultas, menor cadência do G4Flex em segundo plano e reaproveitamento do histórico de Portais |
| [#39](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/39) a [#42](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/42) | Layout S&S do G4Flex atualizado, cabeçalho compartilhado, data/hora na faixa retraída e logomarca transparente |
| [#43](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/43) a [#44](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/44) | Faixas e Programação em uma tela e novo visual dos comunicados |
| [#45](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/45) a [#46](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/46) | Grupos e escala de pausas no Layout S&S; distinção entre pausa ativa e pausa pendente |
| [#47](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/47) a [#48](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/48), [#51](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/51) | Persistência dos perfis e perfil padrão; campo **Disponível para** por tipo de acesso, com caixas de seleção |
| [#53](https://github.com/rycharsonssinfo-beep/monitoramentog4/pull/53) | Lista, Cards e indicadores instantâneos refletem os membros dos grupos do perfil, mesmo com a exibição dos grupos desligada |

Os PRs comprovam a incorporação no GitHub, não a versão em execução nem a homologação no painel autenticado. O PR #53 registra testes locais; a validação em produção não foi executada nesta revisão.

## 4. G4Flex — fontes e distinções importantes

O snapshot `public.g4flex_monitor_atual` tem dados de atendentes e de `resumo` utilizados pelo painel. Conferir sempre o esquema real antes de consultar.

- `atendentes`: nomes, status, atendimentos e, quando disponíveis, `filas_logadas`, horário da coleta dessas filas, `fila_exibida` e `fila_atendimento_atual`. **Não** substituir filas logadas pela primeira fila mostrada embaixo do nome.
- `resumo.matriz_horaria`: dados por período para gráficos/tabela e cálculo de agregados, quando publicados.
- `resumo.ranking_filas`: fonte preferencial de ranking de filas, se disponível.
- `resumo.ranking_motivos`: classificação existente no G4Flex usada como compatibilidade visual. **Não** afirmar que é o mesmo que filas operacionais sem validação.
- `resumo.indicadores_historicos_coletados_em`: referência de atualização dos históricos.
- Os indicadores instantâneos usam somente os atendentes que constam nos grupos da escala do perfil atual e não estão na lista de exclusão visual. Os históricos podem ter escopo global e precisam de rotulagem clara.

A filtragem da equipe e a apresentação dos grupos são independentes: desligar a exibição dos grupos não inclui atendentes de fora do perfil. O total **Em pausa** conta apenas os membros monitorados com status de pausa, sem usar o total global em caso de equipe vazia. A filtragem da equipe é visual e **não** substitui a regra de acesso a perfis do campo **Disponível para** nem as políticas do Supabase.

### Filas logadas

O código do tooltip está no painel web, mas depende de o coletor produzir `filas_logadas`. A coleta no Windows foi discutida em outra conversa e não está dentro do escopo atual. Não prometer a atualização do robô local nem inventar conteúdo quando a lista não estiver no snapshot.

### Relatório do dia

- Gerador: `scripts/g4flex_relatorio_dia.js`.
- Interface: `scripts/g4flex_indicadores.js` e `scripts/g4flex_indicadores.css`.
- Logomarca oficial sem rede adicional: `scripts/logo_grupo_ss_oficial.js`.
- Integrador para `main.py`: `scripts/integrar_g4flex_indicadores.py`.
- Tests: `scripts/test_g4flex_indicadores.cjs`, `scripts/test_g4flex_relatorio_dia.cjs`.
- Emissão em A4 paisagem via HTML imprimível e opção do navegador **Imprimir / Salvar como PDF**.
- Texto padrão do resumo: **Resumo dos atendimentos** / **Soma dos atendimentos**.
- Os relatórios são **parciais até a última coleta**; não são fechamento definitivo de dia sem validação da fonte.

## 5. Outras regras que não podem regredir

- Alerta de portais: indisponibilidade com identidade vermelha; recuperação com mascote específico e identidade verde; preservar regras de disparo/fechamento existentes.
- Visualização Lista e Cards do G4Flex: barra colorida próxima à foto; ligação roxa tem precedência; pausa amarela e atribuição vermelha quando aplicável.
- Preservar os módulos da aplicação para SIM, Fluxus, Portais do Contribuinte e Veículos.
- O usuário relatou preocupação real com excesso de requisições aos sistemas Veículos. **Não** reativar robôs ou aumentar carga por conta própria.

## 6. Checklist de homologação do G4Flex em produção

**Pré-requisitos:** abrir o painel autenticado e confirmar que a versão em execução contém o PR #53. Usar perfis já configurados e contas autorizadas. Em **Configurações → Aparência do monitor**, conferir a composição da escala de cada perfil com uma conta que possa visualizar essa configuração. Comparar resultados dentro de uma mesma leitura do G4Flex, usando o horário de coleta como referência. Não editar perfis operacionais, acessar o banco, acionar robôs nem aumentar a frequência das consultas para executar o roteiro. Se um cenário não existir em configuração autorizada, marcar como **não testado** e reproduzir depois em homologação, com dados simulados.

| Status | Cenário | Como conferir / resultado esperado |
|---|---|---|
| ☐ | Composição da equipe | Usar dois perfis com grupos diferentes e um atendente presente no G4Flex, mas fora dos grupos do perfil sob teste. Limpar pesquisa e filtros. Nos layouts **S&S** e **G4Flex**, conferir **Lista** e **Cards**: só aparecem membros elegíveis do perfil aberto. O atendente de fora não aparece nem em **Todos**, nem em eventual seção **Sem grupo**. As exclusões visuais preexistentes continuam valendo. |
| ☐ | Troca de perfil | Alternar entre os dois perfis e voltar ao primeiro. A lista e os indicadores instantâneos acompanham o perfil ativo, sem reaproveitar integrantes do anterior. |
| ☐ | Exibição dos grupos desligada | Abrir um perfil de teste com a exibição dos grupos desligada e com membros cadastrados. A apresentação agrupada some onde se aplica, mas a lista de membros elegíveis e os indicadores instantâneos conservam o mesmo recorte. |
| ☐ | Totais instantâneos e pausas | Com uma leitura atualizada, conferir **Total monitorados** e **Em pausa** calculando somente sobre os membros elegíveis. Um atendente de fora que esteja pausado não altera o total. No Layout S&S, conferir que **Pausa pendente** não é tratada como **Pausa ativa**. |
| ☐ | Nenhum membro elegível | Abrir um perfil de teste sem membros elegíveis na leitura. Lista e Cards não devem mostrar pessoas de fora; **Total monitorados** e **Em pausa** devem ser zero, ainda que o G4Flex global tenha pessoas pausadas. |
| ☐ | Acesso ao perfil | Com contas de teste, conferir um perfil restrito em **Disponível para**: a conta não autorizada não deve acessá-lo pela lista nem por link direto; **Gestão** e administradores mantêm acesso. |
| ☐ | Histórico e relatório diário | Conferir **Histórico** e **Relatório do dia**. Os dados históricos não devem ser apresentados como exclusivos da equipe do perfil. O relatório continua usando a última coleta e abre a opção **Imprimir / Salvar como PDF**, quando há histórico disponível. |

Para cada cenário, anotar data/hora de Fortaleza, versão implantada, perfil (ou alias de teste), layout, horário da coleta e resultado: **OK**, **falhou** ou **não testado**. Em caso de erro, anexar uma captura sem dados sensíveis e informar o resultado esperado e o observado. Considerar a validação concluída apenas quando os cenários aplicáveis passarem e os não testados estiverem identificados.

## 7. Como retomar o desenvolvimento

1. Conectar o repositório do GitHub e selecionar a branch `main`.
2. Ler `AGENTS.md`, este documento e `docs/G4FLEX_INDICADORES.md`.
3. Inspecionar a organização de `main.py`, as fontes `scripts/` e os testes atuais.
4. Distinguir o que foi integrado na `main`, o que foi publicado e o que foi homologado. Usar o checklist da seção 6 para registrar a validação no painel.
5. Opcionalmente configurar conexão ao **projeto Supabase** em modo **somente leitura**, com autenticação própria no Codex; confirmar esquema sem modificar dados.
6. Propor um plano de melhorias por prioridade, com estimativa de impacto em performance e banco.
7. **Aguardar aprovação** antes de qualquer edição no código, criação de migration, mudança de permissões ou merge.

## 8. Como configurar o Supabase com segurança

O Supabase não é 'transportado' automaticamente junto com a autenticação desta conversa. Configurar e autorizar o conector/MCP no Codex, restringindo-o ao projeto escolhido e começando com `read_only=true`.

A documentação oficial do Supabase recomenda limitar o escopo do MCP por `project_ref`, usar apenas os grupos de ferramentas necessários e começar com leitura. Não inserir chaves `service_role`, senhas ou tokens em prompts ou arquivos versionados.

**Princípio de continuidade:** GitHub é a fonte do código; Supabase é a fonte dos dados/estado do banco; esta documentação preserva decisões de produto e limitações. Sempre validar com a fonte antes de assumir que um recurso está em produção.
