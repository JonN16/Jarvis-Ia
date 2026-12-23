# Jarvis

Assistente de voz para Windows que entende português. Diga "hey jarvis" e peça para tocar música, mandar mensagem no WhatsApp, marcar um lembrete, controlar o PC ou só conversar.

[English version](README.md)

![A janela do Jarvis esperando, ouvindo, processando e parada](docs/window.png)

## O que ele faz

- Toca e controla o Spotify Premium sem abrir a tela ([como conectar](docs/SPOTIFY.md))
- Manda mensagens pelo WhatsApp Desktop
- Passa pedidos ao Muse, o agente da Meta, pelo WhatsApp
- Marca lembretes, alarmes e timers
- Liga modos com uma frase: "modo estudo" abre programas, põe música e liga um timer
- Conta a previsão do tempo, as notícias e um resumo do dia
- Lê suas aulas no JúpiterWeb da USP, sem guardar a senha ([como conectar](docs/JUPITER.md))
- Abre programas e controla janelas, volume, brilho e energia
- Guarda notas e informações no Obsidian
- Conversa com o Gemini, no uso gratuito: ele entende o que você quer sem a frase certa, faz com os comandos acima e pesquisa na internet

## Como abrir

Na primeira vez, siga o [guia de instalação](docs/INSTALAR.md). Depois disso, o Jarvis abre sozinho com o Windows e fica escondido em um ícone perto do relógio, já ouvindo. Para abrir você mesmo, procure **Jarvis** no menu Iniciar.

## Como usar

1. Diga "**hey jarvis**", com pronúncia em inglês, ou aperte **F9** ou o botão **Iniciar**.
2. Espere ele responder "Diga seu comando".
3. Fale o comando:
   - "abre spotify" - Abre o Spotify
   - "abre chrome" - Abre o navegador
   - "abrir o aplicativo ..." - Abre qualquer programa que apareça no Menu Iniciar, ou avisa se não encontrar
   - "qual é sua cor favorita?" - Conversa com IA
   - "quanto está o dólar?" - Pesquisa na internet e responde
   - "me lembra de pagar a conta amanhã às 9" - Avisa por voz na hora
   - "pede pro Muse me lembrar da prova dia 15" - Manda o pedido para a conversa do Muse no WhatsApp
   - "timer de 5 minutos" ou "me acorda às 7" - Repete até você responder
   - "modo estudo" - Abre os programas do modo, põe a playlist e liga o timer
   - "previsão do tempo" - Na primeira vez, pergunta sua cidade
   - "bom dia" - Hora, tempo, lembretes de hoje e notícias
   - "encerrar" - Desliga o assistente

Depois de responder, ele ouve por mais 4 segundos: é só continuar falando, sem repetir "hey jarvis". Se você não disser nada, ele volta a esperar, sem reclamar. "Obrigado" ou "era só isso" também encerram. Como ninguém o chamou, nesse tempo ele:

- ignora o que não parece ser com ele, como uma conversa ao lado ou a letra de uma música
- pergunta antes de mandar mensagem, fechar programas ou desligar o computador. Para pular a pergunta, diga "jarvis" no começo

O tempo fica em `SEGUNDOS_CONTINUAR`, em `config.py`; com 0, ele só ouve quando chamado.

Para interromper a fala do Jarvis, diga "hey jarvis" ou aperte F9: ele se cala e já ouve o próximo comando, sem perguntar nada. Se só quiser silêncio, diga "para" ou não diga nada. Com o som alto, o F9 é mais garantido.

Se o Jarvis estiver falando, o botão **Parar** só o cala. Senão, ele fecha o microfone até o próximo F9 ou Iniciar. Se um comando já estiver em andamento, ele termina primeiro. Fechar a janela ou apertar ESC nela só a esconde, e o Jarvis continua ouvindo.

O ícone perto do relógio é azul enquanto ele espera, dourado com o microfone aberto para você falar e cinza parado. O clique normal mostra a janela. O botão direito tem **Abrir com o Windows** (marque ou desmarque), **Ver o log**, para descobrir o que deu errado, e **Encerrar**, que fecha de verdade. Dizer "encerrar" também fecha. Se o ícone não aparecer, clique na setinha **^** ao lado do relógio.

Os avisos só tocam com o Jarvis aberto e o computador ligado. Se a hora passar com ele fechado, ele avisa quando abrir.

## Privacidade

Enquanto espera, o Jarvis mantém o microfone aberto e procura "hey jarvis" no próprio computador, sem enviar nem gravar áudio. Depois da ativação, a fala do comando é enviada ao Google para ser transcrita. O mesmo vale para o que for dito nos segundos em que ele espera você continuar, mesmo que não seja com ele; se não parecer um comando, o texto também vai para o Gemini, que decide se deve ignorar.

Quando a fala não é um comando rápido, o texto vai para o Gemini, do Google, junto com as últimas perguntas e respostas da conversa. No uso gratuito, o Google usa esse conteúdo para melhorar os produtos dele, e revisores humanos podem ler. Não diga senhas nem dados pessoais nessas conversas. Quando o Gemini escolhe um comando, ele só fica sabendo se deu certo, e não o que o Jarvis respondeu. Ele também recebe os nomes dos seus modos. Fechar programas, desligar e enviar mensagens sempre esperam o seu "sim".

O Jarvis lembra dos últimos comandos enquanto está aberto. Diga "você não fez o último comando que eu pedi" ou "tenta de novo" para ele refazer, ou "qual foi o último comando" para ouvir o que você pediu e o que ele respondeu. "Volta para a música que eu pedi" toca de novo a última que você pediu pelo nome, "volta para a playlist anterior" faz o mesmo com playlists, e "não foi essa música que eu pedi" tenta a anterior. Se você disser que algo saiu errado, ele não repete: conta o que entendeu e pede para você dizer de outro jeito. Antes de repetir uma mensagem de WhatsApp, fechar um programa ou desligar o computador, ele pergunta. Essa memória não vai para o Gemini. O log, em `logs/`, também tem o que você pediu e fica só no seu computador.

A janela do WhatsApp aparece por alguns segundos durante o envio e depois volta a ficar como estava. Não mexa no teclado nesse momento. O Jarvis confere o nome da conversa e o texto antes de enviar; se a conversa tiver um nome diferente do que você disse, ele pergunta e lembra da resposta. Essa lista fica só no seu computador, em `conversas_whatsapp.json`; apague o arquivo para ele esquecer. Para testar com um contato sem enviar nada: `python -m services.whatsapp_service "Nome do contato"`.

Para falar com o Muse, a conversa dele precisa já existir no seu WhatsApp. Comece com "pede pro Muse", "pergunta pro Muse" ou "fala pro Muse que". Frases mais soltas também servem ("eu falei para você pedir pro Muse...", "Muse, me lembra da prova"). O microfone às vezes troca "Muse" por "almoço" ou "música"; nesses casos, e sempre que houver dúvida, o Jarvis lê o texto e só envia depois do seu "sim". Para corrigir, diga "não, é me lembrar da prova". "Abre a conversa dele" mostra a última conversa para onde ele enviou. O Jarvis só entrega o pedido: a resposta do Muse chega no WhatsApp, e o Jarvis não a lê. Um lembrete pedido assim fica no Muse, não no Jarvis.

Os lembretes ficam em `lembretes.json`, no seu computador. Para a previsão do tempo, só a cidade é enviada ao Open-Meteo. As notícias vêm do G1. Quando a resposta depende de algo atual, o Gemini escolhe o texto da pesquisa, e o Jarvis o envia ao [Tavily](https://tavily.com), um buscador gratuito que não pede conta, ou ao [Firecrawl](https://firecrawl.dev), também gratuito e sem conta, se o Tavily recusar. A Wikipédia só entra em assuntos que não dependem da data; se nada responder, o Jarvis avisa que não conseguiu pesquisar. A cotação de moedas vem do Banco Central. Cada pesquisa conta como duas perguntas no limite gratuito do Gemini. Sem chave, esses buscadores recusam pesquisas quando passam do limite (erro 429 no log). Para evitar isso, crie uma [chave grátis do Tavily](https://app.tavily.com), sem cartão, com 1.000 pesquisas por mês, e rode `venv\Scripts\python.exe conectar_tavily.py`. A chave fica só no seu computador, no arquivo `.env`.

As notas do Obsidian e os comandos rápidos, como mensagens de WhatsApp, não vão para o Gemini, a menos que você mude `ENVIAR_DADOS_PESSOAIS` para `True` em `config.py`.

## Modos

Já vêm cinco: estudo, programação, jogo, descanso e estrutura de dados. Diga "editar os modos" para abrir o arquivo `modos.ini` no Bloco de notas e escolher os programas, os sites, a playlist e o timer de cada um, ou criar outros. Salve e use, sem reiniciar o Jarvis.

"Modo estudo por 30 minutos" troca o tempo só daquela vez. "Sair do modo estudo" cancela o timer e pausa a música, mas deixa os programas abertos, para você não perder nada que não salvou. "Quais são meus modos" diz os nomes.

Também dá para mudar por voz, e a mudança fica guardada: "quando eu pedir o modo estudo, abre o Discord", "coloca o site youtube no modo estudo", "tira o Discord do modo jogo" ou "muda o timer do modo estudo para 30 minutos".

Há também um modo por matéria. "Modo estrutura de dados" abre o Claude e o VS Code na pasta que você escolher: "a pasta do modo estrutura de dados é estudos de C". O Jarvis procura a pasta pelo nome; se achar a errada, cole o caminho em `modos.ini`. "Cria o modo estudo de inglês" faz um modo novo, com a playlist e o timer do modo estudo até você mudar.

Para trocar a música, diga "troca a música do modo estudo para mix amor" ou, com o modo ligado, "coloca a playlist mix amor em vez dessas". A escolha fica guardada. O Jarvis só procura entre as suas playlists. Os mixes que o próprio Spotify cria não aparecem para ele: coloque o mix para tocar no aplicativo e diga "usa essa playlist no modo estudo".

## Personalizar

A voz, a sensibilidade do "hey jarvis" e o modelo do Gemini ficam em [config.py](config.py), com uma explicação ao lado de cada um.

## Para quem quer mexer no código

- [Arquitetura](docs/ARQUITETURA.md): como funciona por dentro e como criar um comando
- [Próximos passos](docs/ROADMAP.md)

Os testes rodam em qualquer sistema, com o Windows e os serviços simulados:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Os modelos prontos do openWakeWord, que detectam "hey jarvis", só permitem uso não comercial.
