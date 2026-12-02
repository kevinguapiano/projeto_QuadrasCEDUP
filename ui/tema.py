"""Cores, comodidades e ícones compartilhados pela interface."""

import flet as ft

# Paleta visual: laranja para ações, verde para disponibilidade/sucesso,
# âmbar para pendências e vermelho suave apenas para erros e exclusões.
FUNDO = "#121212"
SUPERFICIE = "#1E1E1E"
SUPERFICIE_ELEVADA = "#282828"
BORDA = "#333333"
TEXTO = "#F5F5F5"
TEXTO_SUAVE = "#A7A7A7"
LARANJA = "#F57C00"
VERDE = "#2E9E5B"
VERDE_ESCURO = "#205F3B"
INDISPONIVEL = "#393939"
INDISPONIVEL_BORDA = "#4A4A4A"
AMBAR = "#E6A23C"
VERMELHO_SUAVE = "#E57373"
TEXTO_ESCURO = "#171717"

# Escala tipográfica, espaçamento, bordas e áreas de toque compartilhadas.
TAMANHO_TITULO_TELA = 27
TAMANHO_TITULO_CARTAO = 18
TAMANHO_TEXTO = 14
TAMANHO_LEGENDA = 12
ESPACAMENTO_1 = 8
ESPACAMENTO_2 = 16
ESPACAMENTO_3 = 24
ESPACAMENTO_4 = 32
RAIO_CARTAO = 16
RAIO_CONTROLE = 12
RAIO_CHIP = 12
AREA_TOQUE = 44
ALTURA_MINIMA_BOTAO = 44
RAIO_BOTAO = 12
RAIO_PAINEL = 16
ESPACAMENTOS = (8, 16, 24, 32)

COMODIDADES_DISPONIVEIS = (
    "Vestiário",
    "Estacionamento",
    "Churrasqueira",
    "Iluminação",
    "Bar/Lanchonete",
    "Wi-Fi",
    "Acessibilidade",
)
ICONES_COMODIDADES = {
    "Vestiário": ft.Icons.CHECKROOM,
    "Estacionamento": ft.Icons.LOCAL_PARKING,
    "Churrasqueira": ft.Icons.OUTDOOR_GRILL,
    "Iluminação": ft.Icons.LIGHTBULB,
    "Bar/Lanchonete": ft.Icons.LOCAL_CAFE,
    "Wi-Fi": ft.Icons.WIFI,
    "Acessibilidade": ft.Icons.ACCESSIBLE,
}
