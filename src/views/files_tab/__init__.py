import os

# Suppress ffmpeg backend noise from QMediaPlayer
if 'AV_LOG_LEVEL' not in os.environ:
    os.environ['AV_LOG_LEVEL'] = 'quiet'
if 'QT_LOGGING_RULES' not in os.environ:
    os.environ['QT_LOGGING_RULES'] = 'qt.multimedia.ffmpeg.debug=false;qt.multimedia.ffmpeg.info=false'

from .metadata import _tag_label, _load_audio, _extract_title_artist, _check_lyrics, _extract_artwork, _extract_all_metadata, _extract_lyrics_text
from .artwork import _ArtworkLabel, _ArtworkWrapper
from .widgets import _SeekSlider
from .setup import FilesSetupMixin
from .player import FilesPlayerMixin
from .file_list import FilesListMixin
from .file_actions import FilesActionsMixin
from .restructure import FilesRestructureMixin
from .detail import FilesDetailMixin
from .multi_detail import FilesMultiDetailMixin
from .artwork_edit import FilesArtworkEditMixin
from .cover_selector import FilesCoverSelectorMixin
from .identify import FilesIdentifyMixin
from .lyrics_search import FilesLyricsSearchMixin
from .editor import FilesEditorMixin
from .track_numbering import FilesTrackNumberingMixin
from .i18n import FilesI18nMixin
from .batch_identify import BatchIdentifyMixin
from .normalize import FilesNormalizeMixin


class FilesMixin(
    FilesSetupMixin, FilesPlayerMixin, FilesListMixin, FilesActionsMixin,
    FilesRestructureMixin, FilesDetailMixin, FilesMultiDetailMixin,
    FilesArtworkEditMixin, FilesCoverSelectorMixin, FilesIdentifyMixin,
    FilesLyricsSearchMixin, FilesEditorMixin, FilesTrackNumberingMixin,
    FilesI18nMixin, BatchIdentifyMixin, FilesNormalizeMixin,
):
    """Mixin that provides the 'Download folder' tab."""
    pass
