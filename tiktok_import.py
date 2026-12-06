"""Pull a video from a TikTok link and hand back a local mp4 for upload.

Uses yt-dlp. TikTok changes its site often, so when downloads start failing the
first fix is usually rebuilding the image to pick up a newer yt-dlp.
"""
import logging
import os
import re
import tempfile
from urllib.parse import urlparse

import yt_dlp
from PIL import Image
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)

DEFAULT_EXPIRATION_DAYS = 60
MAX_FILESIZE = 1024 * 1024 * 1024  # match MAX_CONTENT_LENGTH for regular uploads

# Only TikTok hosts: keeps this from being a general "fetch any URL" endpoint.
_ALLOWED_HOST = re.compile(r'^([a-z0-9-]+\.)*tiktok\.com$')


class TikTokImportError(Exception):
    pass


def validate_url(url):
    url = (url or '').strip()
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not _ALLOWED_HOST.match((parsed.hostname or '').lower()):
        raise TikTokImportError("That doesn't look like a tiktok.com link.")
    return url


def download(url, workdir=None):
    """Download the video at `url` into a temp dir.

    Returns (local_path, suggested_key, info, thumb_path). thumb_path is a
    JPEG or None. The caller owns `workdir` and should delete it when finished.
    """
    url = validate_url(url)
    workdir = workdir or tempfile.mkdtemp(prefix='tiktok_')
    opts = {
        'outtmpl': os.path.join(workdir, '%(id)s.%(ext)s'),
        # Prefer H.264 mp4: some TikTok renditions are H.265, which most
        # browsers won't play inline.
        'format': 'best[ext=mp4][vcodec^=h264]/best[ext=mp4][vcodec^=avc]/best[ext=mp4]/best',
        'max_filesize': MAX_FILESIZE,
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
        'noprogress': True,
        'writethumbnail': True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(info)
    except yt_dlp.utils.DownloadError as e:
        logger.error(f"TikTok download failed for {url}: {e}")
        raise TikTokImportError(f"Couldn't download that video: {e}") from e

    if not os.path.exists(path):
        # max_filesize skips the download silently instead of raising.
        raise TikTokImportError("Nothing was downloaded. The video may be over 1GB or unavailable.")

    ext = os.path.splitext(path)[1] or '.mp4'
    uploader = info.get('uploader') or info.get('uploader_id') or 'tiktok'
    suggested = secure_filename(f"tiktok_{uploader}_{info.get('id', 'video')}{ext}")
    logger.info(f"Downloaded TikTok {info.get('id')} ({os.path.getsize(path)} bytes) to {path}")
    return path, suggested, info, _thumbnail_jpeg(workdir, path)


def _thumbnail_jpeg(workdir, video_path):
    """Convert whatever thumbnail yt-dlp wrote (usually webp) to a JPEG.

    JPEG because some link-preview scrapers don't accept webp for og:image.
    """
    for name in os.listdir(workdir):
        src = os.path.join(workdir, name)
        if src == video_path or not name.lower().endswith(('.webp', '.jpg', '.jpeg', '.png', '.image')):
            continue
        dest = os.path.join(workdir, 'thumb_converted.jpg')
        try:
            with Image.open(src) as im:
                im.convert('RGB').save(dest, 'JPEG', quality=85)
            return dest
        except Exception as e:
            logger.warning(f"Couldn't convert TikTok thumbnail {src}: {e}")
    return None


def metadata(info):
    """The fields the watch page shows, pulled from yt-dlp's info dict."""
    return {
        'title': (info.get('description') or info.get('title') or '').strip(),
        'uploader': info.get('uploader') or info.get('uploader_id') or '',
        'channel': info.get('channel') or info.get('creator') or '',
        'source_url': info.get('webpage_url') or '',
        'width': info.get('width'),
        'height': info.get('height'),
        'duration': info.get('duration'),
    }
