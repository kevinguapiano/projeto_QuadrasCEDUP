# Roteiro de demonstração — Quadra Search

**Duração:** aproximadamente 8 minutos (cada bloco tem um tempo sugerido; corte os blocos marcados como *opcional* se o tempo for menor).
**Objetivo:** mostrar os dois lados do marketplace: o jogador busca, reserva, racha o valor e avalia; o gestor aprova, organiza a agenda, acompanha o dashboard e libera cupons.

## Antes de começar

1. Inicie o app (`python main.py`), entre como `jogador` e confirme que as seis quadras de demonstração aparecem. (Um gestor vê só as quadras dele.)
2. Use a **Arena Coral** (conta `gestor`, aprovação manual) para o fluxo principal.
3. Crie uma segunda conta de jogador pela tela **Criar conta de jogador** (por exemplo, `amigo`), para entrar no racha e pagar a parte dele.
4. **Para a avaliação por estrelas**, prepare com antecedência uma reserva **aceita e já terminada** da conta `jogador` em alguma quadra. Só quem já jogou pode avaliar, e uma reserva criada durante a apresentação ainda não aconteceu.
5. **Para o dashboard ter números**, deixe algumas reservas aceitas e pelo menos um pagamento de racha feitos antes.
6. Tenha à mão as contas:

| Momento | Perfil | Usuário | Senha |
| --- | --- | --- | --- |
| Busca, reserva, racha e avaliação | Jogador | `jogador` | `jogador1` |
| Entrar no racha e pagar | Segundo jogador | o que vocês criaram | a que vocês definiram |
| Aprovação, agenda, dashboard e cupom | Gestor da Arena Coral | `gestor` | `gestor1` |

As senhas são apenas para demonstração local. Para trocar de perfil, use **Sair** na barra superior e entre com a outra conta.

## Apresentação

### 1. Buscar e reservar como jogador (1 min 30 s)

**Conta:** `jogador` / `jogador1`
**Telas:** Login → Explorar quadras → Detalhes da quadra

1. Na Home, pesquise ou filtre por modalidade, disponibilidade, horário e comodidades, e mostre a ordenação.
2. Abra a **Arena Coral**: fotos, comodidades, aba **Sobre** e aba **Avaliações**.
3. Na aba **Horários**, escolha um dia futuro e um horário livre. Se houver cupom ativo, mostre a faixa laranja e o “-X%” no horário.
4. Clique em reservar, informe a quantidade de jogadores e confirme. Como a Arena Coral usa aprovação manual, a reserva fica **pendente**.

**Diga:** “O jogador compara quadras por preço, comodidades, nota e disponibilidade. Ao pedir, o horário fica reservado para ele enquanto o gestor decide.”

### 2. Aprovar como gestor (45 s)

**Conta:** sair; entrar como `gestor` / `gestor1`
**Telas:** Painel do gestor → diálogo da solicitação

1. O pedido pendente aparece no painel. Confira quadra, horário, jogador e valor.
2. Clique em **Aceitar**.
3. *(Opcional)* Toque em **Ver minhas quadras** e mostre que aparecem só as três quadras desse gestor.

**Diga:** “Cada gestor só vê e administra as próprias quadras; as dos concorrentes ficam ocultas. Ele aceita ou recusa, e o jogador é avisado na hora.”

### 3. Rachar o valor e pagar a parte (2 min)

**Conta:** sair; entrar como `jogador` / `jogador1`
**Telas:** Notificações → Minhas reservas → Racha

1. Abra **Notificações** e mostre a confirmação da reserva.
2. Em **Minhas reservas**, toque em **Rachar valor**. Mostre as duas formas de chamar: convidar pelo nome de usuário (aviso dentro do app) ou mandar o link pelo WhatsApp.
3. Convide a segunda conta pelo nome de usuário.
4. Saia e entre com a segunda conta. Abra a notificação do convite, entre no racha e toque em **Pagar minha parte**.
5. Escolha Pix ou cartão de teste e confirme. Mostre o comprovante e a barra “Pago · falta”.

**Diga:** “Cada um paga o que falta dividido por quem ainda não pagou, então a conta sempre fecha. O pagamento é simulado: nenhum valor real é cobrado. Se a reserva for cancelada, todos recebem o estorno automaticamente.”

### 4. Avaliar a quadra com estrelas (1 min)

**Conta:** `jogador` / `jogador1`
**Tela:** Detalhes da quadra preparada → aba Avaliações

1. Abra a quadra da reserva já terminada que vocês prepararam.
2. Na aba **Avaliações**, toque nas estrelas, escreva um comentário curto e envie.
3. Abra uma quadra onde o jogador nunca jogou e mostre as estrelas bloqueadas.

**Diga:** “Só quem já jogou na quadra pode avaliar, e cada jogador tem uma avaliação por quadra, que pode ser alterada depois. Assim a nota é confiável.”

> Se não houver reserva terminada preparada, mostre só a quadra com as estrelas bloqueadas e explique que a avaliação é liberada depois da partida.

### 5. Organizar a agenda (1 min) — *opcional*

**Conta:** sair; entrar como `gestor` / `gestor1`
**Telas:** Painel do gestor → Agenda da quadra

1. Abra **Agenda** de uma quadra. Alterne entre lista e grade e entre “Próximos 7 dias” e “Semana seguinte”.
2. Toque em alguns horários livres e use a barra de baixo para **Bloquear** (manutenção ou uso próprio).
3. Selecione um dos horários bloqueados e toque em **Liberar**.

**Diga:** “O gestor bloqueia ou libera vários horários de uma vez. Horários com reserva não podem ser bloqueados.”

### 6. Dashboard e cupom para horários ociosos (1 min 30 s)

**Conta:** `gestor` / `gestor1`
**Telas:** Painel do gestor → Dashboard e cupons

1. Toque em **Dashboard e cupons**. Mostre os indicadores (recebido, a receber, faturamento, ocupação, ticket médio, descontos) e troque o período (7, 15 ou 30 dias).
2. Mostre o gráfico **Quando você recebe** e o mapa de calor dos **Horários mais usados**.
3. Em **Horários ociosos**, toque em **Liberar cupom**, escolha o desconto e a validade e crie o cupom.
4. Mostre o código gerado, quantos jogadores foram avisados e o botão **Divulgar no WhatsApp**.

**Diga:** “O gestor vê quando a quadra é mais usada e quando vai receber. Nos horários vazios, ele cria um cupom em dois toques, e os jogadores que conhecem a quadra são avisados.”

## Perguntas prováveis da banca

**1. Como as senhas são protegidas?**
Não são guardadas em texto puro. O banco guarda salt e hash PBKDF2-HMAC-SHA256, e a verificação usa comparação segura. As contas simples são exclusivas para demonstração.

**2. O que acontece se duas pessoas tentarem reservar o mesmo horário?**
A reserva é feita numa transação: o horário é marcado como ocupado antes de a reserva ser criada, e um índice único impede duas reservas ativas para a mesma quadra, data e hora. Só um pedido vence.

**3. O app processa pagamentos de verdade?**
Não. O pagamento do racha é uma simulação do fluxo real (Pix ou cartão de teste, comprovante e estorno), mas não cobra nada. A tabela `pagamentos` já está pronta para uma integração futura com um meio de pagamento.

**4. Por que só quem jogou pode avaliar?**
Para evitar notas falsas. O sistema confere se o jogador tem uma reserva aceita e já terminada na quadra (como responsável ou como participante do racha), e cada jogador tem uma única avaliação por quadra.

**5. O sistema está pronto para muitos usuários?**
Ainda não. O SQLite local atende ao protótipo em uma máquina. Para uso entre vários dispositivos, o próximo passo é publicar o app com um banco central, armazenamento de fotos em nuvem e gestão de credenciais.

**6. Quais são os próximos passos?**
Integrar um pagamento real, permitir horários por dia da semana e feriados, publicar o serviço com banco central e levar as notificações para fora do app.
