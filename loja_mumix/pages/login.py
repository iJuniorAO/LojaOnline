"""Tela de autenticação do portal B2B Loja Mumix."""

import reflex as rx

from loja_mumix.state.auth_state import AuthState


def login_page() -> rx.Component:
    """Página de login com suporte a múltiplos usuários e preenchimento rápido no modo local."""
    return rx.center(
        rx.card(
            rx.vstack(
                rx.hstack(
                    rx.icon("store", size=28, color="var(--indigo-10)"),
                    rx.vstack(
                        rx.heading("Loja Mumix", size="6"),
                        rx.text("Portal B2B de Pedidos", size="2", color="gray"),
                        spacing="0",
                        align="start",
                    ),
                    spacing="3",
                    align="center",
                    width="100%",
                ),
                rx.separator(width="100%"),
                rx.form(
                    rx.vstack(
                        rx.vstack(
                            rx.text("E-mail", size="2", weight="medium"),
                            rx.input(
                                placeholder="seu@email.com.br",
                                type="email",
                                value=AuthState.login_email,
                                on_change=AuthState.set_login_email,
                                width="100%",
                                size="3",
                            ),
                            spacing="1",
                            width="100%",
                        ),
                        rx.vstack(
                            rx.text("Senha", size="2", weight="medium"),
                            rx.input(
                                placeholder="••••••••",
                                type="password",
                                value=AuthState.login_password,
                                on_change=AuthState.set_login_password,
                                width="100%",
                                size="3",
                            ),
                            spacing="1",
                            width="100%",
                        ),
                        rx.cond(
                            AuthState.login_error != "",
                            rx.callout(
                                AuthState.login_error,
                                icon="circle-alert",
                                color_scheme="red",
                                variant="soft",
                                width="100%",
                            ),
                        ),
                        rx.button(
                            "Entrar no Portal",
                            type="submit",
                            color_scheme="indigo",
                            size="3",
                            width="100%",
                        ),
                        spacing="4",
                        width="100%",
                    ),
                    on_submit=AuthState.fazer_login,
                    width="100%",
                ),
                rx.cond(
                    AuthState.is_local_mode,
                    rx.box(
                        rx.vstack(
                            rx.text(
                                "Modo Teste Local (SQLite) — Preenchimento rápido:",
                                size="1",
                                weight="bold",
                                color="amber",
                            ),
                            rx.hstack(
                                rx.button(
                                    "Usuário Multi-Loja",
                                    size="1",
                                    variant="soft",
                                    color_scheme="amber",
                                    on_click=AuthState.preencher_demo_multi,
                                ),
                                rx.button(
                                    "Usuário Filial Única",
                                    size="1",
                                    variant="soft",
                                    color_scheme="amber",
                                    on_click=AuthState.preencher_demo_filial,
                                ),
                                spacing="2",
                                wrap="wrap",
                            ),
                            spacing="2",
                            align="start",
                        ),
                        padding="3",
                        border_radius="8px",
                        background="var(--amber-2)",
                        border="1px solid var(--amber-6)",
                        width="100%",
                    ),
                ),
                spacing="4",
                width="100%",
            ),
            size="4",
            width="100%",
            max_width="420px",
        ),
        min_height="100vh",
        padding="4",
        background="var(--gray-2)",
    )
