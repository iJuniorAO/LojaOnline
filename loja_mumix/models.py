"""Modelos SQLModel mapeados para o schema 'public' no PostgreSQL (Supabase)."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import CheckConstraint, Column, ForeignKey, Numeric, Text, UniqueConstraint, Uuid
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    """Retorna o timestamp UTC atual sem informações ambíguas."""
    return datetime.now(timezone.utc)


class Cliente(SQLModel, table=True):
    """Grupo ou cliente corporativo proprietário de uma ou mais lojas."""

    __tablename__ = "clientes"
    __table_args__ = {"schema": "public"}

    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str = Field(max_length=150)
    cnpj: Optional[str] = Field(default=None, max_length=20)
    ativo: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utc_now)


class Loja(SQLModel, table=True):
    """Loja / filial vinculada a um cliente."""

    __tablename__ = "lojas"
    __table_args__ = {"schema": "public"}

    id: Optional[int] = Field(default=None, primary_key=True)
    cliente_id: int = Field(foreign_key="public.clientes.id")
    codigo_erp: str = Field(max_length=40, unique=True)
    nome: str = Field(max_length=150)
    cnpj: Optional[str] = Field(default=None, max_length=20)
    ativo: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utc_now)


class Perfil(SQLModel, table=True):
    """Perfil e permissões vinculados a auth.users (Supabase Auth)."""

    __tablename__ = "perfis"
    __table_args__ = {"schema": "public"}

    user_id: str = Field(sa_column=Column(Uuid(as_uuid=False), primary_key=True))
    created_at: Optional[datetime] = Field(default_factory=utc_now)
    nome: Optional[str] = Field(default=None)
    role: Optional[str] = Field(default="cliente")
    status: Optional[str] = Field(default="pendente")
    dept: Optional[str] = Field(default="cliente")


class LoginLoja(SQLModel, table=True):
    """Tabela associativa N:N entre usuários (UUID) e lojas."""

    __tablename__ = "login_lojas"
    __table_args__ = {"schema": "public"}

    login_id: str = Field(
        sa_column=Column(
            Uuid(as_uuid=False),
            ForeignKey("public.perfis.user_id"),
            primary_key=True,
        )
    )
    loja_id: int = Field(foreign_key="public.lojas.id", primary_key=True)


class Usuario(SQLModel, table=True):
    """Credenciais locais para testes offline em SQLite (não utilizado em produção)."""

    __tablename__ = "usuarios"
    __table_args__ = {"schema": "public"}

    id: Optional[int] = Field(default=None, primary_key=True)
    auth_user_id: str = Field(
        sa_column=Column(
            Uuid(as_uuid=False),
            ForeignKey("public.perfis.user_id"),
            nullable=False,
            unique=True,
        )
    )
    email: str = Field(max_length=180, unique=True)
    senha_hash: str
    ativo: bool = Field(default=True)
    created_at: datetime = Field(default_factory=utc_now)


class Produto(SQLModel, table=True):
    """Produto disponível para venda B2B com estoque real para margem (-3)."""

    __tablename__ = "produtos"
    __table_args__ = {"schema": "public"}

    id: Optional[int] = Field(default=None, primary_key=True)
    codigo_erp: str = Field(max_length=40, unique=True)
    sku: Optional[str] = Field(default=None, max_length=60)
    descricao: str = Field(max_length=220)
    unidade: str = Field(default="UN", max_length=20)
    preco_venda: float = Field(default=0.0, sa_column=Column(Numeric(12, 2), nullable=False))
    estoque_real: int = Field(default=0)
    ativo: bool = Field(default=True)
    updated_at: datetime = Field(default_factory=utc_now)


class Lista(SQLModel, table=True):
    """Lista de produtos liberada pelo operador no Streamlit."""

    __tablename__ = "listas"
    __table_args__ = (
        CheckConstraint(
            "status IN ('RASCUNHO', 'ATIVA', 'ENCERRADA')",
            name="ck_lista_status",
        ),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    titulo: str = Field(max_length=160)
    descricao: Optional[str] = Field(default=None, sa_column=Column(Text))
    status: str = Field(default="ATIVA", max_length=20)
    prazo_limite: datetime
    created_by: Optional[str] = Field(default=None, max_length=120)
    created_at: datetime = Field(default_factory=utc_now)


class ListaItem(SQLModel, table=True):
    """Produto associado a uma lista com preço opcional específico da lista."""

    __tablename__ = "lista_itens"
    __table_args__ = (
        UniqueConstraint("lista_id", "produto_id", name="uq_lista_produto"),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    lista_id: int = Field(foreign_key="public.listas.id")
    produto_id: int = Field(foreign_key="public.produtos.id")
    preco_lista: Optional[float] = Field(
        default=None,
        sa_column=Column(Numeric(12, 2), nullable=True),
    )


class Carrinho(SQLModel, table=True):
    """Carrinho rascunho persistido no banco por (lista_id, loja_id)."""

    __tablename__ = "carrinhos"
    __table_args__ = (
        UniqueConstraint("lista_id", "loja_id", name="uq_carrinho_lista_loja"),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    lista_id: int = Field(foreign_key="public.listas.id")
    loja_id: int = Field(foreign_key="public.lojas.id")
    updated_at: datetime = Field(default_factory=utc_now)


class CarrinhoItem(SQLModel, table=True):
    """Item persistido do carrinho rascunho."""

    __tablename__ = "carrinho_itens"
    __table_args__ = (
        UniqueConstraint("carrinho_id", "produto_id", name="uq_carrinho_produto"),
        CheckConstraint("quantidade > 0", name="ck_carrinho_item_qtd"),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    carrinho_id: int = Field(foreign_key="public.carrinhos.id")
    produto_id: int = Field(foreign_key="public.produtos.id")
    quantidade: int
    preco_unitario: float = Field(sa_column=Column(Numeric(12, 2), nullable=False))


class Pedido(SQLModel, table=True):
    """Pedido B2B confirmado (único por lista e loja)."""

    __tablename__ = "pedidos"
    __table_args__ = (
        UniqueConstraint("lista_id", "loja_id", name="uq_pedido_lista_loja"),
        CheckConstraint("status IN ('PENDENTE', 'BAIXADO')", name="ck_pedido_status"),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    numero_pedido: str = Field(max_length=30, unique=True)
    lista_id: int = Field(foreign_key="public.listas.id")
    loja_id: int = Field(foreign_key="public.lojas.id")
    status: str = Field(default="PENDENTE", max_length=20)
    editado: bool = Field(default=False)
    valor_total: float = Field(default=0.0, sa_column=Column(Numeric(12, 2), nullable=False))
    baixado_em: Optional[datetime] = Field(default=None)
    baixado_por: Optional[str] = Field(default=None, max_length=120)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class PedidoItem(SQLModel, table=True):
    """Item de um pedido confirmado."""

    __tablename__ = "pedido_itens"
    __table_args__ = (
        UniqueConstraint("pedido_id", "produto_id", name="uq_pedido_produto"),
        CheckConstraint("quantidade > 0", name="ck_pedido_item_qtd"),
        {"schema": "public"},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    pedido_id: int = Field(foreign_key="public.pedidos.id")
    produto_id: int = Field(foreign_key="public.produtos.id")
    codigo_erp: str = Field(max_length=40)
    descricao: str = Field(max_length=220)
    quantidade: int
    preco_unitario: float = Field(sa_column=Column(Numeric(12, 2), nullable=False))
    subtotal: float = Field(sa_column=Column(Numeric(12, 2), nullable=False))


class PedidoEdicaoLog(SQLModel, table=True):
    """Log detalhado de alterações feitas em pedidos PENDENTES."""

    __tablename__ = "pedido_edicao_logs"
    __table_args__ = {"schema": "public"}

    id: Optional[int] = Field(default=None, primary_key=True)
    pedido_id: int = Field(foreign_key="public.pedidos.id")
    usuario_nome: str = Field(max_length=120)
    resumo_texto: str = Field(sa_column=Column(Text, nullable=False))
    detalhes_json: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utc_now)
