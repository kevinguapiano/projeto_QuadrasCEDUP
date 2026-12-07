"""Testes do upload de fotos, do perfil do jogador e do racha."""

from datetime import timedelta

import pytest

import armazenamento
import database

PNG_MINIMO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# --- Fotos -------------------------------------------------------------------------

@pytest.fixture
def pasta_uploads(tmp_path, monkeypatch):
    pasta = tmp_path / "uploads"
    monkeypatch.setattr(armazenamento, "PASTA_UPLOADS", pasta)
    return pasta


def test_salvar_imagem_grava_arquivo_e_devolve_caminho_publico(pasta_uploads):
    caminho = armazenamento.salvar_imagem(PNG_MINIMO)
    assert caminho.startswith("/uploads/") and caminho.endswith(".png")
    assert (pasta_uploads / caminho.removeprefix("/uploads/")).read_bytes() == PNG_MINIMO


def test_salvar_imagem_recusa_arquivo_que_nao_e_imagem(pasta_uploads):
    with pytest.raises(ValueError, match="JPG, PNG"):
        armazenamento.salvar_imagem(b"MZ isto e um executavel renomeado")


def test_salvar_imagem_recusa_arquivo_grande(pasta_uploads):
    with pytest.raises(ValueError, match="5 MB"):
        armazenamento.salvar_imagem(PNG_MINIMO + b"\x00" * armazenamento.TAMANHO_MAXIMO)


def test_cadastro_de_quadra_como_o_formulario_envia(banco):
    """O formulário não manda as colunas legadas (estrelas/nota) e manda as fotos enviadas."""
    quadra_id = database.inserir_quadra(
        {
            "nome": "Arena Nova", "preco_hora": 80.0, "categorias": ["Society"],
            "endereco": "Lages/SC", "descricao": "Nova", "foto_url": "/uploads/capa.jpg",
            "fotos_adicionais": ["/uploads/2.jpg", "/uploads/capa.jpg", "/uploads/3.png"],
            "comodidades": [], "confirmacao_automatica": False,
        },
        banco["gestor_id"],
    )
    quadra = database.obter_quadra(quadra_id)
    assert quadra["foto_url"] == "/uploads/capa.jpg"
    assert [foto["url"] for foto in quadra["fotos"]] == ["/uploads/capa.jpg", "/uploads/2.jpg", "/uploads/3.png"]


# --- Perfil ------------------------------------------------------------------------

def test_perfil_conta_partidas_e_atualiza_dados(banco):
    reserva_id = banco["solicitar"]("08:00")[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)
    banco["solicitar"]("20:00")
    banco["relogio"]["agora"] += timedelta(hours=2)  # 09:00: a partida das 08:00 já começou

    perfil = database.obter_perfil(banco["jogador_id"])
    assert (perfil["partidas"], perfil["proximas"], perfil["quadras_diferentes"]) == (1, 1, 1)
    assert perfil["quadra_preferida"]["nome"] == "Quadra de Teste"

    dados = database.atualizar_perfil(banco["jogador_id"], "  Lucas  ", "(49) 99999-0000", "/uploads/eu.png")
    assert dados == {"nome_exibicao": "Lucas", "telefone": "(49) 99999-0000", "foto_url": "/uploads/eu.png"}
    login = database.autenticar_usuario("jogador_teste", "senha-jogador-teste")
    assert (login["nome_exibicao"], login["foto_url"]) == ("Lucas", "/uploads/eu.png")


@pytest.mark.parametrize(
    ("nome", "telefone", "mensagem"),
    [("", "", "Informe como"), ("x" * 41, "", "no máximo"), ("Lucas", "1234", "DDD")],
)
def test_perfil_valida_campos(banco, nome, telefone, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        database.atualizar_perfil(banco["jogador_id"], nome, telefone)


# --- Racha -------------------------------------------------------------------------

@pytest.fixture
def racha(banco):
    reserva_id = banco["solicitar"]("18:00", jogadores_previstos=3)[0]
    amigo = database.criar_usuario("amigo", "senha-do-amigo", "jogador", "Amigo")
    outro = database.criar_usuario("outro", "senha-do-outro", "jogador", "Outro")
    codigo = database.codigo_do_racha(reserva_id, banco["jogador_id"])
    return {**banco, "reserva_id": reserva_id, "codigo": codigo, "amigo": amigo["id"], "outro": outro["id"]}


def test_codigo_do_racha_e_estavel_e_so_do_dono(racha):
    assert database.codigo_do_racha(racha["reserva_id"], racha["jogador_id"]) == racha["codigo"]
    with pytest.raises(ValueError, match="não encontrada"):
        database.codigo_do_racha(racha["reserva_id"], racha["amigo"])


def test_entrar_no_racha_divide_o_valor_e_avisa_o_dono(racha):
    assert database.entrar_no_racha(racha["codigo"], racha["amigo"]) is True
    assert database.entrar_no_racha(racha["codigo"], racha["amigo"]) is False  # já estava

    visto_pelo_amigo = database.obter_racha(racha["codigo"], racha["amigo"])
    assert visto_pelo_amigo["papel"] == "confirmado"
    assert (visto_pelo_amigo["pessoas"], visto_pelo_amigo["valor_por_pessoa"]) == (2, 50.0)
    assert database.obter_racha(racha["codigo"], racha["jogador_id"])["papel"] == "dono"
    avisos = database.listar_notificacoes(racha["jogador_id"])
    assert any(n["titulo"] == "Novo jogador no racha" and n["rota"] == f"/racha/{racha['codigo']}" for n in avisos)

    reservas = database.listar_reservas_jogador(racha["jogador_id"])
    assert reservas[0]["racha_confirmados"] == 1
    assert [r["quadra"] for r in database.listar_rachas_jogador(racha["amigo"])] == ["Quadra de Teste"]


def test_racha_respeita_limite_de_jogadores(racha):
    database.entrar_no_racha(racha["codigo"], racha["amigo"])
    database.entrar_no_racha(racha["codigo"], racha["outro"])  # 3 de 3
    terceiro = database.criar_usuario("terceiro", "senha-terceiro", "jogador")
    with pytest.raises(ValueError, match="completo"):
        database.entrar_no_racha(racha["codigo"], terceiro["id"])


def test_dono_e_gestor_nao_entram_no_proprio_racha(racha):
    with pytest.raises(ValueError, match="responsável"):
        database.entrar_no_racha(racha["codigo"], racha["jogador_id"])
    with pytest.raises(ValueError, match="jogador"):
        database.entrar_no_racha(racha["codigo"], racha["gestor_id"])


def test_convite_pelo_app_notifica_e_sair_recalcula(racha):
    assert database.convidar_para_racha(racha["reserva_id"], racha["jogador_id"], "@AMIGO") == "amigo"
    convite = database.listar_notificacoes(racha["amigo"])[0]
    assert convite["titulo"] == "Convite para racha" and convite["rota"] == f"/racha/{racha['codigo']}"
    assert database.obter_racha(racha["codigo"], racha["amigo"])["papel"] == "convidado"
    with pytest.raises(ValueError, match="Nenhum jogador"):
        database.convidar_para_racha(racha["reserva_id"], racha["jogador_id"], "nao_existe")

    database.entrar_no_racha(racha["codigo"], racha["amigo"])
    assert database.sair_do_racha(racha["codigo"], racha["amigo"]) is True
    assert database.obter_racha(racha["codigo"], racha["amigo"])["pessoas"] == 1


def test_cancelar_reserva_encerra_o_racha_e_avisa_participantes(racha):
    database.entrar_no_racha(racha["codigo"], racha["amigo"])
    ok, _ = database.cancelar_reserva(racha["reserva_id"], racha["jogador_id"])
    assert ok
    assert database.obter_racha(racha["codigo"], racha["amigo"])["aberto"] is False
    assert any(n["titulo"] == "Racha cancelado" for n in database.listar_notificacoes(racha["amigo"]))
    with pytest.raises(ValueError, match="encerrado"):
        database.entrar_no_racha(racha["codigo"], racha["outro"])
    assert database.listar_rachas_jogador(racha["amigo"]) == []
