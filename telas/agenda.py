"""Agenda do gestor: horário de funcionamento, bloqueios e grade da semana."""

from datetime import timedelta

import flet as ft

from database import (
    agora_local,
    configurar_horarios,
    criar_bloqueio,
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
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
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

    def bloquear_slot(item):
        fim_minutos = int(item["hora"][:2]) * 60 + int(item["hora"][3:]) + quadra["duracao_slot"]
        fim = f"{(fim_minutos // 60) % 24:02d}:{fim_minutos % 60:02d}"  # 24:00 vira 00:00 (meia-noite)
        ctx.abrir_dialogo(ft.AlertDialog(
            modal=True,
            title=ft.Text("Bloquear horário?"),
            content=ft.Text(
                f"Bloquear {exibir_data(item['data'])}, das {item['hora']} às {fim} "
                "para uso próprio?"
            ),
            actions=[
                ft.OutlinedButton("Voltar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
                ft.FilledButton("Bloquear", icon=ft.Icons.BLOCK, height=48,
                                on_click=lambda e: confirmar_bloqueio(item, fim)),
            ],
        ))

    def confirmar_bloqueio(item, fim):
        ctx.fechar_dialogo()
        try:
            sucesso = criar_bloqueio(
                quadra_id, sessao_usuario["id"], item["data"], item["hora"], fim, "Uso próprio"
            )
        except Exception as erro_bloqueio:
            tratar_erro(ctx, erro_bloqueio, "Não foi possível bloquear esse horário.")
            return
        ctx.avisar("Horário bloqueado." if sucesso else "Não foi possível bloquear esse horário.")
        ctx.reconstruir_rota()

    dias_semana = [(agora.date() + timedelta(days=i)).isoformat() for i in range(7)]
    dados_semana = obter_grade_semana(quadra_id, sessao_usuario["id"], dias_semana[0])
    por_data_hora = {(item["data"], item["hora"]): item for item in dados_semana}
    horas_semana = sorted({item["hora"] for item in dados_semana})

    def situacao(item):
        """(cor, texto) da célula: reserva > bloqueio > livre/indisponível."""
        if item.get("reserva_status") == "pendente":
            return AMBAR, "Pendente"
        if item.get("reserva_status") == "aceita":
            return CINZA_OCUPADO, "Reservado"
        if item.get("bloqueado"):
            return CINZA_OCUPADO, "Bloqueado"
        inicio_item = inicio_horario(item["data"], item["hora"])
        if item.get("livre") and inicio_item and inicio_item > agora:
            return VERDE, "Livre"
        return CINZA_OCUPADO, "Indisponível"

    def celula_grade(item):
        if item is None:
            return ft.Container(width=82, height=44)
        cor, texto = situacao(item)
        if item.get("reserva_id"):
            callback, dica = (lambda e, registro=item: abrir_detalhes_reserva(registro)), "Ver reserva"
        elif texto == "Livre":
            callback, dica = (lambda e, registro=item: bloquear_slot(registro)), "Bloquear horário"
        else:
            callback, dica = None, texto
        return ft.Container(
            content=ft.Text(
                texto,
                size=TAMANHO_LEGENDA,
                color=TEXTO_ESCURO if cor in (VERDE, AMBAR) else TEXTO,
                text_align=ft.TextAlign.CENTER,
            ),
            width=82, height=44, alignment=ft.Alignment(0, 0),
            bgcolor=cor, border_radius=RAIO_CONTROLE,
            tooltip=dica,
            on_click=callback,
        )

    colunas_grade = [ft.DataColumn(ft.Text("Hora", weight="bold"))]
    colunas_grade.extend(
        ft.DataColumn(ft.Text(rotulo_dia(dia, separador="\n"), text_align=ft.TextAlign.CENTER))
        for dia in dias_semana
    )
    linhas_grade = []
    for hora in horas_semana:
        celulas = [ft.DataCell(ft.Text(hora, weight="bold"))]
        for dia in dias_semana:
            celulas.append(ft.DataCell(celula_grade(por_data_hora.get((dia, hora)))))
        linhas_grade.append(ft.DataRow(cells=celulas))
    tabela_grade = ft.DataTable(
        columns=colunas_grade,
        rows=linhas_grade,
        column_spacing=ESPACAMENTO_1,
        horizontal_margin=ESPACAMENTO_1,
        data_row_min_height=52,
        data_row_max_height=56,
    )
    visao_grade = ft.Column(
        [ft.Row([tabela_grade], scroll=ft.ScrollMode.ALWAYS)],
        scroll=ft.ScrollMode.AUTO,
        height=440,
    )
    lista_semana = ft.Column(spacing=ESPACAMENTO_1)
    for item in sorted(dados_semana, key=lambda registro: (registro["data"], registro["hora"])):
        celula = celula_grade(item)
        lista_semana.controls.append(ft.Row([
            ft.Text(f"{rotulo_dia(item['data'])} · {item['hora']}", width=150),
            celula,
            ft.Text(item.get("jogador") or "", color=TEXTO_SUAVE, expand=True),
        ], spacing=ESPACAMENTO_2))
    visao_lista = ft.Column(lista_semana.controls, spacing=ESPACAMENTO_1, scroll=ft.ScrollMode.AUTO, height=440)
    alternancia_agenda = ft.SegmentedButton(
        selected=[ctx.modo_agenda],
        segments=[
            ft.Segment(value="lista", label=ft.Text("Lista"), icon=ft.Icon(ft.Icons.VIEW_LIST)),
            ft.Segment(value="grade", label=ft.Text("Grade"), icon=ft.Icon(ft.Icons.GRID_VIEW)),
        ],
        on_change=lambda e: (setattr(ctx, "modo_agenda", e.control.selected[0]), ctx.reconstruir_rota(page.route)),
    )
    visao_agenda = visao_grade if ctx.modo_agenda == "grade" else visao_lista
    legenda_grade = ft.Row([
        ft.Container(ft.Text("Livre", size=TAMANHO_LEGENDA, color=TEXTO_ESCURO), bgcolor=VERDE, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Reservado", size=TAMANHO_LEGENDA, color=TEXTO), bgcolor=CINZA_OCUPADO, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Pendente", size=TAMANHO_LEGENDA, color=TEXTO_ESCURO), bgcolor=AMBAR, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Bloqueado", size=TAMANHO_LEGENDA), bgcolor=CINZA_OCUPADO, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
    ], wrap=True, spacing=ESPACAMENTO_1)
    cartao_semana = cartao(ft.Column([
        ft.Row([
            ft.Text("Agenda da semana", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO, expand=True),
            alternancia_agenda,
        ], spacing=ESPACAMENTO_2),
        legenda_grade,
        visao_agenda if dados_semana else estado_vazio(
            ft.Icons.CALENDAR_MONTH,
            "Sem horários nesta semana",
            "Configure a agenda da quadra para exibir os próximos sete dias.",
        ),
    ], spacing=ESPACAMENTO_2), padding=ESPACAMENTO_2)

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Configurar agenda"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=720,
                content=ft.Column(
                    [
                        cartao(
                            ft.Column(
                                [
                                    ft.Text("Gerenciar agenda", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                                    seletor_quadra,
                                    ft.Text(
                                        "Esses horários serão repetidos nos próximos 14 dias. "
                                        "Reservas existentes precisam caber na nova grade.",
                                        color=TEXTO_SUAVE,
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
                        ),
                        cartao(
                            ft.Column(
                                [
                                    ft.Text("Bloquear horários", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                                    ft.Text(
                                        "Use para manutenção ou uso próprio. Reservas ativas impedem o bloqueio.",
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
                        ),
                        cartao_semana,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route=f"/agenda/{quadra_id}",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
