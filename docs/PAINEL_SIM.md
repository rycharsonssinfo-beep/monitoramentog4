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
- **Ver quem falta** (botão embaixo da legenda): troca as entregas pela lista de quem não enviou, e o mapa pinta de amarelo só esses municípios (listrado, se já enviaram em parte). As páginas passam a cada 8 s, ou pelas setas. Na TV a tela volta às entregas depois de 1 minuto sem uso; no celular, quando a pessoa tocar em **Voltar às entregas**. Enquanto a lista está aberta, a rotação dos painéis espera.

- **Ver novembro** (o nome é o do mês anterior): mostra a competência anterior, aberta em quem ficou devendo. **Ver quem enviou** troca para as entregas dela. Volta sozinha ao mês atual depois de 1 minuto sem uso (só na TV) ou quando chega um alerta. Sem lista do mês anterior, o botão não aparece.

## Virada do mês

- A competência é sempre a do mês anterior ao de hoje. No dia 1º o servidor passa a mandar a nova, e a TV aberta troca em até 15 s, sem recarregar.
- Sem leitura da Consulta TCE e sem lista nova, `sim_painel.lista_base` usa as mesmas entidades da última lista, todas sem envio (`"zerada": true`), e o robô marca quem entrega. O que chega com o robô parado fica faltando até alguém conferir a lista. Ao mudar o cadastro de entidades, refaça a lista.
- A lista do mês anterior fica em `"anterior"`, no mesmo arquivo. Com a Consulta TCE respondendo, o servidor lê também o mês anterior, a cada 5 minutos.
- **De que mês é a entrega?** O robô não diz. O TCE recebe as competências em ordem, então a entrega vale para a mais antiga em aberto (`separa`, em `sim_tela.js`): quem ainda devia novembro entregou novembro. Conferido na exportação de 24/12/2026: nas 254 entregas de 10 e 11/2026, nenhuma saiu de ordem. A regra erra se a entrega atrasada chegar com o robô parado: a seguinte, de dezembro, é contada em novembro até a lista ser refeita. Um aviso com `competencia` ('AAAA-MM') dispensa a regra.
- A entrega atrasada que chega ao vivo, em um aviso com `competencia` (robô novo), dispara o alerta com uma tarja "Entrega atrasada de novembro de 2026" e o mapa daquele mês. A que chegou com o robô parado não dispara (pedidos do usuário, 28/12/2026). Sem `competencia`, sai o alerta comum, e a entrega conta no mês da regra acima. No alerta **Original**, o mês não aparece.

## Robô parado

Uma faixa vermelha sobre as entregas, e o selo da faixa do topo, dizem desde quando não há leitura (`SimTela.robo`), em dois casos: sem sinal há mais de 5 minutos em `sim_monitor_status`, ou ligado com `tce_authenticated` falso por mais de 2 minutos e meio, contados a partir de quando a TV percebeu. Usa a consulta que a TV já faz a cada 2 minutos, sem pedido novo ao banco. Falta ver em uso se o robô marca `tce_authenticated` como falso quando o login vence. No mês anterior a faixa não aparece.

## Sem acesso à Consulta TCE

Sem nenhuma leitura, a TV mostra a página original e a faixa do topo diz por quê. Em 24/12/2026 o firewall do site recusava o servidor do Streamlit Cloud (HTTP 403 no login): é preciso liberar os IPs de saída dele. O botão **Testar conexão com o SIM**, nas Configurações, mostra a resposta.

`scripts/assets/sim_lista_base.json` é opcional e cobre esse caso: uma lista conferida à mão, no formato de `sim_painel.retrato()`. O robô marca o que chega depois. A lista também pode sair da API de Dados Abertos do TCE (balancete da competência presente = entregue); ela não informa a hora do envio, então entra sem data a entrega que ninguém viu chegar. A leitura da API, quando volta, toma o lugar da lista.

## Nomes e clique no mapa

- Os nomes ficam em `rotulos`, dentro de `mapa_ceara.json`: posição e tamanho calculados para caber no contorno de cada município. Só os acompanhados aparecem. Quem é pequeno demais mostra o nome ao passar o mouse.
- O clique no mapa ou em uma linha das listas abre o município no lugar das entregas, com o que cada entidade já enviou. Fecha no botão, em outro clique no mapa, quando chega um alerta ou depois de 30 s sem uso (só na TV). Enquanto está aberto, a rotação espera.

## Alerta de nova entrega

O município é recortado do mapa, cresce com o nome e o mascote, sobre fundo escuro para chamar atenção, e volta ao lugar com a cor nova. Quando a entrega fecha um município com mais de uma entidade, o alerta destaca **Município completo**. Em **Original**, o alerta é o antigo. Som, duração e fila são os mesmos nos dois, e um comunicado espera o alerta terminar. A rotação também espera. Com "reduzir movimento" ligado no sistema, o alerta aparece parado.

O mascote animado é `static/sim-mascote.webm` (VP9 com transparência); sem ele, vale a imagem `static/sim-mascote.webp`.

## Arquivos

- `sim_painel.py`: resumo da API, leitura compartilhada e lista de reserva.
- `scripts/sim_tela.js` e `scripts/sim_tela.css`: desenho da tela e do alerta, sem depender do painel.
- `scripts/sim_tv.js`: encaixe no painel (escolha, faixa do topo, mensagens do servidor).
- Testes: `scripts/test_sim_painel.py` e `scripts/test_sim_tela.cjs`. As regras de tipo de entidade existem nos dois lados, e o teste compara.

Para voltar à página original em todas as telas, reverta os PRs da 3.60.1 e da 3.60.0. Não há mudança de banco nem de robô.
