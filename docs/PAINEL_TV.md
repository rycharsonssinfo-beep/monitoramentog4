# Painel da TV · G4Flex (Layout S&S)

Visual da v3.57.0, pensado para leitura a distância em 1920×1080, com versão de celular na v3.59.0. O Layout G4Flex não mudou.

O painel usa somente a leitura que o robô já publica em `g4flex_monitor_atual`. Nenhuma regra abaixo faz consulta adicional.

## Situação dos dados

| Selo da faixa do topo | Quando | Painel |
|---|---|---|
| Ao vivo, atualizado às 13:51 | leitura com até 40 s | normal |
| Sem leitura há 65 s (âmbar) | entre 41 s e 2 min | normal |
| Parado desde 13:34 (vermelho) | mais de 2 min ou robô desligado | aviso vermelho com o tempo parado e a causa; o resto fica cinza, com a última situação recebida |
| Sem dados (vermelho) | falha antes da primeira leitura | aviso vermelho com a causa e travessão nos indicadores |

O robô confirma a leitura a cada 12 s, por isso 2 min sem nada é parada. Indicador sem dado mostra travessão, nunca zero.

## Volta da pausa

- Volta prevista = início real da pausa + duração da janela da escala com o mesmo motivo (a mais próxima do início). Quem sai fora do horário do grupo tem direito à mesma duração.
- Até o horário: `volta às 14:03`. Passou, dentro da tolerância: `previsto 14:03`. Depois da tolerância da escala (5 min por padrão): `atraso de 9 min`, em vermelho, e o indicador **Em pausa** mostra quantos estão atrasados.
- O tempo é medido na hora da leitura, então o atraso não cresce com o robô parado.
- Sem previsão, aparece só `em pausa`: motivo que não está na escala, exceção cadastrada, dia fora da escala ou pausa iniciada no dia anterior.
- O perfil pode desligar o destaque em **Destacar atraso na volta da pausa** (`g4flex_late_return_alert`). Desligado, o painel informa só o horário.

## Indicadores e cores

- **Aguardando atendimento** vem de `resumo.conversas_nao_atendidas`: claro a partir de 1, vermelho cheio a partir de 3.
- **Disponíveis** continua contando quem está em ligação. Os indicadores não mudam com os filtros.
- Vermelho é só para o que pede ação agora: conversa atribuída, fila, atraso e dados parados.
- Ligação roxa, pausa amarela e atribuição vermelha, com a barra lateral junto à foto. Quando há mais de um estado, a linha segue a ordem ligação, pausa, atribuição.

## Conversas abertas hoje

Usa `resumo.matriz_horaria`, só do dia atual. A coluna é atendidas + não atendidas, que no G4Flex dá o mesmo que abertas na hora. O total fica acima da coluna e, ao lado, quantas são de cada cor. Com uma cor só, fica apenas o total.

As encerradas ficam fora do gráfico de propósito: contam na hora em que a conversa termina, incluem as não atendidas que saíram da fila e as que vieram de antes das 8h. Ao lado das atendidas, parecem um erro de soma. A conta que fecha é abertas + vindas de antes = encerradas + em atendimento + aguardando.

O gráfico aparece na sobra abaixo do grupo menor, a partir de 230 px livres, e sai quando os atendentes ocupam o espaço, há mais de uma página ou a lista rola.

## Filtros e botões

Unidade, Lista/Cards, Situação, Pesquisar, Indicadores e a troca de layout descem com a barra de controles quando o mouse chega à borda do topo (ou de baixo, se o perfil usa a barra embaixo). Ficam abertos durante o uso e recolhem depois de sair, ou após 15 s sem uso. Com **Recolher a barra de controles** desligado no perfil, ficam sempre visíveis.

Filtro ligado aparece na faixa do topo: `Mostrando só: Várzea Alegre`.

## Celular

Vale até 720 px de largura, ou até 1000 px com a tela deitada (altura até 500 px). A regra aparece no CSS e em `ssPageScrolls`, no `main.py`; o teste confere se as duas são iguais.

- A página inteira rola. Na TV e no computador só a lista rola.
- Os filtros ficam no botão **Filtros e opções**, que mostra o filtro ligado: `Várzea Alegre`.
- Cada atendente ocupa duas linhas: nome e contagens em cima, situação e tempo embaixo. Uma terceira linha entra só quando há dois avisos ou atraso.

## Peso da tela

A abertura da TV tem 1,3 MB, contra 15,3 MB na 3.58.0. O teste falha acima de 2 MB.

- Imagem que vai dentro da página fica em `scripts/assets`, em WebP e no tamanho em que aparece, e entra por `_imagem_data_uri`. Não colar base64 no `main.py`.
- Uma imagem entra uma vez só. O mapa dos municípios só vai junto quando o alerta do SIM usa a imagem do município.
- Imagem carregada por endereço fica em `static`.

## Arquivos e testes

| Arquivo | Conteúdo |
|---|---|
| `scripts/g4flex_tv.js` | textos de situação, indicadores, gráfico e ajuste dos nomes |
| `scripts/g4flex_tv.css` | visual do painel; tamanhos proporcionais à tela até 4K |
| `scripts/g4flex_escala.js` | `pauseReturn` (volta e atraso) e `windowStates` (janela atual) |
| `scripts/g4flex_grupos.css` | cabeçalho e colunas dos grupos |
| `scripts/barra_paineis.css` | faixa do topo |

Esses módulos entram no `main.py` por marcadores, ao iniciar o painel. `g4flex_layout_ss.css` e `g4flex_indicadores.css` são cópias: após editar, rode o integrador.

```bash
node scripts/test_g4flex_tv.cjs
node scripts/test_g4flex_escala.cjs
node scripts/test_g4flex_grupos.cjs
node scripts/test_realtime_monitor.cjs
```
