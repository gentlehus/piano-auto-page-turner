"""
YouTube Downloader

Download audio from YouTube URLs with caching support.
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any
import logging

import yt_dlp

logger = logging.getLogger(__name__)


class YouTubeDownloader:
    """
    Download audio from YouTube with intelligent caching.

    Features:
    - Cache by video ID
    - Extract metadata
    - Resume support
    - Progress callback
    """

    def __init__(self, cache_dir: str = "data/cache/youtube"):
        """
        Initialize downloader.

        Args:
            cache_dir: Directory for cached downloads
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def download_audio(self, url: str, progress_callback=None) -> Dict[str, Any]:
        """
        Download audio from YouTube URL.

        Args:
            url: YouTube video URL
            progress_callback: Optional callback(status, progress)

        Returns:
            dict with keys:
                - audio_path: path to downloaded audio file
                - metadata: video metadata
                - video_id: YouTube video ID
                - cached: whether file was retrieved from cache
        """
        video_id = self._extract_video_id(url)
        if not video_id:
            raise ValueError(f"Invalid YouTube URL: {url}")

        # Check cache — scan for any existing file with this video ID
        cached_files = list(self.cache_dir.glob(f"{video_id}.*"))
        cache_meta = self.cache_dir / f"{video_id}.json"
        if cached_files:
            cache_audio = cached_files[0]
            logger.info(f"Cache hit: {video_id} ({cache_audio.name})")
            if cache_meta.exists():
                with open(cache_meta, 'r') as f:
                    metadata = json.load(f)
                return {
                    "audio_path": str(cache_audio),
                    "metadata": metadata,
                    "video_id": video_id,
                    "cached": True,
                }
            # Cache file exists but no JSON — treat as cache miss, will overwrite
            logger.warning(f"Cache file {cache_audio.name} exists but no metadata, re-downloading")

        logger.info(f"Downloading: {video_id}")

        output_template = str(self.cache_dir / "%(id)s.%(ext)s")

        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': output_template,
            'quiet': True,
            'no_warnings': True,
            'noplaylist': True,
            'extractaudio': True,
            'audioformat': 'm4a',
            'keepvideo': False,
            'progress_hooks': [self._make_progress_hook(progress_callback)] if progress_callback else [],
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)

                # Extract clean metadata
                metadata = {
                    "title": info.get('title', ''),
                    "duration": info.get('duration', 0),
                    "uploader": info.get('uploader', ''),
                    "upload_date": info.get('upload_date', ''),
                    "view_count": info.get('view_count', 0),
                    "description": info.get('description', '')[:500],
                }

                # Save metadata
                with open(cache_meta, 'w') as f:
                    json.dump(metadata, f, indent=2)

                # Use the actual downloaded file path
                downloaded_ext = info.get('ext', 'audio')
                audio_path = self.cache_dir / f"{video_id}.{downloaded_ext}"

                return {
                    "audio_path": str(audio_path),
                    "metadata": metadata,
                    "video_id": video_id,
                    "cached": False,
                }

        except Exception as e:
            logger.error(f"Download failed: {e}")
            raise

    def _extract_video_id(self, url: str) -> Optional[str]:
        """Extract YouTube video ID from URL."""
        import re

        patterns = [
            r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
            r'(?:youtu\.be\/)([0-9A-Za-z_-]{11})',
            r'^([0-9A-Za-z_-]{11})$',
        ]

        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)

        return None

    def _make_progress_hook(self, callback):
        """Create progress hook for yt-dlp."""
        def hook(d):
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes', 0)
                if total > 0:
                    progress = downloaded / total * 100
                    callback('downloading', progress)
            elif d['status'] == 'finished':
                callback('finished', 100)
        return hook

    def get_cache_info(self, video_id: str) -> Optional[Dict]:
        """Get cache metadata for a video."""
        cache_meta = self.cache_dir / f"{video_id}.json"
        if cache_meta.exists():
            with open(cache_meta, 'r') as f:
                return json.load(f)
        return None

    def clear_cache(self, video_id: str = None):
        """Clear cache entries."""
        if video_id:
            # Clear specific video
            for file in self.cache_dir.glob(f"{video_id}*"):
                file.unlink()
            logger.info(f"Cleared cache for {video_id}")
        else:
            # Clear all
            for file in self.cache_dir.glob("*"):
                file.unlink()
            logger.info("Cleared all cache")