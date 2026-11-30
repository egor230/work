import os, re, shutil, statistics, subprocess, sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton,
    QHBoxLayout, QVBoxLayout, QMessageBox, QStatusBar
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPalette, QColor


# Поддерживаемые форматы и способ их преобразования в Markdown:
#   plain  — читаем как текст (с подбором кодировки);
#   html   — html2text (при отсутствии — BeautifulSoup);
#   docx   — python-docx (при отсутствии — pandoc);
#   pdf    — PyMuPDF;
#   pandoc — всё остальное через pandoc (если установлен).
FORMAT_HANDLERS = {
    '.md': ('plain', None),
    '.markdown': ('plain', None),
    '.txt': ('plain', None),
    '.text': ('plain', None),
    '.html': ('html', None),
    '.htm': ('html', None),
    '.xhtml': ('html', None),
    '.docx': ('docx', 'docx'),
    '.pdf': ('pdf', None),
    '.odt': ('pandoc', 'odt'),
    '.rtf': ('pandoc', 'rtf'),
    '.epub': ('pandoc', 'epub'),
    '.rst': ('pandoc', 'rst'),
    '.tex': ('pandoc', 'latex'),
}


def _normalize(text: str) -> str:
    """Приводит переводы строк к \\n и оставляет ровно одну пустую строку в конце."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return text.rstrip('\n') + '\n'


def read_plain(path: Path) -> str | None:
    """Читает текстовый файл, перебирая популярные кодировки."""
    for enc in ('utf-8-sig', 'utf-8', 'cp1251', 'latin-1'):
        try:
            return _normalize(path.read_text(encoding=enc))
        except UnicodeDecodeError:
            continue
        except OSError:
            return None
    return None


def html_to_markdown(raw: str) -> str | None:
    """Преобразует HTML в Markdown через html2text, при его отсутствии — через BeautifulSoup."""
    try:
        import html2text
        converter = html2text.HTML2Text()
        converter.body_width = 0
        converter.unicode_snob = True
        converter.protect_links = False  # без угловых скобок вокруг URL
        return _normalize(converter.handle(raw))
    except ImportError:
        pass
    except Exception:
        pass

    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw, 'html.parser')
        for tag in soup(['script', 'style', 'noscript']):
            tag.decompose()
        return _normalize(soup.get_text('\n'))
    except Exception:
        return None


def _docx_inline(paragraph) -> str:
    """Собирает текст абзаца, сохраняя жирный, курсив и ссылки."""
    parts = []
    for run in paragraph.runs:
        text = run.text
        if not text:
            continue
        hyperlink = getattr(run, 'hyperlink', None)
        address = getattr(hyperlink, 'address', None) if hyperlink is not None else None
        if address:
            text = f'[{text}]({address})'
        if run.bold:
            text = f'**{text}**'
        if run.italic:
            text = f'*{text}*'
        parts.append(text)
    return ''.join(parts).strip()


def _docx_images(paragraph, doc, media_dir: Path, counter: list[int]) -> list[str]:
    """Извлекает встроенные в абзац картинки в папку media и возвращает ссылки на них."""
    result = []
    try:
        blips = paragraph._p.xpath('.//a:blip')
    except Exception:
        return result

    for blip in blips:
        try:
            from docx.oxml.ns import qn
            rel = doc.part.rels[blip.get(qn('r:embed'))]
            image = rel.target_part
            suffix = Path(str(image.partname)).suffix or '.png'
            counter[0] += 1
            name = f'image{counter[0]}{suffix}'
            media_dir.mkdir(parents=True, exist_ok=True)
            (media_dir / name).write_bytes(image.blob)
            result.append(f'![](media/{name})')
        except Exception:
            continue
    return result


def docx_to_markdown(path: Path, media_dir: Path) -> str | None:
    """Преобразует .docx в Markdown через python-docx, сохраняя порядок блоков."""
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        doc = Document(str(path))
        blocks = []
        image_counter = [0]

        for child in doc.element.body.iterchildren():
            if child.tag == qn('w:p'):
                paragraph = Paragraph(child, doc)
                for image in _docx_images(paragraph, doc, media_dir, image_counter):
                    blocks.append(image)

                text = _docx_inline(paragraph)
                if not text:
                    continue
                style = (paragraph.style.name or '').lower()
                if 'title' in style:
                    blocks.append(f'# {text}')
                elif style.startswith('heading'):
                    match = re.search(r'\d+', style)
                    level = min(int(match.group()), 6) if match else 2
                    blocks.append(f'{"#" * level} {text}')
                elif 'number' in style and 'list' in style:
                    blocks.append(f'1. {text}')
                elif 'list' in style:
                    blocks.append(f'- {text}')
                elif 'quote' in style:
                    blocks.append(f'> {text}')
                else:
                    blocks.append(text)

            elif child.tag == qn('w:tbl'):
                rows = []
                for row in Table(child, doc).rows:
                    cells = [
                        cell.text.replace('\r', ' ').replace('\n', ' ').replace('|', '\\|').strip()
                        for cell in row.cells
                    ]
                    rows.append(cells)
                if not rows:
                    continue
                width = max(len(row) for row in rows)
                rows = [row + [''] * (width - len(row)) for row in rows]
                table_lines = [
                    '| ' + ' | '.join(rows[0]) + ' |',
                    '| ' + ' | '.join(['---'] * width) + ' |',
                ]
                table_lines.extend('| ' + ' | '.join(row) + ' |' for row in rows[1:])
                blocks.append('\n'.join(table_lines))

        return _normalize('\n\n'.join(blocks)) if blocks else None
    except ImportError:
        return None
    except Exception:
        return None


def pdf_to_markdown(path: Path) -> str | None:
    """Извлекает текст PDF через PyMuPDF, помечая заголовки по размеру шрифта."""
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            return None

    try:
        document = fitz.open(str(path))
    except Exception:
        return None

    lines = []
    sizes = []
    try:
        for page in document:
            data = page.get_text('dict', sort=True)
            for block in data.get('blocks', []):
                if block.get('type') != 0:  # пропускаем изображения
                    continue
                for line in block.get('lines', []):
                    text = ''.join(span.get('text', '') for span in line.get('spans', [])).strip()
                    if not text:
                        continue
                    size = max((span.get('size', 0) for span in line.get('spans', [])), default=0)
                    lines.append((text, size))
                    sizes.append(size)
    except Exception:
        return None
    finally:
        document.close()

    if not lines:
        return None

    base_size = statistics.median(sizes) if sizes else 0
    result = []
    paragraph = []

    def flush():
        if paragraph:
            result.append(' '.join(paragraph))
            paragraph.clear()

    for text, size in lines:
        if base_size and size >= base_size * 1.6:
            flush()
            result.append(f'## {text}')
        elif base_size and size >= base_size * 1.25:
            flush()
            result.append(f'### {text}')
        else:
            paragraph.append(text)
            if text.endswith(('.', '!', '?', ':', ';', '»', '"')):
                flush()
    flush()

    return _normalize('\n\n'.join(result))


def _find_pandoc() -> str | None:
    executable = shutil.which('pandoc')
    if executable:
        return executable
    fallback = Path('/usr/bin/pandoc')
    return str(fallback) if fallback.is_file() else None


def pandoc_to_markdown(path: Path, source_format: str, media_dir: Path) -> str | None:
    """Преобразует документ через pandoc в GitHub-flavored Markdown."""
    executable = _find_pandoc()
    if not executable:
        return None
    try:
        media_dir.mkdir(parents=True, exist_ok=True)
        command = [
            executable, '-f', source_format, '-t', 'gfm-raw_html', '--wrap=none',
            '--extract-media', str(media_dir), str(path)
        ]
        process = subprocess.run(
            command, capture_output=True, text=True,
            encoding='utf-8', errors='replace'
        )
        if process.returncode != 0:
            return None
        return _normalize(process.stdout) or None
    except (OSError, subprocess.SubprocessError):
        return None


def document_to_markdown(path: Path, media_dir: Path) -> tuple[str | None, str | None]:
    """Возвращает (Markdown, причина_ошибки) для документа любого поддерживаемого формата."""
    handler = FORMAT_HANDLERS.get(path.suffix.lower())
    if handler is None:
        return None, 'неподдерживаемый формат'

    kind, source_format = handler
    try:
        if kind == 'plain':
            content = read_plain(path)
            error = None if content is not None else 'не удалось прочитать файл'
            return content, error

        if kind == 'html':
            raw = read_plain(path)
            if raw is None:
                return None, 'не удалось прочитать файл'
            content = html_to_markdown(raw)
            error = None if content is not None else 'нужен html2text или BeautifulSoup'
            return content, error

        if kind == 'docx':
            content = docx_to_markdown(path, media_dir)
            if content is None and source_format:
                content = pandoc_to_markdown(path, source_format, media_dir)
            error = None if content is not None else 'нужен python-docx или pandoc'
            return content, error

        if kind == 'pdf':
            content = pdf_to_markdown(path)
            error = None if content is not None else 'нужен PyMuPDF (pymupdf/fitz)'
            return content, error

        if kind == 'pandoc' and source_format:
            content = pandoc_to_markdown(path, source_format, media_dir)
            error = None if content is not None else 'нужен pandoc'
            return content, error
    except Exception as exc:
        return None, str(exc)

    return None, 'неизвестный формат'


class MarkdownMerger(QWidget):
    """Объединение документов разных форматов из выбранной папки в один Markdown."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Документы → Markdown")
        self.setGeometry(650, 300, 580, 300)

        self.apply_light_theme()

        # Виджеты для выбора папки с документами
        self.src_label = QLabel("Папка с документами:")
        self.src_path = QLineEdit()
        self.select_src_btn = QPushButton("Выбрать папку")
        self.select_src_btn.clicked.connect(self.select_src_dir)

        # Виджеты для выбора выходной папки
        self.dst_label = QLabel("Папка для сохранения:")
        self.dst_path = QLineEdit()
        self.select_dst_btn = QPushButton("Выбрать папку")
        self.select_dst_btn.clicked.connect(self.select_dst_dir)

        # Имя итогового Markdown-файла
        self.out_label = QLabel("Имя итогового файла:")
        self.out_name = QLineEdit("all_outfiles.md")

        # Подсказка по форматам
        self.formats_label = QLabel(
            "Форматы: md, txt, html, docx, pdf, odt, rtf, epub, rst, tex"
        )
        self.formats_label.setWordWrap(True)

        # Кнопка запуска объединения
        self.merge_btn = QPushButton("Объединить")
        self.merge_btn.clicked.connect(self.merge_files)

        # Статус-бар
        self.status_bar = QStatusBar()
        self.status_bar.showMessage("Готово")

        # Лэйауты
        src_layout = QHBoxLayout()
        src_layout.addWidget(self.src_path)
        src_layout.addWidget(self.select_src_btn)

        dst_layout = QHBoxLayout()
        dst_layout.addWidget(self.dst_path)
        dst_layout.addWidget(self.select_dst_btn)

        layout = QVBoxLayout()
        layout.addWidget(self.src_label)
        layout.addLayout(src_layout)
        layout.addWidget(self.dst_label)
        layout.addLayout(dst_layout)
        layout.addWidget(self.out_label)
        layout.addWidget(self.out_name)
        layout.addWidget(self.formats_label)
        layout.addWidget(self.merge_btn)
        layout.addWidget(self.status_bar)

        self.setLayout(layout)

    def apply_light_theme(self):
        """Светлая тема через QPalette."""
        app = QApplication.instance()
        app.setStyle('Fusion')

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

    def select_src_dir(self):
        """Выбор исходной папки через zenity (с учётом уже указанной папки назначения)."""
        dst = self.dst_path.text()
        cmd_args = ['zenity', '--file-selection', '--directory']
        if dst and os.path.isdir(dst):
            cmd_args.append(f'--filename={dst}')

        cmd = subprocess.run(cmd_args, capture_output=True, text=True)
        if cmd.returncode == 0:
            self.src_path.setText(cmd.stdout.strip())

    def select_dst_dir(self):
        """Выбор папки назначения через zenity (с учётом уже указанной исходной папки)."""
        src = self.src_path.text()
        cmd_args = ['zenity', '--file-selection', '--directory']
        if src and os.path.isdir(src):
            cmd_args.append(f'--filename={src}')

        cmd = subprocess.run(cmd_args, capture_output=True, text=True)
        if cmd.returncode == 0:
            self.dst_path.setText(cmd.stdout.strip())

    def merge_files(self):
        """Ищет документы поддерживаемых форматов, преобразует их в Markdown и объединяет."""
        src_dir = self.src_path.text().strip()
        dst_dir = self.dst_path.text().strip()

        if not src_dir or not dst_dir:
            QMessageBox.critical(self, "Ошибка", "Укажите обе директории.")
            return

        src_path = Path(src_dir)
        if not src_path.is_dir():
            QMessageBox.critical(self, "Ошибка", f"Папка не найдена: {src_dir}")
            return

        # Создаём выходную папку, если её нет
        dst_path = Path(dst_dir)
        dst_path.mkdir(parents=True, exist_ok=True)
        media_dir = dst_path / "media"

        # Находим все поддерживаемые файлы (без учёта регистра), исключая поддиректории
        documents = []
        for item in src_path.iterdir():
            if item.is_file() and item.suffix.lower() in FORMAT_HANDLERS:
                documents.append(item)

        if not documents:
            self.status_bar.showMessage("Документы не найдены")
            QMessageBox.information(
                self, "Готово",
                f"В папке\n{src_dir}\nне найдено ни одного поддерживаемого документа."
            )
            return

        # Сортируем по имени файла (лексикографически)
        documents.sort(key=lambda p: p.name)

        # Имя итогового файла задаёт пользователь; пустое значение — как раньше
        out_name = self.out_name.text().strip() or "all_outfiles.md"
        out_name = Path(out_name).name  # только имя файла, без путей
        if Path(out_name).suffix.lower() not in ('.md', '.markdown'):
            out_name += '.md'
        out_file = dst_path / out_name

        merged_count = 0
        skipped = []
        total = len(documents)

        try:
            with open(out_file, "w", encoding="utf-8") as out:
                for idx, file_path in enumerate(documents, 1):
                    # Обновляем статус-бар
                    progress_text = f"Обработка {idx} из {total}: {file_path.name}"
                    self.status_bar.showMessage(progress_text)
                    QApplication.instance().processEvents()

                    # Разделитель между файлами (кроме первого)
                    if idx > 1:
                        out.write("\n\n---\n\n")

                    # Заголовок с именем исходного файла
                    out.write(f"# {file_path.name}\n\n")

                    content, error = document_to_markdown(file_path, media_dir)
                    if content is not None:
                        out.write(content)
                        merged_count += 1
                    else:
                        reason = error or "неизвестная ошибка"
                        skipped.append(f"{file_path.name} ({reason})")
                        out.write(f"> **Ошибка преобразования:** {reason}\n")

            status = f"Объединено {merged_count} из {total} документов"
            self.status_bar.showMessage(status)

            message = (
                f"Объединено {merged_count} документ(ов) из {total}.\n"
                f"Результат:\n{out_file}"
            )
            if skipped:
                shown = '\n'.join(f"  • {item}" for item in skipped[:10])
                more = f"\n  … и ещё {len(skipped) - 10}" if len(skipped) > 10 else ""
                message += f"\n\nПропущено {len(skipped)}:\n{shown}{more}"
            QMessageBox.information(self, "Готово", message)

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось записать итоговый файл:\n{e}")

    def _read_md_file(self, file_path: Path) -> str | None:
        """Оставлено для совместимости: читает текстовый файл с подбором кодировки."""
        return read_plain(file_path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MarkdownMerger()
    window.show()
    sys.exit(app.exec())
