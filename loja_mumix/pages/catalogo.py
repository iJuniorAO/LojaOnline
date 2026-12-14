"""Vitrine da lista ativa, validação de estoque (-3) e carrinho persistente."""

import reflex as rx

from loja_mumix.components.navbar import navbar
from loja_mumix.schemas import CarrinhoItemView, ProdutoCatalogoItem
from loja_mumix.state.auth_state import AuthState
from loja_mumix.state.loja_state import LojaState


def _linha_produto(item: ProdutoCatalogoItem) -> rx.Component:
    return rx.table.row(
        rx.table.cell(
            rx.badge(item.codigo_erp, variant="soft", color_scheme="gray"),
        ),
        rx.table.cell(
            rx.vstack(
                rx.text(item.descricao, weight="medium", size="2"),
                rx.cond(
                    item.sku != "",
                    rx.text(f"SKU: {item.sku}", size="1", color="gray"),
                ),
                spacing="0",
                align="start",
            )
        ),
        rx.table.cell(rx.text(item.unidade, size="2")),
        rx.table.cell(rx.text(item.preco_formatado, weight="medium", size="2")),
        rx.table.cell(
            rx.cond(
                item.estoque_vendavel > 0,
                rx.badge(
                    f"{item.estoque_vendavel} {item.unidade}",
                    color_scheme="green",
                    variant="soft",
                ),
                rx.badge(
                    "Sem saldo",
                    color_scheme="red",
                    variant="soft",
                ),
            )
        ),
        rx.table.cell(
            rx.cond(
                LojaState.lista_ja_pedida,
                rx.badge("Lista já pedida", color_scheme="gray", variant="outline"),
                rx.cond(
                    item.estoque_vendavel > 0,
                    rx.hstack(
                        rx.input(
                            type="number",
                            min="1",
                            default_value="1",
                            on_change=lambda v: LojaState.set_qtd_produto(item.produto_id, v),
                            width="68px",
                            size="2",
                        ),
                        rx.button(
                            rx.icon("plus", size=14),
                            "Adicionar",
                            size="2",
                            color_scheme="indigo",
                            on_click=lambda: LojaState.adicionar_ao_carrinho(item.produto_id),
                        ),
                        spacing="2",
                        align="center",
                    ),
                    rx.button("Indisponível", size="2", disabled=True, variant="soft"),
                ),
            )
        ),
        align="center",
    )


def _item_carrinho(item: CarrinhoItemView) -> rx.Component:
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.vstack(
                    rx.text(item.descricao, size="2", weight="medium"),
                    rx.text(
                        f"{item.codigo_erp} · {item.preco_formatado} / {item.unidade}",
                        size="1",
                        color="gray",
                    ),
                    spacing="0",
                    align="start",
                ),
                rx.spacer(),
                rx.icon_button(
                    rx.icon("trash-2", size=14),
                    size="1",
                    variant="ghost",
                    color_scheme="red",
                    on_click=lambda: LojaState.remover_item_carrinho(item.produto_id),
                ),
                width="100%",
                align="start",
            ),
            rx.hstack(
                rx.hstack(
                    rx.icon_button(
                        rx.icon("minus", size=12),
                        size="1",
                        variant="outline",
                        on_click=lambda: LojaState.alterar_qtd_carrinho(item.produto_id, -1),
                    ),
                    rx.text(item.quantidade, size="2", weight="bold", width="26px", text_align="center"),
                    rx.icon_button(
                        rx.icon("plus", size=12),
                        size="1",
                        variant="outline",
                        on_click=lambda: LojaState.alterar_qtd_carrinho(item.produto_id, 1),
                    ),
                    spacing="1",
                    align="center",
                ),
                rx.spacer(),
                rx.text(item.subtotal_formatado, size="2", weight="bold"),
                width="100%",
                align="center",
            ),
            spacing="2",
            width="100%",
        ),
        padding="3",
        border_radius="8px",
        border="1px solid var(--gray-5)",
        background="var(--gray-1)",
        width="100%",
    )


def catalogo_page() -> rx.Component:
    """Página principal do cliente: listas liberadas, estoque (-3) e carrinho persistido."""
    return rx.box(
        navbar("catalogo"),
        rx.box(
            rx.vstack(
                # Cabeçalho da lista ativa
                rx.card(
                    rx.hstack(
                        rx.vstack(
                            rx.heading("Catálogo de Produtos", size="6"),
                            rx.text(
                                "Loja ativa: ",
                                rx.text.strong(AuthState.loja_ativa_label),
                                size="2",
                                color="gray",
                            ),
                            spacing="1",
                            align="start",
                        ),
                        rx.spacer(),
                        rx.cond(
                            LojaState.listas_opcoes.length() > 0,
                            rx.vstack(
                                rx.text("Lista Liberada:", size="1", color="gray", weight="medium"),
                                rx.select(
                                    LojaState.listas_opcoes,
                                    value=LojaState.lista_ativa_label,
                                    on_change=LojaState.selecionar_lista,
                                    size="2",
                                ),
                                rx.text(
                                    f"Prazo limite: {LojaState.lista_ativa_prazo}",
                                    size="1",
                                    color="indigo",
                                    weight="medium",
                                ),
                                spacing="1",
                                align="end",
                            ),
                        ),
                        width="100%",
                        wrap="wrap",
                        gap="4",
                        align="center",
                    ),
                    width="100%",
                ),
                # Alerta de pedido confirmado recentemente
                rx.cond(
                    LojaState.sucesso_pedido_numero != "",
                    rx.callout(
                        rx.hstack(
                            rx.text(
                                f"Pedido {LojaState.sucesso_pedido_numero} confirmado com sucesso!"
                            ),
                            rx.link(
                                rx.button("Ver em Meus Pedidos", size="1", variant="soft"),
                                href="/meus-pedidos",
                            ),
                            spacing="3",
                            align="center",
                        ),
                        icon="circle-check",
                        color_scheme="green",
                        variant="soft",
                        width="100%",
                    ),
                ),
                # Alerta de erro de validação / estoque
                rx.cond(
                    LojaState.erro_catalogo != "",
                    rx.callout(
                        LojaState.erro_catalogo,
                        icon="triangle-alert",
                        color_scheme="red",
                        variant="soft",
                        width="100%",
                    ),
                ),
                # Alerta de unicidade: 1 pedido por loja para cada lista
                rx.cond(
                    LojaState.lista_ja_pedida,
                    rx.callout(
                        rx.hstack(
                            rx.text(
                                f"Pedido Único: Você já possui pedido "
                                f"{LojaState.pedido_existente_numero} ({LojaState.pedido_existente_status}) "
                                "para esta lista."
                            ),
                            rx.link(
                                rx.button(
                                    "Ver 'Meus Pedidos'",
                                    size="1",
                                    variant="outline",
                                ),
                                href="/meus-pedidos",
                            ),
                            spacing="3",
                            align="center",
                            wrap="wrap",
                        ),
                        icon="lock",
                        color_scheme="indigo",
                        variant="soft",
                        width="100%",
                    ),
                ),
                # Corpo principal: Tabela de Produtos + Carrinho Persistente
                rx.flex(
                    # Coluna esquerda: busca + produtos
                    rx.card(
                        rx.vstack(
                            rx.hstack(
                                rx.input(
                                    placeholder="Buscar por descrição, SKU ou código ERP...",
                                    value=LojaState.busca_produto,
                                    on_change=LojaState.set_busca_produto,
                                    width="100%",
                                    size="2",
                                ),
                                width="100%",
                            ),
                            rx.cond(
                                LojaState.produtos_filtrados.length() > 0,
                                rx.table.root(
                                    rx.table.header(
                                        rx.table.row(
                                            rx.table.column_header_cell("Código"),
                                            rx.table.column_header_cell("Produto"),
                                            rx.table.column_header_cell("Unid."),
                                            rx.table.column_header_cell("Preço Unit."),
                                            rx.table.column_header_cell("Saldo Vendável"),
                                            rx.table.column_header_cell("Quantidade"),
                                        )
                                    ),
                                    rx.table.body(
                                        rx.foreach(LojaState.produtos_filtrados, _linha_produto)
                                    ),
                                    variant="surface",
                                    width="100%",
                                ),
                                rx.center(
                                    rx.text(
                                        "Nenhum produto disponível para esta lista.",
                                        color="gray",
                                        size="2",
                                    ),
                                    padding="6",
                                    width="100%",
                                ),
                            ),
                            spacing="4",
                            width="100%",
                        ),
                        flex="2",
                        min_width="320px",
                    ),
                    # Coluna direita: Carrinho persistido no banco
                    rx.card(
                        rx.vstack(
                            rx.hstack(
                                rx.icon("shopping-cart", size=18, color="var(--indigo-10)"),
                                rx.heading("Carrinho da Loja", size="4"),
                                rx.spacer(),
                                rx.badge(
                                    f"{LojaState.carrinho_qtd_itens} un.",
                                    color_scheme="indigo",
                                    variant="soft",
                                ),
                                width="100%",
                                align="center",
                            ),
                            rx.text(
                                "Salvo automaticamente no banco para evitar perdas por oscilação de rede.",
                                size="1",
                                color="gray",
                            ),
                            rx.separator(width="100%"),
                            rx.cond(
                                LojaState.tem_itens_carrinho,
                                rx.vstack(
                                    rx.foreach(LojaState.carrinho_itens, _item_carrinho),
                                    rx.separator(width="100%"),
                                    rx.hstack(
                                        rx.text("Total do Pedido:", size="3", weight="bold"),
                                        rx.spacer(),
                                        rx.text(
                                            LojaState.carrinho_total_formatado,
                                            size="4",
                                            weight="bold",
                                            color="indigo",
                                        ),
                                        width="100%",
                                    ),
                                    rx.button(
                                        rx.icon("check", size=16),
                                        "Confirmar Pedido",
                                        color_scheme="indigo",
                                        size="3",
                                        width="100%",
                                        disabled=LojaState.lista_ja_pedida,
                                        on_click=LojaState.confirmar_pedido,
                                    ),
                                    spacing="3",
                                    width="100%",
                                ),
                                rx.center(
                                    rx.vstack(
                                        rx.icon("shopping-bag", size=28, color="var(--gray-8)"),
                                        rx.text(
                                            "Seu carrinho está vazio.",
                                            size="2",
                                            color="gray",
                                        ),
                                        spacing="2",
                                        align="center",
                                    ),
                                    padding="6",
                                    width="100%",
                                ),
                            ),
                            spacing="3",
                            width="100%",
                        ),
                        flex="1",
                        min_width="300px",
                        max_width="400px",
                    ),
                    direction=rx.breakpoints(initial="column", lg="row"),
                    gap="4",
                    width="100%",
                    align="start",
                ),
                spacing="4",
                width="100%",
            ),
            max_width="1320px",
            margin="0 auto",
            padding="4",
        ),
        min_height="100vh",
        background="var(--gray-2)",
    )
