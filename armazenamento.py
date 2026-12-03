"""Armazenamento das fotos enviadas pelo app (quadras e perfis).

As imagens ficam em assets/uploads, que o Flet serve como arquivos estáticos;
no banco guardamos só o caminho público, por exemplo "/uploads/ab12cd.jpg".
"""

import os
import secrets
from pathlib import Path

PASTA_ASSETS = Path(__file__).resolve().parent / "assets"
PASTA_UPLOADS = Path(os.environ.get("QUADRA_UPLOADS_DIR") or PASTA_ASSETS / "uploads")
PREFIXO_PUBLICO = "/uploads/"
TAMANHO_MAXIMO = 5 * 1024 * 1024  # 5 MB por foto
EXTENSOES_PERMITIDAS = ["jpg", "jpeg", "png", "webp", "gif"]

# Assinatura (primeiros bytes) de cada formato aceito.
_ASSINATURAS = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
)


def _formato(conteudo):
    for assinatura, formato in _ASSINATURAS:
        if conteudo.startswith(assinatura):
            return formato
    if conteudo[:4] == b"RIFF" and conteudo[8:12] == b"WEBP":
        return "webp"
    return None


def salvar_imagem(conteudo):
    """Valida e grava a imagem; devolve o caminho público. Levanta ValueError se inválida."""
    if not conteudo:
        raise ValueError("Não foi possível ler a foto escolhida.")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise ValueError("Cada foto pode ter no máximo 5 MB.")
    formato = _formato(conteudo)
    if formato is None:
        # Confere o conteúdo, não só o nome: um .jpg renomeado de outro tipo é recusado.
        raise ValueError("Envie uma imagem JPG, PNG, WEBP ou GIF.")
    PASTA_UPLOADS.mkdir(parents=True, exist_ok=True)
    nome = f"{secrets.token_hex(12)}.{formato}"
    (PASTA_UPLOADS / nome).write_bytes(conteudo)
    return PREFIXO_PUBLICO + nome


def eh_upload(caminho):
    return (caminho or "").startswith(PREFIXO_PUBLICO)
