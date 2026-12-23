# Instalar o Jarvis

Você precisa de Windows, Python 3.10 ou mais novo, microfone, internet e cerca de 1 GB livre.

## 1. Baixar e instalar

No PowerShell:

```powershell
git clone https://github.com/JonN16/Jarvis-Ia.git
cd Jarvis-Ia
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Criar a chave do Gemini

O Gemini, do Google, responde quando a fala não é um comando rápido. O uso é gratuito, para maiores de 18 anos. Sem a chave, só os comandos rápidos funcionam.

1. Entre em https://aistudio.google.com/apikey com sua conta Google e aceite os termos.
2. Clique em **Create API key** e copie a chave. Não precisa cadastrar cartão. Sem ativar o faturamento, nada é cobrado.
3. No menu Iniciar do Windows, procure **"Editar as variáveis de ambiente para sua conta"**. Em "Variáveis de usuário", clique em **Novo**:
   - Nome: `GEMINI_API_KEY`
   - Valor: a chave copiada
4. Feche e abra de novo o PowerShell.

Não mande a chave para ninguém, nem coloque no código. Ela também funciona no arquivo `.env`, mas, se a pasta do projeto estiver no OneDrive, o arquivo vai junto para a nuvem.

**Limite gratuito:** o Google não publica um número fixo. Em outubro de 2026, usuários viram cerca de 500 perguntas por dia e 15 por minuto no `gemini-3.5-flash-lite`, o modelo configurado, e só 20 por dia no `gemini-3.8-flash`. Veja o seu em https://aistudio.google.com/rate-limit. Os comandos rápidos não contam.

**Privacidade:** no uso gratuito, o Google usa as conversas para melhorar os produtos dele, e revisores humanos podem ler. [Os termos](https://ai.google.dev/gemini-api/terms) pedem para não enviar informações pessoais ou confidenciais.

## 3. Abrir

Na pasta do projeto, rode uma vez:

```powershell
venv\Scripts\python.exe criar_atalhos.py
```

Agora procure **Jarvis** no menu Iniciar. Da próxima vez que você entrar no Windows, ele abre sozinho, escondido em um ícone perto do relógio. O PowerShell não é mais necessário.

Para fechar de verdade, diga "encerrar" ou clique no ícone com o botão direito e escolha **Encerrar**. Feche o Jarvis antes de atualizar os arquivos dele.

Na primeira vez, ele baixa o modelo do "hey jarvis" (cerca de 9 MB) e a voz (cerca de 63 MB). Até a voz chegar, ele fala com a do Windows.

Diga "**hey jarvis**", com pronúncia em inglês, ou aperte **F9**. Espere ele responder "Diga seu comando" e experimente "que horas são". O [README](../README.pt-BR.md) tem mais frases.

## 4. Conectar os extras

- [Spotify](SPOTIFY.md), com conta Premium
- [JúpiterWeb](JUPITER.md), da USP

## Se algo não funcionar

| Problema | O que fazer |
|----------|-------------|
| "Falta configurar a chave do Gemini" | Refaça o passo 2, saia do Windows e entre de novo |
| "Atingi o limite de uso" | Espere um minuto. Se continuar, o limite do dia acabou |
| "Não consegui conectar ao Gemini" | Verifique a internet |
| "Não entendi o que você disse" | Fale mais devagar e confira o microfone nas configurações do Windows |
| "hey jarvis" não ativa | Use F9, ou diminua `WAKE_WORD_SENSIBILIDADE` em `config.py` (por exemplo, 0.3) |
| "hey jarvis" ativa sozinho | Aumente `WAKE_WORD_SENSIBILIDADE` (por exemplo, 0.7) |
| Não acho o ícone | Clique na setinha **^** ao lado do relógio e arraste o ícone para fora |
| Outro erro | Clique no ícone com o botão direito e escolha **Ver o log**. A vez anterior fica em `logs\jarvis-anterior.log` |
| Sem som | Confira o volume do Windows |
| `ModuleNotFoundError` ou `ImportError` | Ative o venv e rode `pip install -r requirements.txt` de novo |
| Erro ao instalar | Rode `pip install --upgrade pip setuptools wheel` e tente de novo |
| Não acha um programa instalado há pouco | Rode `python -m services.app_scanner` e escolha 3 |
