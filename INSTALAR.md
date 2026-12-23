# 🚀 Guia de Instalação - Jarvis em Português

## O Que Você Precisa Instalar

### 1️⃣ CHAVE DA API DO CLAUDE

**O que é?** O Claude é a IA que responde quando a fala não é um comando rápido. Ele roda na internet, e o uso da API é pago.

1. Entre em https://platform.claude.com/ e crie uma conta. Ela é separada da conta do claude.ai.
2. Coloque créditos em https://platform.claude.com/spending/billing (mínimo de US$ 5). Se você assina o Max, Ultra ou Team, o plano inclui créditos mensais de API, que você ativa no claude.ai em **Settings > Billing**. Os planos Free e Pro não incluem.
3. Crie uma chave em https://platform.claude.com/keys/api-keys e copie.
4. No menu Iniciar do Windows, procure **"Editar as variáveis de ambiente para sua conta"**. Em "Variáveis de usuário", clique em **Novo**:
   - Nome: `ANTHROPIC_API_KEY`
   - Valor: a chave copiada
5. Feche e abra de novo o terminal.

A chave dá acesso aos seus créditos: não mande para ninguém, nem coloque no código. Também funciona no arquivo `.env`, mas, se a pasta do projeto estiver no OneDrive, o arquivo vai junto para a nuvem.

Se você usa a ferramenta [`ant`](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart) da Anthropic, pode rodar `ant auth login` em vez de criar uma chave.

#### Quanto custa

Estimativa para uma pergunta com o histórico da conversa cheio (cerca de 1.500 tokens de entrada e 250 de saída). Os comandos rápidos não custam nada.

| Modelo (`MODEL_NAME` em `config.py`) | Preço por milhão de tokens (entrada / saída) | Por pergunta | Com US$ 5 |
|---|---|---|---|
| `claude-opus-5-6` (padrão, o mais capaz) | US$ 4 / US$ 20 | ~US$ 0,011 | ~450 perguntas |
| `claude-sonnet-5-6` | US$ 2 / US$ 10 | ~US$ 0,0055 | ~900 perguntas |
| `claude-haiku-5-5` (o mais barato) | US$ 0,10 / US$ 0,50 | ~US$ 0,0003 | ~18.000 perguntas |

Preços de dezembro de 2026. Confira os atuais em https://platform.claude.com/docs/en/about-claude/pricing.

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
- [ ] `ANTHROPIC_API_KEY` configurada?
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
├── anthropic (Comunica com o Claude)
├── psutil (Info do sistema)
├── keyboard (Controla teclado)
├── pyautogui (Controla mouse)
└── Claude (IA, pela internet)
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
| "Falta configurar a chave" | Crie a variável `ANTHROPIC_API_KEY` (passo 1) e abra o terminal de novo |
| "Os créditos acabaram" | Adicione créditos em https://platform.claude.com/spending/billing |
| "Não consegui conectar ao Claude" | Verifique a internet |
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
- **services/** - Integrações (Claude, apps)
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
