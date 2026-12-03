# Quadra Search

O **Quadra Search** é um protótipo de marketplace de quadras esportivas para Lages/SC: um **“iFood de quadras”** para encontrar espaços, consultar horários e combinar uma partida. Jogadores pesquisam e solicitam reservas; gestores divulgam e administram as próprias quadras.

Projeto acadêmico desenvolvido em Python e Flet para o curso Técnico em Desenvolvimento de Sistemas do CEDUP Renato Ramos da Silva.

## Equipe

- Kevin
- Lucas
- Pablo

## Funcionalidades disponíveis

### Para jogadores

- Criar conta, entrar e manter perfil com nome e telefone opcionais.
- Explorar quadras com foto, endereço, preço, modalidades e comodidades.
- Buscar por texto e filtrar por categoria, disponibilidade hoje, horário, comodidades e favoritas.
- Ordenar por preço, avaliação e disponibilidade.
- Ver detalhes, avaliações e endereço no Google Maps.
- Favoritar quadras e acessar “Jogue de novo” e “Reservar de novo”.
- Solicitar horário e informar de 2 a 22 participantes; o valor por pessoa é apenas uma divisão informativa.
- Acompanhar reservas, receber notificações, convidar amigos pelo WhatsApp e cancelar conforme as regras do app.
- Avaliar uma reserva aceita depois que o horário terminar.

### Para gestores

- Criar conta, cadastrar quadras e editar apenas as próprias.
- Definir preço, categorias, comodidades, horários de abertura e fechamento e duração dos slots.
- Escolher aprovação manual ou confirmação automática das reservas.
- Aprovar ou recusar pedidos, ver próximos jogos e resumo de reservas, faturamento estimado, ocupação e horários procurados.
- Contatar jogadores pelo WhatsApp quando há telefone cadastrado.
- Bloquear e desbloquear faixas de horário para manutenção ou uso próprio; bloqueios não são aceitos se houver reservas ativas no período.
- Excluir uma quadra: ela some da busca, as reservas futuras são canceladas (com aviso aos jogadores) e o histórico é mantido.
- Pedidos pendentes que não forem respondidos até o horário do jogo expiram e o jogador é avisado.
- Receber notificações de solicitações e avaliações.

### Dados de demonstração

Em um banco novo, o app cria seis quadras demonstrativas em bairros de Lages/SC, dois gestores e um jogador. Os acessos são:

| Perfil | Usuário | Senha |
| --- | --- | --- |
| Gestor das quadras Arena Coral, Quadra Centro e Complexo Universitário | `gestor` | `gestor1` |
| Gestor das quadras Estação Esportiva Conta Dinheiro, Arena Santa Helena e Espaço Sagrado | `gestor2` | `gestor2` |
| Jogador | `jogador` | `jogador1` |

Essas credenciais são simples e servem **somente para demonstração local** (por isso não seguem o mínimo de 8 caracteres exigido no cadastro). As senhas são armazenadas com salt e PBKDF2-HMAC-SHA256 no banco. Os dados de exemplo só preenchem a tabela de quadras quando ela está vazia; um banco existente com quadras mantém seus dados e pode não receber o conjunto demonstrativo completo.

## Instalação e execução

Requisitos: Python 3.10 ou superior e `pip`.

Na pasta do projeto, crie e ative um ambiente virtual:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

No macOS/Linux, ative com `source .venv/bin/activate`. Instale as dependências e inicie o app:

```bash
python -m pip install -r requirements-dev.txt
python main.py
```

`requirements.txt` traz o que o app precisa para rodar (Flet e `tzdata`, a base de fusos horários que o Windows não inclui); `requirements-dev.txt` acrescenta o `pytest`.

Por padrão, o SQLite é criado como `quadras.db` na pasta do projeto. Para apontar o app a outro arquivo (por exemplo, para iniciar uma demonstração limpa sem mexer no banco padrão), configure `QUADRA_DB_PATH` antes de iniciar:

```powershell
$env:QUADRA_DB_PATH = "$PWD\quadras-demo.db"
python main.py
```

macOS/Linux:

```bash
export QUADRA_DB_PATH="$PWD/quadras-demo.db"
python main.py
```

## Testes automatizados

Com o ambiente ativado e as dependências instaladas, execute na raiz:

```bash
pytest -q
```

Os testes usam um banco temporário via `tmp_path`; não precisam tocar no banco local `quadras.db`. A variável `QUADRA_DB_PATH` permite também configurar o caminho do banco do app.

## Estrutura do projeto

```text
.
├── main.py                  # inicialização do Flet e callbacks de rota
├── contexto.py              # sessão, navegação e ações compartilhadas
├── rotas.py                 # controle de rotas e montagem das telas
├── database.py              # SQLite, migrações e regras de negócio
├── ui/
│   ├── tema.py              # paleta, medidas e ícones compartilhados
│   └── componentes.py       # componentes e formatadores reutilizados
├── telas/                   # login, home, quadra, agenda e demais telas
│   └── formulario_quadra.py # formulário comum de cadastro e edição de quadra
├── tests/                   # testes automatizados do banco e reservas
├── requirements.txt         # dependências do app (flet, tzdata)
├── requirements-dev.txt     # dependências de desenvolvimento (pytest)
├── README.md
└── ROTEIRO_DEMO.md          # apresentação guiada de cinco minutos
```

## Decisões de projeto

- **SQLite:** é leve, não exige servidor e facilita instalar, desenvolver e demonstrar o protótipo. O arquivo local não sincroniza dados entre máquinas.
- **Aprovação do gestor:** a quadra define se cada pedido aguarda aprovação ou se é confirmado automaticamente; isso deixa o controle do espaço com seu responsável.
- **Pagamento não integrado:** o protótipo não cobra online nem coleta cartão. O valor da reserva e a divisão por participante são informativos, e o pagamento é combinado diretamente com o local.
- **Tabela `pagamentos`:** reserva o vínculo único da reserva com valor, moeda, estado e campos para método/provedor/referência. Hoje ela registra `aguardando_integracao` quando o gestor aprova manualmente; é uma base para conectar um provedor futuramente, não uma transação real.

## Modelo de dados

```mermaid
erDiagram
    USUARIOS {
        INTEGER id PK
        TEXT usuario UK
        TEXT nome_exibicao
        TEXT telefone
        TEXT salt
        TEXT senha_hash
        TEXT tipo
    }
    QUADRAS {
        INTEGER id PK
        TEXT nome
        REAL preco_hora
        INTEGER estrelas
        TEXT nota
        TEXT categorias
        TEXT endereco
        TEXT descricao
        INTEGER owner_id FK
        TEXT foto_url
        TEXT abertura
        TEXT fechamento
        INTEGER duracao_slot
        TEXT comodidades
        INTEGER confirmacao_automatica
        INTEGER ativa
    }
    HORARIOS {
        INTEGER id PK
        INTEGER quadra_id FK
        TEXT dia
        TEXT data
        TEXT hora
        INTEGER livre
    }
    RESERVAS {
        INTEGER id PK
        INTEGER quadra_id FK
        INTEGER jogador_id FK
        TEXT dia
        TEXT data
        TEXT hora
        TEXT status
        INTEGER duracao_minutos
        REAL valor_total
        INTEGER jogadores_previstos
        TEXT criada_em
    }
    AVALIACOES {
        INTEGER id PK
        INTEGER reserva_id FK
        INTEGER quadra_id FK
        INTEGER jogador_id FK
        INTEGER nota
        TEXT comentario
        TEXT criada_em
    }
    FAVORITOS {
        INTEGER usuario_id PK, FK
        INTEGER quadra_id PK, FK
    }
    BLOQUEIOS {
        INTEGER id PK
        INTEGER quadra_id FK
        INTEGER owner_id FK
        TEXT data
        TEXT hora_inicio
        TEXT hora_fim
        TEXT motivo
        TEXT criada_em
    }
    NOTIFICACOES {
        INTEGER id PK
        INTEGER usuario_id FK
        TEXT titulo
        TEXT mensagem
        TEXT rota
        TEXT criada_em
        TEXT lida_em
    }
    PAGAMENTOS {
        INTEGER id PK
        INTEGER reserva_id FK
        REAL valor
        TEXT moeda
        TEXT status
        TEXT metodo
        TEXT gateway
        TEXT referencia_gateway
        TEXT criado_em
    }

    USUARIOS ||--o{ QUADRAS : administra
    QUADRAS ||--o{ HORARIOS : possui
    QUADRAS ||--o{ RESERVAS : recebe
    USUARIOS ||--o{ RESERVAS : solicita
    RESERVAS ||--o| AVALIACOES : recebe
    QUADRAS ||--o{ AVALIACOES : acumula
    USUARIOS ||--o{ AVALIACOES : escreve
    USUARIOS ||--o{ FAVORITOS : marca
    QUADRAS ||--o{ FAVORITOS : recebe
    QUADRAS ||--o{ BLOQUEIOS : possui
    USUARIOS ||--o{ BLOQUEIOS : cria
    USUARIOS ||--o{ NOTIFICACOES : recebe
    RESERVAS ||--o| PAGAMENTOS : prepara
```

## Limitações atuais

- O banco é um arquivo SQLite local. O app não publica nem sincroniza um marketplace entre dispositivos.
- A grade é renovada para os próximos 14 dias e o horário de funcionamento se repete diariamente; não há configuração por dia da semana, feriados ou recorrência especial.
- O funcionamento termina no máximo à meia-noite (opção "24:00", gravada como `00:00`); horários que atravessam a madrugada (ex.: 20:00–02:00) não são aceitos.
- Os horários dos últimos 30 dias ficam guardados para calcular a taxa de ocupação; os mais antigos são apagados.
- Não existe integração de cobrança, confirmação de pagamento, reembolso nem cadastro de cartão.
- A divisão do valor por jogadores é somente informativa; cobrança e acerto entre participantes ficam por conta do local e do grupo.
- Avaliações só podem ser feitas pelo jogador da reserva, depois de uma reserva aceita e concluída. Os dados demonstrativos não incluem reservas concluídas para avaliar.
- Fotos dependem de URLs públicas externas (Unsplash) e de acesso à internet para carregarem.
- As credenciais de demonstração são públicas e inadequadas para uso real.

Para uma implantação pública, será necessário um banco central, autenticação e gestão de segredos apropriadas ao ambiente, serviço de hospedagem e integração de pagamento com tratamento de falhas e reembolsos.
