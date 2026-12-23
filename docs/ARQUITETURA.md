# Arquitetura do Jarvis

## O caminho de um comando

```mermaid
flowchart TD
    A["ei, jarvis, F9 ou Iniciar<br>core/ativacao.py"] --> B["Ouve e transcreve<br>core/listener.py"]
    B --> P{"Faltava uma resposta?<br>main.py"}
    P -- sim --> F
    P -- não --> C{"É um comando rápido?<br>core/brain.py"}
    C -- sim --> D["Executa<br>core/rapidos/ e services/"]
    C -- não --> E["Gemini escolhe as ações<br>services/gemini_service.py"]
    D --> F["Responde<br>core/voice.py"]
    E --> G["O programa faz, confere e confirma o que é arriscado<br>main.py"]
    G -- "não entendeu, ou a IA só falou" --> E
    G --> F
```

A IA não executa nada: ela devolve até cinco ações, e a mais usada é `comando`, uma frase da lista de `core/comandos.py`. Assim, todo comando rápido novo já pode ser pedido em uma conversa. Se ela ensinar uma frase, disser que fez algo sem fazer ou escolher uma frase que o programa não entende, ganha uma segunda chance, e só uma, porque cada pergunta gasta o limite gratuito. Fechar programas, desligar e enviar mensagens sempre esperam o "sim" quando foi ela que escolheu.

O resultado dos comandos não volta para a IA, porque pode ter dados pessoais: ela só sabe se deu certo.

Os comandos rápidos vêm antes da IA porque respondem na hora, são previsíveis e não gastam o limite gratuito.

A janela roda na thread principal, como o Tkinter exige. A espera pelos comandos, a fala e os lembretes rodam em outras.

O `Jarvis.pyw` abre o `main.py` com um terminal invisível e guarda a saída em `logs/jarvis.log`. Fechar a janela só a esconde; quem encerra é o `_encerrar`, do `main.py`, acionado pelo ícone ou por voz.

## Pastas

| Pasta | O que tem |
|---|---|
| `core/` | Ouvir, entender e falar |
| `core/rapidos/` | Comandos rápidos, um módulo por assunto |
| `services/` | Conversa com o Windows, os programas e a internet |
| `ui/` | A janela e o ícone perto do relógio |
| `tests/` | Testes, com o Windows e os serviços simulados |

## core/

- `ativacao.py`: decide quando ouvir. Roda um comando por vez, e o F9 continua valendo se o microfone falhar. A cada 30 segundos, tenta de novo.
- `instancia.py`: impede dois Jarvis abertos. O segundo só mostra a janela do primeiro.
- `wake_word.py`: detecta "ei, jarvis" no próprio computador.
- `sotaque.py`: rede pequena para a pronúncia brasileira; os pesos ficam em `ei_jarvis.npz`, gerado por `treinar_ei_jarvis.py`.
- `continuacao.py`: depois de uma resposta, separa a fala do silêncio e decide se ela era para o Jarvis. Na dúvida, o Gemini decide.
- `listener.py`: grava a fala e a transcreve com o serviço do Google.
- `brain.py`: guarda a lista `_ETAPAS`, com a ordem em que os comandos são tentados. A primeira etapa que reconhece a frase a atende.
- `conversa.py`: separa um comando de uma frase que só cita uma palavra dele, percebe quando a IA ensina em vez de agir e escreve as perguntas de confirmação.
- `comandos.py`: a lista do que o Jarvis faz, que o Gemini recebe para explicar sem inventar.
- `promessas.py`: troca a resposta quando o Gemini diz que marcou ou enviou algo sem ter feito.
- `ultimo_comando.py`: lembra dos pedidos anteriores, para refazer ou corrigir.
- `lembretes.py`, `datas.py`, `informacoes.py` e `jupiter_comandos.py`: entendem as frases desses assuntos.
- `actions.py`: abre o que a IA escolheu e fala o resultado, nesta ordem, para não dizer que abriu algo que não abriu.
- `voice.py`: põe as frases em uma fila e pode ser interrompido.
- `memory.py`: guarda o histórico e as preferências no Obsidian, com cópia em `memory.json`.

## services/

- `gemini_service.py` e `busca_service.py`: conversa com o Gemini e pesquisa na internet.
- `spotify_service.py` e `spotify_janela.py`: música pela API oficial.
- `whatsapp_service.py` e `whatsapp_janela.py`: envio pelo WhatsApp Desktop, com conferência da conversa.
- `jupiter_service.py`, `jupiter_site.py` e `jupiter_leitura.py`: aulas e notas do JúpiterWeb.
- `lembretes_service.py`: guarda os lembretes e avisa na hora, depois que o comando em andamento termina.
- `modos_service.py`: lê os modos de `modos.ini`, que a pessoa edita, e guarda as mudanças feitas por voz.
- `navegador_service.py`: qual navegador está aberto e qual é o padrão, para "fecha o navegador".
- `pastas_service.py`: acha uma pasta pelo nome falado.
- `tempo_service.py` e `noticias_service.py`: previsão do Open-Meteo e manchetes do G1.
- `obsidian_service.py`: notas e o que o Jarvis aprende sobre a pessoa.
- `app_scanner.py` e `app_finder.py`: acham e abrem programas.
- `atalhos.py`: menu Iniciar e abrir junto com o Windows.
- `system_service.py` e `windows_service.py`: volume, brilho, energia, print e janelas.

## Criar um comando rápido

1. Escreva uma função no módulo do assunto, em `core/rapidos/`. Ela recebe a frase inteira e a parte que pode acionar ações, em minúsculas, e devolve `None` se a frase não for dela:

   ```python
   def jogar_moeda(comando, texto):
       if "cara ou coroa" in texto:
           return dizer(random.choice(["Cara", "Coroa"]))
   ```

2. Ponha a função em `_ETAPAS`, em `core/brain.py`.
3. Inclua uma frase de exemplo em `core/comandos.py`. Um teste confere se ela é reconhecida.
4. Rode `python -m pytest`. Para ver o que o Gemini real escolhe, rode `python -m tests.avaliar_conversa`: ele não executa nada, mas gasta cerca de 20 perguntas do limite.

## Arquivos que o Jarvis cria

Ficam fora do GitHub. Na pasta do projeto: `memory.json`, `apps_cache.json`, `lembretes.json`, `modos.ini`, `conversas_whatsapp.json`, `.spotify_cache`, `.env`, `vozes/` e `logs/`. Os dados do JúpiterWeb ficam em `%LOCALAPPDATA%\Jarvis`, e os prints, em `Imagens\Jarvis Screenshots`.
