# Painel do SIM na TV

Tela própria das entregas do SIM (v3.60.0, 24/12/2026), no lugar da página da Consulta TCE. A página original continua disponível pelo botão **Novo / Original**, na barra do topo, e a escolha fica guardada em cada navegador.

## De onde vêm os dados

| Dado | Origem | Frequência |
|---|---|---|
| Quem enviou e quem falta | API da Consulta TCE, lida pelo servidor do painel (`sim_painel.LeitorSim`) | uma leitura por minuto, dividida por todas as telas |
| Alerta e hora das últimas entregas | robô do SIM, pelo Supabase (Realtime, com consulta de reserva) | na hora |
| Contornos dos municípios | `scripts/assets/mapa_ceara.json` (IPECE 2026, os 184 em um só desenho) | fixo |

- O servidor usa as credenciais de `st.secrets["sim_api"]`; a TV recebe só município, tipo de entidade e se enviou. Nenhuma credencial vai ao navegador.
- A leitura chega à TV por um fragmento do Streamlit a cada 15 s, que fica fora do iframe da TV e só envia uma mensagem a ela. A tela cheia, a pausa e a rotação não são afetadas.
- Uma entrega avisada pelo robô conta na hora. Se a Consulta TCE não a confirmar em 10 minutos, vale a leitura.
- O nome do município vem do código do IBGE, porque a API às vezes traz o nome errado.
- Prazo: dia 30 do mês seguinte (`SIM_DIA_DO_PRAZO`, Constituição do Ceará, art. 42). A tela não muda de cor nem de ordem perto do prazo (pedido do usuário, 28/12/2026).

## O que a tela mostra

- **Mapa** sobre fundo azul escuro: completo em verde-água, em parte listrado, sem envio em azul e não acompanhado quase no tom do fundo. São as cores da 3.60.1, que o usuário pediu de volta em 28/12/2026, depois de ver a versão de fundo branco (3.61.0) no painel.
- **Últimas entregas:** a mais nova em destaque, com o recorte do município, e as oito anteriores.
- **Entregas por dia**, nos últimos 14 dias. Só aparece quando pelo menos 90% das entregas têm data; com menos, o gráfico enganaria, e o andamento por tipo ocupa a largura toda.
- **Ver quem falta** (botão embaixo da legenda): troca as entregas pela lista de quem não enviou, e o mapa pinta de amarelo só esses municípios (listrado, se já enviaram em parte). As páginas passam a cada 8 s, ou pelas setas, e o botão de pausa ao lado delas segura a página. A lista só sai com **Voltar às entregas** (pedido do usuário, 29/12/2026): continua aberta depois de um alerta e quando o rodízio volta a este painel. O rodízio dos painéis espera 1 minuto depois do último clique e então segue, para a lista esquecida aberta não esconder os outros painéis.
- **Contabilidade** (segundo botão; o nome foi pedido pelo usuário em 29/12/2026): a tela inteira passa a contar só as entidades que têm o sistema de contabilidade: mapa, totais, últimas entregas, entregas por dia e quem falta. Os outros municípios ficam no tom de "fora do grupo". A TV fica assim até alguém tocar em **Ver todas as entidades**, e a escolha é guardada em cada navegador (`monitor_ss_sim_grupo_v362`).
  - O filtro é por entidade, não por município: se só a prefeitura tem o sistema, a câmara fica fora.
  - O grupo vem da planilha de clientes, enviada em **Configurações > Alerta de Nova Entrega SIM** (coluna CONT). Fica em `sim_alerts.contabilidade`, no banco, como `["2309508PC"]`. **O repositório é público: não gravar aqui a planilha nem a lista.** Sem grupo, o botão não aparece. Depois de trocar o grupo, recarregar a TV (F5).
  - O alerta continua para todas as entidades. Quando a entrega é de fora do grupo, os números do alerta são os de todas. "Município completo" também considera todas as entidades do município.

## Sem acesso à Consulta TCE

Sem nenhuma leitura, a TV mostra a página original e a faixa do topo diz por quê. Em 24/12/2026 o firewall do site recusava o servidor do Streamlit Cloud (HTTP 403 no login): é preciso liberar os IPs de saída dele. O botão **Testar conexão com o SIM**, nas Configurações, mostra a resposta.

`scripts/assets/sim_lista_base.json` é opcional e cobre esse caso: uma lista conferida à mão, no formato de `sim_painel.retrato()`, que vale só na competência dela. O robô marca o que chega depois. A lista também pode sair da API de Dados Abertos do TCE (balancete da competência presente = entregue); ela não informa a hora do envio, então entra sem data a entrega que ninguém viu chegar. A leitura da API, quando volta, toma o lugar da lista.

## Nomes e clique no mapa

- Os nomes ficam em `rotulos`, dentro de `mapa_ceara.json`: posição e tamanho calculados para caber no contorno de cada município. Só os acompanhados aparecem. Quem é pequeno demais mostra o nome ao passar o mouse.
- O clique no mapa ou em uma linha das listas abre o município no lugar das entregas, com o que cada entidade já enviou. Fecha no botão, em outro clique no mapa, quando chega um alerta ou depois de 30 s sem uso (só na TV). Enquanto está aberto, a rotação espera.

## Alerta de nova entrega

O município é recortado do mapa, cresce com o nome e o mascote, sobre fundo escuro para chamar atenção, e volta ao lugar com a cor nova. Em **Original**, o alerta é o antigo. Som, duração e fila são os mesmos nos dois, e um comunicado espera o alerta terminar. A rotação também espera. Com "reduzir movimento" ligado no sistema, o alerta aparece parado.

O mascote animado é `static/sim-mascote.webm` (VP9 com transparência); sem ele, vale a imagem `static/sim-mascote.webp`.

## Arquivos

- `sim_painel.py`: resumo da API, leitura compartilhada e lista de reserva.
- `scripts/sim_tela.js` e `scripts/sim_tela.css`: desenho da tela e do alerta, sem depender do painel.
- `scripts/sim_tv.js`: encaixe no painel (escolha, faixa do topo, mensagens do servidor).
- Testes: `scripts/test_sim_painel.py` e `scripts/test_sim_tela.cjs`. As regras de tipo de entidade existem nos dois lados, e o teste compara.

Para voltar à página original em todas as telas, reverta os PRs da 3.60.1 e da 3.60.0. Não há mudança de banco nem de robô.
