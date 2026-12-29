# Comunicados da TV: Evento e Recado

O administrador escolhe o modelo em **Comunicados**. O desenho é um só, em `scripts/comunicado_modelo.js` e `scripts/comunicado_visual.css`, usado pela prévia e pela TV.

## Como o modelo é guardado

O banco não mudou: `titulo` guarda o assunto e `mensagem` guarda o resto, montado por `_com_montar_mensagem` (`main.py`):

```
**Evento** · Boa tarde, Suporte!
**Data:** quinta-feira, 5 de novembro
**Horário:** 17h
**Local:** Google Meet

Texto do comunicado.

**Contamos com a participação de todos!**
```

- A primeira linha é `**Evento**` ou `**Recado**`, com a saudação depois de ` · `.
- No Evento, as linhas seguintes viram os blocos. Horário e local são opcionais.
- O último parágrafo, quando está todo em negrito, vai para o rodapé.
- Sem a primeira linha, o comunicado aparece no formato antigo. Vale para os enviados antes da 3.65.0, inclusive os que se repetem.
- Uma TV ainda aberta na versão anterior mostra todas as informações, só que como texto.

## Na TV

As letras começam no tamanho do desenho em 1920×1080 e diminuem até a metade para o texto caber sem rolagem (`comAjustarTexto`). O botão de som só aparece quando o navegador exige um clique. O painel não lê o texto em voz alta: toca o alerta sonoro e o áudio anexado, se houver.
