"""Animated logo: a pre-rendered 3D scene with a clip thumbnail composited onto the paper.

Frames are composited in real time on a worker thread, only for the current mode. The
worker always renders the newest requested frame, so a slow frame is dropped, not waited for.
"""

import ast
import logging
import re
import threading
from typing import NamedTuple
from pathlib import Path
from typing import Optional

import numpy as np
from PySide6.QtCore import QElapsedTimer, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import QLabel, QWidget

ANIMATION_DIR = Path(__file__).parent / "Resources" / "Animation"
EXAMPLE_IMAGE = ANIMATION_DIR / "Example.png"
PAPER_WIDTH = 1.8
PAPER_HEIGHT = 1.4
SLOW_FACTOR = 1.0 / 20.0
MIN_SPEED = 0.005
MAX_SPEED = 4.0
THUMB_WIDTH = 512
"""Width the thumbnail is shrunk to once; the paper covers only a small part of the frame."""
log = logging.getLogger(__name__)
_FRAME_RE = re.compile(r"^(\d+)\.Main\.png$")


class CroppedImage(NamedTuple):
    """A cropped render and where it sits in the full frame."""

    pixels: np.ndarray
    left: int
    top: int
    fullWidth: int
    fullHeight: int
    empty: bool


def _loadCropped(path: Path) -> CroppedImage:
    """Load a cropped render PNG and its ``CropOffsets`` metadata (see ``tools/anim-frame-offsets.md``)."""
    image = QImage(str(path))
    text = image.text("CropOffsets")
    if image.isNull() or not text:
        raise ValueError(f"{path.name}: missing image or CropOffsets metadata")
    meta = ast.literal_eval(text)
    if image.width() != meta["width"] or image.height() != meta["height"]:
        raise ValueError(f"{path.name}: size does not match CropOffsets")
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)[:, : image.width()].copy()
    return CroppedImage(pixels, meta["left"], meta["top"], meta["full_width"], meta["full_height"], bool(meta["empty"]))


class PaperTexture(NamedTuple):
    """A thumbnail prepared for sampling: one flat float32 plane (0..1) per colour channel."""

    planes: tuple[np.ndarray, np.ndarray, np.ndarray]
    width: int
    height: int


def makeTexture(rgb: np.ndarray) -> PaperTexture:
    """Prepare an ``(h, w, 3)`` uint8 or float32 (0..1) image for ``compositeFrame``."""
    scale = 1.0 / 255.0 if rgb.dtype == np.uint8 else 1.0
    planes = tuple(np.ascontiguousarray(rgb[..., c], dtype=np.float32).ravel() * np.float32(scale) for c in range(3))
    return PaperTexture(planes, rgb.shape[1], rgb.shape[0])


def compositeFrame(main: CroppedImage, mask: Optional[CroppedImage], thumb: "np.ndarray | PaperTexture") -> CroppedImage:
    """Composite the thumbnail onto the paper of one rendered frame.

    The mask's red and green channels hold the paper's UV coordinates and the blue
    channel its coverage. The paper is black in ``main``, so everything visible on it
    is lighting; the thumbnail is screened with it so the highlights stay on top.
    Main and mask are cropped differently, so both are placed by their full-frame offsets
    and the result covers the union of the two. Only the mask's rectangle is processed.

    Args:
        main: Cropped beauty render.
        mask: Cropped UV/coverage pass, or ``None`` if the paper is not visible.
        thumb: ``(th, tw, 3)`` uint8 thumbnail, or a ``PaperTexture``. Prepare it once with
            ``makeTexture`` when compositing many frames.

    Returns:
        The composited frame with its full-frame offsets.
    """
    if mask is None or mask.empty or not (mask.pixels[..., 2] > 0).any():
        return main
    texture = thumb if isinstance(thumb, PaperTexture) else makeTexture(thumb)
    tw, th = texture.width, texture.height
    mh, mw = mask.pixels.shape[:2]
    if main.empty:
        left, top, right, bottom = mask.left, mask.top, mask.left + mw, mask.top + mh
        base = np.zeros((mh, mw, 4), dtype=np.uint8)
    else:
        nh, nw = main.pixels.shape[:2]
        left, top = min(main.left, mask.left), min(main.top, mask.top)
        right, bottom = max(main.left + nw, mask.left + mw), max(main.top + nh, mask.top + mh)
        base = np.zeros((bottom - top, right - left, 4), dtype=np.uint8)
        base[main.top - top : main.top - top + nh, main.left - left : main.left - left + nw] = main.pixels
    region = base[mask.top - top : mask.top - top + mh, mask.left - left : mask.left - left + mw]

    alpha = mask.pixels[..., 2].astype(np.float32).ravel() * np.float32(1.0 / 255.0)
    fx = (np.float32(1.0) - mask.pixels[..., 0].astype(np.float32).ravel() * np.float32(1.0 / 255.0)) * np.float32(tw - 1)
    fy = (np.float32(1.0) - mask.pixels[..., 1].astype(np.float32).ravel() * np.float32(1.0 / 255.0)) * np.float32(th - 1)
    x0 = np.clip(fx.astype(np.int32), 0, tw - 2)
    y0 = np.clip(fy.astype(np.int32), 0, th - 2)
    wx = fx - x0.astype(np.float32)
    wy = fy - y0.astype(np.float32)
    index = y0 * tw + x0
    for channel, plane in enumerate(texture.planes):
        a = plane.take(index)
        b = plane.take(index + 1)
        c = plane.take(index + tw)
        d = plane.take(index + tw + 1)
        b -= a
        b *= wx
        a += b
        d -= c
        d *= wx
        c += d
        c -= a
        c *= wy
        a += c
        a *= alpha
        under = region[..., channel].astype(np.float32) * np.float32(1.0 / 255.0)
        screened = np.float32(1.0) - (np.float32(1.0) - under) * (np.float32(1.0) - a.reshape(mh, mw))
        region[..., channel] = np.clip(screened * 255.0 + 0.5, 0, 255).astype(np.uint8)
    np.maximum(region[..., 3], (alpha.reshape(mh, mw) * 255.0 + 0.5).astype(np.uint8), out=region[..., 3])
    return CroppedImage(base, left, top, main.fullWidth, main.fullHeight, False)


class _Frame(NamedTuple):
    """A rendered frame: its image and where it sits in the full frame."""

    image: QImage
    left: int
    top: int


def _renderFrame(paths: list[Path], index: int, thumb: PaperTexture, size: Optional[int]) -> tuple[QImage, int, int, int, int]:
    """Composite one frame: load its Main and Mask PNGs and put the thumbnail on the paper.

    Args:
        paths: The ``NNNN.Main.png`` files of the mode.
        index: Frame to render.
        thumb: Prepared thumbnail texture.
        size: Optional square size the frame is downscaled to.

    Returns:
        The image (null if the frame is empty), its left and top offsets and the full-frame size.
    """
    mainPath = paths[index]
    maskPath = mainPath.with_name(mainPath.name.replace(".Main.", ".Mask."))
    main = _loadCropped(mainPath)
    mask = _loadCropped(maskPath) if maskPath.exists() else None
    frame = compositeFrame(main, mask, thumb)
    pixels = np.ascontiguousarray(frame.pixels)
    image = QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.shape[1] * 4, QImage.Format.Format_RGBA8888).copy()
    left, top, fullW, fullH = frame.left, frame.top, frame.fullWidth, frame.fullHeight
    if frame.empty:
        image = QImage()
    elif size is not None:
        factor = size / max(fullW, fullH)
        image = image.scaled(
            max(1, round(image.width() * factor)),
            max(1, round(image.height() * factor)),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        left, top, fullW, fullH = round(left * factor), round(top * factor), round(fullW * factor), round(fullH * factor)
    return image, left, top, fullW, fullH


class _Renderer(QThread):
    """Renders the newest requested frame; requests that were replaced before they started are dropped."""

    frameReady = Signal(int, str, int, QImage, int, int, int, int)

    def __init__(self, size: Optional[int], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = size
        self._wake = threading.Condition()
        self._request: Optional[tuple[int, str, int, list[Path], PaperTexture]] = None
        self._stopping = False

    def request(self, generation: int, mode: str, index: int, paths: list[Path], thumb: PaperTexture) -> None:
        """Ask for a frame, replacing any request that has not started yet."""
        with self._wake:
            self._request = (generation, mode, index, paths, thumb)
            self._wake.notify()

    def stop(self) -> None:
        """Ask the thread to end and wait for it."""
        with self._wake:
            self._stopping = True
            self._wake.notify()
        self.wait()

    def run(self) -> None:
        while True:
            with self._wake:
                while self._request is None and not self._stopping:
                    self._wake.wait()
                if self._stopping:
                    return
                generation, mode, index, paths, thumb = self._request
                self._request = None
            try:
                image, left, top, fullW, fullH = _renderFrame(paths, index, thumb, self._size)
            except Exception:  # noqa: BLE001 - a bad frame must not end the animation
                log.exception("Could not render %s frame %d", mode, index)
                continue
            self.frameReady.emit(generation, mode, index, image, left, top, fullW, fullH)


def _modes() -> list[str]:
    """Return the animation modes: the sub folders of the animation directory."""
    return sorted(p.name for p in ANIMATION_DIR.iterdir() if p.is_dir())


def _framePaths(mode: str) -> list[Path]:
    """Return the ``NNNN.Main.png`` files of one mode in frame order."""
    return sorted(p for p in (ANIMATION_DIR / mode).iterdir() if _FRAME_RE.match(p.name))


def fitToPaper(image: QImage) -> QImage:
    """Fit an image inside a canvas with the paper's aspect ratio, padding with black."""
    width = image.width()
    height = round(width * PAPER_HEIGHT / PAPER_WIDTH)
    if height < image.height():
        height = image.height()
        width = round(height * PAPER_WIDTH / PAPER_HEIGHT)
    canvas = QImage(width, height, QImage.Format.Format_RGB888)
    canvas.fill(QColor(0, 0, 0))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage((width - image.width()) // 2, (height - image.height()) // 2, image)
    painter.end()
    return canvas


class AnimatedLogo(QLabel):
    """QLabel that plays the logo animation with a thumbnail on the paper.

    Only the frame being shown is composited, on a worker thread. Playback is a
    16 ms timer that advances by real elapsed time, so it keeps ``fps * speed``
    even when ticks are late; frames the worker cannot finish in time are skipped.
    When not playing it shows the first frame of the current mode.

    Clicking the right half plays at full speed; the left half plays 20x slower.
    The mouse wheel changes the speed, also while playing.

    The first frame's picture (the box) is scaled to the width of the anchor slot and
    placed at its bottom center; the rest of the scene may overflow the slot.
    """

    def __init__(self, parent: Optional[QWidget] = None, fps: float = 60.0, frameSize: Optional[int] = None) -> None:
        """Create the widget.

        Args:
            parent: Optional Qt parent.
            fps: Playback speed in frames per second at speed 1.
            frameSize: Optional square size to downscale frames to; ``None`` keeps native size.
        """
        super().__init__(parent)
        self._fps = fps
        self._frameSize = frameSize
        self._paths: dict[str, list[Path]] = {mode: _framePaths(mode) for mode in _modes()}
        self._counts: dict[str, int] = {mode: len(files) for mode, files in self._paths.items()}
        self._mode = "Idle" if "Idle" in self._counts else next(iter(self._counts), "")
        self._renderer = _Renderer(frameSize, self)
        self._renderer.frameReady.connect(self._onFrame)
        self._thumb: Optional[PaperTexture] = None
        self._generation = 0
        self._requested: Optional[tuple[int, str, int]] = None
        self._playing = False
        self._allowed = True
        self._position = 0.0
        self._speed = 1.0
        self._current: Optional[_Frame] = None
        self._full = QSize()
        self._anchor: Optional[QRect] = None
        self._box: Optional[QRectF] = None
        self._fallback = QIcon()
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def setAnchor(self, rect: Optional[QRect]) -> None:
        """Set the slot (in this widget's coordinates) the box must fit the width of and sit at the bottom center of.

        Everything else in the scene may draw outside it. ``None`` uses the whole widget.
        """
        self._anchor = rect
        self._refresh()

    def setFallbackIcon(self, icon: QIcon) -> None:
        """Set the icon shown until the first frame of the animation is rendered."""
        self._fallback = icon
        self._refresh()

    def setMode(self, mode: str) -> None:
        """Switch to another animation mode (a sub folder such as ``Idle`` or ``Recording``).

        A running animation continues at the same position; otherwise the mode's first frame is shown.
        """
        if mode not in self._counts:
            raise ValueError(f"unknown animation mode {mode!r}")
        self._mode = mode
        self._sync()
        if not self._timer.isActive():
            self._request(0)

    def _request(self, index: int) -> None:
        """Ask the worker for a frame of the current mode, unless that one was just asked for."""
        key = (self._generation, self._mode, index)
        if self._thumb is None or key == self._requested or not self._paths.get(self._mode):
            return
        self._requested = key
        if not self._renderer.isRunning():
            self._renderer.start()
        self._renderer.request(self._generation, self._mode, index, self._paths[self._mode], self._thumb)

    def setThumbnail(self, source: "str | Path | QImage") -> None:
        """Set the thumbnail on the paper. A running animation continues with it at once.

        Raises:
            ValueError: If the image cannot be loaded; the current thumbnail stays.
        """
        image = source if isinstance(source, QImage) else QImage(str(source))
        if image.isNull():
            raise ValueError(f"cannot load thumbnail {source!r}")
        image = fitToPaper(image.convertToFormat(QImage.Format.Format_RGB888))
        if image.width() > THUMB_WIDTH:
            image = image.scaledToWidth(THUMB_WIDTH, Qt.TransformationMode.SmoothTransformation)
        # Rows are padded to 4 bytes, so bytesPerLine is not a multiple of 3 for most widths
        rows = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())
        rgb = rows[:, : image.width() * 3].reshape(image.height(), image.width(), 3)
        self._thumb = makeTexture(rgb)
        self._generation += 1
        self._requested = None
        if not self._timer.isActive():
            self._request(0)

    def play(self, speed: Optional[float] = None, image: "str | Path | QImage | None" = None) -> None:
        """Play from the start.

        Args:
            speed: Optional new speed multiplier; ``None`` keeps the current one.
            image: Optional thumbnail to put on the paper. Without it the current thumbnail
                is kept, or ``EXAMPLE_IMAGE`` if none has been set yet.
        """
        if image is not None:
            self.setThumbnail(image)
        elif self._thumb is None:
            self.setThumbnail(EXAMPLE_IMAGE)
        if speed is not None:
            self._speed = speed
        self._position = 0.0
        self._playing = True
        self._sync()

    def setPlaybackAllowed(self, allowed: bool) -> None:
        """Pause or resume playback, e.g. while the window is minimized, covered or hidden."""
        self._allowed = allowed
        self._sync()

    def _sync(self) -> None:
        count = self._counts.get(self._mode, 0)
        run = self._playing and self._allowed and count > 0 and self._thumb is not None
        if run and not self._timer.isActive():
            self._clock.restart()
            self._timer.start()
            self._tick()
        elif not run:
            self._timer.stop()

    def _onFrame(self, generation: int, mode: str, index: int, image: QImage, left: int, top: int, fullWidth: int, fullHeight: int) -> None:
        if generation != self._generation or mode != self._mode:
            return
        self._current = _Frame(image, left, top)
        self._full = QSize(fullWidth, fullHeight)
        if index == 0 and not image.isNull():
            self._box = QRectF(left, top, image.width(), image.height())
        self._refresh()

    def _tick(self) -> None:
        self._position += self._clock.restart() * self._fps * self._speed / 1000.0
        index = int(self._position)
        if index >= self._counts[self._mode] - 1:
            self._playing = False
            self._timer.stop()
            index = 0
        self._request(index)

    def _refresh(self) -> None:
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        rect = self.contentsRect()
        if rect.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        frame = self._current
        if frame is None:
            if not self._fallback.isNull():
                self._fallback.paint(painter, self._anchor or rect, Qt.AlignmentFlag.AlignCenter)
        elif not frame.image.isNull() and not self._full.isEmpty():
            slot = self._anchor or rect
            box = self._box
            if box is not None:
                scale = slot.width() / box.width()
                originX = slot.x() + slot.width() / 2 - box.center().x() * scale
                originY = slot.y() + slot.height() - box.bottom() * scale
            else:
                scale = min(rect.width() / self._full.width(), rect.height() / self._full.height())
                originX = rect.x() + (rect.width() - self._full.width() * scale) / 2
                originY = rect.y() + (rect.height() - self._full.height() * scale) / 2
            target = QRectF(originX + frame.left * scale, originY + frame.top * scale, frame.image.width() * scale, frame.image.height() * scale)
            painter.drawImage(target, frame.image)
        painter.end()

    def playAt(self, x: float) -> None:
        """Play from the start at full speed for the right half, 20x slower for the left half.

        Args:
            x: Horizontal position in this widget's coordinates.
        """
        if self._allowed:
            self.play(1.0 if x >= self.width() / 2 else SLOW_FACTOR)

    def adjustSpeed(self, steps: float) -> None:
        """Scale the speed by 1.25 per step, within limits."""
        self._speed = min(MAX_SPEED, max(MIN_SPEED, self._speed * 1.25**steps))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.playAt(event.position().x())
        super().mousePressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.adjustSpeed(steps)
            event.accept()
        else:
            super().wheelEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._renderer.stop()
        super().closeEvent(event)
