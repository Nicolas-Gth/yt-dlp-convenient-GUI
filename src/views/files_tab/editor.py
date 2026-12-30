import os
import traceback

from PySide6.QtCore import Qt

from utils.i18n_utils import t

from .metadata import _load_audio, _is_vorbis_comments
from .constants import _FIELD_KEYS, MIXED_FLAG_ROLE


def _tag_key_for_audio(audio, field_key):
    """Resolve a field name (or raw tag key) to the actual tag key for *audio*."""
    if field_key not in _FIELD_KEYS:
        return field_key
    if _is_vorbis_comments(audio):
        return _FIELD_KEYS[field_key][2]
    from mutagen.mp4 import MP4
    if isinstance(audio, MP4):
        return _FIELD_KEYS[field_key][1]
    return _FIELD_KEYS[field_key][0]


def _apply_tags_to_audio(audio, fields):
    """Apply ``(field_key, value)`` pairs to *audio* tags in place.

    Returns False if the audio object cannot hold tags.
    """
    if audio is None:
        return False
    if audio.tags is None:
        try:
            audio.add_tags()
        except Exception:
            return False
    if audio.tags is None:
        return False

    import mutagen.id3
    from mutagen.mp4 import MP4

    tags = audio.tags
    from utils import track_number_utils
    for field_key, val in fields:
        if field_key in ('tracknumber', 'tracktotal'):
            current_number, current_total = track_number_utils.read_track_number(audio)
            if field_key == 'tracknumber':
                if val:
                    parsed_number, parsed_total = track_number_utils.parse_track_value(val)
                    number = parsed_number or str(val).strip()
                    total = parsed_total if parsed_total is not None else current_total
                    track_number_utils.set_track_number(audio, number, total)
                else:
                    track_number_utils.clear_track_number(audio)
            else:
                if val:
                    track_number_utils.set_track_number(
                        audio, current_number or '0', str(val).strip()
                    )
                elif current_number:
                    track_number_utils.set_track_number(audio, current_number, None)
                else:
                    track_number_utils.clear_track_number(audio)
            continue
        key = _tag_key_for_audio(audio, field_key)
        if _is_vorbis_comments(audio):
            if val:
                tags[key] = [val]
            else:
                try:
                    del tags[key]
                except KeyError:
                    pass
        elif isinstance(audio, MP4):
            if val:
                tags[key] = [val]
            else:
                try:
                    del tags[key]
                except KeyError:
                    pass
        else:
            if val:
                frame = tags.get(key)
                if frame and hasattr(frame, 'text'):
                    frame.text = [val]
                else:
                    frame_cls = getattr(mutagen.id3, key, None)
                    if frame_cls:
                        tags.add(frame_cls(encoding=3, text=[val]))
            else:
                tags.delall(key)
    return True


class FilesEditorMixin:
    """Mixin that handles metadata editing and saving."""

    def _on_lyrics_changed(self):
        self._edited = True
        self._edit_reset_btn.show()
        self._edit_save_btn.show()

    def _on_meta_item_changed(self, item):
        if item.column() == 1 and item.flags() & Qt.ItemIsEditable:
            if item.data(MIXED_FLAG_ROLE):
                self._files_meta.blockSignals(True)
                item.setData(MIXED_FLAG_ROLE, None)
                self._files_meta.blockSignals(False)
            self._modified_rows.add(item.row())
            self._edited = True
            self._edit_reset_btn.show()
            self._edit_save_btn.show()

    def _on_reset_metadata(self):
        if getattr(self, '_multi_filepaths', None):
            self._show_multi_selection_detail(self._multi_filepaths)
        elif self._current_detail_filepath:
            self._files_meta.itemChanged.disconnect(self._on_meta_item_changed)
            self._show_file_detail(self._current_detail_filepath)

    def _on_save_metadata(self):
        if getattr(self, '_multi_filepaths', None):
            self._save_multi_metadata()
            return
        old_filepath = self._current_detail_filepath
        if not old_filepath:
            return
        self._files_meta.setCurrentCell(-1, -1)
        audio = _load_audio(old_filepath)
        if audio is None:
            return
        try:
            from mutagen.mp4 import MP4
            import mutagen.id3
            if audio.tags is None:
                try:
                    audio.add_tags()
                except Exception:
                    pass
            if audio.tags is None:
                return
            tags = audio.tags
            new_filepath = old_filepath
            # Handle lyrics (separate widget)
            lyrics_val = self._lyrics_edit.toPlainText()
            if lyrics_val.strip():
                if _is_vorbis_comments(audio):
                    tags['lyrics'] = [lyrics_val]
                elif isinstance(audio, MP4):
                    tags['\xa9lyr'] = [lyrics_val]
                else:
                    uslt = mutagen.id3.USLT(encoding=3, lang='eng', desc='', text=lyrics_val)
                    tags.delall('USLT')
                    tags.add(uslt)
            else:
                # Remove lyrics tag when text is empty
                if _is_vorbis_comments(audio):
                    try:
                        del tags['lyrics']
                    except KeyError:
                        pass
                elif isinstance(audio, MP4):
                    try:
                        del tags['\xa9lyr']
                    except KeyError:
                        pass
                else:
                    tags.delall('USLT')

            fields = []
            for row in range(self._files_meta.rowCount()):
                val_item = self._files_meta.item(row, 1)
                if not val_item:
                    continue
                key = val_item.data(Qt.UserRole)
                if key == '_filename_':
                    new_name = val_item.text().strip()
                    if new_name:
                        base, ext = os.path.splitext(new_name)
                        orig_ext = os.path.splitext(old_filepath)[1]
                        if not ext:
                            ext = orig_ext
                        elif ext.lower() != orig_ext.lower():
                            ext = orig_ext
                        new_filepath = os.path.join(os.path.dirname(old_filepath), base + ext)
                    continue
                is_fixed = key in _FIELD_KEYS
                if not is_fixed and row not in self._modified_rows:
                    continue
                fields.append((key, val_item.text()))

            _apply_tags_to_audio(audio, fields)
            audio.save()
            if new_filepath != old_filepath and os.path.exists(old_filepath):
                os.rename(old_filepath, new_filepath)
                self._current_detail_filepath = new_filepath
            self._invalidate_multi_cache([old_filepath, new_filepath])
            self._modified_rows.clear()
            self._edited = False
            self._edit_reset_btn.hide()
            self._edit_save_btn.hide()
            self._files_saved_selection = new_filepath
            self.refresh_files_list()
        except Exception as e:
            traceback.print_exc()
            print(f"Save metadata error: {e}")

    def _save_multi_metadata(self):
        """Apply edited metadata fields to all selected files."""
        filepaths = list(self._multi_filepaths)
        if not filepaths:
            return
        self._files_meta.setCurrentCell(-1, -1)
        modified = []
        for row in sorted(self._modified_rows):
            val_item = self._files_meta.item(row, 1)
            if not val_item:
                continue
            if not (val_item.flags() & Qt.ItemIsEditable):
                continue
            key = val_item.data(Qt.UserRole)
            if not key or key == '_filename_':
                continue
            modified.append((key, val_item.text()))
        if not modified:
            return

        from PySide6.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self,
            t("metadata.apply_to_selection_title"),
            t("metadata.apply_metadata_to_selection", count=len(filepaths)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        errors = []
        for filepath in filepaths:
            audio = _load_audio(filepath)
            if audio is None or not _apply_tags_to_audio(audio, modified):
                errors.append(os.path.basename(filepath))
                continue
            try:
                audio.save()
            except Exception:
                traceback.print_exc()
                errors.append(os.path.basename(filepath))

        if errors:
            QMessageBox.warning(
                self,
                t("artwork.error_title"),
                t("metadata.save_multi_error", files="\n".join(f" • {n}" for n in errors)),
            )
        self._modified_rows.clear()
        self._edited = False
        self._edit_reset_btn.hide()
        self._edit_save_btn.hide()
        self._invalidate_multi_cache(filepaths)
        self._show_multi_selection_detail(filepaths)
        self.refresh_files_list()
