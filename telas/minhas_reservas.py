"""Reservas do jogador: próximas partidas, histórico, cancelamento e avaliação."""

import asyncio
from datetime import datetime

import flet as ft

from database import (
    POLITICA_CANCELAMENTO_HORAS,
    agora_local,
    avaliar_reserva as avaliar_reserva_db,
    cancelar_reserva as cancelar_reserva_db,
    codigo_do_racha,
    inicio_horario,
    listar_rachas_jogador,
    listar_reservas_jogador,
)
from ui.componentes import (
    botao_principal,
    campo_formulario,
    estado_vazio,
    formatar_preco,
    link_whatsapp,
    numero_whatsapp,
    rotulo_dia,
    skeleton_cartao,
    tratar_erro,
)
from ui.tema import (
    AMBAR,
    AREA_TOQUE,
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    FUNDO,
    LARANJA,
    RAIO_CARTAO,
    RAIO_CHIP,
    RAIO_CONTROLE,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)


def _inicio(reserva):
    return inicio_horario(reserva["data"], reserva["hora"])


def abrir_dialogo_avaliacao(ctx, reserva):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    selecao_nota = {"valor": 0}
    campo_comentario = campo_formulario(
        "Comentário (opcional)", multiline=True, min_lines=3, max_lines=5
    )
    texto_nota = ft.Text("Escolha de 1 a 5 estrelas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)
    erro_avaliacao = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
    botoes_estrelas = []

    def selecionar_nota(valor):
        selecao_nota["valor"] = valor
        texto_nota.value = f"{valor} de 5 estrelas"
        for indice, botao in enumerate(botoes_estrelas, start=1):
            botao.icon_color = TEXTO if indice <= valor else TEXTO_SUAVE
        page.update()

    botoes_estrelas.extend(
        ft.IconButton(
            icon=ft.Icons.STAR,
            icon_color=TEXTO_SUAVE,
            icon_size=34,
            tooltip=f"{nota} estrela(s)",
            on_click=lambda e, nota=nota: selecionar_nota(nota),
            width=48,
            height=48,
        )
        for nota in range(1, 6)
    )

    async def enviar_avaliacao(e):
        if selecao_nota["valor"] == 0:
            erro_avaliacao.value = "Selecione uma nota antes de enviar."
            page.update()
            return
        botao_enviar.disabled = True
        progresso_avaliacao.visible = True
        page.update()
        try:
            sucesso = await asyncio.to_thread(
                avaliar_reserva_db,
                reserva["id"],
                sessao_usuario["id"],
                selecao_nota["valor"],
                campo_comentario.value or "",
            )
        except Exception as erro:
            sucesso, falha = False, erro
        else:
            falha = None
        if not sucesso:
            botao_enviar.disabled = False
            progresso_avaliacao.visible = False
            tratar_erro(
                ctx, falha or ValueError("Esta reserva não está mais disponível para avaliação."),
                "Não foi possível salvar sua avaliação. Tente novamente.", erro_avaliacao,
            )
            return
        ctx.fechar_dialogo()
        ctx.avisar("Avaliação enviada. Obrigado pelo comentário!")
        ctx.reconstruir_rota()

    progresso_avaliacao = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)
    botao_enviar = botao_principal("Enviar avaliação", enviar_avaliacao, ft.Icons.SEND, largura=190)
    ctx.abrir_dialogo(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Avaliar {reserva['quadra']}"),
            content=ft.Column(
                [
                    ft.Text("Como foi sua experiência?", color=TEXTO_SUAVE),
                    ft.Row(botoes_estrelas, alignment=ft.MainAxisAlignment.CENTER, spacing=ESPACAMENTO_1),
                    texto_nota,
                    campo_comentario,
                    erro_avaliacao,
                    progresso_avaliacao,
                ],
                tight=True,
                width=min(420, max(260, (page.width or 412) - 48)),
                spacing=ESPACAMENTO_2,
            ),
            actions=[
                ft.OutlinedButton("Cancelar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
                botao_enviar,
            ],
        )
    )

def construir_tela_minhas_reservas(ctx, reservas=None, rachas=None):
    """Sem `reservas`, mostra o carregamento e busca a lista atual no banco.

    A lista não fica em cache: assim, novas reservas e respostas do gestor sempre aparecem.
    """
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    navegar = ctx.navegar
    agora = agora_local()
    geracao = ctx.geracao_carregamento
    carregando = reservas is None
    reservas = reservas or []
    rachas = rachas or []

    proximas = []
    historico = []
    for reserva in reservas:
        inicio = _inicio(reserva)
        if reserva["status"] in ("pendente", "aceita") and inicio is not None and inicio > agora:
            proximas.append(reserva)
        else:
            historico.append(reserva)
    proximas.sort(key=lambda item: _inicio(item) or datetime.max.replace(tzinfo=agora.tzinfo))
    historico.sort(key=lambda item: _inicio(item) or datetime.min.replace(tzinfo=agora.tzinfo), reverse=True)

    def texto_contagem(reserva, instante=None):
        instante = instante or agora_local()
        inicio = _inicio(reserva)
        if inicio is None:
            return ""
        minutos = max(0, int((inicio - instante).total_seconds() // 60))
        horas, resto = divmod(minutos, 60)
        dias, horas = divmod(horas, 24)
        if dias:
            return f"começa em {dias}d {horas}h {resto:02d}min"
        if horas:
            return f"começa em {horas}h {resto:02d}min"
        return f"começa em {resto}min"

    def pedir_cancelamento(reserva):
        def confirmar(e):
            ctx.fechar_dialogo()
            try:
                sucesso, mensagem = cancelar_reserva_db(reserva["id"], sessao_usuario["id"])
            except Exception:
                sucesso, mensagem = False, "Não foi possível cancelar a reserva. Tente novamente."
            ctx.avisar(mensagem)
            if sucesso:
                ctx.reconstruir_rota()

        ctx.abrir_dialogo(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Cancelar esta reserva?"),
                content=ft.Column(
                    [
                        ft.Text(
                            f"{reserva['quadra']} · {rotulo_dia(reserva['data'])} às {reserva['hora']}"
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"Cancelamento grátis até {POLITICA_CANCELAMENTO_HORAS} horas antes do jogo.",
                                color=TEXTO_SUAVE,
                                weight="bold",
                                size=TAMANHO_LEGENDA,
                            ),
                            bgcolor=SUPERFICIE_ELEVADA,
                            border=ft.Border.all(1, BORDA),
                            border_radius=RAIO_CONTROLE,
                            padding=ESPACAMENTO_2,
                        ),
                    ],
                    tight=True,
                    spacing=ESPACAMENTO_2,
                ),
                actions=[
                    ft.OutlinedButton("Voltar", height=AREA_TOQUE, on_click=lambda e: ctx.fechar_dialogo()),
                    ft.FilledButton(
                        "Cancelar reserva",
                        height=AREA_TOQUE,
                        bgcolor=VERMELHO_SUAVE,
                        color=TEXTO_ESCURO,
                        on_click=confirmar,
                    ),
                ],
            )
        )

    controles_contagem = []

    async def abrir_racha(reserva):
        try:
            codigo = await asyncio.to_thread(codigo_do_racha, reserva["id"], sessao_usuario["id"])
        except Exception as erro:
            tratar_erro(ctx, erro, "Não foi possível abrir o racha.")
            return
        navegar(f"/racha/{codigo}")

    def cartao_racha(racha):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.GROUPS, color=LARANJA),
                            ft.Text(f"Racha de {racha['dono_nome']}", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, expand=True),
                        ],
                        spacing=ESPACAMENTO_1,
                    ),
                    ft.Text(racha["quadra"], color=TEXTO, size=TAMANHO_TITULO_CARTAO, weight="bold"),
                    ft.Text(f"{rotulo_dia(racha['data'])} · {racha['hora']}", color=TEXTO, weight="bold"),
                    ft.Text(
                        f"{formatar_preco(racha['valor_por_pessoa'])} por pessoa · {racha['pessoas']} no racha",
                        color=LARANJA, size=TAMANHO_LEGENDA,
                    ),
                    ft.Row(
                        [ft.OutlinedButton(
                            "Ver racha", icon=ft.Icons.ARROW_FORWARD, height=AREA_TOQUE,
                            on_click=lambda e, codigo=racha["codigo_racha"]: navegar(f"/racha/{codigo}"),
                        )],
                    ),
                ],
                spacing=ESPACAMENTO_1,
            ),
            padding=ESPACAMENTO_2,
            bgcolor=SUPERFICIE,
            border=ft.Border.all(1, LARANJA),
            border_radius=RAIO_CARTAO,
        )

    def criar_cartao(reserva, proxima):
        status = reserva["status"]
        if proxima and status == "pendente":
            faixa = AMBAR
            status_texto = "Pendente"
        elif proxima and status == "aceita":
            faixa = VERDE
            status_texto = "Confirmada"
        else:
            faixa = TEXTO_SUAVE
            status_texto = {
                "aceita": "Encerrada" if reserva.get("concluida") else "Confirmada",
                "pendente": "Pendente",
                "recusada": "Recusada",
                "cancelada": "Cancelada",
            }.get(status, "Encerrada")

        jogadores = reserva.get("jogadores_previstos")
        valor_por_pessoa = (
            reserva["valor_total"] / int(jogadores)
            if jogadores and int(jogadores) > 0
            else None
        )
        data_reserva = rotulo_dia(reserva["data"])
        acoes = [
            ft.OutlinedButton(
                "Ver quadra",
                icon=ft.Icons.ARROW_FORWARD,
                height=AREA_TOQUE,
                on_click=lambda e, q_id=reserva["quadra_id"]: navegar(f"/quadra/{q_id}"),
            ),
            ft.OutlinedButton(
                "Reservar de novo",
                icon=ft.Icons.REPLAY,
                height=AREA_TOQUE,
                on_click=lambda e, q_id=reserva["quadra_id"], hora=reserva["hora"]:
                ctx.abrir_quadra(q_id, hora=hora),
            ),
        ]

        tem_telefone = numero_whatsapp(reserva.get("gestor_telefone"))
        mensagem_gestor = (
            f"Olá {reserva.get('gestor_nome') or 'gestor'}, quero falar sobre minha reserva "
            f"na quadra {reserva['quadra']} em {data_reserva} às {reserva['hora']}."
        )
        acoes.append(
            ft.OutlinedButton(
                "WhatsApp gestor",
                icon=ft.Icons.CHAT,
                height=AREA_TOQUE,
                url=link_whatsapp(mensagem_gestor, reserva.get("gestor_telefone")) if tem_telefone else None,
                disabled=not tem_telefone,
                tooltip=None if tem_telefone else "O gestor ainda não cadastrou um telefone.",
            )
        )

        if proxima:
            acoes.append(
                ft.OutlinedButton(
                    "Rachar valor",
                    icon=ft.Icons.GROUPS,
                    height=AREA_TOQUE,
                    on_click=lambda e, item=reserva: page.run_task(abrir_racha, item),
                )
            )
            if status in ("pendente", "aceita"):
                acoes.append(
                    ft.OutlinedButton(
                        "Cancelar",
                        icon=ft.Icons.CANCEL_OUTLINED,
                        height=AREA_TOQUE,
                        on_click=lambda e, item=reserva: pedir_cancelamento(item),
                    )
                )
        elif (
            status == "aceita"
            and reserva.get("concluida")
            and reserva.get("avaliacao_id") is None
        ):
            acoes.append(
                ft.OutlinedButton(
                    "Avaliar",
                    icon=ft.Icons.STAR,
                    height=AREA_TOQUE,
                    on_click=lambda e, item=reserva: abrir_dialogo_avaliacao(ctx, item),
                )
            )

        itens = [
            ft.Row(
                [
                    ft.Text(
                        reserva["quadra"],
                        color=TEXTO,
                        size=TAMANHO_TITULO_CARTAO,
                        weight="bold",
                        expand=True,
                    ),
                    ft.Container(
                        content=ft.Text(status_texto, color=TEXTO_ESCURO, size=TAMANHO_LEGENDA, weight="bold"),
                        bgcolor=faixa,
                        border_radius=RAIO_CHIP,
                        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
                    ),
                ],
                run_spacing=ESPACAMENTO_1,
            ),
            ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH, color=faixa, size=18),
                    ft.Text(data_reserva, color=TEXTO, weight="bold"),
                    ft.Text("·", color=TEXTO_SUAVE),
                    ft.Text(reserva["hora"], color=TEXTO, weight="bold"),
                ],
                spacing=ESPACAMENTO_1,
                wrap=True,
            ),
            ft.Text(
                f"{reserva['duracao_minutos']} min · Total {formatar_preco(reserva['valor_total'])}",
                color=TEXTO_SUAVE,
                size=TAMANHO_TEXTO,
            ),
        ]
        confirmados = reserva.get("racha_confirmados") or 0
        if confirmados:
            pessoas = confirmados + 1
            itens.append(
                ft.Text(
                    f"Racha: {pessoas} pessoas · {formatar_preco(reserva['valor_total'] / pessoas)} cada",
                    color=LARANJA, size=TAMANHO_LEGENDA, weight="bold",
                )
            )
        elif valor_por_pessoa is not None:
            itens.append(
                ft.Text(
                    f"{formatar_preco(valor_por_pessoa)} por pessoa · {jogadores} jogadores",
                    color=LARANJA,
                    size=TAMANHO_LEGENDA,
                )
            )
        if proxima:
            contador = ft.Text(texto_contagem(reserva), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, weight="bold")
            controles_contagem.append((reserva, contador))
            itens.append(contador)
        itens.append(
            ft.Row(
                acoes,
                spacing=ESPACAMENTO_1,
                run_spacing=ESPACAMENTO_1,
                wrap=True,
            )
        )

        conteudo = ft.Container(
            content=ft.Column(itens, spacing=ESPACAMENTO_2),
            padding=ft.Padding.only(left=8 + ESPACAMENTO_2, top=ESPACAMENTO_2, right=ESPACAMENTO_2, bottom=ESPACAMENTO_2),
        )
        # Faixa colorida à esquerda com a altura do cartão. Um Row com STRETCH dentro de
        # uma lista rolável tem altura infinita e o Flutter não desenhava os cartões.
        return ft.Container(
            content=ft.Stack(
                [conteudo, ft.Container(width=8, bgcolor=faixa, left=0, top=0, bottom=0)],
            ),
            bgcolor=SUPERFICIE,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CARTAO,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def conteudo_aba(lista, proxima, titulo, mensagem):
        if carregando:
            return ft.Column(
                [skeleton_cartao(altura=224) for _ in range(2)],
                spacing=ESPACAMENTO_2,
            )
        if not lista:
            return ft.Column(
                [
                    estado_vazio(
                        ft.Icons.EVENT_BUSY,
                        titulo,
                        mensagem,
                        "Encontrar quadras",
                        lambda e: navegar("/home"),
                    )
                ],
            )
        return ft.Column(
            [criar_cartao(reserva, proxima) for reserva in lista],
            spacing=ESPACAMENTO_2,
        )

    aba_proximas = conteudo_aba(
        proximas,
        True,
        "Nenhuma reserva próxima",
        "Encontre uma quadra e planeje sua próxima partida.",
    )
    if rachas and not carregando:
        aba_proximas.controls[:0] = [
            ft.Text("Rachas em que você entrou", color=TEXTO, weight="bold"),
            *[cartao_racha(racha) for racha in rachas],
            ft.Text("Suas reservas", color=TEXTO, weight="bold"),
        ]
    aba_historico = conteudo_aba(
        historico,
        False,
        "Seu histórico está vazio",
        "Suas partidas passadas e reservas encerradas aparecerão aqui.",
    )
    # Sem TabBarView (exige altura fixa): a aba troca o conteúdo e a página inteira rola.
    abas = [aba_proximas, aba_historico]
    corpo_aba = ft.Container(content=abas[0])

    def trocar_aba(e):
        corpo_aba.content = abas[e.control.selected_index]
        corpo_aba.update()

    tabs = ft.Tabs(
        content=ft.Column(
            [
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="Próximas", icon=ft.Icons.UPCOMING),
                        ft.Tab(label="Histórico", icon=ft.Icons.HISTORY),
                    ],
                    indicator_color=LARANJA,
                    label_color=LARANJA,
                    unselected_label_color=TEXTO_SUAVE,
                    divider_color=BORDA,
                ),
                corpo_aba,
            ],
            spacing=ESPACAMENTO_1,
        ),
        length=2,
        selected_index=0,
        on_change=trocar_aba,
    )

    def tela_ainda_ativa():
        return page.route == "/minhas-reservas" and geracao == ctx.geracao_carregamento

    async def atualizar_contagens():
        # Uma única tarefa por tela: ao reconstruir a rota, a geração muda e este laço termina.
        while True:
            await asyncio.sleep(60)
            if not tela_ainda_ativa():
                return
            instante = agora_local()
            if any((_inicio(reserva) or instante) <= instante for reserva, _ in controles_contagem):
                ctx.reconstruir_rota()
                return
            for reserva, controle in controles_contagem:
                controle.value = texto_contagem(reserva, instante)
            page.update()

    if proximas:
        page.run_task(atualizar_contagens)

    view = ft.View(
        [
            ft.AppBar(
                title=ft.Text("Minhas reservas"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=960,
                content=ft.Column(
                    [
                        ft.Text("Sua agenda de jogo", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        ft.Text("Acompanhe suas próximas partidas e o histórico de reservas.", color=TEXTO_SUAVE),
                        ft.Row(
                            [
                                ft.Text(f"{len(proximas)} próximas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                                ft.Text(f"{len(historico)} no histórico", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                            ],
                            spacing=ESPACAMENTO_2,
                        ),
                        tabs,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route="/minhas-reservas",
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

    if carregando:
        async def carregar_reservas():
            await asyncio.sleep(0.05)
            if not tela_ainda_ativa():
                return
            try:
                lista = await asyncio.to_thread(listar_reservas_jogador, sessao_usuario["id"])
                lista_rachas = await asyncio.to_thread(listar_rachas_jogador, sessao_usuario["id"])
            except Exception:
                ctx.avisar("Não foi possível carregar suas reservas. Tente novamente.")
                lista, lista_rachas = [], []
            if tela_ainda_ativa() and page.views:
                page.views[-1] = construir_tela_minhas_reservas(ctx, lista, lista_rachas)
                page.update()

        page.run_task(carregar_reservas)
    return view
