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
    assert database.avaliar_reserva(primeira, banco["jogador_id"], 4, "Mudei de ideia")  # edita

    segunda = banco["solicitar"]("10:00")[0]
    assert database.responder_reserva(segunda, banco["gestor_id"], True)
    assert not database.avaliar_reserva(segunda, banco["jogador_id"], 3, "Ainda não terminou")
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=11)
    assert database.avaliar_reserva(segunda, banco["jogador_id"], 3, "Boa")

    # Uma avaliação por jogador em cada quadra: a última nota vale.
    quadra = database.obter_quadra(banco["quadra_id"])
    assert quadra["total_avaliacoes"] == 1
    assert quadra["nota"] == "3,0"
    assert quadra["estrelas"] == 3
