"""Agenda do gestor: horário de funcionamento, bloqueios e grade da semana.

Na grade, o gestor toca nos horários (livres ou bloqueados) para selecioná-los e usa a
barra de baixo para bloquear ou liberar todos de uma vez.
"""

from datetime import timedelta

import flet as ft

from database import (
    DIAS_GRADE,
    agora_local,
    bloquear_horarios,
    configurar_horarios,
    criar_bloqueio,
    desbloquear_horarios,
    inicio_horario,
    listar_bloqueios,
    listar_quadras_gestor,
    obter_grade_semana,
    obter_quadra,
    remover_bloqueio,
    responder_reserva,
)
from ui.componentes import (
    botao_principal,
    cartao,
    estado_vazio,
    exibir_data,
    link_whatsapp,
    numero_whatsapp,
    rotulo_dia,
    tratar_erro,
)
from ui.tema import (
    AMBAR,
    AREA_TOQUE,
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    RAIO_CONTROLE,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)

CINZA_OCUPADO = "#424242"
CINZA_BLOQUEIO = "#5C4033"  # marrom acinzentado: diferente de "reservado"


def construir_tela_agenda(ctx, quadra_id):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    navegar = ctx.navegar
    agora = agora_local()
    minhas_quadras_agenda = listar_quadras_gestor(sessao_usuario["id"])
    quadra = obter_quadra(quadra_id)
    if quadra is None or quadra["owner_id"] != sessao_usuario["id"]:
        return ft.View(
            [ft.AppBar(), ft.Text("Você não tem permissão para configurar esta agenda.", color=VERMELHO_SUAVE)],
            route=f"/agenda/{quadra_id}",
            bgcolor=FUNDO,
        )

    opcoes_hora = [
        ft.DropdownOption(key=f"{hora:02d}:00", text=f"{hora:02d}:00")
        for hora in range(24)
    ]
    # Como horário final, 00:00 significa meia-noite; aparece como "24:00" (cabe no celular).
    opcoes_fim = opcoes_hora[1:] + [ft.DropdownOption(key="00:00", text="24:00")]
    abertura = ft.Dropdown(
        label="Abre às",
        value=quadra["abertura"],
        options=opcoes_hora,
        width=180,
        bgcolor=SUPERFICIE,
    )
    fechamento = ft.Dropdown(
        label="Fecha às",
        value=quadra["fechamento"],
        options=opcoes_fim,
        width=180,
        bgcolor=SUPERFICIE,
    )
    duracao = ft.Dropdown(
        label="Duração de cada horário",
        value=str(quadra["duracao_slot"]),
        options=[
            ft.DropdownOption(key=str(minutos), text=f"{minutos} minutos")
            for minutos in (30, 60, 90, 120)
        ],
        width=240,
        bgcolor=SUPERFICIE,
    )
    erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)

    seletor_quadra = ft.Dropdown(
        label="Quadra",
        value=str(quadra_id),
        options=[
            ft.DropdownOption(key=str(item["id"]), text=item["nome"])
            for item in minhas_quadras_agenda
        ],
        width=320,
        on_select=lambda e: navegar(f"/agenda/{int(e.control.value)}"),
        visible=len(minhas_quadras_agenda) > 1,
    )
    datas_bloqueio = [(agora.date() + timedelta(days=i)).isoformat() for i in range(14)]
    data_bloqueio = ft.Dropdown(
        label="Data",
        value=datas_bloqueio[0],
        options=[
            ft.DropdownOption(key=data, text=rotulo_dia(data))
            for data in datas_bloqueio
        ],
        width=240,
        bgcolor=SUPERFICIE,
    )
    hora_inicio_bloqueio = ft.Dropdown(
        label="Das",
        value="18:00",
        options=opcoes_hora,
        width=130,
        bgcolor=SUPERFICIE,
    )
    hora_fim_bloqueio = ft.Dropdown(
        label="Até",
        value="20:00",
        options=opcoes_fim,
        width=130,
        bgcolor=SUPERFICIE,
    )
    motivo_bloqueio = ft.Dropdown(
        label="Motivo",
        value="Manutenção",
        options=[
            ft.DropdownOption(key="Manutenção", text="Manutenção"),
            ft.DropdownOption(key="Uso próprio", text="Uso próprio"),
        ],
        width=220,
        bgcolor=SUPERFICIE,
    )

    def atualizar_agenda(mensagem=None):
        if mensagem:
            ctx.avisar(mensagem)
        ctx.reconstruir_rota()

    def salvar_bloqueio(e):
        try:
            resultado = criar_bloqueio(
                quadra_id,
                sessao_usuario["id"],
                data_bloqueio.value,
                hora_inicio_bloqueio.value,
                hora_fim_bloqueio.value,
                motivo_bloqueio.value,
            )
        except Exception as erro_bloqueio:
            tratar_erro(ctx, erro_bloqueio, "Não foi possível bloquear essa faixa. Tente novamente.", erro)
            return
        if not resultado:
            erro.value = "Não foi possível bloquear esta quadra."
            page.update()
            return
        atualizar_agenda("Horário bloqueado.")

    bloqueios = listar_bloqueios(quadra_id, sessao_usuario["id"])
    quantidade_slots_bloqueados = sum(
        1
        for dia in quadra["grade_horarios"]
        for slot in dia["slots"]
        if slot.get("bloqueado")
    )
    aviso_bloqueios = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.BLOCK, color=AMBAR),
                ft.Text(
                    f"Há {quantidade_slots_bloqueados} horário(s) bloqueado(s) nesta agenda.",
                    color=TEXTO,
                ),
            ],
            spacing=ESPACAMENTO_2,
        ),
        bgcolor=SUPERFICIE_ELEVADA,
        border_radius=RAIO_CONTROLE,
        padding=ESPACAMENTO_2,
    ) if quantidade_slots_bloqueados else ft.Text(
        "Nenhum horário bloqueado nesta agenda.", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA
    )

    lista_bloqueios = ft.Column(spacing=ESPACAMENTO_1)
    if bloqueios:
        for bloqueio in bloqueios:
            lista_bloqueios.controls.append(
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    f"{exibir_data(bloqueio['data'])} · "
                                    f"{bloqueio['hora_inicio']}–{bloqueio['hora_fim']}",
                                    color=TEXTO,
                                    weight="bold",
                                ),
                                ft.Text(bloqueio["motivo"], color=AMBAR, size=TAMANHO_LEGENDA),
                            ],
                            expand=True,
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.TextButton(
                            "Desbloquear",
                            icon=ft.Icons.LOCK_OPEN,
                            tooltip="Desbloquear esta faixa de horário",
                            height=48,
                            on_click=lambda e, item=bloqueio: desbloquear_horario(item),
                        ),
                    ],
                )
            )
    else:
        lista_bloqueios.controls.append(
            estado_vazio(
                ft.Icons.LOCK_OPEN,
                "Nenhum horário bloqueado",
                "Os bloqueios de manutenção ou uso próprio aparecerão aqui.",
            )
        )

    def aplicar_desbloqueio(bloqueio_id):
        ctx.fechar_dialogo()
        try:
            sucesso = remover_bloqueio(bloqueio_id, sessao_usuario["id"])
        except Exception:
            ctx.avisar("Não foi possível remover o bloqueio. Tente novamente.")
            return
        if sucesso:
            atualizar_agenda("Bloqueio removido; horários sem reserva foram liberados.")
        else:
            erro.value = "Este bloqueio não existe ou não pertence às suas quadras."
            page.update()

    def desbloquear_horario(bloqueio):
        ctx.abrir_dialogo(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Desbloquear horário?"),
                content=ft.Text(
                    f"Liberar {exibir_data(bloqueio['data'])}, das {bloqueio['hora_inicio']} "
                    f"às {bloqueio['hora_fim']} ({bloqueio['motivo']})?"
                ),
                actions=[
                    ft.OutlinedButton("Voltar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
                    ft.FilledButton(
                        "Desbloquear",
                        height=48,
                        bgcolor=VERDE,
                        color=TEXTO_ESCURO,
                        on_click=lambda e, item_id=bloqueio["id"]: aplicar_desbloqueio(item_id),
                    ),
                ],
            )
        )

    def salvar_agenda(e):
        try:
            sucesso = configurar_horarios(
                quadra_id,
                sessao_usuario["id"],
                abertura.value,
                fechamento.value,
                int(duracao.value),
            )
        except Exception as erro_agenda:
            tratar_erro(ctx, erro_agenda, "Não foi possível atualizar a agenda. Tente novamente.", erro)
            return
        if not sucesso:
            erro.value = "Não foi possível atualizar esta agenda."
            page.update()
            return
        ctx.avisar("Agenda atualizada para os próximos 14 dias.")
        navegar("/gestor")

    def abrir_detalhes_reserva(item):
        tem_telefone = numero_whatsapp(item.get("telefone"))
        mensagem = (
            f"Olá {item.get('jogador') or 'jogador'}, sobre sua reserva em {quadra['nome']} "
            f"no dia {exibir_data(item['data'])} às {item['hora']}."
        )
        acoes = [
            ft.OutlinedButton(
                "WhatsApp", icon=ft.Icons.CHAT,
                url=link_whatsapp(mensagem, item.get("telefone")) if tem_telefone else None,
                disabled=not tem_telefone,
                tooltip=None if tem_telefone else "O jogador não cadastrou um telefone.",
                height=48,
            ),
            ft.OutlinedButton("Fechar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
        ]
        if item.get("reserva_status") == "pendente":
            def decidir(aceitar):
                ctx.fechar_dialogo()
                try:
                    sucesso = responder_reserva(item["reserva_id"], sessao_usuario["id"], aceitar)
                except Exception:
                    sucesso = False
                ctx.avisar(
                    ("Reserva aprovada." if aceitar else "Reserva recusada e horário liberado.")
                    if sucesso else "Não foi possível atualizar esta solicitação."
                )
                ctx.reconstruir_rota()
            acoes[:0] = [
                ft.FilledButton("Aceitar", height=48, bgcolor=VERDE, color=TEXTO_ESCURO,
                                on_click=lambda e: decidir(True)),
                ft.FilledButton("Recusar", height=48, bgcolor=VERMELHO_SUAVE, color=TEXTO_ESCURO,
                                on_click=lambda e: decidir(False)),
            ]
        ctx.abrir_dialogo(ft.AlertDialog(
            modal=True,
            title=ft.Text("Detalhes da reserva"),
            content=ft.Column([
                ft.Text(item.get("jogador") or "Jogador", weight="bold"),
                ft.Text(item.get("telefone") or "Telefone não informado"),
                ft.Text(f"{quadra['nome']} · {exibir_data(item['data'])} às {item['hora']}"),
                ft.Text(f"Duração: {item.get('duracao_minutos') or quadra['duracao_slot']} min"),
                ft.Text(f"Status: {item.get('reserva_status', '').capitalize()}"),
            ], tight=True, spacing=ESPACAMENTO_2),
            actions=acoes,
        ))

    # --- Grade da semana com seleção de vários horários ---------------------------------
    semanas = max(1, DIAS_GRADE // 7)
    semana = min(ctx.semana_agenda, semanas - 1)
    inicio_semana = agora.date() + timedelta(days=7 * semana)
    dias_semana = [(inicio_semana + timedelta(days=i)).isoformat() for i in range(7)]
    dados_semana = obter_grade_semana(quadra_id, sessao_usuario["id"], dias_semana[0])
    por_data_hora = {(item["data"], item["hora"]): item for item in dados_semana}
    horas_semana = sorted({item["hora"] for item in dados_semana})
    selecionados = set()
    celulas = {}  # (data, hora) -> controles desenhados (para marcar a seleção sem recarregar)

    def situacao(item):
        """(cor, texto) da célula: reserva > bloqueio > livre/passado."""
        if item.get("reserva_status") == "pendente":
            return AMBAR, "Pendente"
        if item.get("reserva_status") == "aceita":
            return CINZA_OCUPADO, "Reservado"
        if item.get("bloqueado"):
            return CINZA_BLOQUEIO, "Bloqueado"
        inicio_item = inicio_horario(item["data"], item["hora"])
        if inicio_item and inicio_item <= agora:
            return CINZA_OCUPADO, "Passou"
        if item.get("livre"):
            return VERDE, "Livre"
        return CINZA_OCUPADO, "Indisponível"

    def selecionavel(item):
        return situacao(item)[1] in ("Livre", "Bloqueado")

    texto_selecao = ft.Text(color=TEXTO, weight="bold", expand=True)
    botao_bloquear = ft.FilledButton(
        "Bloquear", icon=ft.Icons.BLOCK, height=AREA_TOQUE, bgcolor=LARANJA, color=TEXTO_ESCURO,
        on_click=lambda e: pedir_bloqueio(),
    )
    botao_liberar = ft.FilledButton(
        "Liberar", icon=ft.Icons.LOCK_OPEN, height=AREA_TOQUE, bgcolor=VERDE, color=TEXTO_ESCURO,
        on_click=lambda e: liberar_selecionados(),
    )
    barra_selecao = ft.BottomAppBar(
        bgcolor=SUPERFICIE_ELEVADA,
        visible=False,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
        content=ft.Row(
            [
                texto_selecao,
                botao_bloquear,
                botao_liberar,
                ft.IconButton(ft.Icons.CLOSE, tooltip="Limpar seleção", on_click=lambda e: limpar_selecao()),
            ],
            spacing=ESPACAMENTO_1,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )

    def atualizar_barra():
        livres = sum(1 for chave in selecionados if situacao(por_data_hora[chave])[1] == "Livre")
        bloqueados = len(selecionados) - livres
        texto_selecao.value = f"{len(selecionados)} selecionado(s)"
        botao_bloquear.visible = livres > 0
        botao_bloquear.content = f"Bloquear {livres}" if livres else "Bloquear"
        botao_liberar.visible = bloqueados > 0
        botao_liberar.content = f"Liberar {bloqueados}" if bloqueados else "Liberar"
        barra_selecao.visible = bool(selecionados)

    def pintar(chave):
        for controle in celulas.get(chave, []):
            marcado = chave in selecionados
            controle.border = ft.Border.all(3, LARANJA) if marcado else None
            controle.content.controls[-1].visible = marcado

    def alternar(chave):
        if chave in selecionados:
            selecionados.discard(chave)
        else:
            selecionados.add(chave)
        pintar(chave)
        atualizar_barra()
        page.update()

    def selecionar_dia(data):
        chaves = [chave for chave, item in por_data_hora.items() if chave[0] == data and selecionavel(item)]
        todos = all(chave in selecionados for chave in chaves)
        for chave in chaves:
            if todos:
                selecionados.discard(chave)
            else:
                selecionados.add(chave)
            pintar(chave)
        atualizar_barra()
        page.update()

    def limpar_selecao():
        chaves = list(selecionados)
        selecionados.clear()
        for chave in chaves:
            pintar(chave)
        atualizar_barra()
        page.update()

    def pedir_bloqueio():
        livres = sorted(chave for chave in selecionados if situacao(por_data_hora[chave])[1] == "Livre")
        motivo = ft.RadioGroup(
            value="Uso próprio",
            content=ft.Column([
                ft.Radio(value="Uso próprio", label="Uso próprio"),
                ft.Radio(value="Manutenção", label="Manutenção"),
            ], tight=True),
        )

        def confirmar(e):
            ctx.fechar_dialogo()
            try:
                feitos, pulados = bloquear_horarios(quadra_id, sessao_usuario["id"], livres, motivo.value)
            except Exception as falha:
                tratar_erro(ctx, falha, "Não foi possível bloquear os horários.")
                return
            atualizar_agenda(
                f"{feitos} horário(s) bloqueado(s)."
                + (f" {pulados} foram pulados (reservados ou já bloqueados)." if pulados else "")
            )

        ctx.abrir_dialogo(ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Bloquear {len(livres)} horário(s)?"),
            content=ft.Column(
                [
                    ft.Text("Jogadores não conseguirão reservar esses horários.", color=TEXTO_SUAVE),
                    ft.Text("Motivo", weight="bold"),
                    motivo,
                ],
                tight=True, spacing=ESPACAMENTO_1,
            ),
            actions=[
                ft.OutlinedButton("Voltar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
                ft.FilledButton("Bloquear", icon=ft.Icons.BLOCK, height=48, on_click=confirmar),
            ],
        ))

    def liberar_selecionados():
        bloqueados = sorted(chave for chave in selecionados if situacao(por_data_hora[chave])[1] == "Bloqueado")
        try:
            liberados = desbloquear_horarios(quadra_id, sessao_usuario["id"], bloqueados)
        except Exception as falha:
            tratar_erro(ctx, falha, "Não foi possível liberar os horários.")
            return
        atualizar_agenda(f"{liberados} horário(s) liberado(s) para reserva.")

    def celula_grade(item, largura=82):
        if item is None:
            return ft.Container(width=largura, height=44)
        cor, texto = situacao(item)
        chave = (item["data"], item["hora"])
        if item.get("reserva_id"):
            callback, dica = (lambda e, registro=item: abrir_detalhes_reserva(registro)), "Ver reserva"
        elif selecionavel(item):
            callback = lambda e, c=chave: alternar(c)
            dica = (
                f"Bloqueado ({item.get('motivo_bloqueio')}): toque para selecionar e liberar"
                if texto == "Bloqueado" else "Toque para selecionar e bloquear"
            )
        else:
            callback, dica = None, texto
        rotulo = item["hora"] if largura < 82 else texto
        controle = ft.Container(
            content=ft.Stack(
                [
                    ft.Container(
                        ft.Text(
                            rotulo,
                            size=TAMANHO_LEGENDA,
                            weight="bold" if largura < 82 else None,
                            color=TEXTO_ESCURO if cor in (VERDE, AMBAR) else TEXTO,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        alignment=ft.Alignment(0, 0), left=0, right=0, top=0, bottom=0,
                    ),
                    # Marca de "selecionado", desenhada por cima do texto.
                    ft.Icon(ft.Icons.CHECK_CIRCLE, color=LARANJA, size=14, right=2, top=2, visible=False),
                ],
            ),
            width=largura, height=44,
            bgcolor=cor, border_radius=RAIO_CONTROLE,
            tooltip=dica,
            on_click=callback,
        )
        celulas.setdefault(chave, []).append(controle)
        return controle

    colunas_grade = [ft.DataColumn(ft.Text("Hora", weight="bold"))]
    for dia in dias_semana:
        colunas_grade.append(ft.DataColumn(
            ft.Container(
                ft.Text(rotulo_dia(dia, separador="\n"), text_align=ft.TextAlign.CENTER),
                tooltip="Toque para selecionar o dia todo",
                on_click=lambda e, data=dia: selecionar_dia(data),
            )
        ))
    linhas_grade = []
    for hora in horas_semana:
        linha = [ft.DataCell(ft.Text(hora, weight="bold"))]
        for dia in dias_semana:
            linha.append(ft.DataCell(celula_grade(por_data_hora.get((dia, hora)))))
        linhas_grade.append(ft.DataRow(cells=linha))
    visao_grade = ft.Column(
        [ft.Row([ft.DataTable(
            columns=colunas_grade, rows=linhas_grade, column_spacing=ESPACAMENTO_1,
            horizontal_margin=ESPACAMENTO_1, data_row_min_height=52, data_row_max_height=56,
        )], scroll=ft.ScrollMode.ALWAYS)],
        scroll=ft.ScrollMode.AUTO,
        height=460,
    )

    # Lista: um bloco por dia, com os horários em "fichas" que quebram linha no celular.
    blocos_dias = []
    for dia in dias_semana:
        itens_dia = [por_data_hora[(dia, hora)] for hora in horas_semana if (dia, hora) in por_data_hora]
        if not itens_dia:
            continue
        livres = sum(1 for item in itens_dia if situacao(item)[1] == "Livre")
        reservados = sum(1 for item in itens_dia if item.get("reserva_id"))
        bloqueados = sum(1 for item in itens_dia if situacao(item)[1] == "Bloqueado")
        blocos_dias.append(ft.Column(
            [
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(f"{rotulo_dia(dia)}", color=TEXTO, weight="bold"),
                                ft.Text(
                                    f"{livres} livres · {reservados} reservas · {bloqueados} bloqueados",
                                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                                ),
                            ],
                            spacing=0, expand=True,
                        ),
                        ft.TextButton(
                            "Selecionar dia", icon=ft.Icons.SELECT_ALL,
                            on_click=lambda e, data=dia: selecionar_dia(data),
                            visible=any(selecionavel(item) for item in itens_dia),
                        ),
                    ],
                    # Sem wrap: expand dentro de um Row com wrap quebra o layout no Flet.
                    spacing=ESPACAMENTO_1,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    [celula_grade(item, largura=64) for item in itens_dia],
                    wrap=True, spacing=ESPACAMENTO_1, run_spacing=ESPACAMENTO_1,
                ),
                ft.Divider(color=BORDA),
            ],
            spacing=ESPACAMENTO_1,
        ))
    visao_lista = ft.Column(blocos_dias, spacing=ESPACAMENTO_1)

    alternancia_agenda = ft.SegmentedButton(
        selected=[ctx.modo_agenda],
        segments=[
            ft.Segment(value="lista", label=ft.Text("Lista"), icon=ft.Icon(ft.Icons.VIEW_LIST)),
            ft.Segment(value="grade", label=ft.Text("Grade"), icon=ft.Icon(ft.Icons.GRID_VIEW)),
        ],
        on_change=lambda e: (setattr(ctx, "modo_agenda", e.control.selected[0]), ctx.reconstruir_rota(page.route)),
    )
    seletor_semana = ft.SegmentedButton(
        selected=[str(semana)],
        segments=[
            ft.Segment(value=str(i), label=ft.Text("Próximos 7 dias" if i == 0 else "Semana seguinte"))
            for i in range(semanas)
        ],
        on_change=lambda e: (
            setattr(ctx, "semana_agenda", int(e.control.selected[0])), ctx.reconstruir_rota(page.route)
        ),
    )
    visao_agenda = visao_grade if ctx.modo_agenda == "grade" else visao_lista

    def amostra(texto, cor, escuro=False):
        return ft.Container(
            ft.Text(texto, size=TAMANHO_LEGENDA, color=TEXTO_ESCURO if escuro else TEXTO),
            bgcolor=cor, padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_1, vertical=4),
            border_radius=RAIO_CONTROLE,
        )

    legenda_grade = ft.Row([
        amostra("Livre", VERDE, True),
        amostra("Pendente", AMBAR, True),
        amostra("Reservado", CINZA_OCUPADO),
        amostra("Bloqueado", CINZA_BLOQUEIO),
    ], wrap=True, spacing=ESPACAMENTO_1)
    cartao_semana = cartao(ft.Column([
        ft.Row([
            ft.Text("Agenda", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
            alternancia_agenda,
        ], spacing=ESPACAMENTO_2, wrap=True, run_spacing=ESPACAMENTO_1,
           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Row([seletor_semana], scroll=ft.ScrollMode.AUTO),
        ft.Container(
            ft.Row(
                [
                    ft.Icon(ft.Icons.TOUCH_APP, color=LARANJA, size=18),
                    ft.Text(
                        "Toque nos horários livres ou bloqueados para selecionar vários; depois use "
                        "a barra de baixo para bloquear ou liberar. Toque numa reserva para ver os detalhes.",
                        color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, expand=True,
                    ),
                ],
                spacing=ESPACAMENTO_1,
            ),
            bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE, padding=ESPACAMENTO_1,
        ),
        legenda_grade,
        visao_agenda if dados_semana else estado_vazio(
            ft.Icons.CALENDAR_MONTH,
            "Sem horários nesta semana",
            "Configure o horário de funcionamento da quadra para exibir a agenda.",
        ),
    ], spacing=ESPACAMENTO_2), padding=ESPACAMENTO_2)
    atualizar_barra()

    cartao_funcionamento = cartao(
        ft.Column(
            [
                ft.Text("Horário de funcionamento", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                ft.Text(
                    f"Esses horários serão repetidos nos próximos {DIAS_GRADE} dias. "
                    "Reservas existentes precisam caber na nova grade.",
                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                ),
                ft.Row([abertura, fechamento], wrap=True, spacing=ESPACAMENTO_2),
                duracao,
                ft.Row(
                    [botao_principal("Salvar agenda", salvar_agenda, ft.Icons.SAVE)],
                    alignment=ft.MainAxisAlignment.END,
                ),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_3,
    )
    cartao_faixa = cartao(
        ft.Column(
            [
                ft.Text("Bloquear por faixa", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                ft.Text(
                    "Para períodos longos (ex.: das 18h às 22h). Reservas ativas impedem o bloqueio.",
                    color=TEXTO_SUAVE,
                    size=TAMANHO_LEGENDA,
                ),
                ft.Row([data_bloqueio, hora_inicio_bloqueio, hora_fim_bloqueio], wrap=True, spacing=ESPACAMENTO_2),
                ft.Row(
                    [motivo_bloqueio, botao_principal("Bloquear faixa", salvar_bloqueio, ft.Icons.BLOCK, largura=180)],
                    wrap=True,
                    spacing=ESPACAMENTO_2,
                ),
                erro,
                aviso_bloqueios,
                ft.Divider(color=BORDA),
                ft.Text("Bloqueios cadastrados", weight="bold", color=TEXTO),
                lista_bloqueios,
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_3,
    )

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Agenda da quadra"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=820,
                content=ft.Column(
                    [
                        ft.Text(quadra["nome"], size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        seletor_quadra,
                        cartao_semana,
                        cartao_faixa,
                        cartao_funcionamento,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route=f"/agenda/{quadra_id}",
        bottom_appbar=barra_selecao,
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
