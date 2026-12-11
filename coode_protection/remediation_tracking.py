"""Persist pilot history and derive action status from diagnostic evidence."""

import json
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from .comparison import Observation, Snapshot, read_snapshot
from .models import NEEDS_REVIEW, VERIFIED


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("La fecha debe incluir una zona horaria.")
    return parsed.astimezone(timezone.utc)


def _observation(snapshot: Snapshot, action: dict) -> Observation | None:
    observation = snapshot.observations.get(action["control"])
    if observation and observation.target == action["target"]:
        return observation
    return None


def action_status(action: dict, history: list[Snapshot]) -> tuple[str, str]:
    ready_dates = action["ready_at"]
    if not ready_dates:
        return "abierta", "El responsable aún no indicó que aplicó la corrección."

    ready_at = timestamp(ready_dates[-1])
    checks = [snapshot for snapshot in history if snapshot.timestamp > ready_at]
    if not checks:
        return "pendiente de verificar", "Falta un diagnóstico posterior a la corrección."

    latest = checks[-1]
    observation = _observation(latest, action)
    evidence = f"{latest.timestamp.isoformat()} | "
    if observation is None:
        return "pendiente de verificar", evidence + "El diagnóstico no observó el mismo objetivo."
    evidence += observation.evidence
    if observation.status == VERIFIED:
        return "verificada", evidence
    if observation.status == NEEDS_REVIEW and any(
        (previous := _observation(snapshot, action)) is not None and previous.status == VERIFIED
        for snapshot in checks[:-1]
    ):
        return "reabierta", evidence
    return "pendiente de verificar", evidence


class Pilot:
    def __init__(self, data: dict):
        self.data = data

    @classmethod
    def start(cls, path: Path, baseline: Path) -> None:
        snapshot = read_snapshot(baseline)
        path.parent.mkdir(parents=True, exist_ok=True)
        with _lock(path):
            if path.exists():
                raise FileExistsError(f"El expediente ya existe: {path}")
            pilot = cls({"version": 1, "diagnostics": [], "actions": {}})
            pilot._append(snapshot, baseline)
            pilot._save(path)

    @classmethod
    def load(cls, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") != 1:
            raise ValueError(f"Formato de expediente desconocido: {path}")
        return cls(data)

    @classmethod
    @contextmanager
    def edit(cls, path: Path):
        with _lock(path):
            pilot = cls.load(path)
            yield pilot
            pilot._save(path)

    @property
    def history(self) -> list[Snapshot]:
        return [
            Snapshot(
                row["domain"], row["web_host"], timestamp(row["timestamp"]),
                {control: Observation(**observation) for control, observation in row["observations"].items()},
            )
            for row in self.data["diagnostics"]
        ]

    def _append(self, snapshot: Snapshot, source: Path) -> None:
        row = asdict(snapshot)
        row["timestamp"] = snapshot.timestamp.astimezone(timezone.utc).isoformat()
        row["source"] = source.name
        self.data["diagnostics"].append(row)

    def record(self, report: Path) -> None:
        current = read_snapshot(report)
        latest = self.history[-1]
        if (current.domain, current.web_host) != (latest.domain, latest.web_host):
            raise ValueError("El diagnóstico debe usar el mismo dominio de correo y nombre web del piloto.")
        if current.timestamp <= latest.timestamp:
            raise ValueError("El diagnóstico debe ser posterior al último registrado.")
        self._append(current, report)

    def add_action(self, control: str, owner: str, due: date, description: str) -> None:
        latest = self.history[-1]
        observation = latest.observations.get(control)
        if observation is None or observation.status == VERIFIED:
            raise ValueError(f"{control.upper()} no tiene una observación pendiente en el último diagnóstico.")
        if control in self.data["actions"]:
            raise ValueError(f"El piloto ya tiene una acción para {control.upper()}.")
        if due < latest.timestamp.date():
            raise ValueError("La fecha límite debe ser igual o posterior a la fecha del diagnóstico.")
        owner = owner.strip()
        description = description.strip() or observation.action
        if not owner or not description:
            raise ValueError("Indica un responsable y una descripción para la acción.")
        self.data["actions"][control] = {
            "control": control, "target": observation.target, "owner": owner,
            "due": due.isoformat(), "description": description, "criterion": observation.verification,
            "opened_at": latest.timestamp.isoformat(), "ready_at": [],
        }

    def mark_ready(self, control: str, at: datetime) -> None:
        action = self.data["actions"].get(control)
        if action is None:
            raise ValueError(f"No hay una acción para {control.upper()}.")
        previous_dates = action["ready_at"]
        if at < timestamp(action["opened_at"]) or (previous_dates and at <= timestamp(previous_dates[-1])):
            raise ValueError("La fecha de corrección debe respetar el orden de los eventos de la acción.")
        previous_dates.append(at.isoformat())

    def summary(self) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        history = self.history
        baseline, latest = history[0], history[-1]
        deadline = baseline.timestamp + timedelta(days=30)
        milestone = "Revisión de día 30" if latest.timestamp >= deadline else "Revisión de avance"
        metadata = [
            ("Hito", milestone),
            ("Fecha objetivo", f"{deadline:%Y-%m-%d %H:%M} UTC"),
            ("Diagnósticos registrados", str(len(history))),
        ]
        rows = []
        for action in self.data["actions"].values():
            status, evidence = action_status(action, history)
            criterion = action["criterion"] or "El control debe quedar verificado sobre el mismo objetivo."
            detail = (
                f'{action["description"]} Responsable: {action["owner"]}. '
                f'Fecha límite: {action["due"]}. Objetivo: {action["target"]}. '
                f'Criterio: {criterion} Evidencia: {evidence}'
            )
            rows.append((f'{action["control"].upper()} | {status}', detail))
        return metadata, rows

    def _save(self, path: Path) -> None:
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
                temporary = Path(file.name)
                json.dump(self.data, file, ensure_ascii=False, indent=2)
                file.write("\n")
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


@contextmanager
def _lock(path: Path):
    lock = path.with_suffix(path.suffix + ".lock")
    try:
        file = lock.open("x")
    except FileExistsError as error:
        raise ValueError(f"El expediente está en edición: {path}") from error
    try:
        with file:
            yield
    finally:
        lock.unlink()
