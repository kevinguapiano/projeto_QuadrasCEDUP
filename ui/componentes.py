"""Componentes visuais e formatadores reutilizados pelas telas."""

import asyncio
from datetime import datetime

import flet as ft

from ui.tema import (
    BORDA,
    COMODIDADES_DISPONIVEIS,
    AMBAR,
    ESPACAMENTO_2,
    ICONES_COMODIDADES,
    INDISPONIVEL,
    LARANJA,
    SUPERFICIE,
    TEXTO,
    TEXTO_ESCURO,
    ESPACAMENTO_1,
    VERDE,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_LEGENDA,
    AREA_TOQUE,
    RAIO_CARTAO,
    RAIO_CONTROLE,
    SUPERFICIE_ELEVADA,
    VERDE_ESCURO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)


def botao_principal(rotulo, on_click, icone=None, largura=210, cor=LARANJA):
    return ft.FilledButton(
        content=rotulo,
        icon=icone,
        on_click=on_click,
        width=largura,
        height=AREA_TOQUE,
        bgcolor=cor,
        color=TEXTO_ESCURO,
    )


def cartao(content, padding=16, **kwargs):
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        **kwargs,
    )


def _extrair_bairro(endereco):
    partes = [parte.strip() for parte in (endereco or "").split(",") if parte.strip()]
    if len(partes) >= 2:
        bairro = partes[-2]
        if bairro.casefold().startswith("bairro "):
            bairro = bairro[7:].strip()
        return bairro
    return "Lages"


def cartao_quadra(
    ctx,
    quadra,
    proximos_horarios=None,
    favorita=False,
    on_favorito=None,
    largura=None,
    rebook_hora=None,
):
    """Vitrine clicável de quadra, com favorito e seleção direta de horário."""
    proximos_horarios = list(proximos_horarios or [])[:3]
    estado_favorito = {"ativo": bool(favorita)}
    estado_clique = {"secundario": False}

    async def limpar_sinal_clique():
        await asyncio.sleep(0.12)
        estado_clique["secundario"] = False

    def sinalizar_clique_secundario():
        estado_clique["secundario"] = True
        ctx.page.run_task(limpar_sinal_clique)

    def abrir_detalhes(e):
        if estado_clique["secundario"]:
            estado_clique["secundario"] = False
            return
        ctx.navegar(f"/quadra/{quadra['id']}")

    def alternar(e):
        sinalizar_clique_secundario()
        if on_favorito:
            estado_favorito["ativo"] = not estado_favorito["ativo"]
        else:
            from database import alternar_favorito

            estado_favorito["ativo"] = alternar_favorito(
                ctx.sessao_usuario["id"], quadra["id"]
            )
        botao_favorito.icon = (
            ft.Icons.FAVORITE if estado_favorito["ativo"] else ft.Icons.FAVORITE_BORDER
        )
        botao_favorito.icon_color = TEXTO if estado_favorito["ativo"] else TEXTO_SUAVE
        botao_favorito.tooltip = (
            "Remover dos favoritos" if estado_favorito["ativo"] else "Adicionar aos favoritos"
        )
        if on_favorito:
            on_favorito(e, quadra["id"])
            return
        ctx.page.update()

    def selecionar_horario(e, horario):
        sinalizar_clique_secundario()
        ctx.selecao_pendente = {
            "quadra_id": quadra["id"],
            "data": horario["data"],
            "hora": horario["hora"],
        }
        ctx.navegar(f"/quadra/{quadra['id']}")

    def reservar_novamente(e):
        sinalizar_clique_secundario()
        ctx.reservar_novamente(quadra["id"], rebook_hora)

    imagem = (
        ft.Image(
            src=quadra.get("foto_url", ""),
            fit=ft.BoxFit.COVER,
            error_content=ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=48),
            expand=True,
        )
        if quadra.get("foto_url")
            else ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=48)
    )
    botao_favorito = ft.IconButton(
        icon=ft.Icons.FAVORITE if estado_favorito["ativo"] else ft.Icons.FAVORITE_BORDER,
        icon_color=TEXTO if estado_favorito["ativo"] else TEXTO_SUAVE,
        tooltip="Remover dos favoritos" if estado_favorito["ativo"] else "Adicionar aos favoritos",
        width=AREA_TOQUE,
        height=AREA_TOQUE,
        on_click=alternar,
    )
    acoes_foto = [
        ft.Container(
            content=botao_favorito,
            bgcolor="#AA121212",
            border_radius=RAIO_CARTAO,
            right=8,
            top=8,
        )
    ]
    if (
        ctx.sessao_usuario.get("tipo") == "gestor"
        and quadra.get("owner_id") == ctx.sessao_usuario.get("id")
    ):
        botao_excluir = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=VERMELHO_SUAVE,
            tooltip="Excluir quadra",
            width=AREA_TOQUE,
            height=AREA_TOQUE,
            on_click=lambda e: ctx.excluir_quadra(e, quadra["id"]),
        )
        acoes_foto.append(
            ft.Container(
                content=botao_excluir,
                bgcolor="#AA121212",
                border_radius=RAIO_CARTAO,
                right=8,
                top=56,
            )
        )
    foto_com_favorito = ft.Stack(
        controls=[
            ft.Container(
                content=imagem,
                bgcolor=SUPERFICIE_ELEVADA,
                alignment=ft.Alignment(0, 0),
                left=0,
                top=0,
                right=0,
                bottom=0,
            ),
            *acoes_foto,
        ],
        width=largura,
        height=140,
        fit=ft.StackFit.EXPAND,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )

    nota = str(quadra.get("nota") or "0,0")
    quantidade_avaliacoes = int(quadra.get("total_avaliacoes") or 0)
    avaliacao = (
        ft.Text(
            f"★ {nota} ({quantidade_avaliacoes})",
            color=TEXTO_SUAVE,
            size=TAMANHO_LEGENDA,
            weight="bold",
        )
        if quantidade_avaliacoes
        else ft.Text("Novo", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, weight="bold")
    )
    titulo = ft.Row(
        [
            ft.Text(
                quadra["nome"],
                color=TEXTO,
                size=TAMANHO_TITULO_CARTAO,
                weight="bold",
                max_lines=1,
                expand=True,
            ),
            avaliacao,
        ],
        spacing=ESPACAMENTO_2,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    categorias = " · ".join(quadra.get("categorias", []))
    bairro = _extrair_bairro(quadra.get("endereco", ""))
    linha_secundaria = ft.Row(
        [
            ft.Text(
                f"{categorias} · {bairro}",
                color=TEXTO_SUAVE,
                size=TAMANHO_LEGENDA,
                max_lines=2,
                expand=True,
            ),
            ft.Text(
                f"{formatar_preco(quadra['preco_hora'])}/h",
                color=LARANJA,
                size=TAMANHO_LEGENDA,
                weight="bold",
            ),
        ],
        spacing=ESPACAMENTO_2,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    confirmacao_automatica = bool(quadra.get("confirmacao_automatica"))
    selo = ft.Container(
        content=ft.Row(
            [
                ft.Icon(
                    ft.Icons.CHECK_CIRCLE if confirmacao_automatica else ft.Icons.SCHEDULE,
                    color=VERDE if confirmacao_automatica else AMBAR,
                    size=16,
                ),
                ft.Text(
                    "Confirmação imediata" if confirmacao_automatica else "Sujeita à aprovação",
                    color=VERDE if confirmacao_automatica else AMBAR,
                    size=TAMANHO_LEGENDA,
                    weight="bold",
                ),
            ],
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        bgcolor=VERDE_ESCURO if confirmacao_automatica else SUPERFICIE_ELEVADA,
        border=ft.Border.all(1, VERDE if confirmacao_automatica else AMBAR),
        border_radius=RAIO_CONTROLE,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_1, vertical=ESPACAMENTO_1),
    )

    comodidades = ft.Row(
        [
            ft.Icon(ICONES_COMODIDADES[nome], color=TEXTO_SUAVE, size=18, tooltip=nome)
            for nome in quadra.get("comodidades", [])[:3]
            if nome in ICONES_COMODIDADES
        ],
        spacing=ESPACAMENTO_2,
    )
    controles_horario = (
            [
                ft.Container(
                    content=ft.Text(
                        horario["hora"],
                        color=TEXTO_ESCURO,
                        size=TAMANHO_LEGENDA,
                        weight="bold",
                    ),
                    bgcolor=VERDE,
                    border_radius=RAIO_CHIP,
                    padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
                    height=AREA_TOQUE,
                    alignment=ft.Alignment(0, 0),
                    tooltip=f"Reservar às {horario['hora']}",
                    on_click=lambda e, item=horario: selecionar_horario(e, item),
                )
                for horario in proximos_horarios
            ]
            if proximos_horarios
            else [
                ft.Container(
                    content=ft.Text("Sem horários hoje", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    bgcolor=INDISPONIVEL,
                    border=ft.Border.all(1, BORDA),
                    border_radius=RAIO_CHIP,
                    padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
                    height=AREA_TOQUE,
                    alignment=ft.Alignment(0, 0),
                )
            ]
        )
    if rebook_hora:
        controles_horario.append(
            ft.OutlinedButton(
                "Reservar de novo",
                icon=ft.Icons.REPLAY,
                height=AREA_TOQUE,
                on_click=reservar_novamente,
            )
        )
    chips_horario = ft.Row(
        controls=controles_horario,
        spacing=ESPACAMENTO_1,
        wrap=True,
        run_spacing=ESPACAMENTO_1,
    )

    return ft.Container(
        width=largura,
        content=ft.Column(
            [
                foto_com_favorito,
                ft.Container(
                    content=ft.Column(
                        [titulo, linha_secundaria, selo, comodidades, chips_horario],
                        spacing=ESPACAMENTO_1,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    padding=ESPACAMENTO_2,
                ),
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        on_click=abrir_detalhes,
    )


def campo_formulario(rotulo, **kwargs):
    return ft.TextField(
        label=rotulo,
        border_radius=RAIO_CONTROLE,
        bgcolor=SUPERFICIE,
        border_color=BORDA,
        focused_border_color=LARANJA,
        **kwargs,
    )


def formatar_preco(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


def exibir_data(data):
    try:
        return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return data


def criar_checkboxes_comodidades(selecionadas=()):
    selecionadas = set(selecionadas or ())
    return [
        ft.Checkbox(
            label=nome,
            value=nome in selecionadas,
            fill_color=TEXTO_SUAVE,
            check_color=TEXTO,
        )
        for nome in COMODIDADES_DISPONIVEIS
    ]


def listar_comodidades_selecionadas(checkboxes):
    return [checkbox.label for checkbox in checkboxes if checkbox.value]


def estado_vazio(
    icone, titulo, texto, rotulo_botao=None, ao_clicar=None
):
    """Cartão consistente para listas sem resultados, com ação opcional."""
    controles = [
        ft.Icon(icone, color=TEXTO_SUAVE, size=40),
        ft.Text(titulo, color=TEXTO, size=TAMANHO_TITULO_CARTAO, weight="bold", text_align=ft.TextAlign.CENTER),
        ft.Text(texto, color=TEXTO_SUAVE, size=TAMANHO_TEXTO, text_align=ft.TextAlign.CENTER),
    ]
    if rotulo_botao:
        controles.append(
            ft.OutlinedButton(
                rotulo_botao,
                icon=ft.Icons.ARROW_FORWARD,
                on_click=ao_clicar,
                height=AREA_TOQUE,
                disabled=ao_clicar is None,
            )
        )
    return cartao(
        ft.Column(
            controles,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        padding=24,
    )


def skeleton_cartao(largura=None, altura=224):
    """Placeholder de cartão com retângulos neutros para estados de carregamento."""
    return ft.Container(
        width=largura,
        height=altura,
        padding=ESPACAMENTO_2,
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        content=ft.Column(
            [
                ft.Container(height=88, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=180, height=16, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=220, height=12, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=120, height=12, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
            ],
            spacing=ESPACAMENTO_2,
        ),
    )
