# Quadra Search

O **Quadra Search** é um protótipo de marketplace de quadras esportivas para Lages/SC: um **“iFood de quadras”** para encontrar espaços, consultar horários e combinar uma partida. Jogadores pesquisam, reservam, dividem o valor com os amigos e avaliam as quadras; gestores divulgam, administram a agenda e acompanham o movimento das próprias quadras.

Projeto acadêmico desenvolvido em Python e Flet para o curso Técnico em Desenvolvimento de Sistemas do CEDUP Renato Ramos da Silva.

## Equipe

- Kevin
- Lucas
- Pablo

## Funcionalidades disponíveis

### Para jogadores

- Criar conta, entrar e manter o perfil em **Meu perfil**: foto enviada do aparelho, nome e WhatsApp, além de números de uso (partidas jogadas, rachas, quadras diferentes, avaliações, favoritas e quadra preferida).
- Explorar quadras com fotos, endereço, preço, modalidades e comodidades.
- Buscar por texto e filtrar por categoria, disponibilidade hoje, horário, comodidades e favoritas.
- Ordenar por preço, avaliação e disponibilidade.
- Ver detalhes, avaliações e endereço no Google Maps.
- Favoritar quadras e acessar “Jogue de novo” e “Reservar de novo”.
- Solicitar horário e informar de 2 a 22 participantes.
- Usar **cupons de desconto**: a quadra mostra os cupons ativos, os horários com desconto aparecem marcados (“-20%”) e o cupom já vem preenchido no pedido de reserva, com o preço final calculado antes de confirmar.
- **Rachar o valor** da reserva:
  - convidando outros jogadores pelo nome de usuário (eles recebem uma notificação no app); ou
  - enviando o link `/racha/<código>` pelo WhatsApp: quem abre o link faz login (se precisar) e entra no racha com um toque.
- **Pagar a própria parte do racha (simulado)** por Pix ou cartão de teste: cada pessoa paga o que falta dividido por quem ainda não pagou, o app mostra quanto já foi pago e emite um comprovante com código de transação. Nenhum valor real é cobrado.
- Acompanhar reservas, receber notificações, convidar amigos pelo WhatsApp e cancelar conforme as regras do app.
- **Avaliar a quadra com 1 a 5 estrelas** e um comentário opcional, direto na página da quadra:
  - só quem **já jogou** ali pode avaliar (reserva aceita e já terminada, como responsável ou como participante do racha);
  - cada jogador tem **uma avaliação por quadra**, que pode ser alterada depois;
  - quem ainda não jogou vê as estrelas bloqueadas, com o aviso de que a avaliação é liberada depois do jogo.

### Para gestores

- Criar conta, cadastrar quadras e editar apenas as próprias.
- Ver **somente as próprias quadras**: na lista de quadras e nos detalhes, as quadras de outros gestores ficam ocultas (só jogadores veem todas).
- Enviar até **6 fotos por quadra** direto do celular ou do computador (JPG, PNG, WebP ou GIF de até 5 MB), escolher a capa e remover fotos.
- Definir preço, categorias, comodidades, horários de abertura e fechamento e duração dos slots.
- Escolher aprovação manual ou confirmação automática das reservas.
- Aprovar ou recusar pedidos, ver próximos jogos e contatar jogadores pelo WhatsApp quando há telefone cadastrado.
- **Agenda da quadra** com visão em lista ou grade, para os próximos 7 dias ou a semana seguinte:
  - tocar em vários horários (ou em “Selecionar dia”) e usar a barra inferior para **bloquear** (manutenção ou uso próprio) ou **liberar** todos de uma vez;
  - liberar só parte de um bloqueio maior mantém o restante bloqueado;
  - bloquear uma faixa longa (ex.: das 18h às 22h) pelo formulário “Bloquear por faixa”;
  - horários com reserva ativa não podem ser bloqueados.
- **Dashboard e cupons**, com filtro por quadra e período (7, 15 ou 30 dias):
  - indicadores de valor recebido, valor a receber, faturamento, ocupação, ticket médio e descontos concedidos;
  - gráfico **“Quando você recebe”**, com o que já foi pago e o que as reservas confirmadas ainda vão render, dia a dia;
  - mapa de calor dos **horários mais usados** por dia da semana e hora;
  - lista dos **horários ociosos** (menos de 30% de ocupação) com o botão **“Liberar cupom”**: desconto de 5% a 50% para aquela faixa, validade de 3, 7 ou 14 dias e limite de usos opcional. Jogadores que favoritaram a quadra ou já reservaram nela são avisados, e o código pode ser divulgado pelo WhatsApp;
  - lista dos cupons criados, com usos, situação e opção de encerrar.
- Excluir uma quadra: ela some da busca, as reservas futuras são canceladas (com aviso aos jogadores) e o histórico é mantido.
- Pedidos pendentes que não forem respondidos até o horário do jogo expiram e o jogador é avisado.
- Receber notificações de solicitações, pagamentos de racha e avaliações.

### Regras de cancelamento e estorno

Quando uma reserva com racha é cancelada, recusada, expira ou a quadra é excluída, os pagamentos simulados são **estornados** (cada participante é avisado) e o uso do cupom é devolvido. Quem já pagou a sua parte não pode sair do racha, e ninguém entra num racha que já foi pago por completo.

### Dados de demonstração

Em um banco novo, o app cria seis quadras demonstrativas em bairros de Lages/SC, dois gestores e um jogador. Os acessos são:

| Perfil | Usuário | Senha |
| --- | --- | --- |
| Gestor das quadras Arena Coral, Quadra Centro e Complexo Universitário | `gestor` | `gestor1` |
| Gestor das quadras Estação Esportiva Conta Dinheiro, Arena Santa Helena e Espaço Sagrado | `gestor2` | `gestor2` |
| Jogador | `jogador` | `jogador1` |

Essas credenciais são simples e servem **somente para demonstração local** (por isso não seguem o mínimo de 8 caracteres exigido no cadastro). As senhas são armazenadas com salt e PBKDF2-HMAC-SHA256 no banco. Os dados de exemplo só preenchem a tabela de quadras quando ela está vazia; um banco existente com quadras mantém seus dados e pode não receber o conjunto demonstrativo completo.

Para testar o racha e o pagamento, crie uma segunda conta de jogador pela tela **Criar conta de jogador**.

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

Outras variáveis opcionais:

| Variável | Para que serve | Padrão |
| --- | --- | --- |
| `QUADRA_DB_PATH` | Arquivo do banco SQLite | `quadras.db` na pasta do projeto |
| `QUADRA_UPLOADS_DIR` | Pasta onde as fotos enviadas são gravadas | `assets/uploads` |
| `QUADRA_URL_PUBLICA` | Endereço público do app, usado nos links de racha enviados pelo WhatsApp | o endereço aberto no navegador ou `http://localhost:8550` |

## Testes automatizados

Com o ambiente ativado e as dependências instaladas, execute na raiz:

```bash
pytest -q
```

Os testes usam um banco temporário via `tmp_path`; não precisam tocar no banco local `quadras.db`. Eles cobrem reservas, confirmação automática, bloqueios, racha, pagamento simulado e estorno, cupons, dashboard, fotos, perfil, as regras de avaliação por estrelas e o filtro que mostra a cada gestor só as próprias quadras.

## Estrutura do projeto

```text
.
├── main.py                  # inicialização do Flet e callbacks de rota
├── contexto.py              # sessão, navegação e ações compartilhadas
├── rotas.py                 # controle de rotas e montagem das telas
├── database.py              # SQLite, migrações e regras de negócio
├── armazenamento.py         # validação e gravação das fotos enviadas
├── assets/uploads/          # fotos enviadas pelo app (servidas em /uploads/...)
├── ui/
│   ├── tema.py              # paleta, medidas e ícones compartilhados
│   ├── componentes.py       # componentes reutilizados (cartões, estrelas, formatadores)
│   └── galeria_fotos.py     # seletor de fotos com miniaturas e capa
├── telas/
│   ├── login.py             # entrada e criação de conta
│   ├── home.py              # busca, filtros e vitrines de quadras
│   ├── detalhes.py          # quadra: horários, cupons, sobre e avaliações
│   ├── minhas_reservas.py   # reservas do jogador e diálogo de avaliação
│   ├── racha.py             # racha, convites e pagamento simulado
│   ├── perfil.py            # Meu perfil do jogador
│   ├── notificacoes.py      # central de notificações
│   ├── gestor.py            # painel do gestor
│   ├── agenda.py            # agenda com seleção e bloqueio de horários
│   ├── dashboard.py         # dashboard do gestor e cupons
│   ├── formulario_quadra.py # formulário comum de cadastro e edição de quadra
│   ├── cadastro_quadra.py
│   └── editar_quadra.py
├── tests/                   # testes automatizados do banco e das regras
├── requirements.txt         # dependências do app (flet, tzdata)
├── requirements-dev.txt     # dependências de desenvolvimento (pytest)
├── README.md
└── ROTEIRO_DEMO.md          # apresentação guiada de cinco minutos
```

## Decisões de projeto

- **SQLite:** é leve, não exige servidor e facilita instalar, desenvolver e demonstrar o protótipo. O arquivo local não sincroniza dados entre máquinas.
- **Aprovação do gestor:** a quadra define se cada pedido aguarda aprovação ou se é confirmado automaticamente; isso deixa o controle do espaço com seu responsável.
- **Pagamento simulado:** o protótipo não cobra online nem coleta dados de cartão. O pagamento do racha imita o fluxo real (Pix ou cartão de teste, comprovante, estorno), mas grava apenas um registro na tabela `pagamentos_racha` com um código `SIM-...`.
- **Tabela `pagamentos`:** guarda o vínculo único da reserva com valor, moeda, estado e campos para método/provedor/referência. É criada como `aguardando_integracao` quando o gestor aprova o pedido manualmente e passa a `pago` quando o racha é quitado; é uma base para conectar um provedor de pagamento de verdade no futuro.
- **Fotos no próprio app:** as imagens enviadas são validadas pelo conteúdo do arquivo (não só pela extensão), gravadas em `assets/uploads` com nome aleatório e servidas pelo Flet; o banco guarda apenas o caminho público.
- **Gestor vê só as próprias quadras:** a busca e os detalhes filtram pelo dono da quadra, para que um gestor não acompanhe preços, agenda e avaliações dos concorrentes. Jogadores continuam vendo todas.

- **Uma avaliação por jogador em cada quadra:** evita que quem joga muitas vezes pese mais na média. Avaliar de novo apenas altera a nota; o gestor é avisado só na primeira avaliação.
- **Cupons por faixa de horário:** o desconto vale só para a quadra e a faixa escolhidas, para encher horários ociosos sem baixar o preço dos horários disputados.
- **Gráficos sem biblioteca externa:** o dashboard monta barras e o mapa de calor com componentes do próprio Flet, com os valores escritos e dicas ao tocar em cada barra ou célula.

## Modelo de dados

```mermaid
erDiagram
    USUARIOS {
        INTEGER id PK
        TEXT usuario UK
        TEXT nome_exibicao
        TEXT telefone
        TEXT foto_url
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
    FOTOS_QUADRA {
        INTEGER id PK
        INTEGER quadra_id FK
        TEXT url
        INTEGER ordem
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
        TEXT codigo_racha UK
        TEXT cupom_codigo
        REAL desconto
        TEXT criada_em
    }
    RACHA_PARTICIPANTES {
        INTEGER reserva_id PK, FK
        INTEGER usuario_id PK, FK
        TEXT status
        TEXT criado_em
    }
    PAGAMENTOS_RACHA {
        INTEGER reserva_id PK, FK
        INTEGER usuario_id PK, FK
        REAL valor
        TEXT metodo
        TEXT status
        TEXT transacao
        TEXT pago_em
    }
    CUPONS {
        INTEGER id PK
        INTEGER owner_id FK
        INTEGER quadra_id FK
        TEXT codigo UK
        INTEGER percentual
        TEXT hora_inicio
        TEXT hora_fim
        TEXT valido_ate
        INTEGER limite_usos
        INTEGER usos
        INTEGER ativo
        TEXT criado_em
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
    QUADRAS ||--o{ FOTOS_QUADRA : exibe
    QUADRAS ||--o{ HORARIOS : possui
    QUADRAS ||--o{ RESERVAS : recebe
    USUARIOS ||--o{ RESERVAS : solicita
    RESERVAS ||--o{ RACHA_PARTICIPANTES : divide
    USUARIOS ||--o{ RACHA_PARTICIPANTES : participa
    RESERVAS ||--o{ PAGAMENTOS_RACHA : recebe
    USUARIOS ||--o{ PAGAMENTOS_RACHA : paga
    QUADRAS ||--o{ CUPONS : oferece
    USUARIOS ||--o{ CUPONS : cria
    RESERVAS ||--o{ AVALIACOES : origina
    QUADRAS ||--o{ AVALIACOES : acumula
    USUARIOS ||--o{ AVALIACOES : escreve
    USUARIOS ||--o{ FAVORITOS : marca
    QUADRAS ||--o{ FAVORITOS : recebe
    QUADRAS ||--o{ BLOQUEIOS : possui
    USUARIOS ||--o{ BLOQUEIOS : cria
    USUARIOS ||--o{ NOTIFICACOES : recebe
    RESERVAS ||--o| PAGAMENTOS : prepara
```

Regras garantidas pelo banco: um mesmo horário não pode ter duas reservas ativas, o código do racha é único, cada jogador tem no máximo uma avaliação por quadra (`quadra_id`, `jogador_id`), notas vão de 1 a 5 e cupons de 5% a 50%.

## Limitações atuais

- O banco é um arquivo SQLite local. O app não publica nem sincroniza um marketplace entre dispositivos.
- A grade é renovada para os próximos 14 dias e o horário de funcionamento se repete diariamente; não há configuração por dia da semana, feriados ou recorrência especial.
- O funcionamento termina no máximo à meia-noite (opção "24:00", gravada como `00:00`); horários que atravessam a madrugada (ex.: 20:00–02:00) não são aceitos.
- Os horários dos últimos 30 dias ficam guardados para calcular a taxa de ocupação; os mais antigos são apagados.
- O pagamento do racha é **apenas uma simulação**: não há integração com banco, Pix real, cartão, confirmação externa nem reembolso de verdade.
- O valor “recebido” do dashboard soma só os pagamentos simulados de racha; reservas pagas diretamente no local entram como “a receber”.
- Cada cupom vale para uma quadra e uma faixa de horário; não há cupons gerais, por dia da semana ou por jogador.
- Avaliações só são liberadas depois de uma reserva aceita e concluída. Os dados demonstrativos não incluem partidas já jogadas para avaliar.
- As fotos enviadas ficam no disco do computador que roda o app; as quadras de demonstração usam fotos de URLs públicas (Unsplash) e precisam de internet para carregar.
- Os links de racha só abrem para outras pessoas se o app estiver publicado num endereço acessível (configurado em `QUADRA_URL_PUBLICA`).
- As credenciais de demonstração são públicas e inadequadas para uso real.

Para uma implantação pública, será necessário um banco central, armazenamento de arquivos em nuvem, autenticação e gestão de segredos apropriadas ao ambiente, serviço de hospedagem e integração de pagamento com tratamento de falhas e reembolsos.
