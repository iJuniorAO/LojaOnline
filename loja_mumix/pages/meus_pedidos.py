"""Histórico de pedidos (janela de 7 dias), edição atômica e log de alterações."""

import reflex as rx

from loja_mumix.components.alerts import (
    alerta_limite_7_dias,
    modal_bloqueio_baixado,
    modal_log_edicao,
)
from loja_mumix.components.navbar import navbar
from loja_mumix.schemas import PedidoItemEdit, PedidoResumo
from loja_mumix.state.auth_state import AuthState
from loja_mumix.state.edicao_state import EdicaoState
from loja_mumix.state.loja_state import LojaState


def _linha_pedido(pedido: PedidoResumo) -> rx.Component:
    return rx.table.row(
        rx.table.cell(
            rx.hstack(
                rx.text(pedido.numero_pedido, weight="bold", size="2"),
                rx.cond(
                    pedido.editado,
                    rx.badge("EDITADO", color_scheme="amber", variant="soft", size="1"),
                ),
                spacing="2",
                align="center",
            )
        ),
        rx.table.cell(rx.text(pedido.lista_titulo, size="2")),
        rx.table.cell(rx.text(pedido.criado_em_str, size="2", color="gray")),
        rx.table.cell(rx.text(f"{pedido.qtd_itens} un.", size="2")),
        rx.table.cell(rx.text(pedido.valor_total_formatado, weight="bold", size="2")),
        rx.table.cell(
            rx.cond(
                pedido.status == "PENDENTE",
                rx.badge("PENDENTE", color_scheme="indigo", variant="soft"),
                rx.badge("BAIXADO", color_scheme="green", variant="solid"),
            )
        ),
        rx.table.cell(
            rx.hstack(
                rx.cond(
                    pedido.pode_editar,
                    rx.button(
                        rx.icon("pencil", size=14),
                        "Editar",
                        size="1",
                        color_scheme="indigo",
                        variant="soft",
                        on_click=lambda: EdicaoState.abrir_edicao(pedido.id),
                    ),
                    rx.badge(
                        "Bloqueado",
                        color_scheme="gray",
                        variant="outline",
                        size="1",
                    ),
                ),
                rx.cond(
                    pedido.tem_log,
                    rx.button(
                        rx.icon("file-text", size=14),
                        "Log",
                        size="1",
                        color_scheme="gray",
                        variant="outline",
                        on_click=lambda: EdicaoState.abrir_logs_pedido(
                            pedido.id, pedido.numero_pedido
                        ),
                    ),
                ),
                spacing="2",
                align="center",
            )
        ),
        align="center",
    )


def _linha_item_edicao(item: PedidoItemEdit) -> rx.Component:
    return rx.table.row(
        rx.table.cell(rx.text(item.codigo_erp, size="2", color="gray")),
        rx.table.cell(rx.text(item.descricao, size="2", weight="medium")),
        rx.table.cell(rx.text(item.preco_formatado, size="2")),
        rx.table.cell(
            rx.text(f"{item.estoque_maximo_edicao} {item.unidade}", size="2", color="gray")
        ),
        rx.table.cell(
            rx.input(
                type="number",
                min="0",
                max=item.estoque_maximo_edicao.to_string(),
                value=item.quantidade_nova.to_string(),
                on_change=lambda v: EdicaoState.alterar_qtd_item_edicao(item.produto_id, v),
                width="76px",
                size="2",
            )
        ),
        rx.table.cell(rx.text(item.subtotal_formatado, size="2", weight="bold")),
        align="center",
    )


def _modal_edicao_pedido() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(f"Editar Pedido {EdicaoState.pedido_numero}"),
            rx.dialog.description(
                f"Loja: {EdicaoState.loja_nome} · Informe 0 na quantidade para remover um item. ",
                rx.text("Somente é possível alterar pedidos PENDENTES."),
                size="2",
                margin_bottom="3",
            ),
            rx.vstack(
                rx.cond(
                    EdicaoState.erro_edicao != "",
                    rx.callout(
                        EdicaoState.erro_edicao,
                        icon="triangle-alert",
                        color_scheme="red",
                        variant="soft",
                        width="100%",
                    ),
                ),
                rx.table.root(
                    rx.table.header(
                        rx.table.row(
                            rx.table.column_header_cell("Código"),
                            rx.table.column_header_cell("Produto"),
                            rx.table.column_header_cell("Unit."),
                            rx.table.column_header_cell("Máx."),
                            rx.table.column_header_cell("Qtd."),
                            rx.table.column_header_cell("Subtotal"),
                        )
                    ),
                    rx.table.body(rx.foreach(EdicaoState.itens_edicao, _linha_item_edicao)),
                    variant="surface",
                    width="100%",
                ),
                rx.cond(
                    EdicaoState.produtos_adicionais_opcoes.length() > 0,
                    rx.hstack(
                        rx.select(
                            EdicaoState.produtos_adicionais_opcoes,
                            value=EdicaoState.produto_add_selecionado,
                            on_change=EdicaoState.set_produto_add_selecionado,
                            size="2",
                            flex="1",
                        ),
                        rx.button(
                            rx.icon("plus", size=14),
                            "Incluir Item",
                            size="2",
                            variant="soft",
                            color_scheme="indigo",
                            on_click=EdicaoState.incluir_item_na_edicao,
                        ),
                        width="100%",
                        spacing="2",
                    ),
                ),
                rx.hstack(
                    rx.text("Novo Total Estimado:", weight="bold", size="3"),
                    rx.text(
                        EdicaoState.total_edicao_formatado,
                        weight="bold",
                        size="4",
                        color="indigo",
                    ),
                    rx.spacer(),
                    rx.button(
                        "Cancelar",
                        variant="outline",
                        color_scheme="gray",
                        on_click=EdicaoState.fechar_modal_edicao,
                    ),
                    rx.button(
                        rx.icon("save", size=16),
                        "Salvar Alterações",
                        color_scheme="indigo",
                        on_click=EdicaoState.salvar_edicao,
                    ),
                    width="100%",
                    align="center",
                    margin_top="2",
                ),
                spacing="4",
                width="100%",
            ),
            max_width="820px",
        ),
        open=EdicaoState.modal_edicao_aberto,
    )


def meus_pedidos_page() -> rx.Component:
    """Página de histórico (limite 7 dias) e edição atômica de pedidos pendentes."""
    return rx.box(
        navbar("pedidos"),
        modal_bloqueio_baixado(),
        modal_log_edicao(),
        _modal_edicao_pedido(),
        rx.box(
            rx.vstack(
                rx.card(
                    rx.hstack(
                        rx.vstack(
                            rx.heading("Meus Pedidos", size="6"),
                            rx.text(
                                "Histórico da loja ",
                                rx.text.strong(AuthState.loja_ativa_label),
                                size="2",
                                color="gray",
                            ),
                            spacing="1",
                            align="start",
                        ),
                        rx.spacer(),
                        rx.hstack(
                            rx.vstack(
                                rx.text("Data inicial", size="1", color="gray"),
                                rx.input(
                                    type="date",
                                    value=LojaState.data_inicio,
                                    on_change=LojaState.set_data_inicio,
                                    size="2",
                                ),
                                spacing="1",
                            ),
                            rx.vstack(
                                rx.text("Data final", size="1", color="gray"),
                                rx.input(
                                    type="date",
                                    value=LojaState.data_fim,
                                    on_change=LojaState.set_data_fim,
                                    size="2",
                                ),
                                spacing="1",
                            ),
                            rx.button(
                                rx.icon("search", size=15),
                                "Filtrar",
                                size="2",
                                color_scheme="indigo",
                                on_click=LojaState.filtrar_historico,
                                margin_top="4",
                            ),
                            spacing="2",
                            align="end",
                            wrap="wrap",
                        ),
                        width="100%",
                        wrap="wrap",
                        gap="4",
                        align="center",
                    ),
                    width="100%",
                ),
                alerta_limite_7_dias(),
                rx.card(
                    rx.cond(
                        LojaState.pedidos_historico.length() > 0,
                        rx.table.root(
                            rx.table.header(
                                rx.table.row(
                                    rx.table.column_header_cell("Pedido"),
                                    rx.table.column_header_cell("Lista"),
                                    rx.table.column_header_cell("Data"),
                                    rx.table.column_header_cell("Itens"),
                                    rx.table.column_header_cell("Total"),
                                    rx.table.column_header_cell("Status"),
                                    rx.table.column_header_cell("Ações"),
                                )
                            ),
                            rx.table.body(
                                rx.foreach(LojaState.pedidos_historico, _linha_pedido)
                            ),
                            variant="surface",
                            width="100%",
                        ),
                        rx.center(
                            rx.text(
                                "Nenhum pedido encontrado no período selecionado.",
                                color="gray",
                                size="2",
                            ),
                            padding="6",
                            width="100%",
                        ),
                    ),
                    width="100%",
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
