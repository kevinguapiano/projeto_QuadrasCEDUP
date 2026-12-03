"""Acesso ao banco SQLite local do Quadra Search."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo


DB_PATH = Path(
    os.environ.get("QUADRA_DB_PATH", Path(__file__).resolve().with_name("quadras.db"))
)
ITERACOES_HASH = 310_000
FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")
POLITICA_CANCELAMENTO_HORAS = 2
DIAS_GRADE = 14
DIAS_HISTORICO = 30
TIPOS_USUARIO = ("jogador", "gestor")
MINUTOS_DIA = 24 * 60

COLUNAS_QUADRAS = (
    "id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao, owner_id, "
    "foto_url, abertura, fechamento, duracao_slot, comodidades, confirmacao_automatica, ativa"
)
SQL_TABELA_QUADRAS = """CREATE TABLE IF NOT EXISTS {nome} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    preco_hora REAL NOT NULL CHECK (preco_hora > 0),
    estrelas INTEGER NOT NULL DEFAULT 0,
    nota TEXT NOT NULL DEFAULT '0,0',
    categorias TEXT NOT NULL,
    endereco TEXT NOT NULL,
    descricao TEXT NOT NULL,
    owner_id INTEGER REFERENCES usuarios(id),
    foto_url TEXT NOT NULL DEFAULT '',
    abertura TEXT NOT NULL DEFAULT '08:00',
    fechamento TEXT NOT NULL DEFAULT '00:00',
    duracao_slot INTEGER NOT NULL DEFAULT 60,
    comodidades TEXT NOT NULL DEFAULT '[]',
    confirmacao_automatica INTEGER NOT NULL DEFAULT 0,
    ativa INTEGER NOT NULL DEFAULT 1
)"""

# Data da última renovação da grade, para não repetir o trabalho a cada tela aberta.
_ultima_renovacao = {"data": None}


def _caminho_banco():
    """Resolve o banco a cada conexão para permitir configuração isolada nos testes."""
    return Path(os.environ.get("QUADRA_DB_PATH", DB_PATH))


def agora_local():
    return datetime.now(FUSO_LOCAL)


def inicio_horario(data, hora):
    """Converte data (AAAA-MM-DD) e hora (HH:MM) em datetime no fuso de Lages."""
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO_LOCAL)
    except (TypeError, ValueError):
        return None


def _minutos(hora, fim=False):
    """Converte HH:MM em minutos; como fim de faixa, 00:00 significa meia-noite (24:00)."""
    total = int(hora[:2]) * 60 + int(hora[3:5])
    if not 0 <= total < MINUTOS_DIA or hora[2] != ":":
        raise ValueError("Informe horários válidos no formato HH:MM.")
    return MINUTOS_DIA if fim and total == 0 else total


def _sobrepoe(hora_slot, duracao, hora_inicio, hora_fim):
    """Indica se o slot [hora_slot, +duracao) cruza a faixa [hora_inicio, hora_fim)."""
    inicio_slot = _minutos(hora_slot)
    return inicio_slot < _minutos(hora_fim, fim=True) and inicio_slot + duracao > _minutos(hora_inicio)


def _data_br(data):
    """'2026-12-03' -> '03/12/2026' para as mensagens das notificações."""
    try:
        return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return data


def _notificar(conexao, usuario_id, titulo, mensagem, rota):
    conexao.execute(
        "INSERT INTO notificacoes (usuario_id, titulo, mensagem, rota) VALUES (?, ?, ?, ?)",
        (usuario_id, titulo, mensagem, rota),
    )


def _avisar_racha(conexao, reserva_id, titulo, mensagem):
    """Notifica quem entrou (ou foi chamado) para o racha de uma reserva."""
    for participante in conexao.execute(
        "SELECT usuario_id FROM racha_participantes WHERE reserva_id = ?", (reserva_id,)
    ).fetchall():
        _notificar(conexao, participante["usuario_id"], titulo, mensagem, "/minhas-reservas")


def _desfazer_reserva(conexao, reserva_id):
    """Ao cancelar ou recusar: devolve o uso do cupom e estorna o que foi pago no racha."""
    reserva = conexao.execute("SELECT cupom_codigo FROM reservas WHERE id = ?", (reserva_id,)).fetchone()
    if reserva is not None and reserva["cupom_codigo"]:
        conexao.execute(
            "UPDATE cupons SET usos = usos - 1 WHERE codigo = ? AND usos > 0", (reserva["cupom_codigo"],)
        )
    pagos = conexao.execute(
        "SELECT usuario_id, valor FROM pagamentos_racha WHERE reserva_id = ? AND status = 'pago'",
        (reserva_id,),
    ).fetchall()
    conexao.execute(
        "UPDATE pagamentos_racha SET status = 'estornado' WHERE reserva_id = ? AND status = 'pago'",
        (reserva_id,),
    )
    for pagamento in pagos:
        _notificar(
            conexao, pagamento["usuario_id"], "Pagamento estornado",
            f"Os {_formatar_valor(pagamento['valor'])} que você pagou no racha foram devolvidos "
            "(pagamento simulado).",
            "/minhas-reservas",
        )


def _migrar_quadras_autoincrement():
    """Recria quadras preservando IDs e referências das tabelas dependentes."""
    conexao = sqlite3.connect(_caminho_banco(), timeout=10)
    try:
        conexao.execute("PRAGMA foreign_keys = OFF")
        conexao.execute("BEGIN IMMEDIATE")
        registro = conexao.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'quadras'"
        ).fetchone()
        if registro is None or "AUTOINCREMENT" in registro[0].upper():
            conexao.commit()
            return

        conexao.execute(SQL_TABELA_QUADRAS.format(nome="quadras_nova"))
        conexao.execute(
            f"INSERT INTO quadras_nova ({COLUNAS_QUADRAS}) SELECT {COLUNAS_QUADRAS} FROM quadras"
        )
        conexao.execute("DROP TABLE quadras")
        conexao.execute("ALTER TABLE quadras_nova RENAME TO quadras")
        conexao.commit()
        conexao.execute("PRAGMA foreign_keys = ON")
        problemas_fk = conexao.execute("PRAGMA foreign_key_check").fetchall()
        if problemas_fk:
            raise sqlite3.IntegrityError("A migração de quadras gerou referências inválidas.")
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


@contextmanager
def conectar():
    conexao = sqlite3.connect(_caminho_banco(), timeout=10)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    try:
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def _gerar_hash(senha, salt=None):
    salt = salt or secrets.token_bytes(16)
    senha_hash = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES_HASH)
    return salt.hex(), senha_hash.hex()


def inicializar_banco(incluir_dados_exemplo=True):
    with conectar() as conexao:
        conexao.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT NOT NULL COLLATE NOCASE UNIQUE,
                nome_exibicao TEXT NOT NULL DEFAULT '',
                telefone TEXT NOT NULL DEFAULT '',
                salt TEXT NOT NULL,
                senha_hash TEXT NOT NULL,
                tipo TEXT NOT NULL CHECK (tipo IN ('jogador', 'gestor'))
            );

            """
            + SQL_TABELA_QUADRAS.format(nome="quadras")
            + """;

            CREATE TABLE IF NOT EXISTS horarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                dia TEXT NOT NULL,
                data TEXT NOT NULL,
                hora TEXT NOT NULL,
                livre INTEGER NOT NULL CHECK (livre IN (0, 1)),
                UNIQUE (quadra_id, data, hora)
            );

            CREATE TABLE IF NOT EXISTS fotos_quadra (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                url TEXT NOT NULL,
                ordem INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bloqueios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                owner_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                data TEXT NOT NULL,
                hora_inicio TEXT NOT NULL,
                hora_fim TEXT NOT NULL,
                motivo TEXT NOT NULL CHECK (motivo IN ('Manutenção', 'Uso próprio')),
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reservas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                jogador_id INTEGER NOT NULL REFERENCES usuarios(id),
                dia TEXT NOT NULL,
                data TEXT NOT NULL,
                hora TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pendente'
                    CHECK (status IN ('pendente', 'aceita', 'recusada', 'cancelada')),
                duracao_minutos INTEGER NOT NULL DEFAULT 60,
                valor_total REAL NOT NULL DEFAULT 0,
                jogadores_previstos INTEGER NOT NULL DEFAULT 10,
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS notificacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                titulo TEXT NOT NULL,
                mensagem TEXT NOT NULL,
                rota TEXT NOT NULL DEFAULT '',
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                lida_em TEXT
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_reserva_horario_ativo
            ON reservas(quadra_id, data, hora)
            WHERE status IN ('pendente', 'aceita');
            """
        )

        # Migra bancos já criados em versões anteriores do protótipo.
        colunas_usuario = {linha["name"] for linha in conexao.execute("PRAGMA table_info(usuarios)")}
        for nome, definicao in (
            ("nome_exibicao", "TEXT NOT NULL DEFAULT ''"),
            ("telefone", "TEXT NOT NULL DEFAULT ''"),
            ("foto_url", "TEXT NOT NULL DEFAULT ''"),
        ):
            if nome not in colunas_usuario:
                conexao.execute(f"ALTER TABLE usuarios ADD COLUMN {nome} {definicao}")

        colunas_quadra = {linha["name"] for linha in conexao.execute("PRAGMA table_info(quadras)")}
        for nome, definicao in (
            ("owner_id", "INTEGER REFERENCES usuarios(id)"),
            ("foto_url", "TEXT NOT NULL DEFAULT ''"),
            ("abertura", "TEXT NOT NULL DEFAULT '08:00'"),
            ("fechamento", "TEXT NOT NULL DEFAULT '00:00'"),
            ("duracao_slot", "INTEGER NOT NULL DEFAULT 60"),
            ("comodidades", "TEXT NOT NULL DEFAULT '[]'"),
            ("confirmacao_automatica", "INTEGER NOT NULL DEFAULT 0"),
            ("ativa", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if nome not in colunas_quadra:
                conexao.execute(f"ALTER TABLE quadras ADD COLUMN {nome} {definicao}")

        schema_reservas = conexao.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'reservas'"
        ).fetchone()["sql"]
        if "cancelada" not in schema_reservas:
            conexao.execute("DROP INDEX IF EXISTS idx_reserva_horario_ativo")
            conexao.execute("ALTER TABLE reservas RENAME TO reservas_anteriores")
            conexao.execute(
                """CREATE TABLE reservas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                    jogador_id INTEGER NOT NULL REFERENCES usuarios(id),
                    dia TEXT NOT NULL,
                    data TEXT NOT NULL,
                    hora TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pendente'
                        CHECK (status IN ('pendente', 'aceita', 'recusada', 'cancelada')),
                    duracao_minutos INTEGER NOT NULL DEFAULT 60,
                    valor_total REAL NOT NULL DEFAULT 0,
                    jogadores_previstos INTEGER NOT NULL DEFAULT 10,
                    criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            conexao.execute(
                """INSERT INTO reservas
                   (id, quadra_id, jogador_id, dia, data, hora, status, duracao_minutos, valor_total, jogadores_previstos, criada_em)
                   SELECT id, quadra_id, jogador_id, dia, data, hora, status, 60, 0, 10, criada_em
                   FROM reservas_anteriores"""
            )
            conexao.execute("DROP TABLE reservas_anteriores")
            conexao.execute(
                """CREATE UNIQUE INDEX idx_reserva_horario_ativo
                   ON reservas(quadra_id, data, hora)
                   WHERE status IN ('pendente', 'aceita')"""
            )

        colunas_reserva = {linha["name"] for linha in conexao.execute("PRAGMA table_info(reservas)")}
        if "duracao_minutos" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN duracao_minutos INTEGER NOT NULL DEFAULT 60")
        if "valor_total" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN valor_total REAL NOT NULL DEFAULT 0")
        if "jogadores_previstos" not in colunas_reserva:
            conexao.execute(
                "ALTER TABLE reservas ADD COLUMN jogadores_previstos INTEGER NOT NULL DEFAULT 10"
            )
        if "codigo_racha" not in colunas_reserva:
            # Código do link de convite (/racha/<codigo>), criado quando o dono abre o racha.
            conexao.execute("ALTER TABLE reservas ADD COLUMN codigo_racha TEXT")
        conexao.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_reserva_codigo_racha ON reservas(codigo_racha)"
        )
        conexao.execute(
            """CREATE TABLE IF NOT EXISTS racha_participantes (
                reserva_id INTEGER NOT NULL REFERENCES reservas(id) ON DELETE CASCADE,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                status TEXT NOT NULL CHECK (status IN ('convidado', 'confirmado')),
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (reserva_id, usuario_id)
            )"""
        )
        conexao.execute(
            """UPDATE reservas SET valor_total = (
                   SELECT q.preco_hora * reservas.duracao_minutos / 60.0
                   FROM quadras q WHERE q.id = reservas.quadra_id
               ) WHERE valor_total = 0"""
        )

        conexao.execute(
            """CREATE TABLE IF NOT EXISTS pagamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reserva_id INTEGER NOT NULL UNIQUE REFERENCES reservas(id) ON DELETE CASCADE,
                valor REAL NOT NULL,
                moeda TEXT NOT NULL DEFAULT 'BRL',
                status TEXT NOT NULL DEFAULT 'aguardando_integracao'
                    CHECK (status IN ('aguardando_integracao', 'pendente', 'pago', 'cancelado', 'falhou')),
                metodo TEXT,
                gateway TEXT,
                referencia_gateway TEXT,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )

        # Cada jogador da partida (responsável ou quem entrou no racha) avalia uma vez.
        sql_avaliacoes = """CREATE TABLE IF NOT EXISTS {nome} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reserva_id INTEGER NOT NULL REFERENCES reservas(id) ON DELETE CASCADE,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                jogador_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                nota INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
                comentario TEXT NOT NULL DEFAULT '',
                criada_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (reserva_id, jogador_id)
            )"""
        existente = conexao.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'avaliacoes'"
        ).fetchone()
        if existente is not None and "UNIQUE (reserva_id, jogador_id)" not in existente["sql"]:
            conexao.execute(sql_avaliacoes.format(nome="avaliacoes_nova"))
            conexao.execute(
                """INSERT INTO avaliacoes_nova (id, reserva_id, quadra_id, jogador_id, nota, comentario, criada_em)
                   SELECT id, reserva_id, quadra_id, jogador_id, nota, comentario, criada_em FROM avaliacoes"""
            )
            conexao.execute("DROP TABLE avaliacoes")
            conexao.execute("ALTER TABLE avaliacoes_nova RENAME TO avaliacoes")
        conexao.execute(sql_avaliacoes.format(nome="avaliacoes"))
        # Uma avaliação por jogador em cada quadra (editável). Bancos antigos podiam ter
        # várias (uma por reserva): fica só a mais recente de cada jogador.
        tem_indice = conexao.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = 'idx_avaliacao_quadra_jogador'"
        ).fetchone()
        if tem_indice is None:
            conexao.execute(
                """DELETE FROM avaliacoes WHERE id NOT IN (
                       SELECT MAX(id) FROM avaliacoes GROUP BY quadra_id, jogador_id)"""
            )
            conexao.execute(
                "CREATE UNIQUE INDEX idx_avaliacao_quadra_jogador ON avaliacoes (quadra_id, jogador_id)"
            )

        if "cupom_codigo" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN cupom_codigo TEXT")
        if "desconto" not in colunas_reserva:
            conexao.execute("ALTER TABLE reservas ADD COLUMN desconto REAL NOT NULL DEFAULT 0")
        conexao.execute(
            """CREATE TABLE IF NOT EXISTS cupons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                codigo TEXT NOT NULL COLLATE NOCASE UNIQUE,
                percentual INTEGER NOT NULL CHECK (percentual BETWEEN 5 AND 50),
                hora_inicio TEXT NOT NULL,
                hora_fim TEXT NOT NULL,
                valido_ate TEXT NOT NULL,
                limite_usos INTEGER,
                usos INTEGER NOT NULL DEFAULT 0,
                ativo INTEGER NOT NULL DEFAULT 1,
                criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        # Pagamento simulado da parte de cada pessoa no racha (nenhum dinheiro de verdade).
        conexao.execute(
            """CREATE TABLE IF NOT EXISTS pagamentos_racha (
                reserva_id INTEGER NOT NULL REFERENCES reservas(id) ON DELETE CASCADE,
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                valor REAL NOT NULL,
                metodo TEXT NOT NULL CHECK (metodo IN ('pix', 'cartao')),
                status TEXT NOT NULL DEFAULT 'pago' CHECK (status IN ('pago', 'estornado')),
                transacao TEXT NOT NULL,
                pago_em TEXT NOT NULL,
                PRIMARY KEY (reserva_id, usuario_id)
            )"""
        )

        conexao.execute(
            """CREATE TABLE IF NOT EXISTS favoritos (
                usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                quadra_id INTEGER NOT NULL REFERENCES quadras(id) ON DELETE CASCADE,
                PRIMARY KEY (usuario_id, quadra_id)
            )"""
        )

        if incluir_dados_exemplo:
            ids_demo = _criar_contas_demo(conexao)
            # Quadras legadas sem dono passam para o gestor demonstrativo.
            conexao.execute(
                "UPDATE quadras SET owner_id = ? WHERE owner_id IS NULL", (ids_demo["gestor"],)
            )

    _migrar_quadras_autoincrement()
    if incluir_dados_exemplo:
        popular_dados_exemplo()
        _migrar_comodidades_dados_exemplo()
    renovar_grade_horarios(forcar=True)


def criar_usuario(usuario, senha, tipo="gestor", nome_exibicao="", telefone=""):
    usuario = usuario.strip()
    if len(usuario) < 3:
        raise ValueError("O usuário precisa ter pelo menos 3 caracteres.")
    if len(senha) < 8:
        raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
    if tipo not in TIPOS_USUARIO:
        raise ValueError("Tipo de conta inválido.")
    salt, senha_hash = _gerar_hash(senha)
    with conectar() as conexao:
        try:
            cursor = conexao.execute(
                """INSERT INTO usuarios
                   (usuario, nome_exibicao, telefone, salt, senha_hash, tipo)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (usuario, nome_exibicao.strip(), telefone.strip(), salt, senha_hash, tipo),
            )
        except sqlite3.IntegrityError as erro:
            raise ValueError("Esse nome de usuário já está em uso.") from erro
        return {
            "id": cursor.lastrowid,
            "usuario": usuario,
            "nome_exibicao": nome_exibicao.strip() or usuario,
            "telefone": telefone.strip(),
            "foto_url": "",
            "tipo": tipo,
        }


def autenticar_usuario(usuario, senha):
    with conectar() as conexao:
        registro = conexao.execute(
            """SELECT id, usuario, nome_exibicao, telefone, foto_url, salt, senha_hash, tipo
               FROM usuarios WHERE usuario = ? COLLATE NOCASE""",
            (usuario.strip(),),
        ).fetchone()
    if registro is None:
        return None
    _, senha_hash = _gerar_hash(senha, bytes.fromhex(registro["salt"]))
    if not hmac.compare_digest(senha_hash, registro["senha_hash"]):
        return None
    return {
        "id": registro["id"],
        "usuario": registro["usuario"],
        "nome_exibicao": registro["nome_exibicao"] or registro["usuario"],
        "telefone": registro["telefone"],
        "foto_url": registro["foto_url"],
        "tipo": registro["tipo"],
    }


def _formatar_nota(media):
    return f"{media:.1f}".replace(".", ",")


def listar_quadras(quadra_ids=None):
    """Lista quadras ativas com fotos, nota calculada e grade a partir de hoje.

    Usa uma consulta por tabela (sem consultas por quadra) para manter a Home rápida.
    """
    agora = agora_local()
    hoje = agora.date().isoformat()
    filtro, parametros = "", []
    if quadra_ids is not None:
        ids = [int(quadra_id) for quadra_id in quadra_ids]
        if not ids:
            return []
        filtro = f" AND q.id IN ({','.join('?' for _ in ids)})"
        parametros = ids

    with conectar() as conexao:
        quadras = conexao.execute(
            f"""SELECT q.*, COUNT(a.id) AS total_avaliacoes, AVG(a.nota) AS media_avaliacoes
                FROM quadras q LEFT JOIN avaliacoes a ON a.quadra_id = q.id
                WHERE q.ativa = 1{filtro}
                GROUP BY q.id ORDER BY q.id""",
            parametros,
        ).fetchall()
        ids_encontrados = [quadra["id"] for quadra in quadras]
        if not ids_encontrados:
            return []
        marcadores = ",".join("?" for _ in ids_encontrados)
        fotos = conexao.execute(
            f"""SELECT quadra_id, url, ordem FROM fotos_quadra
                WHERE quadra_id IN ({marcadores}) ORDER BY quadra_id, ordem, id""",
            ids_encontrados,
        ).fetchall()
        bloqueios = conexao.execute(
            f"""SELECT b.quadra_id, b.data, b.hora_inicio, b.hora_fim, b.motivo
                FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id AND q.owner_id = b.owner_id
                WHERE b.quadra_id IN ({marcadores}) AND b.data >= ?""",
            [*ids_encontrados, hoje],
        ).fetchall()
        slots = conexao.execute(
            f"""SELECT quadra_id, dia, data, hora, livre FROM horarios
                WHERE quadra_id IN ({marcadores}) AND data >= ?
                ORDER BY quadra_id, data, hora""",
            [*ids_encontrados, hoje],
        ).fetchall()

    fotos_por_quadra, bloqueios_por_dia, slots_por_quadra = {}, {}, {}
    for foto in fotos:
        fotos_por_quadra.setdefault(foto["quadra_id"], []).append(
            {"url": foto["url"], "ordem": foto["ordem"]}
        )
    for bloqueio in bloqueios:
        bloqueios_por_dia.setdefault((bloqueio["quadra_id"], bloqueio["data"]), []).append(bloqueio)
    for slot in slots:
        slots_por_quadra.setdefault(slot["quadra_id"], []).append(slot)

    resultado = []
    for quadra in quadras:
        grade, por_data = [], {}
        for slot in slots_por_quadra.get(quadra["id"], []):
            inicio = inicio_horario(slot["data"], slot["hora"])
            bloqueio_slot = next(
                (
                    b for b in bloqueios_por_dia.get((quadra["id"], slot["data"]), [])
                    if _sobrepoe(slot["hora"], quadra["duracao_slot"], b["hora_inicio"], b["hora_fim"])
                ),
                None,
            )
            if slot["data"] not in por_data:
                por_data[slot["data"]] = {"dia": slot["dia"], "data": slot["data"], "slots": []}
                grade.append(por_data[slot["data"]])
            por_data[slot["data"]]["slots"].append(
                {
                    "hora": slot["hora"],
                    "livre": bool(slot["livre"]) and inicio is not None and inicio > agora,
                    "bloqueado": bloqueio_slot is not None,
                    "motivo_bloqueio": bloqueio_slot["motivo"] if bloqueio_slot else None,
                }
            )
        lista_fotos = [{"url": quadra["foto_url"], "ordem": 0}] if quadra["foto_url"] else []
        lista_fotos.extend(
            foto for foto in fotos_por_quadra.get(quadra["id"], [])
            if foto["url"] != quadra["foto_url"]
        )
        media = quadra["media_avaliacoes"] or 0.0
        resultado.append(
            {
                "id": quadra["id"],
                "owner_id": quadra["owner_id"],
                "nome": quadra["nome"],
                "preco_hora": quadra["preco_hora"],
                "nota_media": media,
                "nota": _formatar_nota(media),
                "estrelas": int(media + 0.5),
                "categorias": json.loads(quadra["categorias"]),
                "endereco": quadra["endereco"],
                "descricao": quadra["descricao"],
                "foto_url": quadra["foto_url"],
                "fotos": lista_fotos,
                "total_avaliacoes": quadra["total_avaliacoes"],
                "abertura": quadra["abertura"],
                "fechamento": quadra["fechamento"],
                "duracao_slot": quadra["duracao_slot"],
                "comodidades": json.loads(quadra["comodidades"] or "[]"),
                "confirmacao_automatica": bool(quadra["confirmacao_automatica"]),
                "grade_horarios": grade,
            }
        )
    return resultado


def obter_quadra(quadra_id):
    """Busca uma quadra ativa direto do banco (evita dados desatualizados na memória)."""
    quadras = listar_quadras([quadra_id])
    return quadras[0] if quadras else None


def listar_quadras_gestor(owner_id):
    """Versão leve para o painel do gestor: só os dados exibidos na lista."""
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT id, nome, abertura, fechamento, duracao_slot FROM quadras
               WHERE owner_id = ? AND ativa = 1 ORDER BY id""",
            (owner_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def _agora_consulta_horarios(agora=None):
    momento = agora or agora_local()
    if momento.tzinfo is None:
        return momento.replace(tzinfo=FUSO_LOCAL)
    return momento.astimezone(FUSO_LOCAL)


def listar_proximos_horarios_livres_todas(quadra_ids=None, limite=3, agora=None):
    """Busca em uma consulta os próximos horários livres de hoje por quadra."""
    momento = _agora_consulta_horarios(agora)
    limite = max(1, min(int(limite), 100))
    parametros = [momento.date().isoformat(), momento.strftime("%H:%M")]
    filtro_ids = ""
    if quadra_ids is not None:
        ids = list(dict.fromkeys(int(quadra_id) for quadra_id in quadra_ids))
        if not ids:
            return {}
        filtro_ids = f" AND quadra_id IN ({','.join('?' for _ in ids)})"
        parametros.extend(ids)

    with conectar() as conexao:
        rows = conexao.execute(
            f"""SELECT quadra_id, data, hora FROM horarios
                WHERE data = ? AND hora > ? AND livre = 1{filtro_ids}
                ORDER BY quadra_id, hora""",
            parametros,
        ).fetchall()

    resultado = {}
    for row in rows:
        horarios = resultado.setdefault(row["quadra_id"], [])
        if len(horarios) < limite:
            horarios.append({"data": row["data"], "hora": row["hora"]})
    return resultado


def inserir_quadra(quadra, owner_id):
    with conectar() as conexao:
        cursor = conexao.execute(
            """INSERT INTO quadras
               (owner_id, nome, preco_hora, estrelas, nota, categorias, endereco, descricao,
                foto_url, abertura, fechamento, duracao_slot, comodidades, confirmacao_automatica)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                owner_id, quadra["nome"], quadra["preco_hora"],
                quadra.get("estrelas", 0), quadra.get("nota", "0,0"),  # colunas legadas
                json.dumps(quadra["categorias"], ensure_ascii=False),
                quadra["endereco"], quadra["descricao"],
                quadra.get("foto_url", ""), quadra.get("abertura", "08:00"),
                quadra.get("fechamento", "00:00"), quadra.get("duracao_slot", 60),
                json.dumps(quadra.get("comodidades", []), ensure_ascii=False),
                int(bool(quadra.get("confirmacao_automatica", False))),
            ),
        )
        quadra_id = cursor.lastrowid
        if quadra.get("fotos_adicionais"):
            _salvar_fotos_adicionais(conexao, quadra_id, quadra.get("foto_url"), quadra["fotos_adicionais"])
        grade = quadra.get("grade_horarios") or gerar_grade_horarios(
            abertura=quadra.get("abertura", "08:00"),
            fechamento=quadra.get("fechamento", "00:00"),
            duracao_minutos=quadra.get("duracao_slot", 60),
        )
        conexao.executemany(
            """INSERT INTO horarios (quadra_id, dia, data, hora, livre)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (quadra_id, dia["dia"], dia["data"], slot["hora"], int(slot["livre"]))
                for dia in grade
                for slot in dia["slots"]
            ],
        )
        return quadra_id


CONTAS_DEMO = (
    # usuario, senha, tipo, nome exibido — senhas simples só para demonstração local.
    ("gestor", "gestor1", "gestor", "Gestor Demonstração 1"),
    ("gestor2", "gestor2", "gestor", "Gestor Demonstração 2"),
    ("jogador", "jogador1", "jogador", ""),
)

QUADRAS_DEMO = (
    {
        "nome": "Arena Coral",
        "preco": 120,
        "categorias": ["Sintético", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Estacionamento", "Churrasqueira", "Iluminação"],
        "endereco": "Av. Luiz de Camões, bairro Coral, Lages - SC",
        "descricao": "Campo sintético demonstrativo com espaço para confraternização.",
        "foto_url": "https://images.unsplash.com/photo-1521412644187-c49fa049e84d?auto=format&fit=crop&w=1200&q=80",
        "abertura": "08:00",
        "fechamento": "23:00",
        "owner": 0,
    },
    {
        "nome": "Quadra Centro",
        "preco": 90,
        "categorias": ["Salão"],
        "comodidades": ["Vestiário", "Iluminação", "Wi-Fi", "Acessibilidade"],
        "endereco": "Rua Correia Pinto, Centro, Lages - SC",
        "descricao": "Quadra coberta para futsal e atividades em grupo.",
        "foto_url": "https://images.unsplash.com/photo-1574629810360-7efbbe195018?auto=format&fit=crop&w=1200&q=80",
        "abertura": "14:00",
        "fechamento": "00:00",
        "owner": 0,
    },
    {
        "nome": "Estação Esportiva Conta Dinheiro",
        "preco": 150,
        "categorias": ["Sintético"],
        "comodidades": ["Estacionamento", "Iluminação", "Bar/Lanchonete"],
        "endereco": "Rua Frei Gabriel, bairro Conta Dinheiro, Lages - SC",
        "descricao": "Campo de grama sintética para jogos entre amigos.",
        "foto_url": "https://images.unsplash.com/photo-1526232761682-d26e03ac148e?auto=format&fit=crop&w=1200&q=80",
        "abertura": "09:00",
        "fechamento": "22:00",
        "owner": 1,
    },
    {
        "nome": "Arena Santa Helena",
        "preco": 75,
        "categorias": ["Areia"],
        "comodidades": ["Estacionamento", "Churrasqueira", "Iluminação", "Wi-Fi"],
        "endereco": "Rua Cirilo Vieira Ramos, bairro Santa Helena, Lages - SC",
        "descricao": "Espaço demonstrativo para vôlei e futebol de areia.",
        "foto_url": "https://images.unsplash.com/photo-1505666287802-931dc83948e9?auto=format&fit=crop&w=1200&q=80",
        "abertura": "08:00",
        "fechamento": "21:00",
        "owner": 1,
    },
    {
        "nome": "Complexo Universitário",
        "preco": 180,
        "categorias": ["Sintético", "Salão", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Estacionamento", "Churrasqueira", "Iluminação", "Bar/Lanchonete", "Acessibilidade"],
        "endereco": "Av. Castelo Branco, bairro Universitário, Lages - SC",
        "descricao": "Complexo demonstrativo com opções para diferentes modalidades.",
        "foto_url": "https://images.unsplash.com/photo-1519861531473-9200262188bf?auto=format&fit=crop&w=1200&q=80",
        "abertura": "10:00",
        "fechamento": "00:00",
        "owner": 0,
    },
    {
        "nome": "Espaço Sagrado",
        "preco": 60,
        "categorias": ["Salão", "Espaço Gourmet"],
        "comodidades": ["Vestiário", "Churrasqueira", "Bar/Lanchonete", "Wi-Fi"],
        "endereco": "Rua João de Castro, bairro Sagrado Coração de Jesus, Lages - SC",
        "descricao": "Quadra coberta demonstrativa com espaço de apoio para grupos.",
        "foto_url": "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        "abertura": "12:00",
        "fechamento": "23:00",
        "owner": 1,
    },
)


def _criar_contas_demo(conexao):
    """Garante as contas demonstrativas e devolve {usuario: id}."""
    ids = {}
    for usuario, senha, tipo, nome in CONTAS_DEMO:
        existente = conexao.execute(
            "SELECT id, tipo FROM usuarios WHERE usuario = ? COLLATE NOCASE", (usuario,)
        ).fetchone()
        if existente is None:
            salt, senha_hash = _gerar_hash(senha)
            ids[usuario] = conexao.execute(
                """INSERT INTO usuarios (usuario, nome_exibicao, salt, senha_hash, tipo)
                   VALUES (?, ?, ?, ?, ?)""",
                (usuario, nome, salt, senha_hash, tipo),
            ).lastrowid
        elif existente["tipo"] == tipo:
            ids[usuario] = existente["id"]
        else:
            raise ValueError(f"A conta demonstrativa '{usuario}' não é do tipo {tipo}.")
    return ids


def popular_dados_exemplo():
    """Cria as quadras demonstrativas somente em um banco sem quadras."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        if conexao.execute("SELECT COUNT(*) FROM quadras").fetchone()[0]:
            return False
        ids = _criar_contas_demo(conexao)
        donos = (ids["gestor"], ids["gestor2"])
        for exemplo in QUADRAS_DEMO:
            conexao.execute(
                """INSERT INTO quadras
                   (owner_id, nome, preco_hora, categorias, endereco, descricao, foto_url,
                    abertura, fechamento, duracao_slot, comodidades)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 60, ?)""",
                (
                    donos[exemplo["owner"]],
                    exemplo["nome"],
                    exemplo["preco"],
                    json.dumps(exemplo["categorias"], ensure_ascii=False),
                    exemplo["endereco"],
                    exemplo["descricao"],
                    exemplo["foto_url"],
                    exemplo["abertura"],
                    exemplo["fechamento"],
                    json.dumps(exemplo["comodidades"], ensure_ascii=False),
                ),
            )
    # A grade dos próximos dias é criada por renovar_grade_horarios.
    return True


def _migrar_comodidades_dados_exemplo():
    """Preenche comodidades dos exemplos antigos sem alterar perfis editados."""
    with conectar() as conexao:
        conexao.executemany(
            """UPDATE quadras SET comodidades = ?
               WHERE nome = ? COLLATE NOCASE
                 AND (comodidades IS NULL OR TRIM(comodidades) IN ('', '[]'))""",
            [
                (json.dumps(exemplo["comodidades"], ensure_ascii=False), exemplo["nome"])
                for exemplo in QUADRAS_DEMO
            ],
        )


def atualizar_quadra(quadra_id, owner_id, dados):
    with conectar() as conexao:
        cursor = conexao.execute(
            """UPDATE quadras SET nome = ?, preco_hora = ?, categorias = ?,
                      endereco = ?, descricao = ?, foto_url = ?, comodidades = ?,
                      confirmacao_automatica = ?
               WHERE id = ? AND owner_id = ?""",
            (
                dados["nome"],
                dados["preco_hora"],
                json.dumps(dados["categorias"], ensure_ascii=False),
                dados["endereco"],
                dados["descricao"],
                dados["foto_url"],
                json.dumps(dados.get("comodidades", []), ensure_ascii=False),
                int(bool(dados.get("confirmacao_automatica", False))),
                quadra_id,
                owner_id,
            ),
        )
        if cursor.rowcount != 1:
            return False
        if "fotos_adicionais" in dados:
            _salvar_fotos_adicionais(conexao, quadra_id, dados.get("foto_url"), dados["fotos_adicionais"])
        return True


def _salvar_fotos_adicionais(conexao, quadra_id, principal, fotos):
    """Substitui as fotos extras (até 5, sem repetir a capa)."""
    conexao.execute("DELETE FROM fotos_quadra WHERE quadra_id = ?", (quadra_id,))
    principal = (principal or "").strip()
    urls = []
    for url in fotos:
        url = (url or "").strip()
        if url and url != principal and url not in urls:
            urls.append(url)
    conexao.executemany(
        "INSERT INTO fotos_quadra (quadra_id, url, ordem) VALUES (?, ?, ?)",
        [(quadra_id, url, ordem) for ordem, url in enumerate(urls[:5], start=1)],
    )


def excluir_quadra(quadra_id, owner_id):
    """Desativa a quadra, cancela reservas futuras e preserva o histórico dos jogadores."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT nome FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        ativas = conexao.execute(
            """SELECT id, jogador_id, data, hora FROM reservas
               WHERE quadra_id = ? AND status IN ('pendente', 'aceita')""",
            (quadra_id,),
        ).fetchall()
        for reserva in ativas:
            conexao.execute("UPDATE reservas SET status = 'cancelada' WHERE id = ?", (reserva["id"],))
            conexao.execute(
                "UPDATE pagamentos SET status = 'cancelado' WHERE reserva_id = ?", (reserva["id"],)
            )
            _desfazer_reserva(conexao, reserva["id"])
            _notificar(
                conexao,
                reserva["jogador_id"],
                "Quadra removida",
                f"A quadra {quadra['nome']} foi removida. Sua reserva de {_data_br(reserva['data'])} "
                f"às {reserva['hora']} foi cancelada.",
                "/minhas-reservas",
            )
            _avisar_racha(
                conexao, reserva["id"], "Racha cancelado",
                f"A quadra {quadra['nome']} foi removida e o racha de {_data_br(reserva['data'])} "
                f"às {reserva['hora']} foi cancelado.",
            )
        conexao.execute(
            "DELETE FROM horarios WHERE quadra_id = ? AND data >= ?",
            (quadra_id, agora_local().date().isoformat()),
        )
        conexao.execute("DELETE FROM favoritos WHERE quadra_id = ?", (quadra_id,))
        conexao.execute("UPDATE quadras SET ativa = 0 WHERE id = ?", (quadra_id,))
        return True


def solicitar_reserva(quadra_id, jogador_id, dia, data, hora, jogadores_previstos=10, cupom=None):
    """Reserva atomicamente um horário, aceitando-o se a quadra confirmar automaticamente.

    Com `cupom`, aplica o desconto (ValueError se o cupom não valer para este horário).
    """
    try:
        jogadores_previstos = int(jogadores_previstos)
    except (TypeError, ValueError) as erro:
        raise ValueError("A quantidade de jogadores deve ser de 2 a 22.") from erro
    if not 2 <= jogadores_previstos <= 22:
        raise ValueError("A quantidade de jogadores deve ser de 2 a 22.")
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        inicio = inicio_horario(data, hora)
        if inicio is None or inicio <= agora_local():
            return None
        cursor = conexao.execute(
            """UPDATE horarios SET livre = 0
               WHERE quadra_id = ? AND data = ? AND hora = ? AND livre = 1""",
            (quadra_id, data, hora),
        )
        if cursor.rowcount != 1:
            return None
        local = conexao.execute(
            """SELECT owner_id, nome, preco_hora, duracao_slot, confirmacao_automatica
               FROM quadras WHERE id = ? AND ativa = 1""",
            (quadra_id,),
        ).fetchone()
        if local is None:
            conexao.rollback()
            return None
        valor_total = local["preco_hora"] * local["duracao_slot"] / 60
        desconto, codigo_cupom = 0.0, None
        if cupom and cupom.strip():
            dados_cupom = _cupom_valido(conexao, cupom, quadra_id, data, hora)
            desconto = round(valor_total * dados_cupom["percentual"] / 100, 2)
            codigo_cupom = dados_cupom["codigo"]
            conexao.execute("UPDATE cupons SET usos = usos + 1 WHERE id = ?", (dados_cupom["id"],))
        valor_total = round(valor_total - desconto, 2)
        confirmada_automaticamente = bool(local["confirmacao_automatica"])
        status = "aceita" if confirmada_automaticamente else "pendente"
        try:
            reserva = conexao.execute(
                """INSERT INTO reservas
                   (quadra_id, jogador_id, dia, data, hora, status, duracao_minutos, valor_total,
                    jogadores_previstos, cupom_codigo, desconto)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    quadra_id,
                    jogador_id,
                    dia,
                    data,
                    hora,
                    status,
                    local["duracao_slot"],
                    valor_total,
                    jogadores_previstos,
                    codigo_cupom,
                    desconto,
                ),
            )
        except sqlite3.IntegrityError:
            conexao.rollback()
            return None
        if confirmada_automaticamente:
            _notificar(
                conexao, jogador_id, "Reserva confirmada",
                f"Sua reserva para {local['nome']} em {_data_br(data)} às {hora} está confirmada.",
                "/minhas-reservas",
            )
            _notificar(
                conexao, local["owner_id"], "Nova reserva confirmada",
                f"Uma reserva para {local['nome']} em {_data_br(data)} às {hora} foi confirmada automaticamente.",
                "/gestor",
            )
        else:
            _notificar(
                conexao, local["owner_id"], "Nova solicitação de reserva",
                f"Uma reserva foi solicitada para {local['nome']} em {_data_br(data)} às {hora}.",
                "/gestor",
            )
        return reserva.lastrowid, confirmada_automaticamente


def _hoje_e_hora():
    """(hoje, hoje, HH:MM atual) para filtrar reservas que ainda não começaram."""
    agora = agora_local()
    hoje = agora.date().isoformat()
    return hoje, hoje, agora.strftime("%H:%M")


def listar_reservas_pendentes(owner_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.dia, r.data, r.hora, r.status, q.id AS quadra_id,
                      q.nome AS quadra, r.valor_total, r.duracao_minutos,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id
               WHERE q.owner_id = ? AND r.status = 'pendente'
                 AND (r.data > ? OR (r.data = ? AND r.hora > ?))
               ORDER BY r.criada_em, r.id""",
            (owner_id, *_hoje_e_hora()),
        ).fetchall()
        return [dict(row) for row in rows]


def resumo_gestor(owner_id):
    """Retorna indicadores mensais e de ocupação apenas das quadras do gestor."""
    agora = agora_local()
    primeiro_dia_mes = agora.date().replace(day=1).isoformat()
    if agora.month == 12:
        proximo_mes = agora.date().replace(year=agora.year + 1, month=1, day=1).isoformat()
    else:
        proximo_mes = agora.date().replace(month=agora.month + 1, day=1).isoformat()
    inicio_30_dias = (agora.date() - timedelta(days=29)).isoformat()
    hoje = agora.date().isoformat()
    with conectar() as conexao:
        mensal = conexao.execute(
            """SELECT q.owner_id, COUNT(r.id) AS reservas_mes,
                      COALESCE(SUM(CASE WHEN r.status = 'aceita' THEN 1 ELSE 0 END), 0)
                          AS reservas_aceitas,
                      COALESCE(SUM(CASE WHEN r.status = 'aceita' THEN r.valor_total ELSE 0 END), 0)
                          AS faturamento_estimado
               FROM quadras q
               LEFT JOIN reservas r ON r.quadra_id = q.id
                    AND r.data >= ? AND r.data < ?
               WHERE q.owner_id = ?
               GROUP BY q.owner_id""",
            (primeiro_dia_mes, proximo_mes, owner_id),
        ).fetchone()
        ocupacao = conexao.execute(
            """SELECT q.owner_id, COUNT(h.id) AS slots_totais,
                      COALESCE(SUM(CASE WHEN EXISTS (
                          SELECT 1 FROM reservas r
                          WHERE r.quadra_id = q.id AND r.data = h.data AND r.hora = h.hora
                            AND r.status IN ('pendente', 'aceita')
                      ) THEN 1 ELSE 0 END), 0) AS slots_reservados
               FROM quadras q
               LEFT JOIN horarios h ON h.quadra_id = q.id
                    AND h.data >= ? AND h.data <= ?
               WHERE q.owner_id = ?
               GROUP BY q.owner_id""",
            (inicio_30_dias, hoje, owner_id),
        ).fetchone()
        mais_procurado = conexao.execute(
            """SELECT q.owner_id, r.hora, COUNT(*) AS quantidade
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE q.owner_id = ? AND r.status IN ('pendente', 'aceita')
                 AND r.data >= ? AND r.data < ?
               GROUP BY q.owner_id, r.hora
               ORDER BY quantidade DESC, r.hora
               LIMIT 1""",
            (owner_id, primeiro_dia_mes, proximo_mes),
        ).fetchone()
    total = ocupacao["slots_totais"] if ocupacao else 0
    reservados = ocupacao["slots_reservados"] if ocupacao else 0
    return {
        "reservas_mes": mensal["reservas_mes"] if mensal else 0,
        "reservas_aceitas": mensal["reservas_aceitas"] if mensal else 0,
        "faturamento_estimado": mensal["faturamento_estimado"] if mensal else 0,
        "slots_reservados": reservados,
        "slots_totais": total,
        "taxa_ocupacao": (reservados / total * 100) if total else 0,
        "horario_mais_procurado": mais_procurado["hora"] if mais_procurado else "—",
    }


def listar_proximos_jogos(owner_id):
    hoje = agora_local().date()
    amanha = (hoje + timedelta(days=1)).isoformat()
    hora_atual = agora_local().strftime("%H:%M")
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.data, r.hora, r.duracao_minutos, r.valor_total,
                      q.id AS quadra_id, q.nome AS quadra,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador,
                      u.telefone
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id
               WHERE q.owner_id = ? AND r.status = 'aceita'
                 AND r.data BETWEEN ? AND ?
                 AND (r.data > ? OR r.hora >= ?)
               ORDER BY r.data, r.hora, r.id""",
            (owner_id, hoje.isoformat(), amanha, hoje.isoformat(), hora_atual),
        ).fetchall()
        return [dict(row) for row in rows]


def obter_grade_semana(quadra_id, owner_id, data_inicial):
    """Retorna a grade de sete dias com situação e reserva, validando o dono da quadra."""
    try:
        inicio = date.fromisoformat(str(data_inicial))
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe uma data inicial válida.") from erro
    fim = inicio + timedelta(days=7)
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT h.data, h.dia, h.hora, h.livre, q.duracao_slot,
                      r.id AS reserva_id, r.status AS reserva_status,
                      r.duracao_minutos, r.valor_total,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador,
                      u.telefone AS telefone
               FROM horarios h
               JOIN quadras q ON q.id = h.quadra_id AND q.owner_id = ?
               LEFT JOIN reservas r ON r.quadra_id = h.quadra_id
                    AND r.data = h.data AND r.hora = h.hora
                    AND r.status IN ('pendente', 'aceita')
               LEFT JOIN usuarios u ON u.id = r.jogador_id
               WHERE h.quadra_id = ? AND h.data >= ? AND h.data < ?
               ORDER BY h.hora, h.data""",
            (owner_id, quadra_id, inicio.isoformat(), fim.isoformat()),
        ).fetchall()
        bloqueios = conexao.execute(
            """SELECT data, hora_inicio, hora_fim, motivo FROM bloqueios
               WHERE quadra_id = ? AND owner_id = ? AND data >= ? AND data < ?""",
            (quadra_id, owner_id, inicio.isoformat(), fim.isoformat()),
        ).fetchall()
    resultado = []
    for row in rows:
        item = dict(row)
        bloqueio = next(
            (
                b for b in bloqueios
                if b["data"] == item["data"]
                and _sobrepoe(item["hora"], item["duracao_slot"], b["hora_inicio"], b["hora_fim"])
            ),
            None,
        )
        item["bloqueado"] = bloqueio is not None
        item["motivo_bloqueio"] = bloqueio["motivo"] if bloqueio else None
        resultado.append(item)
    return resultado


def criar_bloqueio(quadra_id, owner_id, data, hora_inicio, hora_fim, motivo):
    """Bloqueia os slots sobrepostos após conferir dono e reservas ativas.

    O fim "00:00" significa meia-noite, para permitir bloquear o último horário do dia.
    """
    try:
        dia = date.fromisoformat(data)
        inicio_minutos = _minutos(hora_inicio)
        fim_minutos = _minutos(hora_fim, fim=True)
    except (TypeError, ValueError) as erro:
        raise ValueError("Informe uma data (AAAA-MM-DD) e uma faixa de horários válidas.") from erro
    if dia < agora_local().date():
        raise ValueError("A data do bloqueio deve ser hoje ou uma data futura.")
    if inicio_minutos >= fim_minutos:
        raise ValueError("O horário final deve ser posterior ao inicial.")
    if motivo not in ("Manutenção", "Uso próprio"):
        raise ValueError("Selecione manutenção ou uso próprio.")

    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id, duracao_slot FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ? ORDER BY hora",
            (quadra_id, data),
        ).fetchall()
        afetados = [
            slot["hora"] for slot in slots
            if _sobrepoe(slot["hora"], quadra["duracao_slot"], hora_inicio, hora_fim)
        ]
        if not afetados:
            raise ValueError("Não há horários da agenda dentro da faixa selecionada.")

        reservas = conexao.execute(
            """SELECT hora, duracao_minutos FROM reservas
               WHERE quadra_id = ? AND data = ? AND status IN ('pendente', 'aceita')""",
            (quadra_id, data),
        ).fetchall()
        if any(
            _sobrepoe(reserva["hora"], reserva["duracao_minutos"], hora_inicio, hora_fim)
            for reserva in reservas
        ):
            raise ValueError("Há reservas pendentes ou aceitas nessa faixa; resolva-as antes do bloqueio.")

        cursor = conexao.execute(
            """INSERT INTO bloqueios
               (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo),
        )
        conexao.executemany(
            "UPDATE horarios SET livre = 0 WHERE quadra_id = ? AND data = ? AND hora = ?",
            [(quadra_id, data, hora) for hora in afetados],
        )
        return cursor.lastrowid


def listar_bloqueios(quadra_id, owner_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT b.id, b.quadra_id, b.data, b.hora_inicio, b.hora_fim, b.motivo
               FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id
               WHERE b.quadra_id = ? AND q.owner_id = ? AND b.owner_id = ?
               ORDER BY b.data, b.hora_inicio""",
            (quadra_id, owner_id, owner_id),
        ).fetchall()
        return [dict(row) for row in rows]


def remover_bloqueio(bloqueio_id, owner_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        bloqueio = conexao.execute(
            """SELECT b.*, q.duracao_slot FROM bloqueios b JOIN quadras q ON q.id = b.quadra_id
               WHERE b.id = ? AND b.owner_id = ? AND q.owner_id = ?""",
            (bloqueio_id, owner_id, owner_id),
        ).fetchone()
        if bloqueio is None:
            return False
        conexao.execute("DELETE FROM bloqueios WHERE id = ?", (bloqueio_id,))
        quadra_id, data, duracao = bloqueio["quadra_id"], bloqueio["data"], bloqueio["duracao_slot"]
        outros = conexao.execute(
            "SELECT hora_inicio, hora_fim FROM bloqueios WHERE quadra_id = ? AND data = ?",
            (quadra_id, data),
        ).fetchall()
        reservados = {
            row["hora"]
            for row in conexao.execute(
                """SELECT hora FROM reservas WHERE quadra_id = ? AND data = ?
                     AND status IN ('pendente', 'aceita')""",
                (quadra_id, data),
            )
        }
        slots = conexao.execute(
            "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ?", (quadra_id, data)
        ).fetchall()
        for slot in slots:
            hora = slot["hora"]
            if not _sobrepoe(hora, duracao, bloqueio["hora_inicio"], bloqueio["hora_fim"]):
                continue
            ainda_bloqueado = any(
                _sobrepoe(hora, duracao, outro["hora_inicio"], outro["hora_fim"]) for outro in outros
            )
            conexao.execute(
                "UPDATE horarios SET livre = ? WHERE quadra_id = ? AND data = ? AND hora = ?",
                (int(not ainda_bloqueado and hora not in reservados), quadra_id, data, hora),
            )
        return True


def responder_reserva(reserva_id, owner_id, aceitar):
    status = "aceita" if aceitar else "recusada"
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            """SELECT r.id, r.quadra_id, r.jogador_id, r.data, r.hora,
                      r.valor_total, r.duracao_minutos, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND q.owner_id = ? AND r.status = 'pendente'""",
            (reserva_id, owner_id),
        ).fetchone()
        if reserva is None:
            return False
        inicio = inicio_horario(reserva["data"], reserva["hora"])
        if aceitar and (inicio is None or inicio <= agora_local()):
            return False
        conexao.execute("UPDATE reservas SET status = ? WHERE id = ?", (status, reserva_id))
        if not aceitar:
            conexao.execute(
                """UPDATE horarios SET livre = 1
                   WHERE quadra_id = ? AND data = ? AND hora = ?""",
                (reserva["quadra_id"], reserva["data"], reserva["hora"]),
            )
            _desfazer_reserva(conexao, reserva_id)
            titulo = "Reserva recusada"
            mensagem = f"O pedido para {reserva['quadra']} não foi aceito."
        else:
            conexao.execute(
                """INSERT OR IGNORE INTO pagamentos (reserva_id, valor, status)
                   VALUES (?, ?, 'aguardando_integracao')""",
                (reserva_id, reserva["valor_total"]),
            )
            titulo = "Reserva aprovada"
            mensagem = (
                f"Sua reserva para {reserva['quadra']} foi aprovada. "
                "A forma de pagamento será combinada diretamente com o local nesta versão."
            )
        _notificar(conexao, reserva["jogador_id"], titulo, mensagem, "/minhas-reservas")
        quando = f"{reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']}"
        if aceitar:
            _avisar_racha(conexao, reserva_id, "Racha confirmado", f"O gestor aprovou o racha de {quando}.")
        else:
            _avisar_racha(conexao, reserva_id, "Racha cancelado", f"O gestor recusou o pedido do racha de {quando}.")
        return True


def listar_reservas_jogador(jogador_id):
    agora = agora_local()
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT r.id, r.dia, r.data, r.hora, r.status, q.id AS quadra_id,
                      q.nome AS quadra, q.endereco, q.preco_hora,
                      r.valor_total, r.duracao_minutos, r.jogadores_previstos,
                      p.status AS pagamento_status, a.id AS avaliacao_id,
                      COALESCE(NULLIF(g.nome_exibicao, ''), g.usuario) AS gestor_nome,
                      g.telefone AS gestor_telefone, r.codigo_racha, r.cupom_codigo, r.desconto,
                      (SELECT COUNT(*) FROM racha_participantes rp
                       WHERE rp.reserva_id = r.id AND rp.status = 'confirmado') AS racha_confirmados
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               LEFT JOIN usuarios g ON g.id = q.owner_id
               LEFT JOIN pagamentos p ON p.reserva_id = r.id
               LEFT JOIN avaliacoes a ON a.quadra_id = r.quadra_id AND a.jogador_id = r.jogador_id
               WHERE r.jogador_id = ?
               ORDER BY r.data DESC, r.hora DESC, r.id DESC""",
            (jogador_id,),
        ).fetchall()
        resultado = []
        for row in rows:
            reserva = dict(row)
            inicio = inicio_horario(reserva["data"], reserva["hora"])
            reserva["concluida"] = (
                inicio is not None
                and inicio + timedelta(minutes=reserva["duracao_minutos"]) <= agora
            )
            resultado.append(reserva)
        return resultado


def _validar_nota(nota):
    try:
        nota = int(nota)
    except (TypeError, ValueError) as erro:
        raise ValueError("A nota deve ser um número de 1 a 5.") from erro
    if not 1 <= nota <= 5:
        raise ValueError("A nota deve ser um número de 1 a 5.")
    return nota


# Reservas aceitas em que o jogador jogou: como responsável ou como participante do racha.
_SQL_JOGOU = """SELECT r.id, r.quadra_id, r.data, r.hora, r.duracao_minutos,
                       q.owner_id, q.nome AS quadra
                FROM reservas r JOIN quadras q ON q.id = r.quadra_id
                WHERE r.status = 'aceita' AND (r.jogador_id = ? OR EXISTS (
                    SELECT 1 FROM racha_participantes p
                    WHERE p.reserva_id = r.id AND p.usuario_id = ? AND p.status = 'confirmado'
                ))"""


def _ja_terminou(reserva, agora=None):
    inicio = inicio_horario(reserva["data"], reserva["hora"])
    return inicio is not None and inicio + timedelta(minutes=reserva["duracao_minutos"]) <= (agora or agora_local())


def _salvar_avaliacao(conexao, reserva, jogador_id, nota, comentario):
    """Cria ou atualiza a avaliação do jogador para a quadra da reserva. Devolve True se é nova."""
    existente = conexao.execute(
        "SELECT id FROM avaliacoes WHERE quadra_id = ? AND jogador_id = ?",
        (reserva["quadra_id"], jogador_id),
    ).fetchone()
    comentario = (comentario or "").strip()
    if existente is not None:
        conexao.execute(
            """UPDATE avaliacoes SET nota = ?, comentario = ?, reserva_id = ?, criada_em = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (nota, comentario, reserva["id"], existente["id"]),
        )
        return False
    conexao.execute(
        """INSERT INTO avaliacoes (reserva_id, quadra_id, jogador_id, nota, comentario)
           VALUES (?, ?, ?, ?, ?)""",
        (reserva["id"], reserva["quadra_id"], jogador_id, nota, comentario),
    )
    # A nota média é calculada a partir de avaliacoes em listar_quadras.
    _notificar(
        conexao, reserva["owner_id"], "Nova avaliação recebida",
        f"{nota} estrela(s) para {reserva['quadra']}.", f"/quadra/{reserva['quadra_id']}",
    )
    return True


def avaliar_reserva(reserva_id, jogador_id, nota, comentario):
    """Avalia a quadra de uma partida já jogada. Se já avaliou essa quadra, atualiza a nota."""
    nota = _validar_nota(nota)
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            _SQL_JOGOU + " AND r.id = ?", (jogador_id, jogador_id, reserva_id)
        ).fetchone()
        if reserva is None or not _ja_terminou(reserva):
            return False
        _salvar_avaliacao(conexao, reserva, jogador_id, nota, comentario)
    return True


def avaliar_quadra(quadra_id, jogador_id, nota, comentario=""):
    """Dá (ou muda) a nota de 1 a 5 estrelas de uma quadra.

    Só vale para quem já jogou nela: uma reserva aceita e já terminada, como
    responsável ou como participante confirmado do racha.
    """
    nota = _validar_nota(nota)
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        jogadas = conexao.execute(
            _SQL_JOGOU + " AND r.quadra_id = ? ORDER BY r.data DESC, r.hora DESC",
            (jogador_id, jogador_id, quadra_id),
        ).fetchall()
        agora = agora_local()
        reserva = next((linha for linha in jogadas if _ja_terminou(linha, agora)), None)
        if reserva is None:
            raise ValueError("Você só pode avaliar quadras em que já jogou.")
        nova = _salvar_avaliacao(conexao, reserva, jogador_id, nota, comentario)
    return {"nova": nova, "nota": nota}


def minha_avaliacao(quadra_id, jogador_id):
    """Se o jogador já jogou na quadra e qual nota deu: {"jogou", "nota", "comentario"}."""
    with conectar() as conexao:
        jogadas = conexao.execute(
            _SQL_JOGOU + " AND r.quadra_id = ?", (jogador_id, jogador_id, quadra_id)
        ).fetchall()
        avaliacao = conexao.execute(
            "SELECT nota, comentario FROM avaliacoes WHERE quadra_id = ? AND jogador_id = ?",
            (quadra_id, jogador_id),
        ).fetchone()
    agora = agora_local()
    return {
        "jogou": any(_ja_terminou(linha, agora) for linha in jogadas),
        "nota": avaliacao["nota"] if avaliacao else 0,
        "comentario": avaliacao["comentario"] if avaliacao else "",
    }


def listar_avaliacoes(quadra_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT a.id, a.reserva_id, a.quadra_id, a.jogador_id, a.nota,
                      a.comentario, a.criada_em,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS jogador
               FROM avaliacoes a
               JOIN usuarios u ON u.id = a.jogador_id
               WHERE a.quadra_id = ?
               ORDER BY a.criada_em DESC, a.id DESC""",
            (quadra_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def alternar_favorito(usuario_id, quadra_id):
    """Alterna favorito e retorna True quando a quadra passa a ser favorita."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        existe = conexao.execute(
            "SELECT 1 FROM favoritos WHERE usuario_id = ? AND quadra_id = ?",
            (usuario_id, quadra_id),
        ).fetchone()
        if existe:
            conexao.execute(
                "DELETE FROM favoritos WHERE usuario_id = ? AND quadra_id = ?",
                (usuario_id, quadra_id),
            )
            return False
        cursor = conexao.execute(
            "INSERT OR IGNORE INTO favoritos (usuario_id, quadra_id) VALUES (?, ?)",
            (usuario_id, quadra_id),
        )
        return cursor.rowcount == 1


def listar_favoritos_ids(usuario_id):
    with conectar() as conexao:
        rows = conexao.execute(
            "SELECT quadra_id FROM favoritos WHERE usuario_id = ? ORDER BY quadra_id",
            (usuario_id,),
        ).fetchall()
        return [row["quadra_id"] for row in rows]


def listar_ultimas_quadras_reservadas(jogador_id, limite=3):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT q.id, q.nome, q.foto_url,
                      (SELECT r2.hora FROM reservas r2
                       WHERE r2.quadra_id = q.id AND r2.jogador_id = ?
                       ORDER BY r2.criada_em DESC, r2.id DESC LIMIT 1) AS ultima_hora,
                      (SELECT MAX(r3.criada_em) FROM reservas r3
                       WHERE r3.quadra_id = q.id AND r3.jogador_id = ?) AS reservado_em
               FROM quadras q
               WHERE q.ativa = 1 AND EXISTS (
                   SELECT 1 FROM reservas r
                   WHERE r.quadra_id = q.id AND r.jogador_id = ?
               )
               ORDER BY reservado_em DESC, q.id DESC LIMIT ?""",
            (jogador_id, jogador_id, jogador_id, max(1, min(int(limite), 10))),
        ).fetchall()
        return [dict(row) for row in rows]


def cancelar_reserva(reserva_id, jogador_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            """SELECT r.quadra_id, r.data, r.hora, r.status, q.owner_id, q.nome AS quadra
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.id = ? AND r.jogador_id = ?""",
            (reserva_id, jogador_id),
        ).fetchone()
        if reserva is None or reserva["status"] not in ("pendente", "aceita"):
            return False, "Esta reserva não pode mais ser cancelada."

        if reserva["status"] == "aceita":
            inicio = inicio_horario(reserva["data"], reserva["hora"])
            if inicio is None or inicio - agora_local() < timedelta(hours=POLITICA_CANCELAMENTO_HORAS):
                return False, (
                    "Reservas aceitas só podem ser canceladas com "
                    f"{POLITICA_CANCELAMENTO_HORAS} horas de antecedência."
                )

        conexao.execute("UPDATE reservas SET status = 'cancelada' WHERE id = ?", (reserva_id,))
        conexao.execute(
            """UPDATE horarios SET livre = 1
               WHERE quadra_id = ? AND data = ? AND hora = ?""",
            (reserva["quadra_id"], reserva["data"], reserva["hora"]),
        )
        conexao.execute(
            "UPDATE pagamentos SET status = 'cancelado' WHERE reserva_id = ?",
            (reserva_id,),
        )
        _desfazer_reserva(conexao, reserva_id)
        _notificar(
            conexao, reserva["owner_id"], "Reserva cancelada pelo jogador",
            f"A reserva de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']} foi cancelada.",
            "/gestor",
        )
        _avisar_racha(
            conexao, reserva_id, "Racha cancelado",
            f"O racha de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']} "
            "foi cancelado pelo responsável.",
        )
        return True, "Reserva cancelada e horário liberado."


def listar_notificacoes(usuario_id):
    with conectar() as conexao:
        rows = conexao.execute(
            """SELECT id, titulo, mensagem, rota, criada_em, lida_em
               FROM notificacoes WHERE usuario_id = ?
               ORDER BY id DESC LIMIT 100""",
            (usuario_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def contar_notificacoes_nao_lidas(usuario_id):
    with conectar() as conexao:
        return conexao.execute(
            "SELECT COUNT(*) FROM notificacoes WHERE usuario_id = ? AND lida_em IS NULL",
            (usuario_id,),
        ).fetchone()[0]


def marcar_todas_notificacoes_lidas(usuario_id):
    with conectar() as conexao:
        conexao.execute(
            """UPDATE notificacoes SET lida_em = CURRENT_TIMESTAMP
               WHERE usuario_id = ? AND lida_em IS NULL""",
            (usuario_id,),
        )


def configurar_horarios(quadra_id, owner_id, abertura, fechamento, duracao_minutos):
    grade = gerar_grade_horarios(
        abertura=abertura,
        fechamento=fechamento,
        duracao_minutos=duracao_minutos,
    )
    slots_novos = {(dia["data"], slot["hora"]) for dia in grade for slot in dia["slots"]}
    if not slots_novos:
        raise ValueError("O intervalo não gera nenhum horário de reserva.")

    hoje = agora_local().date().isoformat()
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
            (quadra_id, owner_id),
        ).fetchone()
        if quadra is None:
            return False
        ativos = conexao.execute(
            """SELECT data, hora FROM reservas
               WHERE quadra_id = ? AND data >= ? AND status IN ('pendente', 'aceita')""",
            (quadra_id, hoje),
        ).fetchall()
        ativos_chaves = {(item["data"], item["hora"]) for item in ativos}
        if not ativos_chaves.issubset(slots_novos):
            raise ValueError("Há reservas ativas fora do novo horário. Resolva-as antes de alterar a agenda.")

        conexao.execute(
            """UPDATE quadras SET abertura = ?, fechamento = ?, duracao_slot = ?
               WHERE id = ? AND owner_id = ?""",
            (abertura, fechamento, duracao_minutos, quadra_id, owner_id),
        )
        # Dias passados ficam guardados para o cálculo de ocupação.
        conexao.execute("DELETE FROM horarios WHERE quadra_id = ? AND data >= ?", (quadra_id, hoje))
        bloqueios = conexao.execute(
            """SELECT data, hora_inicio, hora_fim FROM bloqueios
               WHERE quadra_id = ? AND owner_id = ? AND data >= ?""",
            (quadra_id, owner_id, hoje),
        ).fetchall()

        def livre(data, hora):
            if (data, hora) in ativos_chaves:
                return 0
            return int(not any(
                b["data"] == data and _sobrepoe(hora, duracao_minutos, b["hora_inicio"], b["hora_fim"])
                for b in bloqueios
            ))

        conexao.executemany(
            "INSERT INTO horarios (quadra_id, dia, data, hora, livre) VALUES (?, ?, ?, ?, ?)",
            [
                (quadra_id, dia["dia"], dia["data"], slot["hora"], livre(dia["data"], slot["hora"]))
                for dia in grade
                for slot in dia["slots"]
            ],
        )
    return True


def _expirar_pedidos_pendentes(conexao, agora):
    """Recusa pedidos pendentes cujo horário já começou sem resposta do gestor."""
    hoje, hora = agora.date().isoformat(), agora.strftime("%H:%M")
    vencidas = conexao.execute(
        """SELECT r.id, r.jogador_id, r.data, r.hora, q.nome AS quadra
           FROM reservas r JOIN quadras q ON q.id = r.quadra_id
           WHERE r.status = 'pendente' AND (r.data < ? OR (r.data = ? AND r.hora <= ?))""",
        (hoje, hoje, hora),
    ).fetchall()
    for reserva in vencidas:
        conexao.execute("UPDATE reservas SET status = 'recusada' WHERE id = ?", (reserva["id"],))
        _desfazer_reserva(conexao, reserva["id"])
        _notificar(
            conexao, reserva["jogador_id"], "Pedido expirado",
            f"O gestor não respondeu ao pedido para {reserva['quadra']} em "
            f"{_data_br(reserva['data'])} às {reserva['hora']} a tempo.",
            "/minhas-reservas",
        )
        _avisar_racha(
            conexao, reserva["id"], "Racha cancelado",
            f"O pedido do racha de {reserva['quadra']} em {_data_br(reserva['data'])} expirou sem resposta.",
        )


def renovar_grade_horarios(forcar=False):
    """Completa os próximos dias preservando os estados já gravados.

    Roda no máximo uma vez por dia (ou sempre, com forcar=True): apaga horários com mais de
    DIAS_HISTORICO dias, cria os que faltam e expira pedidos pendentes vencidos.
    """
    agora = agora_local()
    hoje = agora.date()
    if not forcar and _ultima_renovacao["data"] == hoje:
        with conectar() as conexao:
            _expirar_pedidos_pendentes(conexao, agora)
        return
    limite_historico = (hoje - timedelta(days=DIAS_HISTORICO)).isoformat()
    with conectar() as conexao:
        conexao.execute("DELETE FROM horarios WHERE data < ? OR date(data) IS NULL", (limite_historico,))
        quadras = conexao.execute(
            "SELECT id, abertura, fechamento, duracao_slot FROM quadras WHERE ativa = 1"
        ).fetchall()
        for quadra in quadras:
            try:
                grade = gerar_grade_horarios(
                    abertura=quadra["abertura"],
                    fechamento=quadra["fechamento"],
                    duracao_minutos=quadra["duracao_slot"],
                )
            except ValueError:
                continue  # Configuração antiga inválida: o gestor precisa ajustar a agenda.
            conexao.executemany(
                """INSERT OR IGNORE INTO horarios (quadra_id, dia, data, hora, livre)
                   VALUES (?, ?, ?, ?, 1)""",
                [
                    (quadra["id"], dia["dia"], dia["data"], slot["hora"])
                    for dia in grade
                    for slot in dia["slots"]
                ],
            )
        _expirar_pedidos_pendentes(conexao, agora)
    _ultima_renovacao["data"] = hoje


def gerar_grade_horarios(dias_a_frente=DIAS_GRADE, abertura="08:00", fechamento="00:00", duracao_minutos=60):
    """Gera os slots diários; fechamento 00:00 significa meia-noite.

    Horários que atravessam a meia-noite (ex.: 20:00–02:00) não são aceitos, porque cada
    slot é gravado com a data do dia em que começa.
    """
    nomes_dias = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
    hoje = agora_local().date()
    try:
        inicio = _minutos(abertura)
        fim = _minutos(fechamento, fim=True)
    except (TypeError, ValueError, IndexError) as erro:
        raise ValueError("Informe horários válidos no formato HH:MM.") from erro
    if fim <= inicio:
        raise ValueError(
            "O fechamento deve ser depois da abertura (escolha 24:00 para fechar à meia-noite)."
        )
    if duracao_minutos not in (30, 60, 90, 120):
        raise ValueError("A duração deve ser de 30, 60, 90 ou 120 minutos.")
    horarios = [
        f"{minuto // 60:02d}:{minuto % 60:02d}"
        for minuto in range(inicio, fim - duracao_minutos + 1, duracao_minutos)
    ]
    return [
        {
            "dia": nomes_dias[(hoje + timedelta(days=offset)).weekday()],
            "data": (hoje + timedelta(days=offset)).isoformat(),
            "slots": [{"hora": hora, "livre": True} for hora in horarios],
        }
        for offset in range(dias_a_frente)
    ]


# --- Perfil do jogador -------------------------------------------------------------------------
LIMITE_NOME = 40


def _somente_digitos(texto):
    return "".join(caractere for caractere in (texto or "") if caractere.isdigit())


def obter_perfil(usuario_id):
    """Dados da conta e números de uso do jogador (reservas, partidas, rachas...)."""
    agora = agora_local().strftime("%Y-%m-%d %H:%M")
    with conectar() as conexao:
        usuario = conexao.execute(
            "SELECT id, usuario, nome_exibicao, telefone, foto_url, tipo FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None:
            return None
        numeros = conexao.execute(
            """SELECT COUNT(*) AS reservas,
                      COALESCE(SUM(status = 'aceita' AND data || ' ' || hora <= ?), 0) AS partidas,
                      COALESCE(SUM(status IN ('pendente', 'aceita') AND data || ' ' || hora > ?), 0) AS proximas,
                      COUNT(DISTINCT CASE WHEN status = 'aceita' THEN quadra_id END) AS quadras_diferentes
               FROM reservas WHERE jogador_id = ?""",
            (agora, agora, usuario_id),
        ).fetchone()
        rachas = conexao.execute(
            "SELECT COUNT(*) FROM racha_participantes WHERE usuario_id = ? AND status = 'confirmado'",
            (usuario_id,),
        ).fetchone()[0]
        avaliacoes = conexao.execute(
            "SELECT COUNT(*) FROM avaliacoes WHERE jogador_id = ?", (usuario_id,)
        ).fetchone()[0]
        favoritas = conexao.execute(
            "SELECT COUNT(*) FROM favoritos WHERE usuario_id = ?", (usuario_id,)
        ).fetchone()[0]
        preferida = conexao.execute(
            """SELECT q.id, q.nome, COUNT(*) AS vezes
               FROM reservas r JOIN quadras q ON q.id = r.quadra_id
               WHERE r.jogador_id = ? AND r.status = 'aceita'
               GROUP BY q.id ORDER BY vezes DESC, MAX(r.data) DESC LIMIT 1""",
            (usuario_id,),
        ).fetchone()
    perfil = dict(usuario)
    perfil["nome_exibicao"] = perfil["nome_exibicao"] or perfil["usuario"]
    perfil.update(dict(numeros))
    perfil.update(
        rachas=rachas,
        avaliacoes=avaliacoes,
        favoritas=favoritas,
        quadra_preferida=dict(preferida) if preferida else None,
    )
    return perfil


def atualizar_perfil(usuario_id, nome_exibicao, telefone, foto_url=None):
    """Atualiza nome, telefone e (opcionalmente) a foto. Levanta ValueError se inválido."""
    nome = (nome_exibicao or "").strip()
    if not nome:
        raise ValueError("Informe como você quer ser chamado.")
    if len(nome) > LIMITE_NOME:
        raise ValueError(f"O nome pode ter no máximo {LIMITE_NOME} caracteres.")
    digitos = _somente_digitos(telefone)
    if digitos and not 10 <= len(digitos) <= 13:
        raise ValueError("Informe o WhatsApp com DDD, por exemplo (49) 99999-9999.")
    telefone = (telefone or "").strip() if digitos else ""
    with conectar() as conexao:
        if foto_url is None:
            cursor = conexao.execute(
                "UPDATE usuarios SET nome_exibicao = ?, telefone = ? WHERE id = ?",
                (nome, telefone, usuario_id),
            )
        else:
            cursor = conexao.execute(
                "UPDATE usuarios SET nome_exibicao = ?, telefone = ?, foto_url = ? WHERE id = ?",
                (nome, telefone, foto_url, usuario_id),
            )
        if cursor.rowcount != 1:
            raise ValueError("Conta não encontrada.")
    dados = {"nome_exibicao": nome, "telefone": telefone}
    if foto_url is not None:
        dados["foto_url"] = foto_url
    return dados


# --- Racha (dividir o valor da reserva) ------------------------------------------------------
SQL_RACHA = """SELECT r.id, r.jogador_id, r.data, r.hora, r.status, r.valor_total,
                      r.duracao_minutos, r.jogadores_previstos, r.codigo_racha,
                      q.id AS quadra_id, q.nome AS quadra, q.endereco,
                      COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS dono_nome,
                      u.foto_url AS dono_foto
               FROM reservas r
               JOIN quadras q ON q.id = r.quadra_id
               JOIN usuarios u ON u.id = r.jogador_id"""


def _formatar_valor(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


def _racha_aberto(reserva):
    inicio = inicio_horario(reserva["data"], reserva["hora"])
    return reserva["status"] in ("pendente", "aceita") and inicio is not None and inicio > agora_local()


def _confirmados(conexao, reserva_id):
    return conexao.execute(
        "SELECT COUNT(*) FROM racha_participantes WHERE reserva_id = ? AND status = 'confirmado'",
        (reserva_id,),
    ).fetchone()[0]


def codigo_do_racha(reserva_id, dono_id):
    """Devolve (criando se preciso) o código do link de convite da reserva do jogador."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(
            SQL_RACHA + " WHERE r.id = ? AND r.jogador_id = ?", (reserva_id, dono_id)
        ).fetchone()
        if reserva is None:
            raise ValueError("Reserva não encontrada.")
        if reserva["codigo_racha"]:
            return reserva["codigo_racha"]
        if not _racha_aberto(reserva):
            raise ValueError("Só dá para rachar reservas ativas que ainda não começaram.")
        while True:
            codigo = secrets.token_urlsafe(6)
            try:
                conexao.execute("UPDATE reservas SET codigo_racha = ? WHERE id = ?", (codigo, reserva_id))
                return codigo
            except sqlite3.IntegrityError:
                continue  # Código repetido (raríssimo): sorteia outro.


def obter_racha(codigo, usuario_id):
    """Detalhes do racha para a tela /racha/<codigo>, do ponto de vista de `usuario_id`."""
    with conectar() as conexao:
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            return None
        participantes = [
            dict(linha)
            for linha in conexao.execute(
                """SELECT p.usuario_id, p.status, u.usuario, u.foto_url,
                          COALESCE(NULLIF(u.nome_exibicao, ''), u.usuario) AS nome
                   FROM racha_participantes p JOIN usuarios u ON u.id = p.usuario_id
                   WHERE p.reserva_id = ?
                   ORDER BY p.status = 'confirmado' DESC, p.criado_em""",
                (reserva["id"],),
            )
        ]
        pagamentos = {
            linha["usuario_id"]: dict(linha)
            for linha in conexao.execute(
                "SELECT usuario_id, valor, metodo, pago_em FROM pagamentos_racha WHERE reserva_id = ? AND status = 'pago'",
                (reserva["id"],),
            )
        }
    racha = dict(reserva)
    confirmados = sum(1 for p in participantes if p["status"] == "confirmado")
    pessoas = 1 + confirmados  # o responsável pela reserva também paga a parte dele
    meu = next((p["status"] for p in participantes if p["usuario_id"] == usuario_id), None)
    for participante in participantes:
        participante["pago"] = participante["usuario_id"] in pagamentos
    total_pago = round(sum(p["valor"] for p in pagamentos.values()), 2)
    pendentes = pessoas - sum(
        1 for uid in pagamentos if uid == racha["jogador_id"] or any(
            p["usuario_id"] == uid and p["status"] == "confirmado" for p in participantes
        )
    )
    falta = max(0.0, round(racha["valor_total"] - total_pago, 2))
    racha.update(
        dono_pago=racha["jogador_id"] in pagamentos,
        meu_pagamento=pagamentos.get(usuario_id),
        total_pago=total_pago,
        falta=falta,
        quitado=falta <= 0.009,
        # Quem ainda não pagou divide o que falta (assim a soma fecha no valor total).
        sua_parte=round(falta / pendentes, 2) if pendentes > 0 else 0.0,
    )
    racha.update(
        participantes=participantes,
        pessoas=pessoas,
        valor_por_pessoa=round(racha["valor_total"] / pessoas, 2),
        vagas=max(0, racha["jogadores_previstos"] - pessoas),
        aberto=_racha_aberto(racha),
        papel="dono" if usuario_id == racha["jogador_id"] else meu,
    )
    return racha


def entrar_no_racha(codigo, usuario_id):
    """Confirma o jogador no racha. Devolve False se ele já estava confirmado."""
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            raise ValueError("Convite de racha não encontrado.")
        usuario = conexao.execute(
            "SELECT tipo, COALESCE(NULLIF(nome_exibicao, ''), usuario) AS nome FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None or usuario["tipo"] != "jogador":
            raise ValueError("Só contas de jogador podem entrar em um racha.")
        if usuario_id == reserva["jogador_id"]:
            raise ValueError("Você é o responsável por esta reserva.")
        if not _racha_aberto(reserva):
            raise ValueError("Este racha já foi encerrado.")
        atual = conexao.execute(
            "SELECT status FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ?",
            (reserva["id"], usuario_id),
        ).fetchone()
        if atual is not None and atual["status"] == "confirmado":
            return False
        if 1 + _confirmados(conexao, reserva["id"]) >= reserva["jogadores_previstos"]:
            raise ValueError("O racha já está completo.")
        if _total_pago(conexao, reserva["id"]) >= reserva["valor_total"] - 0.009:
            raise ValueError("Este racha já foi pago por completo.")
        conexao.execute(
            """INSERT INTO racha_participantes (reserva_id, usuario_id, status) VALUES (?, ?, 'confirmado')
               ON CONFLICT (reserva_id, usuario_id) DO UPDATE SET status = 'confirmado'""",
            (reserva["id"], usuario_id),
        )
        pessoas = 1 + _confirmados(conexao, reserva["id"])  # já conta quem acabou de entrar
        _notificar(
            conexao, reserva["jogador_id"], "Novo jogador no racha",
            f"{usuario['nome']} entrou no racha de {reserva['quadra']} em {_data_br(reserva['data'])} "
            f"às {reserva['hora']}. Agora fica {_formatar_valor(reserva['valor_total'] / pessoas)} por pessoa.",
            f"/racha/{codigo}",
        )
        return True


def sair_do_racha(codigo, usuario_id):
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            return False
        nome = conexao.execute(
            "SELECT COALESCE(NULLIF(nome_exibicao, ''), usuario) FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if _pagou(conexao, reserva["id"], usuario_id):
            raise ValueError("Você já pagou sua parte; combine com o responsável antes de sair.")
        cursor = conexao.execute(
            "DELETE FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ? AND status = 'confirmado'",
            (reserva["id"], usuario_id),
        )
        if cursor.rowcount != 1:
            return False
        if _racha_aberto(reserva):
            _notificar(
                conexao, reserva["jogador_id"], "Jogador saiu do racha",
                f"{nome[0]} saiu do racha de {reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']}.",
                f"/racha/{codigo}",
            )
        return True


def convidar_para_racha(reserva_id, dono_id, usuario_convidado):
    """Chama outro jogador pelo nome de usuário; ele recebe uma notificação com o link."""
    codigo = codigo_do_racha(reserva_id, dono_id)
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.id = ?", (reserva_id,)).fetchone()
        alvo = conexao.execute(
            "SELECT id, tipo, usuario FROM usuarios WHERE usuario = ? COLLATE NOCASE",
            ((usuario_convidado or "").strip().lstrip("@"),),
        ).fetchone()
        if alvo is None:
            raise ValueError("Nenhum jogador encontrado com esse usuário.")
        if alvo["tipo"] != "jogador":
            raise ValueError("Só dá para chamar contas de jogador.")
        if alvo["id"] == dono_id:
            raise ValueError("Você já está neste racha.")
        atual = conexao.execute(
            "SELECT status FROM racha_participantes WHERE reserva_id = ? AND usuario_id = ?",
            (reserva_id, alvo["id"]),
        ).fetchone()
        if atual is not None and atual["status"] == "confirmado":
            raise ValueError(f"{alvo['usuario']} já está no racha.")
        if atual is None:
            conexao.execute(
                "INSERT INTO racha_participantes (reserva_id, usuario_id, status) VALUES (?, ?, 'convidado')",
                (reserva_id, alvo["id"]),
            )
        pessoas = 2 + _confirmados(conexao, reserva_id)  # se ele entrar
        _notificar(
            conexao, alvo["id"], "Convite para racha",
            f"{reserva['dono_nome']} chamou você para rachar {reserva['quadra']} em "
            f"{_data_br(reserva['data'])} às {reserva['hora']} "
            f"(cerca de {_formatar_valor(reserva['valor_total'] / pessoas)} por pessoa).",
            f"/racha/{codigo}",
        )
        return alvo["usuario"]


def listar_rachas_jogador(usuario_id):
    """Reservas de outros jogadores em que `usuario_id` entrou no racha (ainda por jogar)."""
    agora = agora_local().strftime("%Y-%m-%d %H:%M")
    with conectar() as conexao:
        linhas = conexao.execute(
            SQL_RACHA
            + """ JOIN racha_participantes p ON p.reserva_id = r.id
               WHERE p.usuario_id = ? AND p.status = 'confirmado'
                 AND r.status IN ('pendente', 'aceita') AND r.data || ' ' || r.hora > ?
               ORDER BY r.data, r.hora""",
            (usuario_id, agora),
        ).fetchall()
        rachas = []
        for linha in linhas:
            racha = dict(linha)
            pessoas = 1 + _confirmados(conexao, racha["id"])
            racha.update(pessoas=pessoas, valor_por_pessoa=round(racha["valor_total"] / pessoas, 2))
            rachas.append(racha)
    return rachas


# --- Pagamento simulado do racha -------------------------------------------------------------
METODOS_PAGAMENTO = {"pix": "Pix", "cartao": "Cartão"}


def _pagou(conexao, reserva_id, usuario_id):
    return conexao.execute(
        "SELECT 1 FROM pagamentos_racha WHERE reserva_id = ? AND usuario_id = ? AND status = 'pago'",
        (reserva_id, usuario_id),
    ).fetchone() is not None


def _total_pago(conexao, reserva_id):
    return conexao.execute(
        "SELECT COALESCE(SUM(valor), 0) FROM pagamentos_racha WHERE reserva_id = ? AND status = 'pago'",
        (reserva_id,),
    ).fetchone()[0]


def pagar_parte_racha(codigo, usuario_id, metodo):
    """Simula o pagamento da parte de `usuario_id` no racha. Nenhuma cobrança real é feita.

    Cada pessoa paga o que falta dividido por quem ainda não pagou, então a soma fecha
    exatamente no valor da reserva. Devolve {"valor", "transacao", "quitado"}.
    """
    if metodo not in METODOS_PAGAMENTO:
        raise ValueError("Escolha Pix ou cartão.")
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        reserva = conexao.execute(SQL_RACHA + " WHERE r.codigo_racha = ?", (codigo,)).fetchone()
        if reserva is None:
            raise ValueError("Racha não encontrado.")
        if not _racha_aberto(reserva):
            raise ValueError("Este racha já foi encerrado.")
        participa = usuario_id == reserva["jogador_id"] or conexao.execute(
            """SELECT 1 FROM racha_participantes
               WHERE reserva_id = ? AND usuario_id = ? AND status = 'confirmado'""",
            (reserva["id"], usuario_id),
        ).fetchone() is not None
        if not participa:
            raise ValueError("Entre no racha antes de pagar.")
        if _pagou(conexao, reserva["id"], usuario_id):
            raise ValueError("Você já pagou sua parte.")
        pessoas = 1 + _confirmados(conexao, reserva["id"])
        ja_pagaram = conexao.execute(
            "SELECT COUNT(*) FROM pagamentos_racha WHERE reserva_id = ? AND status = 'pago'",
            (reserva["id"],),
        ).fetchone()[0]
        falta = round(reserva["valor_total"] - _total_pago(conexao, reserva["id"]), 2)
        if falta <= 0.009:
            raise ValueError("O racha já está pago por completo.")
        valor = round(falta / max(1, pessoas - ja_pagaram), 2)
        transacao = "SIM-" + secrets.token_hex(4).upper()
        conexao.execute(
            """INSERT INTO pagamentos_racha (reserva_id, usuario_id, valor, metodo, status, transacao, pago_em)
               VALUES (?, ?, ?, ?, 'pago', ?, ?)
               ON CONFLICT (reserva_id, usuario_id) DO UPDATE SET
                   valor = excluded.valor, metodo = excluded.metodo, status = 'pago',
                   transacao = excluded.transacao, pago_em = excluded.pago_em""",
            (reserva["id"], usuario_id, valor, metodo, transacao, agora_local().strftime("%Y-%m-%d %H:%M")),
        )
        nome = conexao.execute(
            "SELECT COALESCE(NULLIF(nome_exibicao, ''), usuario) FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()[0]
        quando = f"{reserva['quadra']} em {_data_br(reserva['data'])} às {reserva['hora']}"
        if usuario_id != reserva["jogador_id"]:
            _notificar(
                conexao, reserva["jogador_id"], "Pagamento no racha",
                f"{nome} pagou {_formatar_valor(valor)} do racha de {quando}.", f"/racha/{codigo}",
            )
        quitado = _total_pago(conexao, reserva["id"]) >= reserva["valor_total"] - 0.009
        if quitado:
            conexao.execute(
                """UPDATE pagamentos SET status = 'pago', metodo = 'racha', gateway = 'simulado'
                   WHERE reserva_id = ?""",
                (reserva["id"],),
            )
            _notificar(
                conexao, reserva["jogador_id"], "Racha pago",
                f"Todo mundo pagou: o racha de {quando} está quitado.", f"/racha/{codigo}",
            )
            dono_quadra = conexao.execute(
                "SELECT owner_id FROM quadras WHERE id = ?", (reserva["quadra_id"],)
            ).fetchone()["owner_id"]
            _notificar(
                conexao, dono_quadra, "Pagamento recebido",
                f"A reserva de {quando} foi paga ({_formatar_valor(reserva['valor_total'])}, simulado).",
                "/dashboard",
            )
        return {"valor": valor, "transacao": transacao, "quitado": quitado}


# --- Avaliações ------------------------------------------------------------------------------
def partidas_para_avaliar(jogador_id, quadra_id=None):
    """Quadras em que o jogador já jogou (reserva ou racha) e ainda não avaliou: a partida mais recente de cada."""
    agora = agora_local()
    filtro, parametros = "", [jogador_id, jogador_id, jogador_id]
    if quadra_id is not None:
        filtro, parametros = " AND r.quadra_id = ?", parametros + [quadra_id]
    with conectar() as conexao:
        linhas = conexao.execute(
            f"""SELECT r.id, r.data, r.hora, r.duracao_minutos, q.id AS quadra_id, q.nome AS quadra
                FROM reservas r JOIN quadras q ON q.id = r.quadra_id
                WHERE r.status = 'aceita'
                  AND (r.jogador_id = ? OR EXISTS (
                      SELECT 1 FROM racha_participantes p
                      WHERE p.reserva_id = r.id AND p.usuario_id = ? AND p.status = 'confirmado'))
                  AND NOT EXISTS (SELECT 1 FROM avaliacoes a WHERE a.quadra_id = r.quadra_id AND a.jogador_id = ?)
                  {filtro}
                ORDER BY r.data DESC, r.hora DESC""",
            parametros,
        ).fetchall()
    resultado, quadras_vistas = [], set()
    for linha in linhas:
        # A avaliação é da quadra: basta a partida mais recente de cada uma.
        if linha["quadra_id"] not in quadras_vistas and _ja_terminou(linha, agora):
            quadras_vistas.add(linha["quadra_id"])
            resultado.append(dict(linha))
    return resultado


def resumo_avaliacoes(quadra_id):
    """Média, total e quantas avaliações há de cada nota (5 a 1)."""
    with conectar() as conexao:
        linhas = conexao.execute(
            "SELECT nota, COUNT(*) AS quantidade FROM avaliacoes WHERE quadra_id = ? GROUP BY nota",
            (quadra_id,),
        ).fetchall()
    por_nota = {nota: 0 for nota in range(5, 0, -1)}
    for linha in linhas:
        por_nota[linha["nota"]] = linha["quantidade"]
    total = sum(por_nota.values())
    media = sum(nota * quantidade for nota, quantidade in por_nota.items()) / total if total else 0.0
    return {"media": media, "nota": _formatar_nota(media), "total": total, "por_nota": por_nota}


# --- Bloqueio e desbloqueio por horário ------------------------------------------------------
def _somar_minutos(hora, minutos):
    total = _minutos(hora) + minutos
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"  # 24:00 vira 00:00 (meia-noite)


def _faixas_consecutivas(horas, duracao):
    """['18:00','19:00','21:00'] -> [('18:00','20:00'), ('21:00','22:00')]."""
    faixas = []
    for hora in sorted(horas):
        if faixas and faixas[-1][1] == hora:
            faixas[-1][1] = _somar_minutos(hora, duracao)
        else:
            faixas.append([hora, _somar_minutos(hora, duracao)])
    return [tuple(faixa) for faixa in faixas]


def _quadra_do_gestor(conexao, quadra_id, owner_id):
    quadra = conexao.execute(
        "SELECT id, duracao_slot FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1",
        (quadra_id, owner_id),
    ).fetchone()
    if quadra is None:
        raise ValueError("Quadra não encontrada entre as suas.")
    return quadra


def bloquear_horarios(quadra_id, owner_id, itens, motivo):
    """Bloqueia vários horários de uma vez (itens = [(data, hora), ...]).

    Horários com reserva ou já bloqueados são pulados. Devolve (bloqueados, pulados).
    """
    if motivo not in ("Manutenção", "Uso próprio"):
        raise ValueError("Selecione manutenção ou uso próprio.")
    hoje = agora_local().date().isoformat()
    por_data = {}
    for data, hora in itens:
        por_data.setdefault(data, set()).add(hora)
    if not por_data:
        raise ValueError("Selecione pelo menos um horário.")
    bloqueados = pulados = 0
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = _quadra_do_gestor(conexao, quadra_id, owner_id)
        duracao = quadra["duracao_slot"]
        for data, horas in por_data.items():
            if data < hoje:
                pulados += len(horas)
                continue
            existentes = {
                linha["hora"] for linha in conexao.execute(
                    "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ?", (quadra_id, data)
                )
            }
            reservas = conexao.execute(
                """SELECT hora, duracao_minutos FROM reservas
                   WHERE quadra_id = ? AND data = ? AND status IN ('pendente', 'aceita')""",
                (quadra_id, data),
            ).fetchall()
            bloqueios = conexao.execute(
                "SELECT hora_inicio, hora_fim FROM bloqueios WHERE quadra_id = ? AND data = ?",
                (quadra_id, data),
            ).fetchall()
            validas = []
            for hora in horas:
                fim = _somar_minutos(hora, duracao)
                ocupado = hora not in existentes or any(
                    _sobrepoe(r["hora"], r["duracao_minutos"], hora, fim) for r in reservas
                ) or any(_sobrepoe(hora, duracao, b["hora_inicio"], b["hora_fim"]) for b in bloqueios)
                if ocupado:
                    pulados += 1
                else:
                    validas.append(hora)
            for inicio, fim in _faixas_consecutivas(validas, duracao):
                conexao.execute(
                    """INSERT INTO bloqueios (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (quadra_id, owner_id, data, inicio, fim, motivo),
                )
            conexao.executemany(
                "UPDATE horarios SET livre = 0 WHERE quadra_id = ? AND data = ? AND hora = ?",
                [(quadra_id, data, hora) for hora in validas],
            )
            bloqueados += len(validas)
    return bloqueados, pulados


def desbloquear_horarios(quadra_id, owner_id, itens):
    """Libera horários específicos, mesmo que façam parte de um bloqueio maior.

    O bloqueio maior é recortado: o que não foi escolhido continua bloqueado. Devolve
    quantos horários foram liberados.
    """
    por_data = {}
    for data, hora in itens:
        por_data.setdefault(data, set()).add(hora)
    liberados = 0
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = _quadra_do_gestor(conexao, quadra_id, owner_id)
        duracao = quadra["duracao_slot"]
        for data, horas in por_data.items():
            slots = [
                linha["hora"] for linha in conexao.execute(
                    "SELECT hora FROM horarios WHERE quadra_id = ? AND data = ? ORDER BY hora", (quadra_id, data)
                )
            ]
            bloqueios = conexao.execute(
                "SELECT * FROM bloqueios WHERE quadra_id = ? AND owner_id = ? AND data = ?",
                (quadra_id, owner_id, data),
            ).fetchall()
            for bloqueio in bloqueios:
                cobertos = {
                    hora for hora in slots
                    if _sobrepoe(hora, duracao, bloqueio["hora_inicio"], bloqueio["hora_fim"])
                }
                if not cobertos & horas:
                    continue
                conexao.execute("DELETE FROM bloqueios WHERE id = ?", (bloqueio["id"],))
                for inicio, fim in _faixas_consecutivas(cobertos - horas, duracao):
                    conexao.execute(
                        """INSERT INTO bloqueios (quadra_id, owner_id, data, hora_inicio, hora_fim, motivo)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (quadra_id, owner_id, data, inicio, fim, bloqueio["motivo"]),
                    )
            restantes = conexao.execute(
                "SELECT hora_inicio, hora_fim FROM bloqueios WHERE quadra_id = ? AND data = ?", (quadra_id, data)
            ).fetchall()
            reservados = {
                linha["hora"] for linha in conexao.execute(
                    """SELECT hora FROM reservas WHERE quadra_id = ? AND data = ?
                         AND status IN ('pendente', 'aceita')""",
                    (quadra_id, data),
                )
            }
            for hora in horas & set(slots):
                if hora in reservados or any(
                    _sobrepoe(hora, duracao, b["hora_inicio"], b["hora_fim"]) for b in restantes
                ):
                    continue
                cursor = conexao.execute(
                    "UPDATE horarios SET livre = 1 WHERE quadra_id = ? AND data = ? AND hora = ? AND livre = 0",
                    (quadra_id, data, hora),
                )
                liberados += cursor.rowcount
    return liberados


# --- Cupons de desconto para horários ociosos ------------------------------------------------
PERCENTUAIS_CUPOM = (10, 15, 20, 25, 30, 40, 50)


def _cupom_valido(conexao, codigo, quadra_id, data, hora):
    cupom = conexao.execute(
        "SELECT * FROM cupons WHERE codigo = ? COLLATE NOCASE", ((codigo or "").strip(),)
    ).fetchone()
    if cupom is None or not cupom["ativo"]:
        raise ValueError("Cupom inválido ou encerrado.")
    if cupom["quadra_id"] != quadra_id:
        raise ValueError("Este cupom é de outra quadra.")
    if data > cupom["valido_ate"]:
        raise ValueError(f"Este cupom vale só até {_data_br(cupom['valido_ate'])}.")
    if not _minutos(cupom["hora_inicio"]) <= _minutos(hora) < _minutos(cupom["hora_fim"], fim=True):
        raise ValueError(
            f"Este cupom vale para horários das {cupom['hora_inicio']} às "
            f"{'24:00' if cupom['hora_fim'] == '00:00' else cupom['hora_fim']}."
        )
    if cupom["limite_usos"] is not None and cupom["usos"] >= cupom["limite_usos"]:
        raise ValueError("Este cupom já foi usado o número máximo de vezes.")
    return cupom


def previa_preco(quadra_id, data, hora, codigo):
    """Valor com o cupom aplicado, para mostrar antes de reservar. ValueError se não valer."""
    with conectar() as conexao:
        quadra = conexao.execute(
            "SELECT preco_hora, duracao_slot FROM quadras WHERE id = ?", (quadra_id,)
        ).fetchone()
        cupom = _cupom_valido(conexao, codigo, quadra_id, data, hora)
    original = quadra["preco_hora"] * quadra["duracao_slot"] / 60
    desconto = round(original * cupom["percentual"] / 100, 2)
    return {
        "codigo": cupom["codigo"], "percentual": cupom["percentual"],
        "original": original, "desconto": desconto, "total": round(original - desconto, 2),
    }


def cupons_ativos_quadra(quadra_id):
    """Cupons que os jogadores podem usar agora nesta quadra."""
    hoje = agora_local().date().isoformat()
    with conectar() as conexao:
        linhas = conexao.execute(
            """SELECT codigo, percentual, hora_inicio, hora_fim, valido_ate, limite_usos, usos
               FROM cupons
               WHERE quadra_id = ? AND ativo = 1 AND valido_ate >= ?
                 AND (limite_usos IS NULL OR usos < limite_usos)
               ORDER BY percentual DESC""",
            (quadra_id, hoje),
        ).fetchall()
    return [dict(linha) for linha in linhas]


def cupom_para_horario(cupons, data, hora):
    """O maior desconto da lista que vale para (data, hora), ou None."""
    for cupom in cupons:
        if data <= cupom["valido_ate"] and (
            _minutos(cupom["hora_inicio"]) <= _minutos(hora) < _minutos(cupom["hora_fim"], fim=True)
        ):
            return cupom
    return None


def criar_cupom(owner_id, quadra_id, percentual, hora_inicio, hora_fim, dias_validade=7, limite_usos=None):
    """Cria um cupom para a faixa de horários e avisa os jogadores que já conhecem a quadra."""
    try:
        percentual = int(percentual)
        dias_validade = int(dias_validade)
        limite_usos = int(limite_usos) if limite_usos not in (None, "", 0, "0") else None
        inicio, fim = _minutos(hora_inicio), _minutos(hora_fim, fim=True)
    except (TypeError, ValueError) as erro:
        raise ValueError("Confira o desconto, a faixa de horários e a validade.") from erro
    if not 5 <= percentual <= 50:
        raise ValueError("O desconto deve ser de 5% a 50%.")
    if inicio >= fim:
        raise ValueError("O horário final deve ser depois do inicial.")
    if not 1 <= dias_validade <= DIAS_GRADE:
        raise ValueError(f"A validade deve ser de 1 a {DIAS_GRADE} dias.")
    if limite_usos is not None and limite_usos < 1:
        raise ValueError("O limite de usos deve ser pelo menos 1.")
    valido_ate = (agora_local().date() + timedelta(days=dias_validade - 1)).isoformat()
    with conectar() as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        quadra = conexao.execute(
            "SELECT id, nome FROM quadras WHERE id = ? AND owner_id = ? AND ativa = 1", (quadra_id, owner_id)
        ).fetchone()
        if quadra is None:
            raise ValueError("Quadra não encontrada entre as suas.")
        while True:
            codigo = f"OCIOSO{percentual}-{secrets.token_hex(2).upper()}"
            try:
                cursor = conexao.execute(
                    """INSERT INTO cupons (owner_id, quadra_id, codigo, percentual, hora_inicio, hora_fim,
                                           valido_ate, limite_usos)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (owner_id, quadra_id, codigo, percentual, hora_inicio, hora_fim, valido_ate, limite_usos),
                )
                break
            except sqlite3.IntegrityError:
                continue
        faixa = f"das {hora_inicio} às {'24:00' if hora_fim == '00:00' else hora_fim}"
        interessados = conexao.execute(
            """SELECT u.id FROM usuarios u
               WHERE u.tipo = 'jogador' AND (
                   EXISTS (SELECT 1 FROM favoritos f WHERE f.usuario_id = u.id AND f.quadra_id = ?)
                   OR EXISTS (SELECT 1 FROM reservas r WHERE r.jogador_id = u.id AND r.quadra_id = ?))""",
            (quadra_id, quadra_id),
        ).fetchall()
        for jogador in interessados:
            _notificar(
                conexao, jogador["id"], f"{percentual}% de desconto na {quadra['nome']}",
                f"Use o cupom {codigo} em horários {faixa} até {_data_br(valido_ate)}.",
                f"/quadra/{quadra_id}",
            )
        return {
            "id": cursor.lastrowid, "codigo": codigo, "percentual": percentual, "valido_ate": valido_ate,
            "avisados": len(interessados),
        }


def encerrar_cupom(cupom_id, owner_id):
    with conectar() as conexao:
        cursor = conexao.execute(
            "UPDATE cupons SET ativo = 0 WHERE id = ? AND owner_id = ? AND ativo = 1", (cupom_id, owner_id)
        )
        return cursor.rowcount == 1


def listar_cupons_gestor(owner_id):
    hoje = agora_local().date().isoformat()
    with conectar() as conexao:
        linhas = conexao.execute(
            """SELECT c.*, q.nome AS quadra,
                      (SELECT COALESCE(SUM(r.desconto), 0) FROM reservas r
                       WHERE r.cupom_codigo = c.codigo AND r.status IN ('pendente', 'aceita')) AS desconto_total
               FROM cupons c JOIN quadras q ON q.id = c.quadra_id
               WHERE c.owner_id = ?
               ORDER BY c.ativo DESC, c.id DESC LIMIT 30""",
            (owner_id,),
        ).fetchall()
    cupons = []
    for linha in linhas:
        cupom = dict(linha)
        esgotado = cupom["limite_usos"] is not None and cupom["usos"] >= cupom["limite_usos"]
        cupom["vigente"] = bool(cupom["ativo"]) and cupom["valido_ate"] >= hoje and not esgotado
        cupons.append(cupom)
    return cupons


# --- Dashboard do gestor ---------------------------------------------------------------------
DIAS_SEMANA = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
LIMITE_OCIOSO = 0.3  # horários com menos de 30% de ocupação contam como ociosos


def dashboard_gestor(owner_id, quadra_id=None, dias=30):
    """Números do dashboard: uso por dia/horário, dinheiro recebido e horários ociosos.

    Considera `dias` para trás e os próximos DIAS_GRADE dias (o que já está reservado).
    """
    dias = max(7, min(int(dias), DIAS_HISTORICO))
    agora = agora_local()
    hoje = agora.date()
    inicio = (hoje - timedelta(days=dias)).isoformat()
    fim = (hoje + timedelta(days=DIAS_GRADE)).isoformat()
    filtro, parametros_quadra = "", []
    if quadra_id is not None:
        filtro, parametros_quadra = " AND q.id = ?", [int(quadra_id)]

    with conectar() as conexao:
        reservas = conexao.execute(
            f"""SELECT r.id, r.data, r.hora, r.status, r.valor_total, r.desconto, r.cupom_codigo,
                       (SELECT COALESCE(SUM(p.valor), 0) FROM pagamentos_racha p
                        WHERE p.reserva_id = r.id AND p.status = 'pago') AS pago
                FROM reservas r JOIN quadras q ON q.id = r.quadra_id
                WHERE q.owner_id = ? AND r.data >= ? AND r.data < ?{filtro}""",
            [owner_id, inicio, fim, *parametros_quadra],
        ).fetchall()
        slots = conexao.execute(
            f"""SELECT h.data, h.hora FROM horarios h JOIN quadras q ON q.id = h.quadra_id
                WHERE q.owner_id = ? AND q.ativa = 1 AND h.data >= ? AND h.data < ?{filtro}""",
            [owner_id, inicio, fim, *parametros_quadra],
        ).fetchall()
        recebimentos = conexao.execute(
            f"""SELECT substr(p.pago_em, 1, 10) AS dia, SUM(p.valor) AS valor
                FROM pagamentos_racha p JOIN reservas r ON r.id = p.reserva_id
                JOIN quadras q ON q.id = r.quadra_id
                WHERE q.owner_id = ? AND p.status = 'pago' AND p.pago_em >= ?{filtro}
                GROUP BY dia""",
            [owner_id, (hoje - timedelta(days=13)).isoformat(), *parametros_quadra],
        ).fetchall()

    ativas = [r for r in reservas if r["status"] in ("pendente", "aceita")]
    # Uso por dia da semana x horário (pedidos pendentes e confirmados).
    mapa = {}
    for reserva in ativas:
        dia_semana = date.fromisoformat(reserva["data"]).weekday()
        mapa[(dia_semana, reserva["hora"])] = mapa.get((dia_semana, reserva["hora"]), 0) + 1
    horas = sorted({slot["hora"] for slot in slots} | {r["hora"] for r in ativas})

    # Ocupação por horário do dia: reservados / horários oferecidos no período.
    oferecidos, ocupados = {}, {}
    chaves_reservadas = {(r["data"], r["hora"]) for r in ativas}
    for slot in slots:
        oferecidos[slot["hora"]] = oferecidos.get(slot["hora"], 0) + 1
        if (slot["data"], slot["hora"]) in chaves_reservadas:
            ocupados[slot["hora"]] = ocupados.get(slot["hora"], 0) + 1
    ocupacao_hora = [
        {"hora": hora, "reservas": ocupados.get(hora, 0), "oferecidos": oferecidos[hora],
         "taxa": ocupados.get(hora, 0) / oferecidos[hora]}
        for hora in sorted(oferecidos)
    ]

    # Faixas ociosas: horários seguidos abaixo do limite de ocupação.
    ociosas, atual = [], []
    for item in ocupacao_hora:
        if item["taxa"] < LIMITE_OCIOSO:
            atual.append(item)
        elif atual:
            ociosas.append(atual)
            atual = []
    if atual:
        ociosas.append(atual)
    duracao = 60
    if len(ocupacao_hora) > 1:
        duracao = _minutos(ocupacao_hora[1]["hora"]) - _minutos(ocupacao_hora[0]["hora"])
    faixas_ociosas = [
        {
            "hora_inicio": faixa[0]["hora"],
            "hora_fim": _somar_minutos(faixa[-1]["hora"], max(30, duracao)),
            "taxa": sum(i["reservas"] for i in faixa) / max(1, sum(i["oferecidos"] for i in faixa)),
            "horarios": len(faixa),
        }
        for faixa in ociosas
    ]
    faixas_ociosas.sort(key=lambda faixa: (faixa["taxa"], -faixa["horarios"]))

    # Dinheiro: o que já entrou (pagamentos do racha) e o que está previsto nos próximos dias.
    recebido_por_dia = {linha["dia"]: linha["valor"] for linha in recebimentos}
    previsto_por_dia = {}
    hoje_txt = hoje.isoformat()
    for reserva in ativas:
        if reserva["status"] == "aceita" and reserva["data"] >= hoje_txt:
            restante = max(0.0, reserva["valor_total"] - reserva["pago"])
            previsto_por_dia[reserva["data"]] = previsto_por_dia.get(reserva["data"], 0) + restante
    linha_tempo = []
    for deslocamento in range(-13, DIAS_GRADE):
        dia = (hoje + timedelta(days=deslocamento)).isoformat()
        linha_tempo.append({
            "data": dia,
            "recebido": round(recebido_por_dia.get(dia, 0.0), 2),
            "previsto": round(previsto_por_dia.get(dia, 0.0), 2) if deslocamento >= 0 else 0.0,
        })

    aceitas_periodo = [r for r in reservas if r["status"] == "aceita" and r["data"] <= hoje_txt]
    total_slots = len(slots)
    return {
        "dias": dias,
        "dias_semana": DIAS_SEMANA,
        "horas": horas,
        "mapa_uso": mapa,
        "maior_uso": max(mapa.values(), default=0),
        "ocupacao_hora": ocupacao_hora,
        "faixas_ociosas": faixas_ociosas[:3],
        "linha_tempo": linha_tempo,
        "recebido_14_dias": round(sum(recebido_por_dia.values()), 2),
        "a_receber": round(sum(previsto_por_dia.values()), 2),
        "faturamento_periodo": round(sum(r["valor_total"] for r in aceitas_periodo), 2),
        "reservas_periodo": len(aceitas_periodo),
        "ticket_medio": (
            round(sum(r["valor_total"] for r in aceitas_periodo) / len(aceitas_periodo), 2)
            if aceitas_periodo else 0.0
        ),
        "desconto_cupons": round(sum(r["desconto"] for r in ativas if r["cupom_codigo"]), 2),
        "reservas_com_cupom": sum(1 for r in ativas if r["cupom_codigo"]),
        "taxa_ocupacao": len(chaves_reservadas & {(s["data"], s["hora"]) for s in slots}) / total_slots
        if total_slots else 0.0,
    }
