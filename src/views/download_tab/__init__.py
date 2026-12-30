from .setup import DownloadSetupMixin
from .source import DownloadSourceMixin
from .url import DownloadURLMixin
from .path import DownloadPathMixin
from .format import DownloadFormatMixin
from .playlist import DownloadPlaylistMixin
from .options import DownloadOptionsMixin
from .results import SoulseekResultsMixin
from .button import DownloadButtonMixin
from .disclaimer import DownloadDisclaimerMixin


class DownloadTabMixin(DownloadSetupMixin, DownloadSourceMixin, DownloadURLMixin,
                       DownloadPathMixin, DownloadFormatMixin, DownloadPlaylistMixin,
                       DownloadOptionsMixin, SoulseekResultsMixin,
                       DownloadButtonMixin, DownloadDisclaimerMixin):
    """Mixin that provides all download-tab widgets for MainApplicationView."""
    pass
