import asyncio
import json
import re
import threading

from typing import AsyncGenerator

import aiohttp
import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from src.core.config import settings
from src.france_travail.sectors import SECTORS
from src.rag.filter_extractor import inject_composante_links
from style import st_horizontal

st.set_page_config(
    page_title="URCA Orientation",
    page_icon="🎓",
    layout="wide",
)

CLEANING_REGEX = re.compile(
    # Annotations internes type [formation 42] ou [parcours 123] — DOIT contenir un chiffre
    r"(?i)\[\s*(?:formation|parcours|offre|détail offre|programme)\s+\d+[^\]]*\]"
    # Citations (ID : 42) ou (id:42)
    r"|\s*\(\s*[Ii][Dd]\s*:?\s*\d+\s*\)"
    # Marqueurs gras vides ** **
    r"|\*\*\s*\*\*"
)

_SECTOR_OPTIONS = ["— Tous les secteurs —"] + SECTORS

_GREETING = (
    "Bonjour et bienvenue ! Je suis votre assistant d'orientation de l'**Université de Reims Champagne-Ardenne**.\n\n"
    "Que vous cherchiez à découvrir une première formation après le bac, à évoluer dans votre parcours, "
    "ou à identifier les **compétences** que vous développerez dans chaque filière — "
    "je suis là pour vous accompagner parmi l'ensemble des formations proposées par l'URCA.\n\n"
    "Pour commencer, sélectionnez le **secteur d'activité** qui vous intéresse. "
    "Vous ne savez pas encore ? Pas de souci, cliquez sur **« Je ne sais pas »** et nous trouverons ensemble !"
)


# ── Utilitaires ───────────────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    """Nettoie le texte retourné par le modèle."""
    return CLEANING_REGEX.sub("", text).replace("()", "").strip()


# ── Gestion de l'état de session ──────────────────────────────────────────────

def init_session_state() -> None:
    """Initialise l'état de la session."""
    defaults = {
        "selected_sector": "",
        "sector_confirmed": False,
        "messages": [],
        "prompt_from_suggestion": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_conversation() -> None:
    """Repart de zéro : sélection de secteur + historique."""
    st.session_state.selected_sector = ""
    st.session_state.sector_confirmed = False
    st.session_state.messages = []
    st.session_state.prompt_from_suggestion = None


# ── Sélecteur de secteur inline ───────────────────────────────────────────────

def show_sector_picker() -> None:
    """Affiche la sélection de secteur directement dans la bulle du bot."""
    with st.container(border=True):
        with st.chat_message("assistant"):
            st.markdown(_GREETING)
            st.write("")

            with st_horizontal():
                chosen = st.selectbox(
                    "secteur",
                    options=_SECTOR_OPTIONS,
                    index=0,
                    label_visibility="collapsed",
                    key="sector_inline_select",
                )

                go = st.button("Continuer →", use_container_width=True, type="primary")
                dont_know = st.button("Je ne sais pas", use_container_width=True)

    if go or dont_know:
        sector = "" if (dont_know or chosen == _SECTOR_OPTIONS[0]) else chosen
        st.session_state.selected_sector = sector
        st.session_state.sector_confirmed = True

        # Ajoute l'échange initial à l'historique (texte seulement, pas de widget)
        st.session_state.messages.append({"role": "assistant", "content": _GREETING})
        if sector:
            st.session_state.messages.append({"role": "user", "content": f"Secteur : **{sector}**"})
        st.rerun()


# ── Affichage du chat ─────────────────────────────────────────────────────────

def display_chat_history() -> None:
    """Affiche l'historique des messages."""
    debug = st.session_state.get("debug_mode", False)
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            content = message["content"]
            if message["role"] == "assistant" and not message.get("_raw"):
                content = inject_composante_links(clean_text(content))
            st.markdown(content)

            if debug and message["role"] == "assistant":
                raw = message.get("_raw", "")
                if raw:
                    with st.expander("🔍 Texte brut LLM (debug)"):
                        st.code(raw, language=None)
                with st.expander("🔍 Texte après traitement (debug)"):
                    st.code(content, language=None)

            if message.get("sources") and message["role"] == "assistant":
                display_sources(message["sources"])


def _source_title(src: dict) -> str:
    meta = src.get("metadata") or {}
    if isinstance(meta, dict) and meta.get("libelle"):
        return meta["libelle"]
    return src.get("type", src.get("doc_type", "Document")).capitalize()


def _source_subtitle(src: dict) -> str:
    meta = src.get("metadata") or {}
    parts = []
    if isinstance(meta, dict):
        comp = meta.get("composante")
        if isinstance(comp, list) and comp:
            parts.append(comp[0])
        elif isinstance(comp, str) and comp:
            parts.append(comp)
        tf = meta.get("type_formation")
        if isinstance(tf, list) and tf:
            parts.append(tf[0])
    dt = src.get("type", src.get("doc_type", ""))
    if dt and dt not in ("formation", "parcours"):
        parts.append(dt)
    return " · ".join(parts)


def display_sources(sources: list) -> None:
    """Affiche les sources consultées."""
    seen: set = set()
    unique = [s for s in sources if (sid := s.get("source_id")) not in seen and not seen.add(sid)]

    with st.expander(f"Sources consultées ({len(unique)})"):
        for src in unique:
            col1, col2 = st.columns([4, 1])
            with col1:
                st.markdown(f"**{_source_title(src)}**")
                sub = _source_subtitle(src)
                if sub:
                    st.caption(sub)
            with col2:
                sim = src.get("similarity")
                if sim is not None:
                    st.caption(f"Score : {sim:.2f}")
            preview = src.get("content", "")[:120].strip()
            if preview:
                st.text(preview + "…")
            st.divider()


# ── WebSocket + streaming ─────────────────────────────────────────────────────

async def stream_from_ws(query: str, history: list, sector: str) -> AsyncGenerator:
    """Ouvre une connexion WS et yield les événements du backend."""
    timeout = aiohttp.ClientTimeout(total=180, connect=10, sock_read=120)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.ws_connect(settings.WS_FULL_URL) as ws:
                payload: dict = {"query": query, "history": history}
                if sector:
                    payload["sector"] = sector
                await ws.send_json(payload)

                sources = []
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.ERROR:
                        yield "error", f"Erreur WebSocket : {ws.exception()}"
                        return
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        continue

                    data = json.loads(msg.data)
                    t, c = data.get("type"), data.get("content")
                    if t == "token":
                        yield "text", c
                    elif t == "sources":
                        sources = c
                    elif t == "error":
                        yield "error", c
                        return
                    elif t == "done":
                        break

                if sources:
                    yield "sources", sources

    except aiohttp.ClientConnectorError:
        yield "error", "Impossible de joindre le serveur. Vérifiez que le backend est démarré."
    except asyncio.TimeoutError:
        yield "error", "Le serveur met trop de temps à répondre. Réessayez dans quelques instants."


def _run_async(coro):
    """Exécute une coroutine dans un thread dédié avec le ScriptRunContext Streamlit."""
    ctx = get_script_run_ctx()
    result = None
    exc = None

    def target():
        nonlocal result, exc
        add_script_run_ctx(threading.current_thread(), ctx)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(coro)
        except Exception as e:
            exc = e
        finally:
            loop.close()

    t = threading.Thread(target=target)
    t.start()
    t.join()
    if exc:
        raise exc
    return result


async def run_stream(
    prompt: str,
    sector: str,
    history: list,
    placeholder: st.delta_generator.DeltaGenerator,
) -> dict | None:
    """Streame la réponse et renvoie le dict message final.

    :param placeholder: Élément vide créé dans le thread principal (bon contexte de container).
    """
    state: dict = {"role": "assistant", "content": "", "_raw": "", "sources": []}

    async for kind, content in stream_from_ws(prompt, history, sector):
        if kind == "text":
            state["_raw"] += content
            placeholder.markdown(inject_composante_links(clean_text(state["_raw"])) + "▌")
        elif kind == "sources":
            state["sources"] = content
        elif kind == "error":
            placeholder.error(content)
            return None

    final_text = inject_composante_links(clean_text(state["_raw"]))
    if not final_text:
        final_text = (
            "Je n'ai pas trouvé de réponse correspondant à votre demande dans notre référentiel. "
            "Vous pouvez reformuler votre question ou choisir un autre secteur."
        )
    placeholder.markdown(final_text)
    state["content"] = final_text
    return state


# ── Point d'entrée ────────────────────────────────────────────────────────────

def main() -> None:
    """Point d'entrée de l'application."""
    init_session_state()

    with st.sidebar:
        st.header("Options")
        st.session_state["debug_mode"] = st.checkbox(
            "Mode debug",
            value=st.session_state.get("debug_mode", False),
            help="Affiche le texte brut du LLM et le texte après traitement sous chaque réponse.",
        )

    sector = st.session_state.selected_sector
    confirmed = st.session_state.sector_confirmed

    # ── En-tête ───────────────────────────────────────────────────────────────
    col_title, col_sector, col_btn = st.columns([4, 2, 1])
    with col_title:
        st.title("🎓 URCA Orientation")
    with col_sector:
        st.write("")
        if confirmed and sector:
            st.button(f"🏷️ {sector}", disabled=True, use_container_width=True)
    with col_btn:
        st.write("")
        if st.button("🔄 Nouvelle conversation", use_container_width=True):
            reset_conversation()
            st.rerun()

    st.divider()

    # ── Phase de sélection du secteur (inline dans le chat) ───────────────────
    if not confirmed:
        show_sector_picker()
        return

    # ── Chat normal ───────────────────────────────────────────────────────────
    with st.container(border=True):
        display_chat_history()

    prompt = st.chat_input("Que souhaitez-vous savoir ?")

    # Suggestions rapides si l'historique ne contient que l'échange de secteur
    user_msgs = [m for m in st.session_state.messages if m["role"] == "user"]
    if not prompt and len(user_msgs) <= 1 and not st.session_state.prompt_from_suggestion:
        suggestions = [
            "Quelles formations sont disponibles dans ce secteur ?",
            "Je suis lycéen et je ne sais pas encore quelle formation choisir.",
            "Quelles formations sont accessibles après un bac général ?",
            "Quels débouchés professionnels offrent ces formations ?",
            "Je cherche une formation en alternance.",
            "Quelles compétences vais-je acquérir avec ces formations ?",
            "Quelles formations mènent à un métier dans le secteur public ?",
            "Je veux poursuivre en master après ma licence, quelles options ?",
            "Il y a-t-il des formations disponibles à Reims et en région ?",
            "Quelles formations préparent aux concours de la fonction publique ?",
        ]
        chosen_suggestion = st.selectbox(
            "Suggestions rapides",
            suggestions,
            index=None,
            placeholder="Sélectionnez une question…",
            key="suggestion_select",
        )
        if chosen_suggestion:
            st.session_state.prompt_from_suggestion = chosen_suggestion
            st.rerun()

    if not prompt and st.session_state.prompt_from_suggestion:
        prompt = st.session_state.prompt_from_suggestion
        st.session_state.prompt_from_suggestion = None

    if not prompt:
        return

    # ── Traitement de la question ─────────────────────────────────────────────
    with st.container(border=True):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            # Placeholder créé ici (thread principal) pour rester dans le bon contexte de container
            placeholder = st.empty()
            try:
                with st.spinner("Génération de la réponse…", show_time=True):
                    history = list(st.session_state.messages)
                    message_state = _run_async(run_stream(prompt, sector, history, placeholder))
            except Exception as e:
                placeholder.error(f"Impossible de joindre le serveur : {e}")
                message_state = None
            # Sources affichées ici (thread principal, bon contexte chat_message)
            if message_state and message_state.get("sources"):
                display_sources(message_state["sources"])

        if message_state:
            st.session_state.messages.append(message_state)


if __name__ == "__main__":
    main()
