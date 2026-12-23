# Jarvis

A voice assistant for Windows that understands Brazilian Portuguese. Say "ei, jarvis" ("hey, jarvis") and ask it to play music, send a WhatsApp message, set a reminder, control the PC or just talk.

[Versão em português](README.pt-BR.md)

![The Jarvis window waiting, listening, processing and stopped](docs/window.png)

## What it does

| Area | Example (spoken in Portuguese) |
|---|---|
| Music on Spotify Premium | "tocar Legião Urbana", "tocar playlist treino" |
| WhatsApp messages | "manda mensagem para Ana dizendo que já cheguei" |
| Requests to Meta's Muse agent, through WhatsApp | "pede pro Muse me lembrar da prova dia 15" |
| Reminders, alarms and timers | "me lembra de pagar a conta amanhã às 9", "timer de 5 minutos" |
| Modes: one phrase opens apps, starts a playlist and sets a timer | "modo estudo", "sair do modo estudo" |
| Weather, news and a daily briefing | "vai chover amanhã em Campinas", "bom dia" |
| Apps, windows, volume, brightness and power | "abrir discord", "volume para 50", "bloquear tela" |
| Notes and memory in Obsidian | "lembre que meu aniversário é em maio" |
| Corrections | "não foi essa música que eu pedi", "tenta de novo" |
| Classes and grades from JúpiterWeb (USP) | "quais minhas aulas amanhã", "saiu nota nova" |
| Anything else | Google's Gemini, on the free API tier, works out what you mean from the conversation and picks from the actions above, or just talks. It looks things up on the web when the answer may have changed |

After each answer it keeps listening for four seconds, so you can go on without repeating "ei, jarvis". You can interrupt it while it speaks by saying "ei, jarvis" or pressing F9.

## How it works

```mermaid
flowchart LR
    A["ei, jarvis / F9"] --> B[Speech to text]
    B --> C{Known command?}
    C -- yes --> D[Run it locally]
    C -- no --> E[Gemini picks actions, the program runs them]
    D --> F[Spoken answer]
    E --> F
```

- **Rules first, AI second.** Known commands run without the language model, so they are fast, predictable and don't use up the free quota.
- **Dictated text can't trigger commands.** The text of a message is separated from the request before any matching. "Tell João I'm going to sleep" sends a message; it does not suspend the PC.
- **It reports what really happened.** Jarvis only says it opened an app after Windows accepted the request, and it checks the WhatsApp conversation before sending.
- **Follow-ups are filtered.** Without the wake word, it ignores speech that isn't addressed to it, and asks before doing anything risky.
- **Risky repeats are confirmed.** It asks before redoing a request that sends a message, closes a program or shuts down the PC.

## Project structure

```
Jarvis.pyw         Opens Jarvis without a terminal and keeps the log
main.py            Listening loop and follow-up questions
config.py          Settings
core/
  brain.py         Order in which commands are tried
  rapidos/         Commands, one module per subject
  lembretes.py     Understands reminder requests
  promessas.py     Stops the AI from claiming actions it did not take
  datas.py         Dates and times in spoken Portuguese
  voice.py         Speech queue that can be interrupted
  wake_word.py     Local wake word detection
  continuacao.py   Follow-ups without the wake word
services/          Spotify, WhatsApp, Gemini, Obsidian, weather, news and Windows
ui/                Animated window and tray icon
docs/              Guides, in Portuguese
tests/             Automated tests
```

[docs/ARQUITETURA.md](docs/ARQUITETURA.md) has more detail, in Portuguese.

## Getting started

You need Windows, Python 3.10 or newer, a microphone and an internet connection.

```bash
git clone https://github.com/JonN16/Jarvis-Ia.git
cd Jarvis-Ia
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python criar_atalhos.py
```

The last command adds Jarvis to the Start menu and makes it start with Windows, hidden in the system tray. Closing the window keeps it listening; say "encerrar" or use the tray icon to quit. To see the log in a terminal instead, run `python main.py`.

For open conversation, create a free key at [Google AI Studio](https://aistudio.google.com/apikey) and save it in the `GEMINI_API_KEY` environment variable. Without it, the built-in commands still work. Spotify needs a Premium account and a one-time setup, described in [docs/SPOTIFY.md](docs/SPOTIFY.md) (in Portuguese).

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Windows, the microphone and every online service are simulated, so the tests run on any operating system and never send or play anything.

## Privacy

- The wake word is detected on the computer. Audio leaves it only after activation, when Google transcribes the command.
- Questions that are not built-in commands go to Gemini with the recent conversation. On the free tier, Google may use that text to improve its products.
- When Gemini picks an action, it is told only whether it worked, not what the program answered. It also gets the names of your modes. Closing programs, shutting down and sending messages always wait for a "yes".
- WhatsApp messages and Obsidian notes are not sent to Gemini unless `ENVIAR_DADOS_PESSOAIS` is turned on in `config.py`.
- For JúpiterWeb, you type the password on the university's own page. Jarvis never reads or stores it, and grades stay on the computer. Setup is in [docs/JUPITER.md](docs/JUPITER.md) (in Portuguese).
- Weather requests send only the city to Open-Meteo.
- Web lookups send only the search text, written by Gemini, to Tavily, or to Firecrawl if Tavily refuses. Wikipedia is a last resort, never used for current topics. Exchange rates come from the Central Bank of Brazil, which receives only the currency code. No account is needed; an optional free Tavily key, saved locally by `conectar_tavily.py`, raises the limit.

## Built with

Python, CustomTkinter, openWakeWord, SpeechRecognition, Piper, Google Gemini, Spotify Web API and pytest. The ready-made openWakeWord models are licensed for non-commercial use only.
