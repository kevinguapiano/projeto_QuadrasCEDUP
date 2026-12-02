"""Testes das regras de avaliação de reservas concluídas."""

import database


def test_avalia_apenas_reserva_aceita_concluida_e_do_jogador_e_recalcula_media(banco):
    primeira = banco["solicitar"]("08:00")[0]
    assert not database.avaliar_reserva(primeira, banco["jogador_id"], 5, "Ótimo")
    assert database.responder_reserva(primeira, banco["gestor_id"], True)
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=9)

    outro_jogador = database.criar_usuario(
        "avaliador_outro", "senha-avaliador-outro", "jogador", "Outro Avaliador"
    )
    assert not database.avaliar_reserva(primeira, outro_jogador["id"], 1, "Não é minha reserva")
    assert database.avaliar_reserva(primeira, banco["jogador_id"], 5, "Ótimo")
    assert not database.avaliar_reserva(primeira, banco["jogador_id"], 4, "Duplicada")

    segunda = banco["solicitar"]("10:00")[0]
    assert database.responder_reserva(segunda, banco["gestor_id"], True)
    assert not database.avaliar_reserva(segunda, banco["jogador_id"], 3, "Ainda não terminou")
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=11)
    assert database.avaliar_reserva(segunda, banco["jogador_id"], 3, "Boa")

    with database.conectar() as conexao:
        quadra = conexao.execute(
            "SELECT estrelas, nota FROM quadras WHERE id = ?", (banco["quadra_id"],)
        ).fetchone()
        total = conexao.execute(
            "SELECT COUNT(*) FROM avaliacoes WHERE quadra_id = ?", (banco["quadra_id"],)
        ).fetchone()[0]
    assert total == 2
    assert quadra["nota"] == "4,0"
    assert quadra["estrelas"] == 4
