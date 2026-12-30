"""yt-dlp post-processor adapter.

All the actual work (conversion, tags, cover art, lyrics, normalization,
renaming) now lives in :mod:`utils.media_finalizer`, so Soulseek downloads go
through the exact same pipeline.  This module only bridges yt-dlp's
post-processor interface to that shared implementation.
"""
from typing import Callable, Optional

import yt_dlp

from models import DownloadConfig
from utils.media_finalizer import clean_title, finalize_media


class CustomPostProcessor(yt_dlp.postprocessor.PostProcessor):
    """Custom post-processor for metadata, renaming and album covers."""

    # Kept for backwards compatibility with code/tests that used the helper.
    _clean_title = staticmethod(clean_title)

    def __init__(self, download_config: DownloadConfig,
                 normalize_callback: Optional[Callable] = None):
        super().__init__()
        self.config = download_config
        self.normalize_callback = normalize_callback

    def run(self, video_infos):
        """Process the downloaded file with the shared finalizer."""
        file_path = video_infos.get('filepath')
        if not file_path:
            return [], video_infos

        final_path = finalize_media(
            file_path,
            video_infos,
            self.config,
            on_track_summary=self.normalize_callback,
            preserve_source_tags=self.config.preserve_source_tags,
        )
        if final_path:
            video_infos['filepath'] = final_path
        return [], video_infos
