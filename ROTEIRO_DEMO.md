# Roteiro de demonstração — Quadra Search

**Duração:** aproximadamente 5 minutos  
**Objetivo:** demonstrar a busca e reserva como jogador, a aprovação pelo gestor, a notificação e avaliação, e o painel do gestor.

## Antes de começar

1. Inicie o app e confirme que as seis quadras de demonstração foram carregadas.
2. Use a quadra **Arena Coral**, administrada pela conta `gestor`, para o fluxo de aprovação manual.
3. Para a etapa de avaliação, prepare com antecedência uma reserva **aceita e já concluída** da conta `jogador` na quadra escolhida. Uma base nova não inclui reservas históricas, e o botão **Avaliar** só aparece depois que uma reserva aceita termina. Essa preparação não pode ser feita durante os cinco minutos: uma reserva recém-criada para um horário futuro ainda não pode ser avaliada.
4. Tenha à mão as contas:

| Momento | Perfil | Usuário | Senha |
| --- | --- | --- | --- |
| Busca, reserva, notificação e avaliação | Jogador | `jogador` | `jogador1` |
| Aprovação e painel | Gestor da Arena Coral | `gestor` | `gestor1` |

As senhas são apenas para demonstração local. Para trocar de perfil, use **Sair** na barra superior e entre com a outra conta.

## Apresentação em cinco minutos

### 0:00–0:45 — Entrar como jogador e encontrar uma quadra

**Conta:** `jogador` / `jogador1`  
**Telas:** Login → Explorar quadras (Home)

1. Entre como jogador.
2. Na Home, pesquise ou filtre por uma modalidade. Mostre filtros de disponibilidade, horário e comodidades, e ordenação.
3. Abra o cartão da **Arena Coral**.

**Diga:** “O jogador consegue comparar quadras locais por modalidade, preço, comodidades e disponibilidade antes de abrir os detalhes.”

### 0:45–1:35 — Solicitar uma reserva

**Conta:** `jogador` / `jogador1`  
**Tela:** Detalhes da Arena Coral

1. Escolha um dia futuro e um horário livre.
2. Clique em reservar, informe a quantidade de jogadores e mostre o valor por pessoa.
3. Confirme a solicitação. Como a Arena Coral usa aprovação manual, a reserva fica pendente.

**Diga:** “A solicitação bloqueia aquele horário enquanto aguarda o gestor. O valor por pessoa é uma estimativa para organizar o racha; o pagamento ainda é combinado com o local.”

### 1:35–2:25 — Aprovar pelo gestor

**Conta:** sair do jogador; entrar como `gestor` / `gestor1`  
**Telas:** Painel do gestor → diálogo de solicitação

1. Abra o painel do gestor. A solicitação pendente da Arena Coral aparece para revisão.
2. Confira quadra, horário, jogador e valor.
3. Clique em **Aceitar**.

**Diga:** “Cada gestor administra as próprias quadras. Ele pode revisar e aceitar ou recusar um pedido; essa aprovação também confirma a reserva no fluxo manual.”

### 2:25–3:10 — Conferir a notificação do jogador

**Conta:** sair do gestor; entrar como `jogador` / `jogador1`  
**Telas:** Home → Notificações → Minhas reservas

1. Abra **Notificações** pela barra superior e mostre a confirmação recebida.
2. Abra **Minhas reservas** para ver o horário confirmado e o resumo do racha.

**Diga:** “A mudança de status é registrada e o jogador encontra a confirmação nas notificações e na própria lista de reservas.”

### 3:10–4:00 — Avaliar uma partida concluída

**Conta:** `jogador` / `jogador1`  
**Tela:** Minhas reservas

1. Localize a reserva histórica aceita e concluída preparada antes da apresentação.
2. Clique em **Avaliar**, escolha as estrelas e envie um comentário curto.

**Diga:** “A avaliação fica vinculada à reserva concluída do próprio jogador. Ela atualiza a nota da quadra e notifica o gestor.”

> Se não houver uma reserva histórica elegível, mostre a lista de reservas e explique que a avaliação será liberada quando uma reserva aceita terminar. Não tente avaliar a reserva recém-criada para um horário futuro.

### 4:00–5:00 — Mostrar o painel e o retorno da avaliação

**Conta:** sair do jogador; entrar como `gestor` / `gestor1`  
**Telas:** Painel do gestor → Notificações

1. No painel, mostre o resumo de reservas, faturamento estimado, ocupação, horário mais procurado e próximos jogos.
2. Abra as notificações e mostre o aviso da nova avaliação.

**Diga:** “O gestor acompanha a operação em um único painel: atividade, próximos jogos e avisos recebidos. Assim, o protótipo demonstra os dois lados do marketplace.”

## Perguntas prováveis da banca

**1. Como as senhas são protegidas?**  
Não são armazenadas em texto puro. O banco guarda salt e hash PBKDF2-HMAC-SHA256; a verificação usa comparação segura. As contas simples publicadas são exclusivas para demonstração.

**2. O que acontece se duas pessoas tentarem reservar o mesmo horário?**  
A operação de reserva é transacional: o horário é marcado como ocupado antes da criação da reserva, e um índice único impede duas reservas ativas para a mesma quadra, data e hora. Só uma solicitação vence.

**3. O app processa pagamentos?**  
Não. O jogador vê valores informativos e combina o pagamento diretamente com o local. A tabela `pagamentos` já relaciona uma reserva ao valor, status e campos de integração; ela não processa cobranças.

**4. O sistema está pronto para muitos usuários ou várias unidades?**  
Ainda não. O SQLite local atende ao protótipo e à demonstração em uma máquina. Para uso simultâneo entre dispositivos, o próximo passo é um serviço hospedado com banco central, como PostgreSQL, além de monitoramento e gestão de credenciais.

**5. Quais são os próximos passos?**  
Conectar um provedor de pagamento, oferecer horários por dia da semana, publicar o serviço com banco central e melhorar as notificações para uso em produção.
