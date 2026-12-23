# 🎵 Conectar o Spotify

O Jarvis usa a API oficial do Spotify, então a música começa sem a tela do Spotify aparecer. Você precisa de:

- **conta Premium**, que [o Spotify exige para usar a API](https://developer.spotify.com/documentation/web-api/concepts/apps)
- o **aplicativo do Spotify** instalado neste computador e com a sua conta. É dele que sai o som. Se estiver fechado, o Jarvis abre minimizado

## Conectar (uma única vez)

1. Entre em https://developer.spotify.com/dashboard com a sua conta Premium e clique em **Create app**.
2. Preencha:
   - **App name:** `Jarvis`
   - **App description:** `Meu assistente`
   - **Redirect URI:** `http://127.0.0.1:8888/callback` e clique em **Add**, se o botão aparecer
   - Se ele perguntar qual API você vai usar, marque **Web API**
3. Aceite os termos e clique em **Save**.
4. Copie o **Client ID** que aparece na página do app. O *Client secret* não é usado: não copie nem mostre para ninguém.
5. No PowerShell, na pasta do projeto, rode o comando abaixo e cole o Client ID quando ele pedir:
   ```
   venv\Scripts\python.exe conectar_spotify.py
   ```
6. O navegador abre. Clique em **Aceitar** (ou *Agree*).

A autorização fica no arquivo `.spotify_cache` e o Client ID no `.env`, só neste computador. Os dois ficam fora do GitHub.

## O que dizer

| Você diz | O que acontece |
|----------|----------------|
| "tocar Metallica" | Toca o artista |
| "tocar Evidências" | Toca a música e segue pelo álbum |
| "colocar música no Spotify" | Continua a última música, ou toca as curtidas |
| "tocar minhas curtidas no Spotify" | Embaralha as curtidas |
| "tocar playlist treino no Spotify" | Procura nas suas playlists e depois no Spotify |
| "pausar o Spotify", "próxima música no Spotify" | Pausa ou troca de música |
| "volume do Spotify em 40" | Muda só o volume do Spotify |
| "adicionar na fila do Spotify a música Evidências" | Põe na fila |
| "o que está tocando no Spotify" | Diz o nome da música |

## Se algo der errado

| O Jarvis diz | O que fazer |
|--------------|-------------|
| "Ainda não está conectada" ou "A autorização venceu" | Rode `conectar_spotify.py` de novo |
| "Está aberto, mas não respondeu" | Abra o Spotify e confira se ele está com a sua conta |
| "O Spotify não permitiu" | Confira se a conta é Premium e é a mesma que criou o app |

Se o navegador mostrar **INVALID_CLIENT** ou **redirect_uri**, o Redirect URI cadastrado no painel está diferente de `http://127.0.0.1:8888/callback`. `localhost` não funciona.
