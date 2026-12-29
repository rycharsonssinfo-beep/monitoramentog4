/* Comunicados: modelos Evento e Recado. O mesmo arquivo desenha a prévia e a TV.
   O modelo vai escrito no começo da mensagem (docs/COMUNICADOS.md). Sem ele, vale o formato antigo. */
const COM_ICONES={
    Data:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    'Horário':'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    Local:'<path d="M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>'
};
function comTextoHtml(value){
    return String(value||'')
        .replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
        .replace(/\*\*([^*]{1,300})\*\*/g,'<strong>$1</strong>')
        .replace(/\r?\n/g,'<br>');
}
function comLerModelo(mensagem){
    const texto=String(mensagem||'').replace(/\r\n/g,'\n').trim();
    const inicio=texto.match(/^\*\*(Evento|Recado)\*\*(?: · ([^\n]*))?(?:\n|$)/);
    if(!inicio)return null;
    const modelo={tipo:inicio[1],saudacao:inicio[2]||'',blocos:[],corpo:'',fechamento:''};
    const corte=texto.indexOf('\n\n');
    const campos=corte<0?texto:texto.slice(0,corte);
    for(const linha of campos.split('\n').slice(1)){
        const campo=linha.match(/^\*\*(Data|Horário|Local):\*\* (.+)$/);
        if(!campo)return null;
        let rotulo=campo[1],valor=campo[2];
        const dia=rotulo==='Data'&&valor.match(/^([^,]+), (.+)$/);
        if(dia){rotulo=dia[1][0].toUpperCase()+dia[1].slice(1);valor=dia[2];}
        modelo.blocos.push({icone:campo[1],rotulo,valor});
    }
    const partes=corte<0?[]:texto.slice(corte+2).trim().split(/\n{2,}/);
    const fim=partes.length&&partes[partes.length-1].match(/^\*\*([^*\n]{1,120})\*\*$/);
    if(fim){modelo.fechamento=fim[1];partes.pop();}
    modelo.corpo=partes.join('\n\n');
    return modelo;
}
function comAplicarModelo(card,item){
    const parte=nome=>card.querySelector('.com-'+nome);
    const titulo=String(item.titulo||'Comunicado');
    const modelo=comLerModelo(item.mensagem);
    card.classList.toggle('com-modelo',!!modelo);
    parte('title').textContent=titulo;
    parte('message').innerHTML=comTextoHtml(modelo?modelo.corpo:item.mensagem);
    parte('message').hidden=!!modelo&&!modelo.corpo;
    parte('saudacao').textContent=modelo?.saudacao||'';
    parte('fechamento').textContent=modelo?.fechamento||'';
    const blocos=modelo?.blocos||[];
    parte('blocos').hidden=!blocos.length;
    parte('blocos').innerHTML=blocos.map(b=>'<div class="com-bloco'+(b.icone==='Data'?' com-bloco-data':'')+'"><span class="com-bloco-rotulo">'+
        '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+
        COM_ICONES[b.icone]+'</svg>'+comTextoHtml(b.rotulo)+'</span><strong>'+comTextoHtml(b.valor)+'</strong></div>').join('');
    card.style.setProperty('--titulo',titulo.length>85?.66:titulo.length>50?.8:1);
    card.style.setProperty('--bloco',blocos.reduce((n,b)=>n+b.valor.length,0)>36?.72:1);
    comAjustarTexto(card);
}
// Diminui as letras só até o texto caber na tela, sem rolagem.
function comAjustarTexto(card){
    if(!card.classList.contains('com-modelo'))return;
    const areas=[card.querySelector('.com-card-inner'),card.querySelector('.com-copy')];
    for(let escala=100;escala>=50;escala-=4){
        card.style.setProperty('--escala',escala/100);
        if(areas.every(a=>a.scrollHeight<=a.clientHeight+1))break;
    }
}
