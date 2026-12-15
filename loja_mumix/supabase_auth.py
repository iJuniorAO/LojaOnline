"""Cliente leve para autenticação via Supabase Auth REST API (GoTrue)."""

from dataclasses import dataclass
import json
import os
from typing import Optional
import urllib.error
import urllib.request

from dotenv import load_dotenv

load_dotenv()


@dataclass
class SupabaseAuthResult:
    """Resultado da validação de credenciais no Supabase Auth."""

    ok: bool
    user_id: str = ""
    email: str = ""
    access_token: str = ""
    error_message: str = ""


def _get_supabase_credentials() -> tuple[str, str]:
    """Obtém SUPABASE_URL e SUPABASE_KEY (ou SUPABASE_ANON_KEY) do ambiente."""
    url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    key = (
        os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    return url, key


def _traduzir_erro_supabase(status_code: int, payload: dict) -> str:
    """Converte erros do endpoint /auth/v1/token em mensagens amigáveis em português."""
    error_code = str(payload.get("error_code") or payload.get("error") or "").lower()
    msg = str(
        payload.get("msg")
        or payload.get("error_description")
        or payload.get("message")
        or ""
    ).lower()

    if "email_not_confirmed" in error_code or "email not confirmed" in msg:
        return "E-mail ainda não confirmado. Verifique sua caixa de entrada."
    if "user_banned" in error_code or "banned" in msg:
        return "Usuário bloqueado no Supabase Auth. Contate o administrador."
    if (
        "invalid_credentials" in error_code
        or "invalid login credentials" in msg
        or status_code in (400, 401)
    ):
        return "E-mail ou senha inválidos."
    if status_code == 429 or "over_request_rate_limit" in error_code:
        return "Muitas tentativas de login. Aguarde alguns instantes e tente novamente."
    return "Não foi possível validar o usuário no Supabase Auth."


def autenticar_supabase(
    email: str, password: str, timeout: float = 10.0
) -> SupabaseAuthResult:
    """Valida e-mail e senha no Supabase Auth (/auth/v1/token?grant_type=password)."""
    supabase_url, supabase_key = _get_supabase_credentials()
    if not supabase_url or not supabase_key:
        return SupabaseAuthResult(
            ok=False,
            error_message=(
                "Configuração do Supabase Auth ausente "
                "(defina SUPABASE_URL e SUPABASE_KEY no .env)."
            ),
        )

    endpoint = f"{supabase_url}/auth/v1/token?grant_type=password"
    body = json.dumps({"email": email, "password": password}).encode("utf-8")
    headers = {
        "apikey": supabase_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if supabase_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {supabase_key}"

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw_err) if raw_err else {}
        except json.JSONDecodeError:
            payload = {}
        return SupabaseAuthResult(
            ok=False,
            error_message=_traduzir_erro_supabase(exc.code, payload),
        )
    except (urllib.error.URLError, TimeoutError, OSError):
        return SupabaseAuthResult(
            ok=False,
            error_message="Erro de comunicação com o servidor de autenticação Supabase.",
        )

    user_obj: Optional[dict] = data.get("user") if isinstance(data, dict) else None
    user_id = str((user_obj or {}).get("id") or "").strip()
    user_email = str((user_obj or {}).get("email") or email).strip().lower()
    access_token = str(data.get("access_token") or "").strip()

    if not user_id:
        return SupabaseAuthResult(
            ok=False,
            error_message="Resposta inválida do Supabase Auth (user_id ausente).",
        )

    return SupabaseAuthResult(
        ok=True,
        user_id=user_id,
        email=user_email,
        access_token=access_token,
    )
