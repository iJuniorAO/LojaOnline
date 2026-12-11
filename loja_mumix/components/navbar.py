"""Barra de navegação superior com seletor rápido de loja (multi-loja)."""

import reflex as rx

from loja_mumix.state.auth_state import AuthState


def navbar(pagina_ativa: str = "catalogo") -> rx.Component:
    """Cabeçalho persistente do portal cliente com troca rápida de filial."""
    return rx.box(
        rx.hstack(
            # Marca + indicador de ambiente
            rx.hstack(
                rx.icon("store", size=22, color="var(--indigo-10)"),
                rx.vstack(
                    rx.text("Loja Mumix", weight="bold", size="4", line_height="1.1"),
                    rx.text("Portal B2B de Pedidos", size="1", color="gray"),
                    spacing="0",
                    align="start",
                ),
                rx.cond(
                    AuthState.is_local_mode,
                    rx.badge("Modo Teste Local", color_scheme="amber", variant="soft", size="1"),
                    rx.badge("Supabase", color_scheme="green", variant="soft", size="1"),
                ),
                spacing="3",
                align="center",
            ),
            # Links de navegação
            rx.hstack(
                rx.link(
                    rx.button(
                        rx.icon("shopping-bag", size=16),
                        "Catálogo",
                        variant=rx.cond(pagina_ativa == "catalogo", "solid", "ghost"),
                        color_scheme="indigo",
                        size="2",
                    ),
                    href="/catalogo",
                ),
                rx.link(
                    rx.button(
                        rx.icon("clipboard-list", size=16),
                        "Meus Pedidos",
                        variant=rx.cond(pagina_ativa == "pedidos", "solid", "ghost"),
                        color_scheme="indigo",
                        size="2",
                    ),
                    href="/meus-pedidos",
                ),
                spacing="2",
                align="center",
            ),
            # Seletor rápido de loja + usuário + sair
            rx.hstack(
                rx.cond(
                    AuthState.has_multiple_lojas,
                    rx.hstack(
                        rx.text("Loja:", size="2", color="gray", weight="medium"),
                        rx.select(
                            AuthState.lojas_opcoes,
                            value=AuthState.loja_ativa_label,
                            on_change=AuthState.trocar_loja,
                            size="2",
                            variant="surface",
                        ),
                        spacing="2",
                        align="center",
                    ),
                    rx.badge(
                        rx.icon("building-2", size=14),
                        AuthState.loja_ativa_label,
                        color_scheme="indigo",
                        variant="soft",
                        size="2",
                    ),
                ),
                rx.separator(orientation="vertical", size="2"),
                rx.text(
                    AuthState.user_name,
                    size="2",
                    weight="medium",
                    display=["none", "none", "block"],
                ),
                rx.button(
                    rx.icon("log-out", size=15),
                    "Sair",
                    variant="outline",
                    color_scheme="gray",
                    size="2",
                    on_click=AuthState.sair,
                ),
                spacing="3",
                align="center",
            ),
            width="100%",
            max_width="1320px",
            margin="0 auto",
            padding_x="4",
            padding_y="3",
            justify="between",
            align="center",
            wrap="wrap",
            gap="3",
        ),
        width="100%",
        border_bottom="1px solid var(--gray-5)",
        background="var(--color-background)",
        position="sticky",
        top="0",
        z_index="50",
    )
