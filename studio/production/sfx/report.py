"""Звіти про синтез і матеріали для художнього відбору."""

from pathlib import Path
from statistics import median


def shown(value, digits=2):
    return f"{value:.{digits}f}" if isinstance(value, (float, int)) else "—"


def artifact(label, path):
    return f"[{label}](<{Path(path).as_posix()}>)"


def comparison_summary(attempts):
    rows = [row for row in attempts if row["stage"] == "comparison" and row["status"] == "ok"]
    result = []
    for model, device in sorted({(row["model"], row["device"]) for row in rows}):
        group = [row for row in rows if (row["model"], row["device"]) == (model, device)]
        short = [row["generation_seconds"] for row in group if row["requested_seconds"] < 30
                 and not row["load_seconds"]]
        long = [row["generation_seconds"] for row in group if row["requested_seconds"] >= 30]
        result.append({"model": model, "device": device, "samples": len(group),
                       "median_short_seconds": median(short) if short else None,
                       "median_ambience_seconds": median(long) if long else None,
                       "raw_clipped_files": sum(row["analysis"]["raw"]["clipped_samples"] > 0
                                                for row in group),
                       "master_clipped_files": sum(row["analysis"]["master"]["clipped_samples"] > 0
                                                   for row in group)})
    return result


def render_reports(folder, plan, result):
    attempts = result["runs"]
    names = {row["id"]: row["name"] for row in plan["cases"]}
    lines = [
        f"# Порівняння моделей SFX для {plan['project']}", "",
        f"Збережено **{result['completed']} із {result['expected']} зразків** парного порівняння.", "",
        "## Контрольні запуски", "",
        "| Модель і пристрій | Seed | Завантаження, с | Синтез, с | Декодування, с | Пік VRAM, МіБ | RAM воркера, МіБ | Довжина, с |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    columns = ("load_seconds", "synthesis_seconds", "decode_seconds", "peak_vram_reserved_mib",
               "peak_ram_worker_mib", "actual_seconds")
    for row in attempts:
        if row["stage"] == "smoke" and row["status"] == "ok":
            sample = artifact(f"{row['model']}/{row['device']}", row["master"])
            values = " | ".join(shown(row.get(col)) for col in columns)
            lines.append(f"| {sample} | {row['seed']} | {values} |")
    errors = list(dict.fromkeys((row["model"], row["device"], row["reason"])
                                for row in attempts if row["status"] == "error"))
    if errors:
        lines.extend(["", "## Обмеження прогону", ""])
        lines.extend(f"- {model}/{device} — {error.splitlines()[0]}" for model, device, error in errors)
    lines.extend(["", "## Продуктивність", ""])
    preferred = result["preferred_small_device"]
    if preferred:
        lines.append(f"Найшвидший доступний Small SFX у повторному контрольному запуску — {preferred}.")
    lines.append("Синтез включає кодування умов і дифузію. RAM — дискретні виміри робочого набору процесу. "
                 "VRAM — зарезервована пам’ять CUDA. Дані системної пам’яті та окремих запусків містить JSON.")
    summary = result.get("comparison_summary", [])
    if summary:
        lines.extend(["", "| Модель | Кліпи | Медіана коротких, с | Медіана атмосфер, с | Файли з кліпінгом Raw / Master |",
                      "| --- | ---: | ---: | ---: | ---: |"])
        for row in summary:
            lines.append(f"| {row['model']}/{row['device']} | {row['samples']} | "
                         f"{shown(row['median_short_seconds'])} | {shown(row['median_ambience_seconds'])} | "
                         f"{row['raw_clipped_files']} / {row['master_clipped_files']} |")
    if result["godot_pack"]:
        lines.extend(["", "## Тестовий пакет Godot", "",
                      artifact("Маніфест пакета", Path(result["godot_pack"]) / "manifest.json")])
    lines.extend(["", "[Промпти](prompts.json) · [Метрики](benchmarks.json) · "
                  "[Прослуховування](LISTENING_REVIEW.md) · [Ліцензії](LICENSES.md)"])
    if (folder / "VERIFICATION.md").is_file():
        lines.append("[Перевірки монтажу, Audio Edit і Godot](VERIFICATION.md)")
    (folder / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    render_listening(folder, names, attempts)


def render_listening(folder, names, attempts):
    review = folder / "LISTENING_REVIEW.md"
    notes = "\n## Нотатки прослуховування\n"
    previous = review.read_text(encoding="utf-8-sig") if review.is_file() else ""
    table, _, tail = previous.partition(notes)
    fields = (line.strip("| ").split(" | ") for line in table.splitlines() if line.startswith("| "))
    assessments = {tuple(row[:3]): row[-1] for row in fields if len(row) == 8}
    lines = [
        "# Порівняльне прослуховування SFX", "",
        "Усі зразки мають статус draft. У колонці «Художня оцінка» фіксуйте відповідність дії, атаку, згасання, "
        "повтори, сторонні голоси або музику та генеративні артефакти.",
        "Для циклів прослухайте щонайменше три повтори й відзначте клацання, перепади гучності та помітну періодичність.",
        "", "| Ефект | Модель | Seed | Файли | Активний час Raw / Master, с | Пік Raw / Master, дБFS | Кліпінг Raw / Master | Художня оцінка |",
        "| --- | --- | ---: | --- | ---: | ---: | ---: | --- |",
    ]
    order = {case_id: pos for pos, case_id in enumerate(names)}
    ordered = sorted(attempts, key=lambda row: (row["stage"] != "smoke", order[row["case"]],
                                                row["seed"], row["model"], row["device"]))
    for row in ordered:
        if row["status"] != "ok":
            continue
        analysis = row["analysis"]
        metrics = [f"{shown(analysis['raw'][field])} / {shown(analysis['master'][field])}"
                   for field in ("active_seconds", "peak_dbfs", "clipped_samples")]
        files = " · ".join(artifact(kind.capitalize(), row[kind]) for kind in ("raw", "master"))
        name = names[row["case"]] + (" (smoke)" if row["stage"] == "smoke" else "")
        identity = name, f"{row['model']}/{row['device']}", str(row["seed"])
        grade = assessments.get(identity, "Очікує прослуховування")
        lines.append("| " + " | ".join((*identity, files, *metrics, grade)) + " |")
    review.write_text("\n".join(lines) + "\n" + notes + tail, encoding="utf-8")
