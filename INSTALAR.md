# 🚀 Guia de Instalação - Jarvis em Português

## O Que Você Precisa Instalar

### 1️⃣ CHAVE DO GEMINI (GRATUITA)

**O que é?** O Gemini, do Google, é a IA que responde quando a fala não é um comando rápido. Ele roda na internet e tem uso gratuito, para maiores de 18 anos.

1. Entre em https://aistudio.google.com/apikey com sua conta Google e aceite os termos.
2. Clique em **Create API key** e copie a chave. Não precisa cadastrar cartão. Sem ativar o faturamento, nada é cobrado.
3. No menu Iniciar do Windows, procure **"Editar as variáveis de ambiente para sua conta"**. Em "Variáveis de usuário", clique em **Novo**:
   - Nome: `GEMINI_API_KEY`
   - Valor: a chave copiada
4. Feche e abra de novo o terminal.

Não mande a chave para ninguém, nem coloque no código. Também funciona no arquivo `.env`, mas, se a pasta do projeto estiver no OneDrive, o arquivo vai junto para a nuvem.

**Limite gratuito:** o Google não publica um número fixo. Em outubro de 2026, usuários viram cerca de 500 perguntas por dia e 15 por minuto no `gemini-3.5-flash-lite`, o modelo configurado, e só 20 por dia no `gemini-3.8-flash`. Veja o seu em https://aistudio.google.com/rate-limit. Os comandos rápidos não contam.

**Privacidade:** no uso gratuito, o Google usa as conversas para melhorar os produtos dele, e revisores humanos podem ler. [Os termos](https://ai.google.dev/gemini-api/terms) pedem para não enviar informações pessoais ou confidenciais. Por isso, as notas do Obsidian e os comandos rápidos não são enviados. Para enviar também, mude `ENVIAR_DADOS_PESSOAIS` para `True` em `config.py`.

---

### 2️⃣ DEPENDÊNCIAS PYTHON (Já estão prontas!)

Execute este comando **UMA VEZ** (já fizemos para você):

```bash
# Vá para a pasta do projeto
cd c:\Users\joaoe\OneDrive\Área de Trabalho\programação\jarvis_projeto

# Ative o ambiente virtual
venv\Scripts\activate

# Instale tudo
pip install setuptools
pip install -r requirements.txt
```

**Se der erro**, tente:

```bash
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt --no-cache-dir
```

---

## Requisitos de Hardware

| Item | Mínimo | Recomendado |
|------|--------|-------------|
| **RAM** | 4 GB | 8 GB |
| **Disco** | 1 GB livre | 2 GB livres |
| **Internet** | Obrigatória | Obrigatória |
| **Processador** | Qualquer um | Atual |

---

## Checklist Antes de Rodar

- [ ] Python 3.10 ou mais novo?
- [ ] `GEMINI_API_KEY` configurada?
- [ ] venv ativado (`venv\Scripts\activate`)?
- [ ] Dependências instaladas (`pip install -r requirements.txt`)?
- [ ] Microfone do computador conectado?
- [ ] Volume do computador ligado?

---

## Como Rodar o Jarvis

```bash
cd c:\Users\joaoe\OneDrive\Área de Trabalho\programação\jarvis_projeto
venv\Scripts\activate
python main.py
```

---

## Arquitetura - O Que Está Instalado

```
Jarvis
├── Python 3.x (Linguagem de programação)
├── pyttsx3 (Fala - converte texto em voz)
├── SpeechRecognition (Ouve - converte voz em texto)
├── openwakeword (Detecta "hey jarvis" no computador)
├── customtkinter (Interface - tela bonita)
├── google-genai (Comunica com o Gemini)
├── psutil (Info do sistema)
├── keyboard (Controla teclado)
├── pyautogui (Controla mouse)
└── Gemini (IA, pela internet)
```

---

## Tamanho das Instalações

| Componente | Tamanho |
|-----------|---------|
| Python + venv | ~500 MB |
| Dependências | ~300 MB |
| **TOTAL** | **~800 MB** |

---

## Pronto! Agora...

### Teste Rápido

Diga "**hey jarvis**" (pronúncia em inglês) ou aperte **F9**, espere ele responder "Diga seu comando" e fale um destes:

```
"olá"
"abre spotify"
"qual é sua cor favorita?"
"encerrar"
```

### Se Algo Não Funcionar

| Problema | Solução |
|----------|---------|
| "Falta configurar a chave" | Crie a variável `GEMINI_API_KEY` (passo 1) e abra o terminal de novo |
| "Atingi o limite de uso" | Espere um minuto. Se continuar, o limite do dia acabou |
| "Não consegui conectar ao Gemini" | Verifique a internet |
| "Não entendi o que você disse" | Fale mais devagar e claro |
| Sem som | Verifique volume do Windows |
| Sem reconhecimento | Teste microfone nas configurações do Windows |
| ImportError | Reinstale: `pip install -r requirements.txt` |

---

## 📚 Arquivos Importantes

- **main.py** - Arquivo principal (execute este!)
- **config.py** - Configurações do Jarvis
- **requirements.txt** - Lista de dependências
- **core/** - Cérebro do Jarvis
- **services/** - Integrações (Gemini, apps)
- **ui/** - Interface gráfica

---

## 🎯 Próximos Passos

Quando tudo estiver funcionando:

1. Customize `config.py` (velocidade de voz, wake word, etc)
2. Adicione mais comandos em `core/brain.py`
3. Explore o arquivo `ROADMAP.md` para melhorias

---

## 💡 Dicas Importantes

- ✅ Se vir erro de distutils → instale `pip install setuptools`
- ✅ Se PyAudio falhar → tente `pip install pyaudio==0.2.14`
- ✅ ESC, fechar a janela ou Ctrl+C no terminal para parar o Jarvis
- ✅ Na primeira execução, fique conectado à internet: o modelo do "hey jarvis" é baixado (cerca de 9 MB)

---

## 📞 Resumo Rápido

```bash
cd c:\Users\joaoe\OneDrive\Área de Trabalho\programação\jarvis_projeto
venv\Scripts\activate
python main.py
```

**Pronto! Seu assistente de IA pessoal está rodando! 🎉**

---

**Dúvidas? Veja os outros arquivos:**
- **QUICK_START.md** - Início rápido
- **README.md** - Documentação completa
- **ARCHITECTURE.md** - Como funciona por dentro
- **ROADMAP.md** - Futuros recursos
