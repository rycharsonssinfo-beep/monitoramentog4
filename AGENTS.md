# AGENTS.md — Monitor Grupo S&S

Estas instruções orientam agentes de programação (incluindo Codex) que atuam neste repositório.

## Escopo atual autorizado

- Trabalhar **somente** no projeto hospedado no GitHub e, após autorização explícita do usuário, na integração com o Supabase.
- **Não** operar nem modificar os robôs/coletores locais instalados no Windows (por exemplo, `C:\Monitor_G4Flex`, `MonitorG4Flex.exe`, pastas de sessão Playwright, serviços do Windows ou scripts de inicialização).
- **Não** aumentar a frequência, simultaneidade ou volume de requisições ao G4Flex, aos Portais do Contribuinte ou aos sistemas de Veículos.
- No primeiro contato, ler `docs/CODEX_CONTINUIDADE.md` e `docs/G4FLEX_INDICADORES.md`, revisar a branch `main` e apresentar um diagnóstico antes de editar arquivos ou banco.
- Preferir **branch específica + testes + pull request**. Não efetuar merge para `main` sem aprovação do usuário.

## Estrutura e regras de implementação

- A aplicação principal é Streamlit, concentrada em `main.py`. A tela G4Flex possui JavaScript/CSS incorporado no arquivo principal e módulos fonte em `scripts/`.
- O integrador `scripts/integrar_g4flex_indicadores.py` sincroniza o código dos módulos com `main.py`. Após editar módulos, atualizar a cópia incorporada e executar os testes correspondentes.
- Arquivos relevantes: `scripts/g4flex_indicadores.js`, `scripts/g4flex_indicadores.css`, `scripts/g4flex_relatorio_dia.js`, `scripts/g4flex_tooltip_filas.js`, `scripts/logo_grupo_ss_oficial.js`.
- Preservar os módulos existentes SIM, Fluxus, Veículos, Portais do Contribuinte, G4Flex, autenticação, permissões e alertas.
- O painel de atendimento G4Flex exclui visualmente três nomes fora da equipe de suporte; preservar esse filtro e o fato de que exclusão visual **não** é regra de segurança de banco.
- Cores do estado do atendente: **ligação roxa**, **pausa amarela**, **atribuições pendentes vermelhas**. Preservar a barra lateral junto à foto e as visualizações Lista/Cards.
- Não assumir que a primeira fila exibida no cartão é a fila da conversa atual; `filas_logadas` é uma lista distinta.
- O relatório diário usa dados já recebidos no snapshot. **Não** inventar números, equivalência entre filas e motivos ou dados ainda não coletados.
- O ranking pode vir de `resumo.ranking_filas` ou, por compatibilidade, `resumo.ranking_motivos`. A equivalência com filas operacionais ainda requer confirmação.
- Manter a logomarca oficial do projeto em relatórios e a opção **Imprimir/Salvar como PDF**.
- **Portais desligados até segunda ordem** (Portais do Contribuinte, Fluxus, Veículos e o mapa dentro desse painel). Não ligar, não testar e não tratar como falha. Os testes `test_portal*` e `test_mapa*` ficam fora do GitHub Actions; o que se confere é que nenhuma consulta sai com a chave desligada.
- Tela e alerta do SIM: regras, origem dos dados e o que fazer sem acesso à Consulta TCE em `docs/PAINEL_SIM.md`.
- Comunicados da TV (modelos Evento e Recado, e como são guardados sem mudar o banco): `docs/COMUNICADOS.md`.
- Opção nova que vale para todos os perfis entra em `SHARED_SETTINGS` (`config_settings.py`), senão se perde quando o servidor reinicia.
- Imagem nova vai em `scripts/assets`, em WebP, por `_imagem_data_uri`. Não colar base64 no `main.py`.
- Módulo do projeto importado pelo `main.py` entra na lista de `_atualizar_modulos_v3591`. Publicar troca os arquivos sem reiniciar o servidor, e o módulo antigo pode seguir na memória (derrubou a abertura da 3.59.0).
- Pasta importada pelo `main.py` tem `__init__.py` e entra na mesma lista. Sem ele, o Streamlit vigia a pasta inteira, e cada arquivo trocado na publicação recarrega todas as telas.
- Antes de publicar, testar a troca dos arquivos com uma TV aberta e alguém entrando logo depois, e não só a abertura do zero.
- Mudança em `.streamlit/config.toml` com telas abertas pode travar o servidor de vez (Streamlit 1.69: a releitura da configuração e a do `main.py` esperam uma pela outra). Publicar sozinha, fora do expediente, com **Reboot app** logo depois.
- `requirements.txt` fixa o Streamlit. Só mudar a versão depois de testar a tela da TV nela.

## Supabase: segurança e rastreabilidade

- Projeto utilizado pelo painel G4Flex: `gtkeacejcplkrhpbmkoj`; tabela principal conhecida `public.g4flex_monitor_atual`.
- A ligação do Codex ao Supabase deve ser **feita e autorizada separadamente**. Começar com acesso **somente leitura**, restrito ao projeto, e consultar os dados antes de propor mudanças.
- Não modificar tabelas, RLS, políticas, dados, funções, secrets, autenticação ou permissões sem pedido e aprovação explícita.
- Antes de qualquer mudança aprovada no banco: verificar esquema real, fazer proposta de migração, avaliar impacto e rollback, validar em ambiente seguro e confirmar que backups estão disponíveis.
- Não inserir tokens, senhas, strings de conexão ou `service_role` no código, commits, documentação ou respostas.
- Não usar `Supabase` ou rede externa como substituto para testes locais de lógica e UI quando fixtures são suficientes.

## Verificação antes de PR

O GitHub Actions (`.github/workflows/testes.yml`) roda estas verificações e os demais testes em todo PR. **Não fazer merge com a verificação vermelha**: o merge na `main` já publica.

- `node --check scripts/g4flex_indicadores.js`
- `node --check scripts/g4flex_relatorio_dia.js`
- `node --check scripts/g4flex_tooltip_filas.js`
- `node scripts/test_g4flex_indicadores.cjs`
- `node scripts/test_g4flex_relatorio_dia.cjs`
- `python scripts/integrar_g4flex_indicadores.py`
- `python -m py_compile main.py`
- `git diff --check`
- Validar que `main.py` e os módulos em `scripts/` permaneçam sincronizados.
- Descrever o que foi testado e o que ainda exige verificação visual no navegador/produção.

O repositório voltou a ser público em 24/12/2026: enquanto esteve privado, o Streamlit Cloud não baixou as atualizações. Se um merge não aparecer no painel em alguns minutos (a versão está no nome da aba), usar **Reboot app**. Conferir o diff antes de cada push: nenhuma chave pode ir para o repositório.

**Documento de transição:** `docs/CODEX_CONTINUIDADE.md`.
