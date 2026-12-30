# Login e Central de Configurações

Visual da v3.58.0, com a mesma linguagem do painel da TV. Nenhuma tela abaixo faz consulta nova ao banco.

## Telas antes do painel

Entrar, recuperar senha, solicitar acesso, confirmar link ou convite, primeiro acesso, conta não liberada, sem perfil e sem conexão usam o mesmo cartão (`_auth_card`, em `main.py`). Os avisos de acesso (`_render_auth_message`) sempre trazem um botão de saída.

No celular a ilustração vira um selo ao lado do título, para o formulário caber na tela.

## Barra do topo da Central

Acompanha a rolagem a partir de 1121 px de largura. Mostra o perfil em edição, os painéis ativos e a situação da gravação:

| Texto | Quando |
|---|---|
| Nenhuma alteração nesta sessão | nada foi salvo desde a entrada |
| ✓ Salvo às 13:51:20 | última gravação confirmada, no horário de Fortaleza |
| As edições não estão sendo salvas | falha ou conflito; o aviso logo abaixo traz o botão para resolver |

O menu **Conta** tem o usuário conectado, o Mapa de Sistemas, Sair e a versão em uso.

## Visão geral

- **Ordem de exibição**: a largura de cada painel acompanha o tempo dele na tela. Painéis desligados não entram na conta da volta.
- **Como está configurado**: lê só a configuração já carregada. A chave geral das faixas vale mais que a da Agenda, e o som do alerta SIM só aparece como ligado quando toca de fato.

## Usuários e permissões

- **Senha provisória**: abre em uma janela na frente da tela, tanto ao criar a conta quanto ao redefinir. Só fecha em **Já copiei a senha**, porque ela não aparece de novo, e cada senha gerada cancela a anterior. Se a auditoria falhar, a janela mostra a senha e avisa.
- **Confirmações**: usam `st.toast`. A página é longa, e um aviso no topo dela fica fora da vista de quem clicou, além de fechar a seção aberta.

- **Conta do tipo SIM** (`monitor_ss_profile = "sim"`): entra direto no Painel do SIM, com os alertas de entrega e os comunicados. O servidor monta um perfil com esse painel só (`config_somente_sim`), sem depender do `?perfil=` do endereço nem da lista **Disponível para**. Sem Mapa de Sistemas e sem configurações.
  - É uma restrição da aplicação. No banco, qualquer conta autenticada ainda consegue ler `g4flex_monitor_atual` direto pela API do Supabase; fechar isso exige mudar a RLS.
  - Voltando a uma versão anterior à 3.67.0, essas contas passam a ser tratadas como **Visualizador** e veem todos os painéis liberados para esse tipo.

## Monitoramento dos Portais

Uma chave em **Integrações e alertas** vale para todos os perfis e começa desligada. Desligada:

- a TV não recebe o código de alerta nem o acesso aos dados dos portais, então nenhuma consulta sai, com qualquer painel na tela;
- o painel de portais sai da volta da TV e aparece como **Portais desligados** na lista de painéis. Ele continua no perfil e volta ao ligar a chave.

As telas já abertas seguem a mudança depois de um F5. O **Mapa de Sistemas** do menu Conta continua disponível: ele só reúne endereços e não consulta as leituras dos portais.

## Onde a configuração fica guardada

`monitor_profiles.settings`, no Supabase, guarda os perfis e as opções que valem para todos: `ticker` (faixas, agenda e S&S Conecta), `sim_alerts` e `portais` (`SHARED_SETTINGS`, em `config_settings.py`). O arquivo no disco do Streamlit é só uma cópia, porque o servidor pode apagá-lo ao reiniciar.

- O que está no banco vale mais que o disco. O cache do S&S Conecta fica fora do banco: cada servidor refaz o seu.
- Banco gravado antes da 3.59.0 não tem as opções gerais. A primeira sessão administrativa leva para lá as do disco.
- Contas que não são de gestão leem por `monitor_profiles_for_account()`. Sem a migração `202612230001_monitor_shared_settings.sql`, a função devolve só os perfis, e as opções gerais dessas contas vêm do disco.

## Regras visuais

- Uma ação principal por tela, em azul-petróleo. Vermelho é para erro e para excluir.
- Aviso azul informa, amarelo pede atenção, vermelho indica falha e verde confirma.
- Chave, opção e campo vazios têm contorno visível. Texto com contraste de 4,5:1 ou mais.
- Liga e desliga em linha usa `config_switch` (`config_workspace.py`): nome e explicação à esquerda, chave à direita.
- O texto da tela não usa termo técnico quando existe um comum: "troca de painéis", não "watchdog" ou "iframe".

## Tema e versões do Streamlit

As cores dos controles vêm de `.streamlit/config.toml`; o Streamlit não lê `config.toml` na raiz. Se as cores não mudarem depois de publicar, use **Reboot app** no Streamlit Cloud.

`scripts/login.css` e `scripts/central_config.css` são lidos a cada abertura. As regras dos controles foram conferidas na 1.54.0 e na 1.69.0. O campo de envio de arquivo só existe em inglês no Streamlit: o botão é traduzido no CSS, e o limite e os formatos vão no nome do campo.

A versão do Streamlit é fixa em `requirements.txt`. A 1.69.0 já avisa que `components.html` será retirado, e a tela da TV inteira depende dele: trocar por `st.iframe` antes de subir a versão. A versão em uso aparece em **Diagnóstico**, nos detalhes para o suporte.

## Teste

```bash
python -m unittest discover -s scripts -p "test_*.py"
```

`test_main_app.py` abre o painel do login à tela da TV com um Supabase de mentira, sem rede.
