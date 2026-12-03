"""Detalhes da quadra, galeria, agenda, avaliações e fluxo de reserva."""

import asyncio
import urllib.parse

import flet as ft

from database import (
    POLITICA_CANCELAMENTO_HORAS,
    alternar_favorito,
    cupom_para_horario,
    cupons_ativos_quadra,
    listar_avaliacoes,
    minha_avaliacao,
    listar_favoritos_ids,
    obter_quadra,
    partidas_para_avaliar,
    previa_preco,
    resumo_avaliacoes,
    solicitar_reserva,
)
from telas.minhas_reservas import abrir_dialogo_avaliacao
from ui.componentes import (
    cartao,
    estado_vazio,
    exibir_data,
    exibir_data_hora,
    formatar_preco,
    rotulo_dia,
    seletor_estrelas,
    selo_confirmacao,
    tratar_erro,
)
from ui.tema import (
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    FUNDO,
    ICONES_COMODIDADES,
    INDISPONIVEL,
    INDISPONIVEL_BORDA,
    LARANJA,
    RAIO_CARTAO,
    RAIO_CHIP,
    RAIO_CONTROLE,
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


def _escolher_slot(grade, hora, data=None):
    """Primeiro slot livre com a hora pedida (e a data, se informada); senão, o primeiro livre."""
    livres = [(dia, slot) for dia in grade for slot in dia["slots"] if slot["livre"]]
    exato = next(
        ((dia, slot) for dia, slot in livres
         if slot["hora"] == hora and (data is None or dia["data"] == data)),
        None,
    )
    if exato or data is not None:
        return exato
    return livres[0] if livres else None


def construir_tela_detalhes(ctx, quadra_id):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    eh_jogador = sessao_usuario["tipo"] == "jogador"
    # Lê do banco para mostrar a disponibilidade atual (outros jogadores podem ter reservado).
    quadra = obter_quadra(quadra_id)
    if quadra is None:
        return ft.View(
            [ft.AppBar(title=ft.Text("Quadra não encontrada")),
             estado_vazio(ft.Icons.SEARCH_OFF, "Quadra não encontrada",
                          "Ela pode ter sido removida pelo gestor.")],
            route=f"/quadra/{quadra_id}",
            bgcolor=FUNDO,
        )

    avaliacoes = listar_avaliacoes(quadra_id)
    resumo_notas = resumo_avaliacoes(quadra_id)
    cupons = cupons_ativos_quadra(quadra_id)
    para_avaliar = partidas_para_avaliar(sessao_usuario["id"], quadra_id) if eh_jogador else []
    minha_nota = minha_avaliacao(quadra_id, sessao_usuario["id"]) if eh_jogador else None
    nota_texto = quadra["nota"]
    fotos = [
        foto["url"] if isinstance(foto, dict) else foto
        for foto in quadra.get("fotos", [])
        if (foto.get("url") if isinstance(foto, dict) else foto)
    ]
    principal = quadra.get("foto_url", "")
    fotos = ([principal] if principal else []) + [url for url in fotos if url != principal]
    if not fotos:
        fotos = [""]

    selecao = {
        "dia": quadra["grade_horarios"][0]["data"] if quadra["grade_horarios"] else None,
        "hora": None,
    }
    pre_selecao, ctx.pre_selecao = ctx.pre_selecao, {}
    if pre_selecao.get("quadra_id") == quadra_id:
        escolhido = _escolher_slot(quadra["grade_horarios"], pre_selecao.get("hora"), pre_selecao.get("data"))
        if escolhido:
            selecao.update({"dia": escolhido[0]["data"], "hora": escolhido[1]["hora"]})

    foto_largura = min(920, max(280, (page.width or 960) - 40))
    carrossel_fotos = ft.Row(
        scroll=ft.ScrollMode.AUTO,
        spacing=ESPACAMENTO_2,
        scroll_interval=16,
    )
    pontos_paginacao = ft.Row(
        alignment=ft.MainAxisAlignment.CENTER,
        spacing=ESPACAMENTO_1,
        visible=len(fotos) > 1,
    )
    estado_carrossel = {"indice": 0}

    def atualizar_pontos(indice=None):
        if indice is not None:
            estado_carrossel["indice"] = max(0, min(indice, len(fotos) - 1))
        for posicao, ponto in enumerate(pontos_paginacao.controls):
            ponto.width = 24 if posicao == estado_carrossel["indice"] else 8
            ponto.bgcolor = TEXTO if posicao == estado_carrossel["indice"] else TEXTO_SUAVE
        page.update()

    def ao_rolar_fotos(e):
        indice = round(e.pixels / (foto_largura + ESPACAMENTO_2))
        indice = max(0, min(indice, len(fotos) - 1))
        if indice != estado_carrossel["indice"]:
            atualizar_pontos(indice)

    async def ir_para_foto(e, indice):
        estado_carrossel["indice"] = indice
        await carrossel_fotos.scroll_to(
            offset=indice * (foto_largura + ESPACAMENTO_2),
            duration=250,
        )
        atualizar_pontos(indice)

    carrossel_fotos.on_scroll = ao_rolar_fotos
    for url in fotos:
        foto = (
            ft.Image(
                src=url,
                width=foto_largura,
                height=240,
                fit=ft.BoxFit.COVER,
                error_content=ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=64),
            )
            if url
            else ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=64)
        )
        carrossel_fotos.controls.append(
            ft.Container(
                content=foto,
                width=foto_largura,
                height=240,
                alignment=ft.Alignment(0, 0),
                bgcolor=SUPERFICIE_ELEVADA,
                border_radius=RAIO_CARTAO,
                clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            )
        )
    for indice in range(len(fotos)):
        async def clicar_ponto(e, posicao=indice):
            await ir_para_foto(e, posicao)

        pontos_paginacao.controls.append(
            ft.Container(
                width=24 if indice == 0 else 8,
                height=8,
                bgcolor=TEXTO if indice == 0 else TEXTO_SUAVE,
                border_radius=RAIO_CHIP,
                on_click=clicar_ponto,
            )
        )

    confirmacao_automatica = bool(quadra.get("confirmacao_automatica"))
    selo_confirmacao_topo = selo_confirmacao(confirmacao_automatica)

    favorito_ativo = {"valor": quadra_id in set(listar_favoritos_ids(sessao_usuario["id"]))}

    def alternar_favorito_detalhes(e):
        favorito_ativo["valor"] = alternar_favorito(sessao_usuario["id"], quadra_id)
        botao_favorito.icon = ft.Icons.FAVORITE if favorito_ativo["valor"] else ft.Icons.FAVORITE_BORDER
        botao_favorito.icon_color = TEXTO if favorito_ativo["valor"] else TEXTO_SUAVE
        botao_favorito.tooltip = "Remover dos favoritos" if favorito_ativo["valor"] else "Adicionar aos favoritos"
        page.update()

    botao_favorito = ft.IconButton(
        icon=ft.Icons.FAVORITE if favorito_ativo["valor"] else ft.Icons.FAVORITE_BORDER,
        icon_color=TEXTO if favorito_ativo["valor"] else TEXTO_SUAVE,
        tooltip="Remover dos favoritos" if favorito_ativo["valor"] else "Adicionar aos favoritos",
        width=48,
        height=48,
        on_click=alternar_favorito_detalhes,
    )

    resumo_topo = ft.Row(
        [
            ft.Column(
                [
                    ft.Text(quadra["nome"], color=TEXTO, size=TAMANHO_TITULO_TELA, weight="bold"),
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.STAR, color=TEXTO_SUAVE, size=18),
                            ft.Text(
                                f"{nota_texto} · {len(avaliacoes)} avaliações",
                                color=TEXTO_SUAVE,
                                size=TAMANHO_LEGENDA,
                            ),
                            ft.Text("·", color=TEXTO_SUAVE),
                            ft.Text(" · ".join(quadra.get("categorias", [])), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                        ],
                        wrap=True,
                        run_spacing=ESPACAMENTO_1,
                    ),
                ],
                spacing=ESPACAMENTO_1,
                expand=True,
            ),
            botao_favorito,
        ],
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    seletor_dias = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=ESPACAMENTO_1)
    grupos_horarios = ft.Column(spacing=ESPACAMENTO_2)
    resumo_selecao = ft.Text(
        "Escolha um horário disponível",
        color=TEXTO_SUAVE,
        size=TAMANHO_TEXTO,
        weight="bold",
        max_lines=2,
    )
    botao_reservar = ft.FilledButton(
        "Reservar" if confirmacao_automatica else "Solicitar horário",
        icon=ft.Icons.CALENDAR_MONTH,
        height=48,
        disabled=True,
        on_click=lambda e: abrir_confirmacao(),
    )

    valor_total = quadra["preco_hora"] * quadra["duracao_slot"] / 60

    def texto_preco(data, hora):
        cupom = cupom_para_horario(cupons, data, hora)
        if cupom is None:
            return formatar_preco(valor_total)
        com_desconto = valor_total * (100 - cupom["percentual"]) / 100
        return f"{formatar_preco(com_desconto)} (-{cupom['percentual']}%)"

    def atualizar_resumo_selecao(atualizar=True):
        if selecao["dia"] and selecao["hora"]:
            resumo_selecao.value = (
                f"{rotulo_dia(selecao['dia'])} · {selecao['hora']} · {texto_preco(selecao['dia'], selecao['hora'])}"
            )
            botao_reservar.disabled = not eh_jogador
        else:
            resumo_selecao.value = "Escolha um horário disponível"
            botao_reservar.disabled = True
        if atualizar:
            page.update()

    atualizar_resumo_selecao(atualizar=False)

    def selecionar_dia(data):
        selecao["dia"] = data
        selecao["hora"] = None
        redesenhar_horarios()
        atualizar_resumo_selecao()

    def selecionar_horario(hora):
        selecao["hora"] = hora
        redesenhar_horarios()
        atualizar_resumo_selecao()

    def redesenhar_horarios():
        seletor_dias.controls.clear()
        grupos_horarios.controls.clear()
        for dia in quadra["grade_horarios"]:
            ativo = selecao["dia"] == dia["data"]
            seletor_dias.controls.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(rotulo_dia(dia["data"], separador="\n"), color=TEXTO_ESCURO if ativo else TEXTO,
                                    weight="bold", text_align=ft.TextAlign.CENTER),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=ESPACAMENTO_1,
                    ),
                    bgcolor=LARANJA if ativo else SUPERFICIE_ELEVADA,
                    border=ft.Border.all(1, LARANJA if ativo else BORDA),
                    border_radius=RAIO_CONTROLE,
                    padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
                    on_click=lambda e, data=dia["data"]: selecionar_dia(data),
                )
            )
        dia_selecionado = next(
            (dia for dia in quadra["grade_horarios"] if dia["data"] == selecao["dia"]),
            None,
        )
        if dia_selecionado is None:
            grupos_horarios.controls.append(
                estado_vazio(ft.Icons.EVENT_BUSY, "Sem horários cadastrados", "Tente novamente mais tarde.")
            )
            return

        grupos = (("Manhã", 0, 12), ("Tarde", 12, 18), ("Noite", 18, 24))
        for nome_grupo, inicio, fim in grupos:
            slots_grupo = [
                slot for slot in dia_selecionado["slots"]
                if inicio <= int(slot["hora"].split(":", 1)[0]) < fim
            ]
            if not slots_grupo:
                continue
            botoes = []
            for slot in slots_grupo:
                selecionado = selecao["hora"] == slot["hora"]
                cupom_slot = cupom_para_horario(cupons, dia_selecionado["data"], slot["hora"]) if slot["livre"] else None
                if selecionado:
                    cor_fundo, cor_texto, cor_borda = LARANJA, TEXTO_ESCURO, LARANJA
                elif slot["livre"]:
                    cor_fundo, cor_texto, cor_borda = VERDE, TEXTO_ESCURO, VERDE
                else:
                    cor_fundo, cor_texto, cor_borda = INDISPONIVEL, TEXTO_SUAVE, INDISPONIVEL_BORDA
                botoes.append(
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Text(slot["hora"], color=cor_texto, weight="bold", size=TAMANHO_LEGENDA),
                                ft.Text(f"-{cupom_slot['percentual']}%", color=cor_texto, size=10, weight="bold"),
                            ],
                            spacing=0,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            alignment=ft.MainAxisAlignment.CENTER,
                        ) if cupom_slot else ft.Text(slot["hora"], color=cor_texto, weight="bold", size=TAMANHO_LEGENDA),
                        width=84,
                        height=48,
                        alignment=ft.Alignment(0, 0),
                        bgcolor=cor_fundo,
                        border=ft.Border.all(1, cor_borda),
                        border_radius=RAIO_CONTROLE,
                        tooltip=f"{slot['hora']} · {'Livre' if slot['livre'] else 'Indisponível'}"
                        + (f" · {cupom_slot['percentual']}% de desconto com o cupom {cupom_slot['codigo']}"
                           if cupom_slot else ""),
                        on_click=lambda e, hora=slot["hora"], livre=slot["livre"]:
                        selecionar_horario(hora) if livre and eh_jogador else None,
                    )
                )
            grupos_horarios.controls.append(
                ft.Column(
                    [
                        ft.Text(nome_grupo, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, weight="bold"),
                        ft.Row(botoes, wrap=True, spacing=ESPACAMENTO_1, run_spacing=ESPACAMENTO_1),
                    ],
                    spacing=ESPACAMENTO_1,
                )
            )
        if not any(
            slot.get("livre") for slot in dia_selecionado["slots"]
        ):
            grupos_horarios.controls.append(
                ft.Text("Não há horários disponíveis neste dia.", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)
            )

    def abrir_confirmacao():
        if not eh_jogador or not selecao["dia"] or not selecao["hora"]:
            return
        dia_escolhido = next(
            (dia for dia in quadra["grade_horarios"] if dia["data"] == selecao["dia"]), None
        )
        slot_escolhido = next(
            (slot for slot in (dia_escolhido or {}).get("slots", []) if slot["hora"] == selecao["hora"]),
            None,
        )
        if slot_escolhido is None or not slot_escolhido["livre"]:
            ctx.avisar("Este horário não está mais disponível.")
            return

        cupom_sugerido = cupom_para_horario(cupons, selecao["dia"], selecao["hora"])
        precos = {"total": valor_total, "codigo": None}
        campo_cupom = ft.TextField(
            label="Cupom de desconto", value=cupom_sugerido["codigo"] if cupom_sugerido else "",
            prefix_icon=ft.Icons.LOCAL_OFFER, width=220, dense=True,
            capitalization=ft.TextCapitalization.CHARACTERS,
        )
        texto_cupom = ft.Text(size=TAMANHO_LEGENDA)
        texto_total = ft.Text(color=TEXTO, size=TAMANHO_TEXTO, weight="bold")

        def aplicar_cupom(e=None, atualizar=True):
            codigo = (campo_cupom.value or "").strip()
            precos.update(total=valor_total, codigo=None)
            texto_cupom.value = ""
            if codigo:
                try:
                    previa = previa_preco(quadra_id, selecao["dia"], selecao["hora"], codigo)
                except ValueError as erro_cupom:
                    texto_cupom.value, texto_cupom.color = str(erro_cupom), VERMELHO_SUAVE
                else:
                    precos.update(total=previa["total"], codigo=previa["codigo"])
                    texto_cupom.value = f"Cupom aplicado: -{previa['percentual']}% ({formatar_preco(previa['desconto'])})"
                    texto_cupom.color = VERDE
            texto_total.value = (
                f"Total: {formatar_preco(precos['total'])}"
                + (f"  (de {formatar_preco(valor_total)})" if precos["codigo"] else "")
            )
            quantidade = int(quantidade_jogadores.value or "10")
            valor_por_pessoa.value = f"{formatar_preco(precos['total'] / quantidade)} por pessoa"
            if atualizar:
                page.update()

        campo_cupom.on_submit = aplicar_cupom
        campo_cupom.on_blur = aplicar_cupom
        quantidade_jogadores = ft.Dropdown(
            label="Quantos jogadores?",
            value="10",
            width=280,
            options=[ft.DropdownOption(key=str(n), text=str(n)) for n in range(2, 23)],
        )
        valor_por_pessoa = ft.Text(color=LARANJA, weight="bold")
        aplicar_cupom(atualizar=False)

        def atualizar_racha(e):
            quantidade = int(e.control.value or "10")
            valor_por_pessoa.value = f"{formatar_preco(precos['total'] / quantidade)} por pessoa"
            page.update()

        quantidade_jogadores.on_select = atualizar_racha
        politica = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.INFO_OUTLINE, color=TEXTO_SUAVE),
                    ft.Text(
                        f"Cancelamento grátis até {POLITICA_CANCELAMENTO_HORAS} horas antes do jogo",
                        color=TEXTO_SUAVE,
                        size=TAMANHO_LEGENDA,
                        weight="bold",
                    ),
                ],
                spacing=ESPACAMENTO_1,
            ),
            bgcolor=SUPERFICIE_ELEVADA,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CONTROLE,
            padding=ESPACAMENTO_2,
        )
        progresso = ft.ProgressRing(visible=False, width=20, height=20, color=LARANJA, stroke_width=2)
        texto_progresso = ft.Text("Enviando solicitação…", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, visible=False)
        linha_progresso = ft.Row([progresso, texto_progresso], visible=False, spacing=ESPACAMENTO_1)
        enviar = ft.FilledButton(
            "Reservar" if confirmacao_automatica else "Solicitar horário",
            height=48,
        )
        cancelar = ft.OutlinedButton("Voltar", height=48)
        em_envio = {"valor": False}

        async def enviar_reserva(e):
            if em_envio["valor"]:
                return
            em_envio["valor"] = True
            enviar.disabled = True
            cancelar.disabled = True
            progresso.visible = texto_progresso.visible = linha_progresso.visible = True
            page.update()
            try:
                resultado = await asyncio.to_thread(
                    solicitar_reserva,
                    quadra_id,
                    sessao_usuario["id"],
                    dia_escolhido["dia"],
                    selecao["dia"],
                    selecao["hora"],
                    int(quantidade_jogadores.value or "10"),
                    precos["codigo"],
                )
            except Exception as erro:
                ctx.fechar_dialogo()
                tratar_erro(ctx, erro, "Não foi possível enviar a reserva. Tente novamente.")
                return
            finally:
                em_envio["valor"] = False

            ctx.fechar_dialogo()
            if resultado is None:
                ctx.avisar("Este horário não está mais disponível.")
            else:
                ctx.avisar(
                    "Reserva confirmada automaticamente."
                    if resultado[1]
                    else "Solicitação enviada. Aguardando aprovação do gestor."
                )
            ctx.reconstruir_rota()

        enviar.on_click = enviar_reserva
        cancelar.on_click = lambda e: ctx.fechar_dialogo()
        ctx.abrir_dialogo(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Confirmar reserva" if confirmacao_automatica else "Solicitar reserva"),
                content=ft.Column(
                    [
                        ft.Text(
                            f"{quadra['nome']}\n{rotulo_dia(selecao['dia']).split()[0]}, {exibir_data(selecao['dia'])} · {selecao['hora']}\n"
                            f"Duração: {quadra['duracao_slot']} minutos",
                            color=TEXTO,
                            size=TAMANHO_TEXTO,
                        ),
                        ft.Row(
                            [campo_cupom, ft.TextButton("Aplicar", on_click=aplicar_cupom)],
                            wrap=True, spacing=ESPACAMENTO_1,
                        ),
                        texto_cupom,
                        texto_total,
                        quantidade_jogadores,
                        valor_por_pessoa,
                        ft.Text(
                            "Depois de reservar, use \"Rachar valor\" para chamar a galera e pagar cada um a sua parte.",
                            color=TEXTO_SUAVE,
                            size=TAMANHO_LEGENDA,
                        ),
                        politica,
                        ft.Text(
                            "A reserva será confirmada após o envio."
                            if confirmacao_automatica
                            else "A reserva ficará pendente até o gestor aprová-la.",
                            color=TEXTO_SUAVE,
                            size=TAMANHO_LEGENDA,
                        ),
                        linha_progresso,
                    ],
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                    width=min(440, max(280, (page.width or 480) - 48)),
                    spacing=ESPACAMENTO_2,
                ),
                actions=[cancelar, enviar],
            )
        )

    redesenhar_horarios()

    aba_horarios = ft.Column(
        [
            ft.Text("Escolha um dia", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
            seletor_dias,
            grupos_horarios,
        ],
        spacing=ESPACAMENTO_2,
    )

    url_maps = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(quadra["endereco"])
    comodidades = [
        ft.Container(
            content=ft.Row(
                [ft.Icon(ICONES_COMODIDADES[nome], color=TEXTO_SUAVE), ft.Text(nome, color=TEXTO)],
                spacing=ESPACAMENTO_1,
            ),
            padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
            bgcolor=SUPERFICIE_ELEVADA,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CONTROLE,
        )
        for nome in quadra.get("comodidades", [])
        if nome in ICONES_COMODIDADES
    ]
    aba_sobre = ft.Column(
        [
            ft.Text("Sobre a quadra", size=TAMANHO_TITULO_CARTAO, color=TEXTO, weight="bold"),
            ft.Text(quadra.get("descricao") or "Sem descrição informada.", color=TEXTO_SUAVE, size=TAMANHO_TEXTO),
            ft.Text(f"Categorias: {' · '.join(quadra.get('categorias', []))}", color=TEXTO_SUAVE),
            ft.Text(
                f"Funcionamento diário: {quadra['abertura']}–{quadra['fechamento']} · "
                f"reservas de {quadra['duracao_slot']} min",
                color=TEXTO_SUAVE,
            ),
            ft.Text(f"{formatar_preco(quadra['preco_hora'])} por hora", color=LARANJA, weight="bold"),
            ft.Row([selo_confirmacao(confirmacao_automatica)]),
            ft.Text("Comodidades", size=TAMANHO_TITULO_CARTAO, color=TEXTO, weight="bold"),
            ft.Row(
                comodidades or [ft.Text("Nenhuma comodidade informada.", color=TEXTO_SUAVE)],
                wrap=True,
                spacing=ESPACAMENTO_1,
                run_spacing=ESPACAMENTO_1,
            ),
            ft.Text("Endereço", size=TAMANHO_TITULO_CARTAO, color=TEXTO, weight="bold"),
            ft.Text(quadra["endereco"], color=TEXTO_SUAVE),
            ft.OutlinedButton(
                "Abrir no Google Maps",
                icon=ft.Icons.LOCATION_ON,
                height=48,
                url=url_maps,
            ),
        ],
        spacing=ESPACAMENTO_2,
    )

    def cartao_comentario(item):
        return cartao(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(item["jogador"], color=TEXTO, weight="bold", expand=True),
                            ft.Row(
                                [
                                    ft.Icon(
                                        ft.Icons.STAR if n <= item["nota"] else ft.Icons.STAR_BORDER,
                                        color=LARANJA if n <= item["nota"] else TEXTO_SUAVE, size=16,
                                    )
                                    for n in range(1, 6)
                                ],
                                spacing=0,
                                tooltip=f"{item['nota']} de 5",
                            ),
                        ],
                    ),
                    ft.Text(item["comentario"] or "Sem comentário.", color=TEXTO_SUAVE, size=TAMANHO_TEXTO),
                    ft.Text(exibir_data_hora(item["criada_em"]), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ],
                spacing=ESPACAMENTO_1,
            ),
            padding=ESPACAMENTO_2,
        )

    def barra_nota(nota, quantidade, maior):
        # Barra proporcional (uma série só, laranja); a quantidade fica escrita ao lado.
        partes = []
        if quantidade:
            partes.append(ft.Container(height=8, bgcolor=LARANJA, expand=quantidade))
        if maior - quantidade:
            partes.append(ft.Container(height=8, expand=maior - quantidade))
        return ft.Row(
            [
                ft.Text(f"{nota}★", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, width=28),
                ft.Container(
                    ft.Row(partes, spacing=0), bgcolor=SUPERFICIE_ELEVADA, border_radius=4,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS, expand=True,
                ),
                ft.Text(str(quantidade), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, width=24,
                        text_align=ft.TextAlign.RIGHT),
            ],
            spacing=ESPACAMENTO_1,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            tooltip=f"{quantidade} avaliação(ões) de {nota} estrela(s)",
        )

    maior_nota = max(resumo_notas["por_nota"].values()) or 1
    resumo_cartao = cartao(
        ft.ResponsiveRow(
            [
                ft.Column(
                    [
                        ft.Text(resumo_notas["nota"], color=TEXTO, size=40, weight="bold"),
                        ft.Row(
                            [
                                ft.Icon(
                                    ft.Icons.STAR if n <= round(resumo_notas["media"]) else ft.Icons.STAR_BORDER,
                                    color=LARANJA, size=18,
                                )
                                for n in range(1, 6)
                            ],
                            spacing=0,
                        ),
                        ft.Text(f"{resumo_notas['total']} avaliações", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    ],
                    col={"xs": 12, "sm": 4},
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=ESPACAMENTO_1,
                ),
                ft.Column(
                    [barra_nota(nota, qtd, maior_nota) for nota, qtd in resumo_notas["por_nota"].items()],
                    col={"xs": 12, "sm": 8},
                    spacing=6,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ESPACAMENTO_2,
    )

    chamada_avaliar = None
    if eh_jogador:
        minha = minha_nota
        if minha["jogou"]:
            # Tocar numa estrela já abre o diálogo com essa nota escolhida.
            estrelas_minhas, _ = seletor_estrelas(
                minha["nota"],
                ao_mudar=lambda valor: abrir_dialogo_avaliacao(
                    ctx, quadra_id, quadra["nome"], valor, minha["comentario"], editando=bool(minha["nota"])
                ),
                tamanho=34,
            )
            if minha["nota"]:
                titulo_minha = "Sua avaliação"
                texto_minha = (f"Você deu {minha['nota']} estrela(s). Toque nas estrelas para mudar a nota."
                               + ("" if minha["comentario"] else " Que tal deixar um comentário?"))
            else:
                partida = para_avaliar[0] if para_avaliar else None
                titulo_minha = "Como foi o seu jogo aqui?"
                texto_minha = (
                    (f"Você jogou em {exibir_data(partida['data'])} às {partida['hora']}. " if partida else "")
                    + "Sua nota ajuda outros jogadores a escolher."
                )
            chamada_avaliar = ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [ft.Icon(ft.Icons.RATE_REVIEW, color=LARANJA),
                             ft.Text(titulo_minha, color=TEXTO, weight="bold", expand=True)],
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.Text(texto_minha, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                        estrelas_minhas,
                        ft.TextButton(
                            "Editar comentário" if minha["comentario"] else "Escrever comentário",
                            icon=ft.Icons.EDIT_OUTLINED,
                            visible=bool(minha["nota"]),
                            on_click=lambda e: abrir_dialogo_avaliacao(
                                ctx, quadra_id, quadra["nome"], minha["nota"], minha["comentario"]
                            ),
                        ),
                    ],
                    spacing=ESPACAMENTO_1,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
                padding=ESPACAMENTO_2,
                bgcolor=SUPERFICIE_ELEVADA,
                border=ft.Border.all(1, LARANJA),
                border_radius=RAIO_CARTAO,
            )
        else:
            estrelas_bloqueadas, _ = seletor_estrelas(0, tamanho=28, ativo=False)
            chamada_avaliar = cartao(
                ft.Column(
                    [
                        ft.Row(
                            [ft.Icon(ft.Icons.LOCK_OUTLINE, color=TEXTO_SUAVE),
                             ft.Text("Avaliação liberada depois do jogo", color=TEXTO, weight="bold", expand=True)],
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.Text(
                            "Só quem já jogou aqui pode dar estrelas: faça uma reserva ou entre num racha "
                            "e avalie depois da partida.",
                            color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                        ),
                        estrelas_bloqueadas,
                    ],
                    spacing=ESPACAMENTO_1,
                ),
                padding=ESPACAMENTO_2,
            )

    lista_comentarios = ft.Column(
        [cartao_comentario(item) for item in avaliacoes[:5]], spacing=ESPACAMENTO_2
    )

    def ver_todas(e):
        lista_comentarios.controls = [cartao_comentario(item) for item in avaliacoes]
        botao_ver_todas.visible = False
        page.update()

    botao_ver_todas = ft.TextButton(
        f"Ver todas as {len(avaliacoes)} avaliações", icon=ft.Icons.EXPAND_MORE,
        on_click=ver_todas, visible=len(avaliacoes) > 5,
    )
    aba_avaliacoes = ft.Column(
        [
            resumo_cartao,
            *([chamada_avaliar] if chamada_avaliar else []),
            lista_comentarios if avaliacoes else estado_vazio(
                ft.Icons.STAR_BORDER,
                "Ainda não há avaliações",
                "Quem jogar aqui pode dar uma nota de 1 a 5 e deixar um comentário.",
            ),
            botao_ver_todas,
        ],
        spacing=ESPACAMENTO_2,
    )

    # Sem TabBarView: ele exige altura fixa, o que no celular sobrava ~130 px para os horários.
    abas = [aba_horarios, aba_sobre, aba_avaliacoes]
    corpo_aba = ft.Container(content=abas[0])

    def trocar_aba(e):
        corpo_aba.content = abas[e.control.selected_index]
        corpo_aba.update()

    tabs = ft.Tabs(
        content=ft.Column(
            [
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="Horários", icon=ft.Icons.CALENDAR_MONTH),
                        ft.Tab(label="Sobre", icon=ft.Icons.INFO_OUTLINE),
                        ft.Tab(label="Avaliações", icon=ft.Icons.STAR),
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
        length=3,
        selected_index=0,
        on_change=trocar_aba,
    )

    rodape = None
    if sessao_usuario["tipo"] == "jogador":
        rodape = ft.BottomAppBar(
            bgcolor=SUPERFICIE_ELEVADA,
            padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
            content=ft.Container(
                alignment=ft.Alignment(0, 0),
                content=ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text("Sua seleção", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                                resumo_selecao,
                            ],
                            spacing=ESPACAMENTO_1,
                            expand=True,
                        ),
                        botao_reservar,
                    ],
                    # Sem wrap: dentro de um Row com wrap, filhos com expand quebram o layout.
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                max_width=960,
            ),
        )

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Detalhes da quadra"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=960,
                alignment=ft.Alignment(0, 0),
                content=ft.Column(
                    [
                        carrossel_fotos,
                        pontos_paginacao,
                        ft.Row([resumo_topo, selo_confirmacao_topo], wrap=True, run_spacing=ESPACAMENTO_1),
                        *[
                            ft.Container(
                                content=ft.Row(
                                    [
                                        ft.Icon(ft.Icons.LOCAL_OFFER, color=TEXTO_ESCURO),
                                        ft.Text(
                                            f"{cupom['percentual']}% de desconto das {cupom['hora_inicio']} às "
                                            f"{'24:00' if cupom['hora_fim'] == '00:00' else cupom['hora_fim']} "
                                            f"até {exibir_data(cupom['valido_ate'])} · cupom {cupom['codigo']}",
                                            color=TEXTO_ESCURO, weight="bold", size=TAMANHO_LEGENDA, expand=True,
                                        ),
                                    ],
                                    spacing=ESPACAMENTO_1,
                                ),
                                bgcolor=LARANJA,
                                border_radius=RAIO_CONTROLE,
                                padding=ESPACAMENTO_2,
                                tooltip="O desconto entra sozinho quando você escolhe um horário dessa faixa.",
                            )
                            for cupom in cupons
                        ],
                        tabs,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route=f"/quadra/{quadra_id}",
        bottom_appbar=rodape,
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
