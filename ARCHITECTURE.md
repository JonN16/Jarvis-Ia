# 🏗️ Arquitetura do Jarvis

## 📊 Diagrama de Fluxo

```
┌──────────────────────────────────────────────────────────┐
│                     USUÁRIO                               │
│        (Diz "hey jarvis", aperta F9 ou Iniciar)           │
└──────────────────────┬───────────────────────────────────┘
                       │
                       ▼
        ┌──────────────────────────┐
        │   core/ativacao.py       │
        │   core/wake_word.py      │
        │                          │
        │  - Detecta a frase no PC │
        │  - Libera o microfone    │
        └──────────┬───────────────┘
                   │
                   ▼
        ┌──────────────────────────┐
        │   core/listener.py       │
        │   (Speech Recognition)   │
        │                          │
        │  - Ouve microfone        │
        │  - Transcreve voz→texto  │
        │  - Retorna comando       │
        └──────────┬───────────────┘
                   │
                   ▼ (comando = "abre spotify")
        ┌──────────────────────────┐
        │   core/brain.py          │
        │   (Fast Commands)        │
        │                          │
        │  - Tenta match rápido    │
        │  - Sem IA                │
        │  - Resposta instantânea  │
        └──────┬──────────┬────────┘
               │          │
           ✅ MATCH    ❌ NÃO MATCH
               │          │
               │          ▼
               │   ┌──────────────────────┐
               │   │services/gemini_service
               │   │   (Gemini, na nuvem) │
               │   │                      │
               │   │ - Envia prompt       │
               │   │ - Aguarda resposta   │
               │   │ - Parse JSON         │
               │   └──────────┬───────────┘
               │              │
               └──────────┬───┘
                          │
                          ▼ {acao, parametro, resposta}
        ┌──────────────────────────┐
        │   core/actions.py        │
        │   (Executa Ações)        │
        │                          │
        │  - Fala resposta         │
        │  - Abre apps             │
        │  - Abre sites            │
        │  - Encerra program       │
        └──────────┬───────────────┘
                   │
        ┌──────────┴──────────┬──────────────┬──────────────┐
        │                     │              │              │
        ▼                     ▼              ▼              ▼
    ┌────────────┐      ┌────────┐   ┌─────────┐    ┌──────────┐
    │ core/      │      │        │   │ browser │    │ process  │
    │ voice.py   │      │windows │   │ (webbrowser)│ (fim)     │
    │ (Falar)    │      │control │   └─────────┘    └──────────┘
    └────────────┘      └────────┘
        │
        ▼
    ┌──────────────────────────┐
    │   core/memory.py         │
    │   (Salva em memory.json) │
    └──────────────────────────┘
```

## 📁 Estrutura & Responsabilidades

### 🧠 core/ (Cérebro)

#### `main.py` - ORQUESTRADOR PRINCIPAL
- Inicializa o sistema
- Loop principal
- Coordena todos os módulos
- Tratamento de erros global

```python
def ciclo_de_comando():
    comando = ouvir()                      # listener.py
    resultado = processar_comando(comando) # brain.py
    if not resultado:
        resultado = pensar(comando)        # gemini_service.py
    executar(resultado)                    # actions.py
```

A janela roda na thread principal, como o Tkinter exige. A espera e os comandos rodam em outra thread, controlada por `ativacao.py`.

#### `ativacao.py` - QUANDO OUVIR
**Responsabilidade:** Iniciar um comando por voz, F9 ou botão, um de cada vez. Se o detector ou o microfone falhar, o F9 continua valendo.

#### `wake_word.py` - FRASE DE ATIVAÇÃO
**Responsabilidade:** Detectar "hey jarvis" com o openWakeWord, sem enviar áudio para a internet. O microfone é liberado antes de o `listener.py` abri-lo.

#### `listener.py` - ENTRADA DE VOZ
**Responsabilidade:** Capturar e transcrever voz

```python
def ouvir():
    # 1. Ativa microfone
    # 2. Ajusta ruído ambiente
    # 3. Ouve até timeout
    # 4. Reconhece voz → texto (Google API)
    # 5. Retorna texto em minúsculas
```

**Fluxo:** Microfone → Áudio → Google Speech → Texto

#### `voice.py` - SAÍDA DE VOZ
**Responsabilidade:** Sintetizar e reproduzir voz

```python
def falar(texto, aguardar=False):
    # 1. Imprime no console
    # 2. Põe a frase na fila; uma thread fala uma de cada vez
    # 3. Usa a voz escolhida em VOZ ou, se ela falhar, a do Windows

def parar():
    # Cala o Jarvis na hora e esvazia a fila
```

**Fluxo:** Texto → Piper (ou edge-tts, ou SAPI5) → Som → Speakers

#### `brain.py` - PROCESSAMENTO RÁPIDO
**Responsabilidade:** Comandos que não precisam de IA

Os comandos ficam em `core/rapidos/`, um módulo por assunto (`whatsapp`, `spotify`, `sistema`...). O `brain.py` só guarda a lista `_ETAPAS`, com a ordem em que são tentados: a primeira etapa que reconhece a frase a atende.

```python
def processar_comando(comando):
    # Retorna ação se for comando rápido
    # Se não for reconhecido, retorna None
    # → main.py envia para o Gemini
```

**Vantagem:** Instantâneo, sem latência, sem servidor

#### `memory.py` - PERSISTÊNCIA
**Responsabilidade:** Guardar dados entre execuções

```python
carregar_memoria()   # memory.json → dict
salvar_memoria(data) # dict → memory.json
adicionar_historico(comando)  # Guarda comando executado
```

**Armazenamento:** JSON local

#### `actions.py` - EXECUÇÃO
**Responsabilidade:** Fazer o que a IA mandou

```python
def executar(resultado):
    # Extrai ação, parâmetro, resposta
    # Fala a resposta
    # Executa ação (abrir app, site, etc)
    # Retorna False se for "encerrar"
```

---

### 🔌 services/ (Integrações)

#### `gemini_service.py` - CONVERSA COM O GEMINI
**Responsabilidade:** Consultar a API do Google

```python
def pensar(comando):
    # 1. Junta histórico e data (e memória do Obsidian, se permitido)
    # 2. Envia para a API do Gemini
    # 3. Recebe um JSON no formato exigido (acao, parametro, resposta)
    # 4. Se algo falhar, retorna uma frase que explica o motivo
```

**Requisitos:** internet e `GEMINI_API_KEY`. Sem eles, os comandos rápidos continuam funcionando.

#### `app_finder.py` - FINDER DE APPS
**Responsabilidade:** Localizar e abrir aplicativos

```python
def abrir_app(nome):
    # 1. Busca em APPS dict (config.py)
    # 2. Executa subprocess
    # 3. Retorna sucesso/falha
```

#### `system_service.py` - CONTROLE DO SISTEMA
**Responsabilidade:** Info do sistema, controle de processos

```python
obter_info_sistema()      # CPU, RAM, disco
obter_processos_em_uso()  # Lista de processos
encerrar_processo(nome)   # Kill process
```

#### `spotify_service.py` - SPOTIFY
**Responsabilidade:** Tocar e controlar música pela API oficial

#### `lembretes_service.py` - LEMBRETES
**Responsabilidade:** Guardar lembretes, alarmes e timers e avisar na hora. A classe `Vigia` roda em uma thread e espera o comando em andamento terminar antes de falar

#### `tempo_service.py` e `noticias_service.py` - INFORMAÇÕES
**Responsabilidade:** Previsão do tempo (Open-Meteo) e manchetes (RSS do G1), sem chave

---

### 🎨 ui/ (Interface)

#### `interface.py` - GUI MODERNA
**Responsabilidade:** Mostrar o status e o último comando

```python
class JarvisInterface:
    # Botões Iniciar/Parar
    # Outras threads mudam os textos por uma fila
    # Exibe status
    # Mostra comandos
    # Tema escuro
```

**Framework:** CustomTkinter (moderna, escura)

#### `orbe.py` - DESENHO ANIMADO
**Responsabilidade:** Desenhar, com o Pillow, o círculo que muda de cor e de movimento conforme o `Estado` definido em `core/ativacao.py`

---

### ⚙️ config.py - CONFIGURAÇÃO CENTRAL

Todos os valores customizáveis em um único lugar:

```python
MODEL_NAME = "gemini-3.5-flash-lite"
ENVIAR_DADOS_PESSOAIS = False
VOZ = "faber"
VOICE_RATE = 190
WAKE_WORD = "hey jarvis"
WAKE_WORD_SENSIBILIDADE = 0.5
APPS = {"spotify": "spotify", ...}
```

---

## 🔄 Fluxos Detalhados

### Cenário 1: Comando Rápido (< 100ms)

```
Usuário: "hey jarvis" → "abre spotify"
              ↓
        listener.py captura
              ↓
        brain.py reconhece
              ↓
        actions.py executa (abre Spotify)
              ↓
        voice.py fala resposta
              ↓
        memory.py salva histórico
```

### Cenário 2: Comando com IA (2-5s)

```
Usuário: "hey jarvis" → "qual é sua cor favorita?"
              ↓
        listener.py captura
              ↓
        brain.py não reconhece → None
              ↓
        gemini_service.py conecta à API
              ↓
        Gemini processa
              ↓
        Retorna: {acao: "falar", resposta: "..."}
              ↓
        actions.py executa
              ↓
        voice.py fala
              ↓
        memory.py salva
```

### Cenário 3: Erro de Conexão

```
gemini_service.py tenta conectar
              ↓
        Erro da API capturado
              ↓
        Retorna resposta de erro
              ↓
        voice.py fala: "Não consegui conectar..."
              ↓
        Aguarda próximo comando
```

---

## 🧬 Padrões de Design

### 1. **Modularidade**
- Cada arquivo = uma responsabilidade
- Funções simples e puras
- Fácil de testar e debugar

### 2. **Configuração Centralizada**
- `config.py` = fonte única da verdade
- Fácil customização sem editar código

### 3. **Error Handling**
- Try/except em pontos críticos
- Mensagens de erro amigáveis
- Continua executando mesmo com erro

### 4. **Logging**
- Print estruturado com [tags]
- Fácil seguir execução
- Pronto para integrar logging.py no futuro

### 5. **Async/Threading**
- Voice.py usa threads (não bloqueia)
- Listener.py usa speech_recognition (nativo)
- Pronto para asyncio no futuro

---

## 🎯 Decisões de Arquitetura

### Por que separar "fast commands" de IA?
```
Tempo de resposta:
- Fast commands: ~50ms
- Com IA: 2-5s

Overhead:
- Fast commands: Nenhum
- Com IA: Rede + processamento + parse JSON
```

### Por que usar a API do Gemini em vez de IA local?
```
Vantagens:
- ✅ Respostas melhores que as de um modelo pequeno local
- ✅ Nada pesado para instalar ou manter aberto
- ✅ Uso gratuito
- ✅ A API responde no formato JSON pedido
- ❌ Requer internet e uma chave
- ❌ Limite de perguntas por dia
- ❌ O Google pode ler e usar o texto da conversa
```

---

## 📈 Escalabilidade Futura

```
Atual (v1)
├── Local
├── Pessoal
└── Protótipo

Próximo (v2)
├── Banco de dados
├── API HTTP
├── Interface web
└── Cloud sync

Futuro (v3)
├── Home automation
├── Mobile app
├── Múltiplos usuários
├── Enterprise
└── Open source community
```

---

## 🧪 Como Testar

### Teste Manual
```bash
python main.py
# Diga comandos e verifique resposta
```

### Teste de Componente
```python
# Testar listener sem Jarvis rodando
from core.listener import ouvir
texto = ouvir()
print(texto)
```

### Teste do Gemini
```python
# Testar conexão com o Gemini
from services.gemini_service import pensar
resultado = pensar("qual é 2+2?")
print(resultado)
```

---

## 🐛 Debugging

### Modo Verbose
Adicionar `print()` em pontos chave:

```python
def executar(resultado):
    print(f"DEBUG: resultado = {resultado}")
    # ...
```

### Ver Logs
Todos os prints vão para console com [tags]:
```
[Boot] Inicializando...
[Processando] Comando: abre spotify
[Info] Comando direto detectado.
[Shutdown] Encerrando aplicação
```

### Testar Offline
```python
# Simula uma resposta do Gemini
resultado = {
    "acao": "falar",
    "parametro": "",
    "resposta": "teste"
}
executar(resultado)
```

---

**Você agora entende a arquitetura completa do Jarvis! 🚀**
