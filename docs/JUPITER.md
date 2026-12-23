# Ligar o Jarvis ao JúpiterWeb

1. Com o Jarvis fechado, rode na pasta do projeto:

   ```bash
   venv\Scripts\python.exe -m pip install -r requirements.txt
   venv\Scripts\python.exe -m services.jupiter_service
   ```

2. Uma janela do Edge (ou do Chrome) abre no JúpiterWeb. Entre com seu número USP e sua senha.
3. A janela se minimiza, o Jarvis lê as telas e ela fecha sozinha. Leva até três minutos, e o PowerShell mostra cada etapa.

Depois é só falar: "quais minhas aulas amanhã?", "saiu nota nova?", "quais minhas notas", "quantos créditos faltam para formar?". Para ler de novo, diga "atualizar o Júpiter" e entre na janela que abrir.

## O que ele ainda não faz

- Subtrair os créditos: ele diz os exigidos e os que você já tem.
- Prazo de matrícula, requerimentos e a grade curricular em HTML.
- Conferir notas sozinho: sem guardar a senha, ele só lê quando você entra. O aviso de nota nova sai nessa hora.
- Saber de feriados e férias: ele repete a grade da semana.

## Privacidade

- Você digita a senha na página da USP. O Jarvis não a lê nem a guarda, e os cookies somem quando a janela fecha.
- Ele só abre telas de consulta: grade horária, evolução no curso, histórico, notas e calendário. Nelas, só aperta "Buscar" e o botão com o nome do seu curso. Não abre as telas de matrícula e não envia formulários.
- As aulas e as notas ficam em `%LOCALAPPDATA%\Jarvis\jupiter.json`, neste computador. As respostas não vão para o Gemini. Se você trocar `VOZ` por uma voz da Microsoft, o que o Jarvis fala, inclusive notas, vai para ela.
- O passo 1 também cria `diagnostico_jupiter.json` na mesma pasta: o formato das telas, com nomes, notas e números trocados por `xxx` e `9`. Ele serve para ensinar as outras telas ao Jarvis.
