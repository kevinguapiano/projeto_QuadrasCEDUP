"""Perfil do jogador: foto, dados de contato e números de uso."""

import asyncio

import flet as ft

from database import atualizar_perfil, obter_perfil
from ui.componentes import (
    avatar,
    botao_principal,
    campo_formulario,
    cartao,
    tratar_erro,
)
from ui.galeria_fotos import escolher_e_salvar_fotos
from ui.tema import (
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    TAMANHO_LEGENDA,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)

TAMANHO_FOTO = 96


def _indicador(icone, valor, rotulo):
    # 2 por linha no celular, 3 no tablet/computador.
    return ft.Container(
        col={"xs": 6, "md": 4},
        content=cartao(
            ft.Column(
                [
                    ft.Icon(icone, color=LARANJA),
                    ft.Text(str(valor), size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                    ft.Text(rotulo, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ],
                spacing=ESPACAMENTO_1,
            ),
            padding=ESPACAMENTO_2,
        ),
    )


def construir_tela_perfil(ctx):
    page = ctx.page
    perfil = obter_perfil(ctx.sessao_usuario["id"])
    if perfil is None:
        return ft.View([ft.AppBar(), ft.Text("Conta não encontrada.", color=VERMELHO_SUAVE)], route="/perfil")

    estado = {"foto_url": perfil["foto_url"]}
    area_foto = ft.Container(avatar(perfil["nome_exibicao"], perfil["foto_url"], TAMANHO_FOTO))
    nome = campo_formulario("Como quer ser chamado", value=perfil["nome_exibicao"], max_length=40)
    telefone = campo_formulario(
        "WhatsApp (com DDD)", value=perfil["telefone"], keyboard_type=ft.KeyboardType.PHONE,
        prefix_icon=ft.Icons.PHONE,
    )
    erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
    seletor = {"picker": None}

    def aplicar_sessao(dados):
        ctx.sessao_usuario.update(dados)

    async def trocar_foto(e):
        if seletor["picker"] is None:
            seletor["picker"] = ft.FilePicker()
        caminhos = await escolher_e_salvar_fotos(ctx, seletor["picker"], multiplas=False)
        if not caminhos:
            return
        try:
            dados = await asyncio.to_thread(
                atualizar_perfil, perfil["id"], nome.value or perfil["nome_exibicao"],
                perfil["telefone"], caminhos[0],
            )
        except Exception as falha:
            tratar_erro(ctx, falha, "Não foi possível salvar a foto.")
            return
        estado["foto_url"] = caminhos[0]
        aplicar_sessao(dados)
        area_foto.content = avatar(dados["nome_exibicao"], caminhos[0], TAMANHO_FOTO)
        ctx.avisar("Foto de perfil atualizada.")
        page.update()

    async def salvar(e):
        erro.value = ""
        try:
            dados = await asyncio.to_thread(atualizar_perfil, perfil["id"], nome.value, telefone.value)
        except Exception as falha:
            tratar_erro(ctx, falha, "Não foi possível salvar seus dados.", erro)
            return
        aplicar_sessao(dados)
        perfil["telefone"] = dados["telefone"]
        area_foto.content = avatar(dados["nome_exibicao"], estado["foto_url"], TAMANHO_FOTO)
        ctx.avisar("Perfil atualizado.")
        page.update()

    preferida = perfil["quadra_preferida"]
    cabecalho = cartao(
        ft.ResponsiveRow(
            [
                ft.Column(
                    [
                        area_foto,
                        ft.TextButton("Trocar foto", icon=ft.Icons.PHOTO_CAMERA_OUTLINED, on_click=trocar_foto),
                    ],
                    col={"xs": 12, "sm": 4},
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=ESPACAMENTO_1,
                ),
                ft.Column(
                    [
                        ft.Text(perfil["nome_exibicao"], size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        ft.Text(f"@{perfil['usuario']} · jogador", color=TEXTO_SUAVE),
                        ft.Text(
                            f"Quadra preferida: {preferida['nome']} ({preferida['vezes']}x)"
                            if preferida else "Você ainda não jogou nenhuma partida confirmada.",
                            color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                        ),
                    ],
                    col={"xs": 12, "sm": 8},
                    spacing=ESPACAMENTO_1,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ESPACAMENTO_3,
    )

    numeros = ft.ResponsiveRow(
        [
            _indicador(ft.Icons.SPORTS_SOCCER, perfil["partidas"], "partidas jogadas"),
            _indicador(ft.Icons.EVENT_AVAILABLE, perfil["proximas"], "reservas futuras"),
            _indicador(ft.Icons.GROUPS, perfil["rachas"], "rachas com amigos"),
            _indicador(ft.Icons.STADIUM, perfil["quadras_diferentes"], "quadras diferentes"),
            _indicador(ft.Icons.STAR_OUTLINE, perfil["avaliacoes"], "avaliações feitas"),
            _indicador(ft.Icons.FAVORITE_BORDER, perfil["favoritas"], "quadras favoritas"),
        ],
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_2,
    )

    dados_conta = cartao(
        ft.Column(
            [
                ft.Text("Seus dados", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                ft.Text(
                    "O WhatsApp aparece para o gestor das quadras que você reservar.",
                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                ),
                nome,
                telefone,
                erro,
                ft.Row([botao_principal("Salvar dados", salvar, ft.Icons.SAVE)], alignment=ft.MainAxisAlignment.END),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_3,
    )

    atalhos = ft.Row(
        [
            ft.OutlinedButton(
                "Minhas reservas", icon=ft.Icons.EVENT_NOTE, height=48,
                on_click=lambda e: ctx.navegar("/minhas-reservas"),
            ),
        ]
        + (
            [ft.OutlinedButton(
                f"Ver {preferida['nome']}", icon=ft.Icons.STADIUM, height=48,
                on_click=lambda e: ctx.navegar(f"/quadra/{preferida['id']}"),
            )]
            if preferida else []
        ),
        wrap=True,
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_1,
    )

    return ft.View(
        [
            ft.AppBar(title=ft.Text("Meu perfil"), bgcolor=ft.Colors.TRANSPARENT, actions=ctx.acoes_appbar()),
            ft.Container(
                max_width=820,
                content=ft.Column([cabecalho, numeros, dados_conta, atalhos], spacing=ESPACAMENTO_2),
            ),
        ],
        route="/perfil",
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
