"""Camada de conexão ao banco de dados, segurança de senha e seed local de testes."""

import hashlib
import hmac
import os
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlmodel import Session, SQLModel, select

from loja_mumix.models import (
    Cliente,
    Lista,
    ListaItem,
    Loja,
    Pedido,
    PedidoItem,
    Produto,
    Usuario,
    UsuarioLoja,
)

load_dotenv()

LOCAL_DB_PATH = Path(__file__).resolve().parent.parent / "loja_mumix_local.db"

_engine = None
_initialized = False


def get_database_url() -> str:
    """Retorna DATABASE_URL do ambiente ou fallback SQLite local para testes."""
    env_url = os.getenv("DATABASE_URL", "").strip()
    if env_url:
        return env_url
    return f"sqlite:///{LOCAL_DB_PATH.as_posix()}"


def is_local_sqlite() -> bool:
    """Indica se a aplicação está operando em modo de teste local (SQLite)."""
    return get_database_url().startswith("sqlite:")


def hash_password(password: str) -> str:
    """Gera hash PBKDF2-HMAC-SHA256 com salt aleatório."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Valida senha contra hash PBKDF2 armazenado (ou texto simples em migrações legadas)."""
    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            _, salt, expected_hex = stored_hash.split("$", 2)
        except ValueError:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
        )
        return hmac.compare_digest(digest.hex(), expected_hex)
    return hmac.compare_digest(password, stored_hash)


def get_engine():
    """Cria (ou reutiliza) a engine SQLAlchemy configurada para Supabase ou SQLite."""
    global _engine, _initialized
    if _engine is None:
        db_url = get_database_url()
        if db_url.startswith("sqlite:"):
            _engine = create_engine(
                db_url,
                connect_args={"check_same_thread": False},
            ).execution_options(schema_translate_map={"loja": None})
        else:
            # Supabase Transaction Pooler (porta 6543): desabilita prepared statements no psycopg3.
            _engine = create_engine(
                db_url,
                pool_pre_ping=True,
                pool_size=5,
                max_overflow=10,
                connect_args={"prepare_threshold": None},
            )
    if not _initialized:
        _initialized = True
        if is_local_sqlite():
            _ensure_local_sqlite_ready(_engine)
    return _engine


@contextmanager
def get_session() -> Iterator[Session]:
    """Context manager transacional para operações no banco."""
    engine = get_engine()
    with Session(engine) as session:
        yield session


def apply_row_lock(stmt, session: Session):
    """Aplica SELECT ... FOR UPDATE quando o dialeto é PostgreSQL."""
    if session.bind and session.bind.dialect.name == "postgresql":
        return stmt.with_for_update()
    return stmt


def estoque_vendavel(estoque_real: int) -> int:
    """Regra de Estoque Zero (-3): MAX(estoque_real - 3, 0)."""
    return max(int(estoque_real) - 3, 0)


def _ensure_local_sqlite_ready(engine) -> None:
    """Cria tabelas e popula dados de demonstração no SQLite local caso esteja vazio."""
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        if session.exec(select(Usuario)).first() is not None:
            return

        now = datetime.now(timezone.utc)

        cliente = Cliente(nome="Rede Mumix Supermercados", cnpj="12.345.678/0001-90")
        session.add(cliente)
        session.flush()

        loja_matriz = Loja(
            cliente_id=cliente.id,
            codigo_erp="LJ001",
            nome="Mumix Matriz - Centro",
            cnpj="12.345.678/0001-90",
        )
        loja_filial = Loja(
            cliente_id=cliente.id,
            codigo_erp="LJ002",
            nome="Mumix Filial - Zona Sul",
            cnpj="12.345.678/0002-71",
        )
        session.add_all([loja_matriz, loja_filial])
        session.flush()

        user_multi = Usuario(
            nome="Carlos Comprador (Multi-loja)",
            email="comprador@mumix.com.br",
            senha_hash=hash_password("123456"),
            role="CLIENTE",
        )
        user_filial = Usuario(
            nome="Mariana Gerente (Filial)",
            email="filial@mumix.com.br",
            senha_hash=hash_password("123456"),
            role="CLIENTE",
        )
        session.add_all([user_multi, user_filial])
        session.flush()

        session.add_all(
            [
                UsuarioLoja(usuario_id=user_multi.id, loja_id=loja_matriz.id),
                UsuarioLoja(usuario_id=user_multi.id, loja_id=loja_filial.id),
                UsuarioLoja(usuario_id=user_filial.id, loja_id=loja_filial.id),
            ]
        )

        produtos = [
            Produto(
                codigo_erp="1001",
                sku="ARZ-5KG",
                descricao="Arroz Tipo 1 Premium 5kg",
                unidade="FD",
                preco_venda=27.90,
                estoque_real=48,  # vendável: 45
            ),
            Produto(
                codigo_erp="1002",
                sku="FEJ-1KG",
                descricao="Feijão Carioca Selecionado 1kg",
                unidade="FD",
                preco_venda=8.45,
                estoque_real=25,  # vendável: 22
            ),
            Produto(
                codigo_erp="1003",
                sku="OLE-900",
                descricao="Óleo de Soja Refinado 900ml",
                unidade="CX",
                preco_venda=6.80,
                estoque_real=15,  # vendável: 12
            ),
            Produto(
                codigo_erp="1004",
                sku="CAF-500",
                descricao="Café Torrado e Moído Tradicional 500g",
                unidade="PCT",
                preco_venda=18.50,
                estoque_real=6,  # vendável: 3
            ),
            Produto(
                codigo_erp="1005",
                sku="ACU-5KG",
                descricao="Açúcar Cristal Especial 5kg",
                unidade="FD",
                preco_venda=19.90,
                estoque_real=3,  # vendável: 0 (margem -3 zera o saldo!)
            ),
            Produto(
                codigo_erp="1006",
                sku="MAC-500",
                descricao="Macarrão Espaguete Sêmola 500g",
                unidade="CX",
                preco_venda=4.20,
                estoque_real=33,  # vendável: 30
            ),
        ]
        session.add_all(produtos)
        session.flush()

        lista_ativa = Lista(
            titulo="Lista Semanal Mercearia — Reposição",
            descricao="Produtos liberados para reposição com prazo até 10:00 do próximo dia útil.",
            status="ATIVA",
            prazo_limite=now + timedelta(days=1, hours=10),
            created_by="operador@mumix.com.br",
        )
        lista_anterior = Lista(
            titulo="Lista Bebidas & Matinais — Semana Anterior",
            descricao="Lista já encerrada com pedido de exemplo no histórico.",
            status="ENCERRADA",
            prazo_limite=now - timedelta(days=2),
            created_by="operador@mumix.com.br",
        )
        lista_pendente_demo = Lista(
            titulo="Lista Ofertas Especiais — Lote 02",
            descricao="Lista ativa com pedido PENDENTE pré-criado para testar edição e log.",
            status="ATIVA",
            prazo_limite=now + timedelta(days=2),
            created_by="operador@mumix.com.br",
        )
        session.add_all([lista_ativa, lista_anterior, lista_pendente_demo])
        session.flush()

        for prod in produtos:
            session.add(ListaItem(lista_id=lista_ativa.id, produto_id=prod.id))
            session.add(ListaItem(lista_id=lista_anterior.id, produto_id=prod.id))
            session.add(ListaItem(lista_id=lista_pendente_demo.id, produto_id=prod.id))

        # Pedido PENDENTE na loja Matriz (editável para testes)
        pedido_pendente = Pedido(
            numero_pedido="PED-2026-0001",
            lista_id=lista_pendente_demo.id,
            loja_id=loja_matriz.id,
            usuario_id=user_multi.id,
            status="PENDENTE",
            editado=False,
            valor_total=round(2 * 27.90 + 3 * 8.45, 2),
            created_at=now - timedelta(hours=3),
            updated_at=now - timedelta(hours=3),
        )
        # Pedido BAIXADO na loja Matriz (bloqueado para edição)
        pedido_baixado = Pedido(
            numero_pedido="PED-2026-0000",
            lista_id=lista_anterior.id,
            loja_id=loja_matriz.id,
            usuario_id=user_multi.id,
            status="BAIXADO",
            editado=False,
            valor_total=round(5 * 6.80, 2),
            baixado_em=now - timedelta(days=1, hours=12),
            baixado_por="operador@mumix.com.br",
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(days=1, hours=12),
        )
        # Pedido antigo (> 7 dias) para demonstrar o filtro de 7 dias
        pedido_antigo = Pedido(
            numero_pedido="PED-2026-0099",
            lista_id=lista_anterior.id,
            loja_id=loja_filial.id,
            usuario_id=user_filial.id,
            status="BAIXADO",
            editado=False,
            valor_total=42.00,
            baixado_em=now - timedelta(days=9),
            baixado_por="operador@mumix.com.br",
            created_at=now - timedelta(days=10),
            updated_at=now - timedelta(days=9),
        )
        session.add_all([pedido_pendente, pedido_baixado, pedido_antigo])
        session.flush()

        session.add_all(
            [
                PedidoItem(
                    pedido_id=pedido_pendente.id,
                    produto_id=produtos[0].id,
                    codigo_erp=produtos[0].codigo_erp,
                    descricao=produtos[0].descricao,
                    quantidade=2,
                    preco_unitario=produtos[0].preco_venda,
                    subtotal=round(2 * produtos[0].preco_venda, 2),
                ),
                PedidoItem(
                    pedido_id=pedido_pendente.id,
                    produto_id=produtos[1].id,
                    codigo_erp=produtos[1].codigo_erp,
                    descricao=produtos[1].descricao,
                    quantidade=3,
                    preco_unitario=produtos[1].preco_venda,
                    subtotal=round(3 * produtos[1].preco_venda, 2),
                ),
                PedidoItem(
                    pedido_id=pedido_baixado.id,
                    produto_id=produtos[2].id,
                    codigo_erp=produtos[2].codigo_erp,
                    descricao=produtos[2].descricao,
                    quantidade=5,
                    preco_unitario=produtos[2].preco_venda,
                    subtotal=round(5 * produtos[2].preco_venda, 2),
                ),
                PedidoItem(
                    pedido_id=pedido_antigo.id,
                    produto_id=produtos[5].id,
                    codigo_erp=produtos[5].codigo_erp,
                    descricao=produtos[5].descricao,
                    quantidade=10,
                    preco_unitario=produtos[5].preco_venda,
                    subtotal=round(10 * produtos[5].preco_venda, 2),
                ),
            ]
        )

        session.commit()
