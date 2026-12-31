import os

from PySide6.QtWidgets import QMenu, QMessageBox
from PySide6.QtCore import Qt

from utils.i18n_utils import t


class FilesActionsMixin:
    """Mixin that provides file context-menu actions."""

    def _on_files_context_menu(self, pos):
        """Right-click context menu on the file table."""
        rows = set(idx.row() for idx in self._files_table.selectedIndexes())
        if not rows:
            return
        from utils.theme_utils import themed_icon
        menu = QMenu(self._files_table)
        open_folder_action = menu.addAction(themed_icon("folder-open"), t("files.open_folder"))
        menu.addSeparator()
        copy_icon = themed_icon("copy")
        copy_path_action = menu.addAction(copy_icon, t("files.copy_path"))
        copy_name_action = menu.addAction(copy_icon, t("files.copy_name"))
        menu.addSeparator()
        restructure_action = menu.addAction(themed_icon("rename"), t("files.restructure_selected"))
        menu.addSeparator()
        normalize_action = menu.addAction(themed_icon("normalize"), t("files.normalize_context_menu"))
        menu.addSeparator()
        batch_action = menu.addAction(themed_icon("search"), t("batch.context_menu"))
        number_action = menu.addAction(themed_icon("list-ordered"), t("files.number_tracks"))
        menu.addSeparator()
        delete_action = menu.addAction(themed_icon("delete"), t("files.delete"))
        action = menu.exec(self._files_table.viewport().mapToGlobal(pos))
        if action == open_folder_action:
            self._open_selected_folders(rows)
        elif action == delete_action:
            self._delete_selected_files(rows)
        elif action == restructure_action:
            self._restructure_selected_files(rows)
        elif action == normalize_action:
            self._on_normalize_selected(rows)
        elif action == batch_action:
            self._on_batch_identify_selected(rows)
        elif action == number_action:
            self._on_number_tracks_selected(rows)
        elif action == copy_path_action:
            self._copy_selected_paths(rows)
        elif action == copy_name_action:
            self._copy_selected_names(rows)

    def _get_selected_filepaths(self, rows):
        """Return list of absolute paths for the given selected rows."""
        filepaths = []
        for r in rows:
            item = self._files_table.item(r, 0)
            if item:
                fp = item.data(Qt.UserRole)
                if fp and os.path.isfile(fp):
                    filepaths.append(fp)
        return filepaths

    def _copy_selected_paths(self, rows):
        filepaths = self._get_selected_filepaths(rows)
        if filepaths:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText("\n".join(filepaths))

    def _copy_selected_names(self, rows):
        filepaths = self._get_selected_filepaths(rows)
        if filepaths:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText("\n".join(os.path.basename(fp) for fp in filepaths))

    def _open_selected_files(self, rows):
        filepaths = self._get_selected_filepaths(rows)
        if filepaths:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            for fp in filepaths:
                QDesktopServices.openUrl(QUrl.fromLocalFile(fp))

    def _open_selected_folders(self, rows):
        filepaths = self._get_selected_filepaths(rows)
        if filepaths:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            folders = set(os.path.dirname(fp) for fp in filepaths)
            for folder in folders:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _delete_selected_files(self, rows):
        """Delete the files in the given selected rows."""
        filepaths = []
        filenames = []
        for r in rows:
            item = self._files_table.item(r, 0)
            if item:
                fp = item.data(Qt.UserRole)
                if fp and os.path.isfile(fp):
                    filepaths.append(fp)
                    filenames.append(os.path.basename(fp))
        if not filepaths:
            return
        msg = t("files.delete_confirm_text") if len(filepaths) == 1 else t("files.delete_confirm_text_multi")
        reply = QMessageBox.question(
            self,
            t("files.delete_confirm_title"),
            msg.format(files="\n".join(f" • {n}" for n in filenames)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        from utils.trash_utils import TrashUnavailableError, move_to_trash

        failed = []
        remaining = []
        for index, fp in enumerate(filepaths):
            try:
                move_to_trash(fp)
            except TrashUnavailableError:
                remaining = filepaths[index:]
                break
            except Exception as exc:
                failed.append((os.path.basename(fp), str(exc)))
        if remaining:
            reply = QMessageBox.question(
                self,
                t("files.delete_confirm_title"),
                t("files.trash_unavailable"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                for fp in remaining:
                    try:
                        os.remove(fp)
                    except OSError as exc:
                        failed.append((os.path.basename(fp), str(exc)))
        self.refresh_files_list()
        if failed:
            details = "\n".join(f" • {name} — {reason}" for name, reason in failed)
            QMessageBox.warning(
                self,
                t("files.delete_error_title"),
                t("files.delete_error_text").format(files=details),
            )

    def _on_remove_empty_folders(self):
        """Remove all empty directories under the download folder."""
        directory = self.path_entry.text().strip()
        if not directory or not os.path.isdir(directory):
            return
        empty_dirs = self._find_empty_dirs(directory)
        if not empty_dirs:
            QMessageBox.information(self, t("files.remove_empty_folders"), t("files.remove_empty_none"))
            return
        reply = QMessageBox.question(
            self,
            t("files.remove_empty_folders"),
            t("files.remove_empty_confirm", count=len(empty_dirs)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        removed = 0
        for path in empty_dirs:
            try:
                os.rmdir(path)
                removed += 1
            except OSError:
                pass
        QMessageBox.information(
            self, t("files.remove_empty_folders"), t("files.remove_empty_done", count=removed)
        )
        self.refresh_files_list()

    @staticmethod
    def _find_empty_dirs(root_dir: str) -> list:
        """Return paths of directories under *root_dir* that are empty
        after cascading removal of empty subdirectories."""
        empty = set()
        for current, dirs, files in os.walk(root_dir, topdown=False):
            for name in dirs:
                path = os.path.join(current, name)
                try:
                    entries = os.listdir(path)
                except OSError:
                    continue
                if all(os.path.join(path, e) in empty for e in entries):
                    empty.add(path)
        return sorted(empty, key=lambda p: p.count(os.sep), reverse=True)
