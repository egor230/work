from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

SUPPORTED_INPUT_EXTENSIONS = {
    ".doc",
    ".docx",
    ".pdf",
    ".html",
    ".htm",
    ".md",
    ".markdown",
    ".txt",
    ".odt",
    ".rtf",
    ".epub",
    ".rst",
    ".tex",
}

FORMAT_MAP: dict[str, tuple[str, list[str]]] = {
    "Markdown": (".md", ["-t", "gfm", "--wrap=none"]),
    "PDF": (".pdf", ["-t", "pdf", "--pdf-engine=pdflatex"]),
    "HTML": (".html", ["-t", "html"]),
    "TXT": (".txt", ["-t", "plain", "--wrap=none"]),
}


class DocumentConverter(QWidget):
    """Конвертация документов между форматами через pandoc/libreoffice."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Document Converter (pandoc)")
        self.setGeometry(650, 300, 580, 260)

        self.apply_light_theme()
        self._build_ui()

    def _build_ui(self) -> None:
        self.input_label = QLabel("Input file or folder:")
        self.input_path = QLineEdit()
        self.select_input_btn = QPushButton("Select Input File/Folder")
        self.select_input_btn.clicked.connect(self.select_input)

        self.output_dir_label = QLabel("Output directory:")
        self.output_dir_path = QLineEdit()
        self.select_output_dir_btn = QPushButton("Select Output Directory")
        self.select_output_dir_btn.clicked.connect(self.select_output_dir)

        self.format_label = QLabel("Target format:")
        self.format_combo = QComboBox()
        self.format_combo.addItems(list(FORMAT_MAP.keys()))

        self.convert_btn = QPushButton("Convert")
        self.convert_btn.clicked.connect(self.convert_documents)

        self.status_bar = QStatusBar()
        self.status_bar.showMessage("Ready")

        input_layout = QHBoxLayout()
        input_layout.addWidget(self.input_path)
        input_layout.addWidget(self.select_input_btn)

        output_layout = QHBoxLayout()
        output_layout.addWidget(self.output_dir_path)
        output_layout.addWidget(self.select_output_dir_btn)

        format_layout = QHBoxLayout()
        format_layout.addWidget(self.format_label)
        format_layout.addWidget(self.format_combo)
        format_layout.addStretch()

        layout = QVBoxLayout()
        layout.addWidget(self.input_label)
        layout.addLayout(input_layout)
        layout.addWidget(self.output_dir_label)
        layout.addLayout(output_layout)
        layout.addLayout(format_layout)
        layout.addWidget(self.convert_btn)
        layout.addWidget(self.status_bar)
        self.setLayout(layout)

    def apply_light_theme(self) -> None:
        """Устанавливает светлую тему Fusion."""
        app = QApplication.instance()
        if app is None:
            return
        app.setStyle("Fusion")

        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(240, 240, 240))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Base, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(245, 245, 245))
        palette.setColor(QPalette.ColorRole.Text, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.Button, QColor(220, 220, 220))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(0, 0, 0))
        palette.setColor(QPalette.ColorRole.BrightText, QColor(255, 0, 0))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 120, 215))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        app.setPalette(palette)

    # ------------------------------------------------------------------
    # UI helpers
    # ------------------------------------------------------------------

    def _set_status(self, message: str) -> None:
        self.status_bar.showMessage(message)
        app = QApplication.instance()
        if app is not None:
            app.processEvents()

    def select_input(self) -> None:
        """Выбор входного файла или папки через zenity."""
        choice = subprocess.run(
            [
                "zenity",
                "--question",
                "--text=What do you want to select?\n\nChoose 'Yes' for File, 'No' for Directory",
                "--ok-label=File",
                "--cancel-label=Directory",
            ],
            capture_output=True,
            check=False,
        )

        if choice.returncode == 0:
            file_filter = "Document files | " + " ".join(f"*{ext}" for ext in sorted(SUPPORTED_INPUT_EXTENSIONS))
            cmd = subprocess.run(
                ["zenity", "--file-selection", f"--file-filter={file_filter}"],
                capture_output=True,
                text=True,
                check=False,
            )
            if cmd.returncode == 0:
                path = cmd.stdout.strip()
                self.input_path.setText(path)
                self.output_dir_path.setText(str(Path(path).parent))
        else:
            cmd = subprocess.run(
                ["zenity", "--file-selection", "--directory"],
                capture_output=True,
                text=True,
                check=False,
            )
            if cmd.returncode == 0:
                path = cmd.stdout.strip()
                self.input_path.setText(path)
                self.output_dir_path.setText(path)

    def select_output_dir(self) -> None:
        """Выбор выходной папки через zenity."""
        selected_path = self.input_path.text().strip()
        cmd_args = ["zenity", "--file-selection", "--directory"]
        if selected_path:
            cmd_args.append(f"--filename={selected_path}")

        cmd = subprocess.run(cmd_args, capture_output=True, text=True, check=False)
        if cmd.returncode == 0:
            self.output_dir_path.setText(cmd.stdout.strip())

    # ------------------------------------------------------------------
    # Conversion helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _command_available(command: str) -> bool:
        return shutil.which(command) is not None

    def _ensure_system_packages(self) -> bool:
        required_packages: list[str] = []
        if not self._command_available("pandoc"):
            required_packages.append("pandoc")
        if not self._command_available("libreoffice"):
            required_packages.append("libreoffice")

        if not required_packages:
            return True

        try:
            self._set_status("Установка недостающих системных пакетов...")
            subprocess.run(["pkexec", "apt-get", "update"], check=True)
            subprocess.run(["pkexec", "apt-get", "install", "-y", *required_packages], check=True)
            return True
        except subprocess.CalledProcessError:
            packages_str = " ".join(required_packages)
            QMessageBox.critical(
                self,
                "Error",
                f"Не удалось установить пакеты. Установите вручную: sudo apt install {packages_str}",
            )
            return False

    @staticmethod
    def _collect_files(input_path: Path, target_ext: str) -> list[Path]:
        source_extensions = {ext for ext in SUPPORTED_INPUT_EXTENSIONS if ext != target_ext.lower()}

        if input_path.is_file():
            return [input_path] if input_path.suffix.lower() in source_extensions else []

        files: list[Path] = []
        for child in sorted(input_path.iterdir()):
            if child.is_file() and child.suffix.lower() in source_extensions:
                files.append(child)
        return files

    @staticmethod
    def _fix_markdown_media_paths(md_file: Path) -> None:
        """Нормализует пути к изображениям и удаляет размерные атрибуты pandoc."""
        try:
            content = md_file.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"Warning: cannot read {md_file}: {exc}")
            return

        def replace_image(match: re.Match[str]) -> str:
            alt = match.group(1) or ""
            old_path = match.group(2)
            filename = Path(old_path).name
            return f"![{alt}](media/{filename})"

        content = re.sub(r"!\[(.*?)\]\((.+?)\)", replace_image, content)
        content = re.sub(r"\{width=.*?\}", "", content)
        content = re.sub(r"\{height=.*?\}", "", content)

        try:
            md_file.write_text(content, encoding="utf-8")
        except OSError as exc:
            print(f"Warning: cannot write {md_file}: {exc}")

    @staticmethod
    def _run_command(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, check=True, capture_output=True, text=True)

    def _convert_with_libreoffice(self, source: Path, output_dir: Path, target_format: str) -> bool:
        cmd = [
            "libreoffice",
            "--headless",
            "--convert-to",
            target_format,
            str(source),
            "--outdir",
            str(output_dir),
        ]
        try:
            self._run_command(cmd)
            return True
        except subprocess.CalledProcessError as exc:
            print(f"Error converting {source} via libreoffice: {exc.stderr}")
            return False

    def _convert_doc_like_to_markdown(
        self,
        source: Path,
        out_file: Path,
        output_dir: Path,
        pandoc_args: list[str],
    ) -> bool:
        """Конвертирует DOC/повреждённый DOCX через LibreOffice -> DOCX -> pandoc."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            repair_cmd = [
                "libreoffice",
                "--headless",
                "--convert-to",
                "docx",
                str(source),
                "--outdir",
                str(tmp_path),
            ]
            try:
                self._run_command(repair_cmd)
                repaired_files = sorted(tmp_path.glob("*.docx"))
                if not repaired_files:
                    print(f"Error: LibreOffice did not produce DOCX for {source}")
                    return False

                repaired_docx = repaired_files[0]
                cmd = ["pandoc", str(repaired_docx), "-o", str(out_file), *pandoc_args]
                self._run_command(cmd)
                self._fix_markdown_media_paths(out_file)
                return True
            except subprocess.CalledProcessError as exc:
                print(f"Error converting {source} via fallback pipeline: {exc.stderr}")
                return False

    @staticmethod
    def _read_text_file(path: Path) -> str:
        for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(encoding="utf-8", errors="replace")

    @classmethod
    def _markdown_to_plain_text(cls, text: str) -> str:
        """Лёгкая очистка Markdown в читаемый TXT без внешних зависимостей."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Убираем fenced code markers, сохраняя содержимое.
        text = re.sub(r"^```[^\n]*\n?", "", text, flags=re.MULTILINE)
        text = re.sub(r"^~~~[^\n]*\n?", "", text, flags=re.MULTILINE)
        # Картинки: ![alt](url) -> alt
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
        # Ссылки: [text](url) -> text (url)
        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
        # Заголовки, цитаты, списки
        text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s{0,3}>\s?", "", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*[-*+]\s+", "- ", text, flags=re.MULTILINE)
        text = re.sub(r"^\s*(\d+)\.\s+", r"\1. ", text, flags=re.MULTILINE)
        # Inline formatting
        text = re.sub(r"`([^`]+)`", r"\1", text)
        text = re.sub(r"(\*\*|__)(.*?)\1", r"\2", text)
        text = re.sub(r"(\*|_)(.*?)\1", r"\2", text)
        # HTML tags / pandoc attrs leftovers
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"\{[.#][^}]+\}", "", text)
        # Сжимаем лишние пустые строки
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"

    @classmethod
    def _convert_textlike_to_txt(cls, source: Path, out_file: Path) -> bool:
        """Быстрая конвертация текстовых форматов в TXT без pandoc."""
        try:
            content = cls._read_text_file(source)
            suffix = source.suffix.lower()
            if suffix in {".md", ".markdown"}:
                content = cls._markdown_to_plain_text(content)
            else:
                content = content.replace("\r\n", "\n").replace("\r", "\n")
                if not content.endswith("\n"):
                    content += "\n"
            out_file.write_text(content, encoding="utf-8")
            return True
        except OSError as exc:
            print(f"Error converting {source} to TXT: {exc}")
            return False

    def _convert_single_file(
        self,
        source: Path,
        output_dir: Path,
        selected_format: str,
        target_ext: str,
        pandoc_args: list[str],
    ) -> bool:
        out_file = output_dir / f"{source.stem}{target_ext}"
        suffix = source.suffix.lower()

        # Быстрый и безопасный путь для больших текстовых файлов.
        if selected_format == "TXT" and suffix in {".md", ".markdown", ".txt"}:
            return self._convert_textlike_to_txt(source, out_file)

        is_doc = suffix == ".doc"
        is_broken_docx = suffix == ".docx" and not zipfile.is_zipfile(source)

        if is_doc or is_broken_docx:
            if selected_format in {"PDF", "HTML", "TXT"}:
                lo_target = "txt" if selected_format == "TXT" else selected_format.lower()
                return self._convert_with_libreoffice(source, output_dir, lo_target)
            if selected_format == "Markdown":
                return self._convert_doc_like_to_markdown(source, out_file, output_dir, pandoc_args)

        cmd = ["pandoc", str(source), "-o", str(out_file), *pandoc_args]
        try:
            self._run_command(cmd)
            if selected_format == "Markdown":
                self._fix_markdown_media_paths(out_file)
            return True
        except subprocess.CalledProcessError as exc:
            err_msg = exc.stderr or str(exc)

            # Fallback для проблемных контейнеров: пробуем LibreOffice для поддерживаемых форматов.
            if ("container" in err_msg or "unpack" in err_msg) and selected_format in {"PDF", "HTML", "TXT"}:
                lo_target = "txt" if selected_format == "TXT" else selected_format.lower()
                if self._convert_with_libreoffice(source, output_dir, lo_target):
                    return True

            print(f"Error converting {source}: {err_msg}")
            return False

    # ------------------------------------------------------------------
    # Main action
    # ------------------------------------------------------------------

    def convert_documents(self) -> None:
        """Конвертирует выбранный файл или все поддерживаемые файлы в папке."""
        input_raw = self.input_path.text().strip()
        output_raw = self.output_dir_path.text().strip()
        selected_format = self.format_combo.currentText()

        if not input_raw:
            QMessageBox.critical(self, "Error", "Input path is empty.")
            return
        if not output_raw:
            QMessageBox.critical(self, "Error", "Output directory is empty.")
            return

        input_path = Path(input_raw).expanduser()
        output_dir = Path(output_raw).expanduser()

        if not input_path.exists():
            QMessageBox.critical(self, "Error", f"Input path does not exist: {input_path}")
            return

        if selected_format not in FORMAT_MAP:
            QMessageBox.critical(self, "Error", f"Unknown format: {selected_format}")
            return

        if not self._ensure_system_packages():
            return

        output_dir.mkdir(parents=True, exist_ok=True)

        target_ext, base_pandoc_args = FORMAT_MAP[selected_format]
        pandoc_args = list(base_pandoc_args)
        if selected_format == "Markdown":
            pandoc_args.extend([f"--extract-media={output_dir}", f"--resource-path={output_dir}"])

        files_to_convert = self._collect_files(input_path, target_ext)
        total_files = len(files_to_convert)

        if total_files == 0:
            self._set_status("Нет файлов для конвертации")
            QMessageBox.information(self, "Done", "Не найдено подходящих файлов для конвертации.")
            return

        converted_count = 0
        for index, source in enumerate(files_to_convert, start=1):
            self._set_status(f"Обработка {index} из {total_files}: {source.name}")
            if self._convert_single_file(source, output_dir, selected_format, target_ext, pandoc_args):
                converted_count += 1

        self._set_status(f"Успешно сконвертировано {converted_count} из {total_files} файлов.")
        QMessageBox.information(
            self,
            "Done",
            f"Converted {converted_count} of {total_files} file(s) to {selected_format}.",
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = DocumentConverter()
    window.show()
    sys.exit(app.exec())
