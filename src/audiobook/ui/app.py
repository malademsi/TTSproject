"""Interface Gradio : importer, relire, écouter, produire, bibliothèque."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import gradio as gr

from audiobook.config import Config, get_config
from audiobook.logging_utils import get_logger
from audiobook.ui import service
from audiobook.ui.jobs import JobManager

LOGGER = get_logger(__name__)

CHAPTER_HEADERS = ["N°", "Titre", "Pages", "Exclu"]
Datatype = Literal["str", "number", "bool", "date", "markdown", "html"]
CHAPTER_TYPES: list[Datatype] = ["number", "str", "str", "bool"]
FAILED_HEADERS = ["Chapitre", "Segment", "Erreur"]
LEXICON_HEADERS = ["Mot écrit", "Prononciation / réécriture"]
LIBRARY_HEADERS = ["Identifiant", "Titre", "Auteur", "Chapitres", "Fichier"]
STEPS = ["clean", "normalize", "tts", "assemble", "m4b"]


def _errors(message: str) -> str:
    """Bandeau d'erreur en Markdown."""
    return f"**Erreur** : {message}"


def build_app(
    config: Config | None = None,
    manager: JobManager | None = None,
) -> gr.Blocks:
    """Construit l'interface complète."""
    settings = config or get_config()
    jobs = manager or JobManager()

    with gr.Blocks(title="Livre audio") as demo:
        gr.Markdown("# Livre audio\nPDF français → M4B avec chapitres, 100 % local.")

        book_state = gr.State("")
        job_state = gr.State("")

        with gr.Tab("Importer"):
            gr.Markdown("## Importer un PDF\nL'extraction et le nettoyage se lancent aussitôt.")
            upload = gr.File(label="PDF source", file_types=[".pdf"], type="filepath")
            import_button = gr.Button("Importer et nettoyer", variant="primary")
            import_status = gr.Markdown()
            chapters_table = gr.Dataframe(
                headers=CHAPTER_HEADERS,
                datatype=CHAPTER_TYPES,
                type="array",
                interactive=False,
                label="Chapitres détectés",
            )
            chapter_picker = gr.Dropdown(label="Chapitre à relire", choices=[], value=None)

            def do_import(file: Any) -> tuple[Any, ...]:
                if not file:
                    return _errors("aucun fichier"), "", gr.update(choices=[], value=None), []
                try:
                    book_id = service.import_pdf(file, settings)
                except Exception as error:
                    LOGGER.exception("Import impossible")
                    return _errors(str(error)), "", gr.update(choices=[], value=None), []
                rows = service.chapter_rows(book_id, settings)
                summary = service.recap(book_id, settings)
                numbers = [row[0] for row in rows]
                first = numbers[0] if numbers else None
                status = (
                    f"Livre **{book_id}** prêt : {len(rows)} chapitre(s), "
                    f"{summary['segments']} segment(s) à produire."
                )
                return status, book_id, gr.update(choices=numbers, value=first), rows

            import_button.click(
                do_import,
                inputs=[upload],
                outputs=[import_status, book_state, chapter_picker, chapters_table],
            )

        with gr.Tab("Relire"):
            gr.Markdown(
                "## Relire le texte\nCorrigez le texte nettoyé : seuls les segments modifiés "
                "seront régénérés. Le texte normalisé (à droite) est recalculé automatiquement."
            )
            with gr.Row():
                review_chapter = gr.Dropdown(label="Chapitre", choices=[], value=None, scale=1)
                save_button = gr.Button("Enregistrer et normaliser", variant="primary", scale=1)
            with gr.Row():
                raw_text = gr.Textbox(
                    label="Texte nettoyé (modifiable)",
                    lines=22,
                    max_lines=40,
                )
                normalized_text = gr.Textbox(
                    label="Texte normalisé pour la voix",
                    lines=22,
                    max_lines=40,
                    interactive=False,
                )
            with gr.Row():
                exclude_checkbox = gr.Checkbox(label="Exclure ce chapitre de la production")
                exclude_button = gr.Button("Appliquer l'exclusion")
            review_status = gr.Markdown()

            with gr.Accordion("Lexique de prononciation", open=False):
                lexicon_table = gr.Dataframe(
                    headers=LEXICON_HEADERS,
                    datatype=["str", "str"],
                    type="array",
                    interactive=True,
                    label="Une ligne par mot (appliqué après la normalisation)",
                )
                lexicon_button = gr.Button("Enregistrer le lexique")

            def load_chapter(book_id: str, number: Any) -> tuple[Any, ...]:
                if not book_id or number is None:
                    return "", "", False, ""
                try:
                    raw, normalized = service.chapter_texts(book_id, int(number), settings)
                    rows = service.chapter_rows(book_id, settings)
                    excluded = any(
                        row[0] == int(number) and bool(row[3]) for row in rows
                    )
                except Exception as error:
                    return "", "", False, _errors(str(error))
                return raw, normalized, excluded, ""

            def save_chapter(book_id: str, number: Any, text: str) -> tuple[Any, ...]:
                if not book_id or number is None:
                    return "", _errors("choisissez un chapitre")
                try:
                    normalized = service.save_chapter_text(
                        book_id, int(number), text or "", settings
                    )
                except Exception as error:
                    return "", _errors(str(error))
                return normalized, "Chapitre enregistré. Relancez la production pour l'audio."

            def apply_exclusion(book_id: str, number: Any, excluded: bool) -> tuple[Any, ...]:
                if not book_id or number is None:
                    return _errors("choisissez un chapitre"), gr.update()
                try:
                    service.set_chapter_excluded(book_id, int(number), bool(excluded), settings)
                    rows = service.chapter_rows(book_id, settings)
                except Exception as error:
                    return _errors(str(error)), gr.update()
                state = "exclu" if excluded else "réintégré"
                return f"Chapitre {number} {state}.", rows

            def load_lexicon() -> list[list[str]]:
                return service.lexicon_entries(settings)

            def save_lexicon(entries: Any) -> str:
                try:
                    count = service.save_lexicon_entries(entries, settings)
                except Exception as error:
                    return _errors(str(error))
                return f"Lexique enregistré ({count} entrée(s))."

            review_chapter.change(
                load_chapter,
                inputs=[book_state, review_chapter],
                outputs=[raw_text, normalized_text, exclude_checkbox, review_status],
            )
            save_button.click(
                save_chapter,
                inputs=[book_state, review_chapter, raw_text],
                outputs=[normalized_text, review_status],
            )
            exclude_button.click(
                apply_exclusion,
                inputs=[book_state, review_chapter, exclude_checkbox],
                outputs=[review_status, chapters_table],
            )
            demo.load(load_lexicon, outputs=[lexicon_table])
            lexicon_button.click(save_lexicon, inputs=[lexicon_table], outputs=[review_status])

        with gr.Tab("Écouter"):
            gr.Markdown("## Prévisualiser\nÉcoutez le premier paragraphe avant de lancer le livre.")
            with gr.Row():
                preview_chapter = gr.Dropdown(label="Chapitre", choices=[], value=None)
                preview_voice = gr.Dropdown(
                    label="Voix", choices=service.voices(settings), value=None
                )
                preview_speed = gr.Slider(
                    0.5, 2.0, value=1.0, step=0.05, label="Vitesse (1 = normal)"
                )
            preview_button = gr.Button("Écouter l'extrait", variant="primary")
            preview_audio = gr.Audio(label="Aperçu", type="filepath")
            preview_status = gr.Markdown()

            def do_preview(
                book_id: str, number: Any, voice: str, speed: float
            ) -> tuple[Any, str]:
                if not book_id or number is None:
                    return None, _errors("importez un livre puis choisissez un chapitre")
                if not voice:
                    return None, _errors("choisissez une voix")
                try:
                    path = service.preview_audio(
                        book_id, int(number), voice, float(speed), settings
                    )
                except Exception as error:
                    return None, _errors(str(error))
                return str(path), f"Aperçu : chapitre {number}, voix `{voice}`."

            preview_button.click(
                do_preview,
                inputs=[book_state, preview_chapter, preview_voice, preview_speed],
                outputs=[preview_audio, preview_status],
            )

        with gr.Tab("Produire"):
            gr.Markdown(
                "## Produire le livre audio\nLa synthèse tourne en arrière-plan : "
                "vous pouvez continuer à utiliser l'interface."
            )
            with gr.Row():
                produce_voice = gr.Dropdown(
                    label="Voix", choices=service.voices(settings), value=None
                )
                produce_speed = gr.Slider(
                    0.5, 2.0, value=1.0, step=0.05, label="Vitesse (1 = normal)"
                )
                produce_format = gr.Radio(
                    choices=["m4b", "mp3", "both"], value="m4b", label="Format"
                )
            with gr.Row():
                produce_button = gr.Button("Lancer la production", variant="primary")
                retry_button = gr.Button("Réessayer les segments en échec")
            progress_bar = gr.Slider(
                0, 100, value=0, label="Progression (%)", interactive=False
            )
            produce_status = gr.Markdown()
            failed_table = gr.Dataframe(
                headers=FAILED_HEADERS,
                datatype=["number", "number", "str"],
                type="array",
                interactive=False,
                label="Segments en échec",
            )
            timer = gr.Timer(value=1.0, active=True)

            def launch(
                book_id: str, voice: str, speed: float, output_format: str
            ) -> tuple[Any, ...]:
                if not book_id:
                    return "", _errors("importez un livre d'abord"), 0, []
                job = jobs.start(
                    book_id,
                    voice=voice or settings.default_voice,
                    speed=float(speed),
                    from_step="normalize",
                    output_format=output_format,
                    config=settings,
                )
                return job.id, f"Production lancée (tâche `{job.id}`).", 0, []

            def retry(book_id: str, voice: str, speed: float, output_format: str) -> tuple[Any, ...]:
                if not book_id:
                    return "", _errors("importez un livre d'abord"), 0, []
                job = jobs.start(
                    book_id,
                    voice=voice or settings.default_voice,
                    speed=float(speed),
                    from_step="tts",
                    output_format=output_format,
                    config=settings,
                )
                return job.id, f"Reprise lancée (tâche `{job.id}`).", 0, []

            def poll(job_id: str, book_id: str) -> tuple[Any, ...]:
                snapshot = jobs.snapshot(job_id)
                if not snapshot["status"]:
                    return 0, "", []
                parts = [f"**{snapshot['message']}**", f"{snapshot['percent']} %"]
                parts.append(f"écoulé {snapshot['elapsed']:.0f} s")
                if snapshot["remaining"] is not None:
                    parts.append(f"restant ~{snapshot['remaining']:.0f} s")
                if snapshot["status"] == "done":
                    parts.append("terminé")
                elif snapshot["status"] == "failed":
                    parts.append(f"échec : {snapshot['error']}")
                rows = service.failed_segments(book_id, settings) if book_id else []
                return snapshot["percent"], " · ".join(parts), rows

            produce_button.click(
                launch,
                inputs=[book_state, produce_voice, produce_speed, produce_format],
                outputs=[job_state, produce_status, progress_bar, failed_table],
            )
            retry_button.click(
                retry,
                inputs=[book_state, produce_voice, produce_speed, produce_format],
                outputs=[job_state, produce_status, progress_bar, failed_table],
            )
            timer.tick(
                poll,
                inputs=[job_state, book_state],
                outputs=[progress_bar, produce_status, failed_table],
            )

        with gr.Tab("Bibliothèque"):
            gr.Markdown("## Bibliothèque\nRetrouvez et téléchargez les livres produits.")
            refresh_button = gr.Button("Rafraîchir")
            library_table = gr.Dataframe(
                headers=LIBRARY_HEADERS,
                datatype=["str", "str", "str", "number", "str"],
                type="array",
                interactive=False,
                label="Livres traités",
            )
            download = gr.DownloadButton(label="Télécharger le M4B", visible=False)

            def refresh() -> tuple[Any, ...]:
                summaries = service.list_library(settings)
                rows = [
                    [item.book_id, item.title, item.author, item.chapters, item.output]
                    for item in summaries
                ]
                return rows, gr.update(visible=False)

            def select_book(rows: Any, event: gr.SelectData) -> Any:
                index = event.index[0] if event.index else 0
                if not rows or index >= len(rows):
                    return gr.update(visible=False)
                output = rows[index][4]
                if not output or not Path(output).exists():
                    return gr.update(visible=False)
                return gr.update(value=output, visible=True)

            refresh_button.click(refresh, outputs=[library_table, download])
            demo.load(refresh, outputs=[library_table, download])
            library_table.select(select_book, inputs=[library_table], outputs=[download])

        # les listes de chapitres des autres onglets suivent l'import
        def sync_chapters(book_id: str) -> tuple[Any, ...]:
            rows = service.chapter_rows(book_id, settings) if book_id else []
            numbers = [row[0] for row in rows]
            first = numbers[0] if numbers else None
            return (
                gr.update(choices=numbers, value=first),
                gr.update(choices=numbers, value=first),
                rows,
            )

        book_state.change(
            sync_chapters,
            inputs=[book_state],
            outputs=[review_chapter, preview_chapter, chapters_table],
        )

    return demo


def launch(
    config: Config | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 7860,
    share: bool = False,
    open_browser: bool = True,
) -> None:
    """Lance le serveur Gradio."""
    demo = build_app(config)
    demo.queue(default_concurrency_limit=4)
    demo.launch(server_name=host, server_port=port, share=share, inbrowser=open_browser)


def main() -> None:
    """Point d'entrée `python -m audiobook.ui`."""
    launch()
