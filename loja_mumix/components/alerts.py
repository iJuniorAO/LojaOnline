"""Modais e alertas de bloqueio de edição, limite de 7 dias e log de alterações."""

import reflex as rx

from loja_mumix.state.edicao_state import EdicaoState
from loja_mumix.state.loja_state import LojaState


def alerta_limite_7_dias() -> rx.Component:
    """Alerta informativo exibido quando a data inicial ultrapassa 7 dias atrás."""
    return rx.cond(
        LojaState.alerta_limite_7_dias,
        rx.callout(
            LojaState.mensagem_limite_7_dias,
            icon="info",
            color_scheme="amber",
            variant="soft",
            width="100%",
        ),
    )


def modal_bloqueio_baixado() -> rx.Component:
    """Modal exibido quando o pedido já foi baixado pelo operador antes da gravação."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Edição Bloqueada — Pedido Baixado"),
            rx.alert_dialog.description(
                EdicaoState.mensagem_bloqueio_baixado,
                size="2",
                margin_y="2",
            ),
            rx.flex(
                rx.alert_dialog.action(
                    rx.button(
                        "Entendi",
                        color_scheme="red",
                        on_click=EdicaoState.fechar_bloqueio_baixado,
                    )
                ),
                justify="end",
                margin_top="3",
            ),
            max_width="460px",
        ),
        open=EdicaoState.bloqueio_baixado_aberto,
    )


def modal_log_edicao() -> rx.Component:
    """Modal com log detalhado de alteração para envio ao vendedor (.txt ou clipboard)."""
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Log de Alteração para o Vendedor"),
            rx.dialog.description(
                "Copie o resumo abaixo ou baixe o arquivo .txt para enviar ao vendedor.",
                size="2",
                margin_bottom="3",
            ),
            rx.text_area(
                value=EdicaoState.ultimo_log_texto,
                read_only=True,
                rows="12",
                width="100%",
                font_family="monospace",
                size="2",
            ),
            rx.hstack(
                rx.button(
                    rx.icon("copy", size=16),
                    "Copiar Log",
                    color_scheme="indigo",
                    variant="soft",
                    on_click=EdicaoState.copiar_log,
                ),
                # rx.button(
                #     rx.icon("download", size=16),
                #     "Baixar .txt",
                #     color_scheme="indigo",
                #     on_click=EdicaoState.baixar_log_txt,
                # ),
                rx.spacer(),
                rx.button(
                    "Fechar",
                    variant="outline",
                    color_scheme="gray",
                    on_click=EdicaoState.fechar_modal_log,
                ),
                width="100%",
                margin_top="4",
                spacing="2",
            ),
            max_width="640px",
        ),
        open=EdicaoState.modal_log_aberto,
    )
