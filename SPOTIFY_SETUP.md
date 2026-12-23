# 🎵 Configuração do Spotify - Integração Profissional

## Você não precisa configurar nada

O Jarvis controla o aplicativo do Spotify instalado no Windows, sem credenciais e sem custo. Basta estar com o login feito no aplicativo.

| Você diz | O que acontece |
|----------|----------------|
| "colocar música no Spotify" | Continua a última música |
| "tocar metallica no Spotify" | Procura no aplicativo e toca o primeiro resultado |
| "pausar o Spotify", "próxima música no Spotify" | Pausa ou troca de música |
| "o que está tocando no Spotify" | Diz o nome da música |
| "tocar minhas curtidas no Spotify", "tocar playlist treino no Spotify" | Abre a página; o play é com você |

Para tocar uma música pelo nome, o Jarvis traz o Spotify para a frente e digita na busca dele. Espere terminar antes de usar o teclado.

## Conexão pela API (opcional, exige Premium)

Com a API do Spotify, o Jarvis também controla a fila e o volume do Spotify e toca playlists direto. Desde março de 2026, [o Spotify só libera a API para quem tem conta Premium](https://developer.spotify.com/blog/2026-02-06-update-on-developer-access-and-platform-security). O resto deste guia é só para esse caso.

## 🚀 Passo a Passo

### 1. Criar App no Spotify Developer

1. Acesse: https://developer.spotify.com/dashboard
2. Faça login com sua conta Spotify
3. Clique em **"Create App"** ou **"Crear una aplicación"**
4. Preencha os dados:
   - **App name**: `Jarvis AI Assistant`
   - **App description**: `Assistente de voz com controle do Spotify`
   - **What are you building?**: Selecione qualquer opção
   - **Redirect URI**: `http://127.0.0.1:8888/callback`
   - **Website**: (deixe em branco)
5. Marque a caixa de termos e clique em **"Save"**

### 2. Obter Credenciais

1. Na página do seu app, clique em **"Settings"**
2. Copie as seguintes informações:
   - **Client ID**
   - **Client Secret** (clique em "Show client secret")

### 3. Configurar Arquivo .env

1. Abra o arquivo `.env` na pasta do projeto
2. Substitua os valores:

```env
# Antes:
SPOTIFY_CLIENT_ID=seu_client_id_aqui
SPOTIFY_CLIENT_SECRET=seu_client_secret_aqui

# Depois (exemplo):
SPOTIFY_CLIENT_ID=abc123def456ghi789
SPOTIFY_CLIENT_SECRET=xyz987uvw654rst321
```

### 4. Instalar Dependências

```bash
# Ative o ambiente virtual
venv\Scripts\activate

# Instale as novas dependências
pip install spotipy python-dotenv
```

### 5. Autenticação Inicial (Uma Única Vez)

Execute este comando no terminal:

```bash
python -c "from services.spotify_service import get_spotify_service; get_spotify_service()"
```

**O que vai acontecer:**
1. O terminal mostrará uma URL
2. Copie e cole no navegador
3. Faça login no Spotify (se necessário)
4. Autorize o aplicativo
5. Você será redirecionado para `http://127.0.0.1:8888/callback?code=...`
6. Copie toda a URL e cole no terminal
7. Pressione Enter

**Pronto!** O token será salvo em `.spotify_cache` e reutilizado automaticamente.

## 🎤 Comandos de Voz Disponíveis

### Tocar Músicas
```
"spotify tocar música crônicas de um babaca"
"spotify tocar quarta cadeira"
"spotify colocar música angra"
```

### Controles de Reprodução
```
"spotify pausar"
"spotify retomar"
"spotify próxima música"
"spotify música anterior"
```

### Volume
```
"spotify volume 50"
"spotify volume 80"
```

### Fila
```
"spotify adicionar à fila next track"
"spotify colocar na fila metallica"
```

### Informações
```
"spotify música atual"
"spotify o que está tocando"
```

## 🔧 Solução de Problemas

### Erro: "Nenhuma música encontrada"
- Tente usar nomes mais específicos
- Use nome do artista + música (ex: "matuê máquina do tempo")

### Erro: "No active device found"
- Abra o aplicativo do Spotify no computador
- Comece a reproduzir algo manualmente primeiro

### Erro: "403" ou "Permissão negada"
A API só funciona com conta Premium. Apague as linhas `SPOTIFY_` do `.env` para o Jarvis voltar a controlar o aplicativo direto.

### Token expirado
- O token é renovado automaticamente
- Se persistir, delete o arquivo `.spotify_cache` e reautentique

## 📁 Arquivos Criados

- `.env` - Credenciais (NÃO compartilhe!)
- `.spotify_cache` - Token cache (automático)
- `services/spotify_service.py` - Serviço atualizado
- `SPOTIFY_SETUP.md` - Este guia

## 🔒 Segurança

- **NUNCA** compartilhe seu arquivo `.env`
- As credenciais ficam salvas localmente
- O token é armazenado em `.spotify_cache`
- O Jarvis só tem acesso às permissões que você autorizou

## 🎯 Próximos Passos

Agora que o Spotify está configurado, você pode:

1. **Testar os comandos** - Use os exemplos acima
2. **Personalizar** - Edite `core/brain.py` para adicionar mais comandos
3. **Integrar com IA** - O Gemini também pode controlar o Spotify
4. **Criar playlists** - Use a fila para organizar músicas

## 💡 Dicas

- Músicas em português funcionam melhor com nomes completos
- Para artistas internacionais, use o nome em inglês
- O volume vai de 0 a 100
- Você pode pedir para "adicionar à fila" sem pausar a música atual

---

**Dúvidas?** Consulte a documentação oficial do [Spotipy](https://spotipy.readthedocs.io/) ou do [Spotify Web API](https://developer.spotify.com/documentation/web-api/).

**Aproveite sua experiência musical com o Jarvis! 🎵**