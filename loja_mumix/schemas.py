"""Tipos Pydantic compartilhados pelo rx.State e utilitários de formatação."""

from datetime import datetime, timezone
from pydantic import BaseModel


def ensure_utc(dt: datetime) -> datetime:
    """Normaliza timestamps naive (SQLite) para UTC aware para comparações seguras."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_brl(value: float) -> str:
    """Formata valor numérico no padrão monetário brasileiro (R$ 1.234,56)."""
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_dt_br(dt: datetime) -> str:
    """Formata datetime em padrão brasileiro DD/MM/AAAA HH:MM."""
    local_dt = ensure_utc(dt).astimezone()
    return local_dt.strftime("%d/%m/%Y %H:%M")


class LojaInfo(BaseModel):
    """Resumo de uma loja vinculada ao usuário autenticado."""

    id: int
    codigo_erp: str
    nome: str
    cnpj: str = ""


class ListaInfo(BaseModel):
    """Resumo de lista ativa disponível para pedido."""

    id: int
    titulo: str
    descricao: str = ""
    prazo_limite_str: str
    ja_pedida: bool = False
    pedido_numero: str = ""
    pedido_status: str = ""


class ProdutoCatalogoItem(BaseModel):
    """Produto exibido na vitrine com saldo vendável já aplicando a margem -3."""

    produto_id: int
    codigo_erp: str
    sku: str = ""
    descricao: str
    unidade: str
    preco_unitario: float
    preco_formatado: str
    estoque_real: int
    estoque_vendavel: int
    no_carrinho: int = 0


class CarrinhoItemView(BaseModel):
    """Item exibido no painel de carrinho persistente."""

    produto_id: int
    codigo_erp: str
    descricao: str
    unidade: str
    quantidade: int
    preco_unitario: float
    preco_formatado: str
    subtotal: float
    subtotal_formatado: str
    estoque_vendavel: int


class PedidoResumo(BaseModel):
    """Linha do histórico de pedidos (janela máxima de 7 dias)."""

    id: int
    numero_pedido: str
    lista_id: int
    lista_titulo: str
    loja_id: int
    loja_nome: str
    status: str
    editado: bool
    valor_total: float
    valor_total_formatado: str
    criado_em_str: str
    atualizado_em_str: str
    qtd_itens: int
    pode_editar: bool
    tem_log: bool = False


class PedidoItemEdit(BaseModel):
    """Item editável de um pedido PENDENTE."""

    produto_id: int
    codigo_erp: str
    descricao: str
    unidade: str
    quantidade_original: int
    quantidade_nova: int
    preco_unitario: float
    preco_formatado: str
    subtotal_formatado: str
    estoque_maximo_edicao: int


class ProdutoAdicionalEdit(BaseModel):
    """Produto da lista disponível para inclusão durante a edição do pedido."""

    produto_id: int
    codigo_erp: str
    descricao: str
    unidade: str
    preco_unitario: float
    preco_formatado: str
    estoque_vendavel: int


class EdicaoLogView(BaseModel):
    """Histórico de log gerado após edição concluída."""

    id: int
    usuario_nome: str
    criado_em_str: str
    resumo_texto: str
