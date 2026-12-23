# Arquitetura do Jarvis

## O caminho de um comando

```mermaid
flowchart TD
    A["hey jarvis, F9 ou Iniciar<br>core/ativacao.py"] --> B["Ouve e transcreve<br>core/listener.py"]
    B --> P{"Faltava uma resposta?<br>main.py"}
    P -- sim --> F
    P -- não --> C{"É um comando rápido?<br>core/brain.py"}
    C -- sim --> D["Executa<br>core/rapidos/ e services/"]
    C -- não --> E["Gemini devolve uma ação em JSON<br>services/gemini_service.py"]
    D --> F["Executa a ação e responde<br>core/actions.py e core/voice.py"]
    E --> F
```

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
- `wake_word.py`: detecta "hey jarvis" no próprio computador.
- `continuacao.py`: depois de uma resposta, separa a fala do silêncio e decide se ela era para o Jarvis. Na dúvida, o Gemini decide.
- `som.py`: diz se o computador está tocando algo; nesse caso, a conversa não continua sozinha.
- `listener.py`: grava a fala e a transcreve com o serviço do Google.
- `brain.py`: guarda a lista `_ETAPAS`, com a ordem em que os comandos são tentados. A primeira etapa que reconhece a frase a atende.
- `comandos.py`: a lista do que o Jarvis faz, que o Gemini recebe para explicar sem inventar.
- `promessas.py`: troca a resposta quando o Gemini diz que marcou ou enviou algo sem ter feito.
- `ultimo_comando.py`: lembra dos pedidos anteriores, para refazer ou corrigir.
- `lembretes.py`, `datas.py`, `informacoes.py` e `jupiter_comandos.py`: entendem as frases desses assuntos.
- `actions.py`: executa a ação e só então fala, para não dizer que abriu algo que não abriu.
- `voice.py`: põe as frases em uma fila e pode ser interrompido.
- `memory.py`: guarda o histórico e as preferências no Obsidian, com cópia em `memory.json`.

## services/

- `gemini_service.py` e `busca_service.py`: conversa com o Gemini e pesquisa na internet.
- `spotify_service.py` e `spotify_janela.py`: música pela API oficial.
- `whatsapp_service.py` e `whatsapp_janela.py`: envio pelo WhatsApp Desktop, com conferência da conversa.
- `jupiter_service.py`, `jupiter_site.py` e `jupiter_leitura.py`: aulas e notas do JúpiterWeb.
- `lembretes_service.py`: guarda os lembretes e avisa na hora, depois que o comando em andamento termina.
- `modos_service.py`: lê os modos de `modos.ini`, que a pessoa edita.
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
4. Rode `python -m pytest`.

## Arquivos que o Jarvis cria

Ficam fora do GitHub. Na pasta do projeto: `memory.json`, `apps_cache.json`, `lembretes.json`, `modos.ini`, `conversas_whatsapp.json`, `.spotify_cache`, `.env`, `vozes/` e `logs/`. Os dados do JúpiterWeb ficam em `%LOCALAPPDATA%\Jarvis`, e os prints, em `Imagens\Jarvis Screenshots`.
