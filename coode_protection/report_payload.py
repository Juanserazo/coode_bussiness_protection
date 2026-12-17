"""Package and recover diagnostic data in portable PDF reports."""

import base64
import hashlib
import zlib
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError


ATTACHMENT_NAME = "coode-diagnostic.json"
QR_PREFIX = "COODE-DIAGNOSTIC-V1"
# Leave room for larger modules when the QR is printed at the report's fixed size.
QR_PAYLOAD_LIMIT = 700


def diagnostic_qr_payload(data: bytes) -> str:
    """Encode the JSON if it fits, or identify the full attachment by checksum."""
    compressed = base64.urlsafe_b64encode(zlib.compress(data)).decode("ascii")
    payload = f"{QR_PREFIX}:ZLIB:{compressed}"
    if len(payload) <= QR_PAYLOAD_LIMIT:
        return payload
    return f"{QR_PREFIX}:SHA256:{hashlib.sha256(data).hexdigest()}"


def embed_diagnostic_json(pdf_content: bytes, data: bytes) -> bytes:
    writer = PdfWriter(clone_from=BytesIO(pdf_content))
    writer.add_attachment(ATTACHMENT_NAME, data)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def read_diagnostic_json(path: Path) -> bytes:
    if path.suffix.lower() != ".pdf":
        return path.read_bytes()

    try:
        with path.open("rb") as source:
            reader = PdfReader(source)
            attachments = reader.attachments.get(ATTACHMENT_NAME, [])
    except PyPdfError as error:
        raise ValueError("No se pudo leer el PDF de diagnóstico.") from error

    if not attachments:
        raise ValueError(
            "El PDF no incluye datos de diagnóstico adjuntos. "
            "Usa el JSON original o un PDF de diagnóstico generado con la versión actual."
        )
    if len(attachments) != 1:
        raise ValueError("El PDF contiene más de un JSON de diagnóstico adjunto.")
    return attachments[0]
