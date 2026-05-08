import io
import logging
from fastapi.responses import StreamingResponse
from docx import Document
from database import Database

logger = logging.getLogger(__name__)

LANGUAGE_NAMES = {
    "hi": "Hindi", "ur": "Urdu", "en": "English",
    "pt": "Portuguese", "fr": "French",
}


class ExportHandler:
    def __init__(self, db: Database):
        self.db = db

    async def export(self, meeting: dict, segments: list[dict], format: str) -> StreamingResponse:
        if format == "docx":
            return self._export_docx(meeting, segments)
        return self._export_txt(meeting, segments)

    def _export_docx(self, meeting: dict, segments: list[dict]) -> StreamingResponse:
        doc = Document()
        doc.add_heading("Meeting Transcript", level=1)

        doc.add_paragraph(f"Meeting ID: {meeting.get('id', 'N/A')}")
        doc.add_paragraph(f"Date: {meeting.get('created_at', 'N/A')}")
        doc.add_paragraph(f"Duration: {meeting.get('duration', 0)} seconds")
        doc.add_paragraph(f"Speakers: {meeting.get('speaker_count', 0)}")
        langs = meeting.get("languages", [])
        doc.add_paragraph(f"Languages: {', '.join(LANGUAGE_NAMES.get(l, l) for l in langs)}")
        doc.add_paragraph("")

        doc.add_heading("Transcript", level=2)
        for seg in segments:
            ts = seg.get("timestamp", 0)
            minutes, seconds = divmod(int(ts), 60)
            lang = LANGUAGE_NAMES.get(seg.get("language", ""), seg.get("language", ""))
            p = doc.add_paragraph()
            runner = p.add_run(f"[{minutes:02d}:{seconds:02d}] Speaker {seg['speaker']} ({lang}): ")
            runner.bold = True
            p.add_run(seg["text"])

        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)

        filename = f"transcript_{meeting.get('id', 'meeting')}.docx"
        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    def _export_txt(self, meeting: dict, segments: list[dict]) -> StreamingResponse:
        lines = [
            "MEETING TRANSCRIPT",
            "=" * 50,
            f"Meeting ID: {meeting.get('id', 'N/A')}",
            f"Date: {meeting.get('created_at', 'N/A')}",
            f"Duration: {meeting.get('duration', 0)} seconds",
            f"Speakers: {meeting.get('speaker_count', 0)}",
            f"Languages: {', '.join(meeting.get('languages', []))}",
            "",
            "TRANSCRIPT",
            "-" * 50,
        ]

        for seg in segments:
            ts = seg.get("timestamp", 0)
            minutes, seconds = divmod(int(ts), 60)
            lang = seg.get("language", "")
            lines.append(
                f"[{minutes:02d}:{seconds:02d}] Speaker {seg['speaker']} ({lang}): {seg['text']}"
            )

        content = "\n".join(lines)
        buffer = io.BytesIO(content.encode("utf-8"))

        filename = f"transcript_{meeting.get('id', 'meeting')}.txt"
        return StreamingResponse(
            buffer,
            media_type="text/plain",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
