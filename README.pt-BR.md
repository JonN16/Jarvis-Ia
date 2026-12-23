# Jarvis Professional AI Assistant

[English version](README.md)

Um assistente de voz profissional baseado em Python que conversa usando o Gemini, do Google.

## 🎯 Características

- ✅ Voz neural que roda no computador e pode ser interrompida
- ✅ Conversa com o Gemini, no uso gratuito da API
- ✅ Reconhecimento de voz em português
- ✅ Estrutura modular e profissional
- ✅ Comandos rápidos (sem IA)
- ✅ Sistema de memória
- ✅ Ativação por voz com "hey jarvis", detectada no próprio computador
- ✅ Janela com status e último comando (CustomTkinter)
- ✅ Controle de Windows
- ✅ Automação de aplicativos
- ✅ Integração com Spotify Premium, sem abrir a tela ([como conectar](SPOTIFY_SETUP.md))
- ✅ Envio de mensagens pelo WhatsApp Desktop
- ✅ Memória e notas no Obsidian
- ✅ Aulas e notas do JúpiterWeb da USP, sem guardar a senha ([como conectar](JUPITER_SETUP.md))
- ✅ Lembretes, alarmes e timers
- ✅ Previsão do tempo, notícias e resumo do dia, sem conta nem chave

## 📁 Estrutura do Projeto

```
Jarvis-Ia/
├── main.py                 # Entrada principal
├── config.py              # Configurações
├── requirements.txt       # Dependências
├── app_scanner.py        # Scanner de aplicativos instalados
│
├── core/
│   ├── brain.py          # Ordem em que os comandos rápidos são tentados
│   ├── rapidos/          # Comandos rápidos, um módulo por assunto
│   ├── voice.py          # Síntese de voz
│   ├── listener.py       # Reconhecimento de voz
│   ├── wake_word.py      # Detecção de "hey jarvis"
│   ├── ativacao.py       # Ativação por voz, F9 e botões
│   ├── memory.py         # Sistema de memória
│   └── actions.py        # Execução de ações
│
├── services/
│   ├── gemini_service.py # Integração com o Gemini
│   ├── busca_service.py  # Pesquisa na internet (Tavily e Wikipédia)
│   ├── app_finder.py     # Localização de aplicativos
│   ├── spotify_service.py # Integração com Spotify
│   ├── whatsapp_service.py # Envio pelo WhatsApp Desktop
│   ├── whatsapp_janela.py  # Leitura e teclado na janela do WhatsApp
│   ├── obsidian_service.py # Memória e notas no Obsidian
│   ├── jupiter_service.py # Aulas e notas do JúpiterWeb
│   ├── windows_service.py # Controle de janelas e processos
│   ├── lembretes_service.py # Lembretes, alarmes e timers
│   ├── tempo_service.py  # Previsão do tempo (Open-Meteo)
│   ├── noticias_service.py # Manchetes do G1
│   └── system_service.py # Controle do sistema
│
├── ui/
│   ├── interface.py      # Interface gráfica
│   └── orbe.py           # Desenho animado do estado
│
└── tests/                # Testes automatizados
```

## 🚀 Como Usar

### 1. Ativar Ambiente Virtual

```bash
venv\Scripts\activate
```

### 2. Instalar Dependências

```bash
pip install -r requirements.txt
```

### 3. Configurar a Chave do Gemini

Crie uma chave gratuita em https://aistudio.google.com/apikey e salve na variável de ambiente `GEMINI_API_KEY`. O passo a passo está em [INSTALAR.md](INSTALAR.md). Sem a chave, só os comandos rápidos funcionam.

### 4. Executar o Jarvis

```bash
python main.py
```

## 🎤 Como Usar o Jarvis

1. Diga "**hey jarvis**", com pronúncia em inglês, ou aperte **F9** ou o botão **Iniciar**.
2. Espere ele responder "Diga seu comando".
3. Fale o comando:
   - "abre spotify" - Abre o Spotify
   - "abre chrome" - Abre o navegador
   - "abrir o aplicativo ..." - Abre qualquer programa que apareça no Menu Iniciar, ou avisa se não encontrar
   - "qual é sua cor favorita?" - Conversa com IA
   - "quanto está o dólar?" - Pesquisa na internet e responde
   - "me lembra de pagar a conta amanhã às 9" - Avisa por voz na hora
   - "timer de 5 minutos" ou "me acorda às 7" - Repete até você responder
   - "previsão do tempo" - Na primeira vez, pergunta sua cidade
   - "bom dia" - Hora, tempo, lembretes de hoje e notícias
   - "encerrar" - Desliga o assistente

Para interromper a fala do Jarvis, diga "hey jarvis" ou aperte F9: ele se cala e já ouve o próximo comando, sem perguntar nada. Se só quiser silêncio, diga "para" ou não diga nada. Com o som alto, o F9 é mais garantido.

Se o Jarvis estiver falando, o botão **Parar** só o cala. Senão, ele fecha o microfone até o próximo F9 ou Iniciar. Se um comando já estiver em andamento, ele termina primeiro. Para sair, diga "encerrar", aperte ESC ou feche a janela.

Os avisos só tocam com o Jarvis aberto e o computador ligado. Se a hora passar com ele fechado, ele avisa quando abrir.

### Privacidade

Enquanto espera, o Jarvis mantém o microfone aberto e procura "hey jarvis" no próprio computador, sem enviar nem gravar áudio. Depois da ativação, a fala do comando é enviada ao Google para ser transcrita.

Quando a fala não é um comando rápido, o texto vai para o Gemini, do Google, junto com as últimas perguntas e respostas da conversa. No uso gratuito, o Google usa esse conteúdo para melhorar os produtos dele, e revisores humanos podem ler. Não diga senhas nem dados pessoais nessas conversas.

O Jarvis lembra dos últimos comandos enquanto está aberto. Diga "você não fez o último comando que eu pedi" ou "tenta de novo" para ele refazer, ou "qual foi o último comando" para ouvir o que você pediu e o que ele respondeu. "Volta para a música que eu pedi" toca de novo a última que você pediu pelo nome, "volta para a playlist anterior" faz o mesmo com playlists, e "não foi essa música que eu pedi" tenta a anterior. Se você disser que algo saiu errado, ele não repete: conta o que entendeu e pede para você dizer de outro jeito. Antes de repetir uma mensagem de WhatsApp, fechar um programa ou desligar o computador, ele pergunta. Essa memória não vai para o Gemini.

A janela do WhatsApp aparece por alguns segundos durante o envio e depois volta a ficar como estava. Não mexa no teclado nesse momento. O Jarvis confere o nome da conversa e o texto antes de enviar; se a conversa tiver um nome diferente do que você disse, ele pergunta e lembra da resposta. Essa lista fica só no seu computador, em `conversas_whatsapp.json`; apague o arquivo para ele esquecer. Para testar com um contato sem enviar nada: `python -m services.whatsapp_service "Nome do contato"`.

Os lembretes ficam em `lembretes.json`, no seu computador. Para a previsão do tempo, só a cidade é enviada ao Open-Meteo. As notícias vêm do G1. Quando a resposta depende de algo atual, o Gemini escolhe o texto da pesquisa, e o Jarvis o envia ao [Tavily](https://tavily.com), um buscador gratuito que não pede conta, ou à Wikipédia, se ele falhar. A cotação de moedas vem do Banco Central. Cada pesquisa conta como duas perguntas no limite gratuito do Gemini. Se o Tavily avisar no terminal que passou do limite (erro 429), crie uma chave grátis no site dele, sem cartão, e salve em `TAVILY_API_KEY`: ela dá 1.000 pesquisas por mês.

As notas do Obsidian e os comandos rápidos, como mensagens de WhatsApp, não vão para o Gemini, a menos que você mude `ENVIAR_DADOS_PESSOAIS` para `True` em `config.py`.

## ⚙️ Configurações

Edite `config.py` para personalizar:

```python
WAKE_WORD = "hey jarvis"    # Frase de ativação (modelo do openWakeWord)
WAKE_WORD_SENSIBILIDADE = 0.5  # Menor = ativa com mais facilidade
VOZ = "faber"               # Voz; as opções estão em config.py
VOICE_RATE = 190            # Velocidade da voz do Windows
MODEL_NAME = "gemini-3.5-flash-lite"  # Modelo do Gemini
ENVIAR_DADOS_PESSOAIS = False  # Envia notas e comandos rápidos ao Gemini
LANGUAGE = "pt-BR"          # Idioma
```

## 📦 Dependências Principais

- **speech_recognition** - Reconhecimento de voz
- **Piper** - Voz que roda no computador
- **edge-tts** - Vozes da Microsoft pela internet (opcional)
- **miniaudio** - Toca o áudio da voz
- **google-genai** - API do Gemini
- **customtkinter** - Interface gráfica
- **pillow** - Desenho animado da janela
- **openwakeword** - Detecção de "hey jarvis" (os modelos prontos só permitem uso não comercial)
- **psutil** - Informações do sistema
- **keyboard** - Controle de teclado
- **pyautogui** - Controle de mouse
- **spotipy** - Integração com a API do Spotify
- **python-dotenv** - Variáveis de ambiente (.env)
- **playwright** - Abre o JúpiterWeb no Edge ou no Chrome já instalado
- **pyperclip** - Área de transferência (usado pelo WhatsApp)
- **uiautomation** - Lê a janela do WhatsApp para conferir a conversa antes de enviar

## 🧪 Testes

Rodam em qualquer sistema, com o Windows e os serviços simulados:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## 🔄 Fluxo de Funcionamento

```
1. Esperar "hey jarvis", F9 ou o botão Iniciar
2. Ouvir comando do usuário
3. Tentar processar como comando rápido (sem IA)
4. Se não for comando rápido, consultar o Gemini
5. Executar ação retornada pela IA
6. Repitir
```

## 📚 Próximos Passos

### Melhorias Rápidas
- [ ] Adicionar mais comandos rápidos
- [x] Integrar Spotify Web API
- [ ] Controle de volume avançado
- [x] Lembretes e alarmes

### Melhorias Avançadas
- [x] Ativação por voz ("hey jarvis")
- [ ] Whisper offline (detecção de som)
- [ ] RAG (Retrieval Augmented Generation)
- [ ] Banco de dados para memória
- [ ] Interface 3D futurista
- [ ] Integração com assistentes (Home Assistant)

## 🐛 Troubleshooting

### O Jarvis diz que só os comandos rápidos funcionam
- Ele fala o motivo logo em seguida: chave, limite de uso ou internet
- Confira a variável `GEMINI_API_KEY` e abra o terminal de novo depois de mudá-la
- Veja o limite de uso em https://aistudio.google.com/rate-limit

### Erro: "Não entendi o que você disse"
- Verifique o microfone
- Tente falar mais alto e claro
- Certifique-se de que nenhum ruído está interferindo

### "hey jarvis" não ativa, ou ativa sozinho
- Na primeira execução é preciso internet para baixar o modelo (cerca de 9 MB)
- Pronuncie como em inglês, ou diminua `WAKE_WORD_SENSIBILIDADE` em `config.py` (por exemplo, 0.3)
- Se ele ativar sozinho, aumente o valor (por exemplo, 0.7)
- O F9 continua funcionando mesmo sem a ativação por voz

### Erro: Imports não encontrados
- Reative o ambiente virtual
- Execute `pip install -r requirements.txt` novamente

## 📝 Notas de Desenvolvimento

Este projeto é um ótimo exemplo de:
- Arquitetura de software modular
- Integração com IA
- Automação do Windows
- Processamento de voz
- Design de sistemas

**Perfeito para portfólio e diferencial em entrevistas!**

## 📄 Licença

Projeto pessoal - Livre para usar e modificar.

---

**Desenvolvido com ❤️ usando Python, Gemini e CustomTkinter**
