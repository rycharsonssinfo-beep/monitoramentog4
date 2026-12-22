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

## Regras visuais

- Uma ação principal por tela, em azul-petróleo. Vermelho é para erro e para excluir.
- Aviso azul informa, amarelo pede atenção, vermelho indica falha e verde confirma.
- Chave, opção e campo vazios têm contorno visível. Texto com contraste de 4,5:1 ou mais.
- Liga e desliga em linha usa `config_switch` (`config_workspace.py`): nome e explicação à esquerda, chave à direita.
- O texto da tela não usa termo técnico quando existe um comum: "troca de painéis", não "watchdog" ou "iframe".

## Tema e versões do Streamlit

As cores dos controles vêm de `.streamlit/config.toml`; o Streamlit não lê `config.toml` na raiz. Se as cores não mudarem depois de publicar, use **Reboot app** no Streamlit Cloud.

`scripts/login.css` e `scripts/central_config.css` são lidos a cada abertura. As regras dos controles cobrem as duas montagens da faixa aceita em `requirements.txt`, conferidas na 1.54.0 e na 1.69.0. O campo de envio de arquivo só existe em inglês no Streamlit: o botão é traduzido no CSS, e o limite e os formatos vão no nome do campo.

## Teste

```bash
python scripts/test_config_workspace.py
```
